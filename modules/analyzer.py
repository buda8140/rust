"""Модуль анализа арбитражных возможностей."""

from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from .logger import logger
from .scraper import ItemPrice


@dataclass
class ArbitrageDeal:
    """Арбитражная сделка."""
    item_name: str
    buy_site: str
    sell_site: str
    buy_price: float
    sell_price: float
    buy_commission: float
    sell_commission: float
    profit: float
    roi: float  # Return on Investment в процентах
    total_cost: float
    total_revenue: float
    
    def __str__(self):
        return (f"{self.item_name}: {self.buy_site} -> {self.sell_site} | "
                f"Buy: ${self.buy_price:.2f} -> Sell: ${self.sell_price:.2f} | "
                f"Profit: ${self.profit:.2f} ({self.roi:.1f}%)")


class ArbitrageAnalyzer:
    """Анализатор арбитражных возможностей."""
    
    def __init__(self, config: Dict, error_handler=None):
        self.config = config
        self.error_handler = error_handler
        self.site_commissions = self._load_commissions()
        self.min_profit_percent = config['trading'].get('min_profit_percent', 10)
        self.min_deal_amount = config['trading'].get('min_deal_amount_usd', 0.5)
        self.max_deal_amount = config['trading'].get('max_deal_amount_usd', 50)
    
    def _load_commissions(self) -> Dict[str, float]:
        """Загрузка комиссий сайтов из конфига."""
        commissions = {}
        for site_name, site_config in self.config['sites'].items():
            commissions[site_name] = site_config.get('commission', 0.05)
        return commissions
    
    def find_opportunities(self, prices: Dict[str, Dict[str, ItemPrice]]) -> List[ArbitrageDeal]:
        """
        Поиск арбитражных возможностей.
        
        Args:
            prices: {item_name: {site: ItemPrice}}
            
        Returns:
            Список выгодных сделок, отсортированных по ROI
        """
        opportunities = []
        
        for item_name, site_prices in prices.items():
            # Пропускаем предметы в черном списке
            if self.error_handler and self.error_handler.is_item_blacklisted(item_name):
                continue
            
            # Находим лучшую сделку для этого предмета
            deal = self._find_best_deal_for_item(item_name, site_prices)
            if deal:
                opportunities.append(deal)
        
        # КРИТИЧЕСКИ ВАЖНО: Приоритизируем предметы доступные в реальном инвентаре Loot.Farm
        def sort_key(deal):
            # Высший приоритет: предметы доступные у бота Loot.Farm (status='available')
            # Проверяем есть ли предмет в инвентаре Loot.Farm (независимо от направления сделки)
            lf_price = prices.get(deal.item_name, {}).get('lootfarm')
            if lf_price and lf_price.status == 'available':
                return (0, -deal.roi)  # Группа 0 (высший приоритет), сортировка по ROI
            
            # Обычный приоритет: остальные сделки
            return (1, -deal.roi)  # Группа 1, сортировка по ROI
        
        opportunities.sort(key=sort_key)
        
        # ИСПРАВЛЕНО: Считаем доступными все сделки с предметами, которые есть в инвентаре Loot.Farm
        available_count = len([d for d in opportunities 
                              if prices.get(d.item_name, {}).get('lootfarm', ItemPrice('', '', 0, 0)).status == 'available'])
        
        logger.info(f"Найдено {len(opportunities)} арбитражных возможностей")
        logger.info(f"🎯 Из них {available_count} доступны в реальном инвентаре Loot.Farm")
        
        return opportunities

    def _find_best_deal_for_item(self, item_name: str, 
                                  site_prices: Dict[str, ItemPrice]) -> Optional[ArbitrageDeal]:
        """
        Поиск лучшей сделки для конкретного предмета.
        
        Args:
            item_name: Название предмета
            site_prices: Цены на разных сайтах
            
        Returns:
            Лучшая сделка или None
        """
        best_deal = None
        best_roi = self.min_profit_percent
        
        sites = list(site_prices.keys())
        
        # Перебираем все пары сайтов
        for buy_site in sites:
            # Пропускаем отключенные сайты
            if self.error_handler and self.error_handler.is_site_disabled(buy_site):
                continue
            
            buy_price_obj = site_prices[buy_site]
            
            # СМЯГЧАЕМ ФИЛЬТРЫ - разрешаем больше предметов
            # Пропускаем только явно проблемные статусы
            if buy_price_obj.status in ['overstock']:  # Убираем 'unstable' из фильтра
                continue
            
            buy_price = buy_price_obj.buy_price
            if not buy_price or buy_price <= 0:
                continue
            
            # СМЯГЧАЕМ лимиты суммы - разрешаем меньшие сделки
            if buy_price < 0.1 or buy_price > self.max_deal_amount:  # Уменьшаем минимум с 0.5 до 0.1
                continue
            
            for sell_site in sites:
                if buy_site == sell_site:
                    continue
                
                if self.error_handler and self.error_handler.is_site_disabled(sell_site):
                    continue
                
                sell_price_obj = site_prices[sell_site]
                
                # СМЯГЧАЕМ фильтры для продажи
                if sell_price_obj.status == 'overstock':  # Только overstock, не unstable
                    continue
                
                sell_price = sell_price_obj.sell_price
                if not sell_price or sell_price <= 0:
                    continue
                
                # Рассчитываем прибыль
                deal = self._calculate_deal(
                    item_name, buy_site, sell_site, buy_price, sell_price
                )
                
                if deal and deal.roi > best_roi:
                    best_roi = deal.roi
                    best_deal = deal
        
        return best_deal
    
    def _calculate_deal(self, item_name: str, buy_site: str, sell_site: str,
                       buy_price: float, sell_price: float) -> Optional[ArbitrageDeal]:
        """
        Расчет параметров сделки.
        
        Returns:
            ArbitrageDeal если сделка выгодна, иначе None
        """
        buy_commission = self.site_commissions.get(buy_site, 0.05)
        sell_commission = self.site_commissions.get(sell_site, 0.05)
        
        # Учитываем бонусы (например, Loot.Farm)
        sell_bonus = self.config['sites'].get(sell_site, {}).get('bonus_percent', 0)
        
        # Расчет
        total_cost = buy_price * (1 + buy_commission)
        total_revenue = sell_price * (1 - sell_commission) * (1 + sell_bonus)
        profit = total_revenue - total_cost
        roi = (profit / total_cost) * 100 if total_cost > 0 else 0
        
        # Проверяем минимальную прибыль
        if roi < self.min_profit_percent:
            return None
        
        return ArbitrageDeal(
            item_name=item_name,
            buy_site=buy_site,
            sell_site=sell_site,
            buy_price=buy_price,
            sell_price=sell_price,
            buy_commission=buy_commission,
            sell_commission=sell_commission,
            profit=profit,
            roi=roi,
            total_cost=total_cost,
            total_revenue=total_revenue
        )
    
    def find_multi_site_chain(self, item_name: str, 
                              site_prices: Dict[str, ItemPrice]) -> Optional[List[ArbitrageDeal]]:
        """
        Поиск мультисайтовой цепочки A -> B -> C.
        
        Иногда выгоднее купить на A, продать на B, купить на B, продать на C.
        
        Returns:
            Список сделок в цепочке или None
        """
        # Для простоты пока возвращаем None
        # TODO: Реализовать поиск сложных цепочек
        return None
    
    def filter_by_balance(self, deals: List[ArbitrageDeal], 
                         balances: Dict[str, float]) -> List[ArbitrageDeal]:
        """
        Фильтрация сделок по доступному балансу.
        
        Args:
            deals: Список сделок
            balances: Балансы на сайтах
            
        Returns:
            Сделки, которые можно выполнить с текущим балансом
        """
        filtered = []
        for deal in deals:
            available = balances.get(deal.buy_site, 0)
            if available >= deal.total_cost:
                filtered.append(deal)
            else:
                # Логируем отклоненные сделки для отладки
                logger.debug(f"Отклонена по балансу: {deal.item_name} требует ${deal.total_cost:.2f}, доступно ${available:.2f}")
        
        logger.info(f"Фильтр по балансу: {len(deals)} → {len(filtered)} сделок")
        return filtered
    
    def get_top_opportunities(self, prices: Dict[str, Dict[str, ItemPrice]], 
                             balances: Dict[str, float], 
                             limit: int = 20,  # Увеличиваем лимит по умолчанию
                             buy_site_filter: str = None,
                             sell_site_filter: str = None) -> List[ArbitrageDeal]:
        """
        Получение топ арбитражных возможностей с учетом баланса.
        
        КРИТИЧЕСКИ ВАЖНО: Возвращает МНОГО альтернатив, а не только лучшую!
        
        Args:
            prices: Цены предметов
            balances: Балансы на сайтах
            limit: Максимальное количество сделок (увеличено до 20)
            buy_site_filter: Фильтр по сайту покупки (опционально)
            sell_site_filter: Фильтр по сайту продажи (опционально)
            
        Returns:
            Топ сделок (МНОГО альтернатив для выбора)
        """
        all_deals = self.find_opportunities(prices)
        
        # Фильтрация по сайтам
        if buy_site_filter or sell_site_filter:
            filtered_deals = []
            for deal in all_deals:
                if buy_site_filter and deal.buy_site != buy_site_filter:
                    continue
                if sell_site_filter and deal.sell_site != sell_site_filter:
                    continue
                filtered_deals.append(deal)
            all_deals = filtered_deals
            logger.info(f"После фильтрации по сайтам: {len(all_deals)} сделок")
        
        # Фильтрация по балансу
        available_deals = self.filter_by_balance(all_deals, balances)
        
        # КРИТИЧЕСКИ ВАЖНО: Возвращаем МНОГО доступных сделок
        # Не только первую лучшую, а ВСЕ до лимита!
        result = available_deals[:limit]
        
        logger.info(f"📊 АНАЛИЗ ВОЗМОЖНОСТЕЙ:")
        logger.info(f"  • Всего найдено: {len(all_deals)}")
        logger.info(f"  • Доступно по балансу: {len(available_deals)}")
        logger.info(f"  • Возвращаем альтернатив: {len(result)}")
        
        # Показываем разнообразие предметов
        unique_items = set(deal.item_name for deal in result)
        logger.info(f"  • Уникальных предметов: {len(unique_items)}")
        
        if len(unique_items) >= 3:
            logger.info("✅ ОТЛИЧНО: Много разных предметов для выбора")
        elif len(unique_items) >= 2:
            logger.info("⚠️ НОРМАЛЬНО: Есть альтернативы")
        else:
            logger.warning("❌ ПЛОХО: Мало альтернатив, бот может зациклиться!")
        
        return result
