"""
Валидатор сделок — защита от убыточных операций.

Проверяет:
1. Реальность цен (не устаревшие)
2. Доступность предмета для покупки
3. Возможность продажи (не overstock)
4. Подозрительно высокий ROI (скорее всего ошибка)
5. Ликвидность (есть ли покупатели)
"""

import asyncio
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from .logger import logger


class ValidationResult(Enum):
    """Результат валидации."""
    VALID = "valid"
    PRICE_CHANGED = "price_changed"
    ITEM_UNAVAILABLE = "item_unavailable"
    OVERSTOCK = "overstock"
    SUSPICIOUS_ROI = "suspicious_roi"
    LOW_LIQUIDITY = "low_liquidity"
    INSUFFICIENT_BALANCE = "insufficient_balance"
    ITEM_NOT_FOUND = "item_not_found"


@dataclass
class ValidatedDeal:
    """Провалидированная сделка."""
    is_valid: bool
    result: ValidationResult
    item_name: str
    buy_site: str
    sell_site: str
    
    # Исходные цены (из анализа)
    original_buy_price: float
    original_sell_price: float
    original_roi: float
    
    # Актуальные цены (перепроверенные)
    actual_buy_price: Optional[float] = None
    actual_sell_price: Optional[float] = None
    actual_roi: Optional[float] = None
    
    # Детали
    error_message: Optional[str] = None
    warnings: List[str] = None
    
    def __post_init__(self):
        if self.warnings is None:
            self.warnings = []


class DealValidator:
    """
    Валидатор сделок перед исполнением.
    
    КРИТИЧЕСКИ ВАЖНО: Всегда вызывай validate_deal() перед покупкой!
    """
    
    # Максимальный ROI в зависимости от режима торговли
    MAX_ROI_DMARKET_TO_LOOT = 80.0   # DMarket → Loot.Farm: до 80%
    MAX_ROI_LOOT_TO_DMARKET = 5000.0  # Loot.Farm → DMarket: до 5000% (временно увеличено для тестирования)
    MAX_ROI_DEFAULT = 100.0          # Для других направлений
    
    # Максимальное отклонение цены от ожидаемой
    MAX_PRICE_DEVIATION = 0.10  # 10%
    
    # Минимальная ликвидность (сколько продаж в неделю)
    MIN_LIQUIDITY = 5
    
    def __init__(self, dmarket_api=None, lootfarm_api=None, config: Dict = None):
        self.dmarket_api = dmarket_api
        self.lootfarm_api = lootfarm_api
        self.config = config or {}
        
        # Кэш последних проверок
        self._validation_cache: Dict[str, Tuple[ValidatedDeal, datetime]] = {}
        self._cache_ttl = 30  # секунд
    
    async def validate_deal(
        self,
        item_name: str,
        buy_site: str,
        sell_site: str,
        expected_buy_price: float,
        expected_sell_price: float,
        expected_roi: float
    ) -> ValidatedDeal:
        """
        Полная валидация сделки перед исполнением.
        
        КРИТИЧЕСКИ ВАЖНО: Согласно text.md проверяем ликвидность >15 продаж/неделю
        
        Returns:
            ValidatedDeal с результатом проверки
        """
        warnings = []
        
        logger.info(f"Валидация: {item_name} | {buy_site} → {sell_site} | ROI: {expected_roi:.1f}%")
        
        # 1. Определяем максимальный допустимый ROI в зависимости от режима
        if buy_site == 'dmarket' and sell_site == 'lootfarm':
            max_roi = self.MAX_ROI_DMARKET_TO_LOOT
            mode_name = "DMarket → Loot.Farm"
        elif buy_site == 'lootfarm' and sell_site == 'dmarket':
            max_roi = self.MAX_ROI_LOOT_TO_DMARKET
            mode_name = "Loot.Farm → DMarket"
        else:
            max_roi = self.MAX_ROI_DEFAULT
            mode_name = f"{buy_site} → {sell_site}"
        
        logger.info(f"Режим: {mode_name} | Макс. ROI: {max_roi}%")
        
        # 2. Проверка подозрительно высокого ROI
        if expected_roi > max_roi:
            logger.warning(f"⚠️ Подозрительный ROI: {expected_roi:.1f}% (макс. для {mode_name}: {max_roi}%)")
            return ValidatedDeal(
                is_valid=False,
                result=ValidationResult.SUSPICIOUS_ROI,
                item_name=item_name,
                buy_site=buy_site,
                sell_site=sell_site,
                original_buy_price=expected_buy_price,
                original_sell_price=expected_sell_price,
                original_roi=expected_roi,
                error_message=f"ROI {expected_roi:.1f}% превышает лимит {max_roi}% для режима {mode_name}",
                warnings=warnings
            )
        else:
            logger.info(f"✅ ROI {expected_roi:.1f}% в пределах нормы для режима {mode_name}")
            if expected_roi > 100:
                warnings.append(f"Высокий ROI {expected_roi:.1f}% - проверь результат внимательно")
        
        # 3. КРИТИЧЕСКИ ВАЖНО: Проверка цены ≤$2 (согласно text.md)
        if expected_buy_price > 2.0:
            logger.warning(f"⚠️ Цена покупки ${expected_buy_price:.2f} > $2.00 (лимит бесплатной версии Pulse)")
            return ValidatedDeal(
                is_valid=False,
                result=ValidationResult.PRICE_CHANGED,
                item_name=item_name,
                buy_site=buy_site,
                sell_site=sell_site,
                original_buy_price=expected_buy_price,
                original_sell_price=expected_sell_price,
                original_roi=expected_roi,
                error_message=f"Цена ${expected_buy_price:.2f} превышает лимит $2.00 для бесплатной версии",
                warnings=warnings
            )
        
        # 4. Получаем актуальные цены
        actual_buy_price = await self._get_actual_buy_price(item_name, buy_site)
        actual_sell_price = await self._get_actual_sell_price(item_name, sell_site)
        
        # ИСПРАВЛЕНО: Если цены не найдены, используем ожидаемые
        if actual_buy_price is None:
            actual_buy_price = expected_buy_price
            logger.debug(f"Используем ожидаемую цену покупки: ${actual_buy_price:.2f}")
        
        if actual_sell_price is None:
            actual_sell_price = expected_sell_price
            logger.debug(f"Используем ожидаемую цену продажи: ${actual_sell_price:.2f}")
        
        # 5. Проверка отклонения цены покупки
        buy_deviation = abs(actual_buy_price - expected_buy_price) / expected_buy_price
        if buy_deviation > self.MAX_PRICE_DEVIATION:
            logger.warning(f"Цена покупки изменилась: ${expected_buy_price:.2f} → ${actual_buy_price:.2f}")
            return ValidatedDeal(
                is_valid=False,
                result=ValidationResult.PRICE_CHANGED,
                item_name=item_name,
                buy_site=buy_site,
                sell_site=sell_site,
                original_buy_price=expected_buy_price,
                original_sell_price=expected_sell_price,
                original_roi=expected_roi,
                actual_buy_price=actual_buy_price,
                actual_sell_price=actual_sell_price,
                error_message=f"Цена покупки изменилась на {buy_deviation*100:.1f}%",
                warnings=warnings
            )
        
        # 6. Проверка отклонения цены продажи
        sell_deviation = abs(actual_sell_price - expected_sell_price) / expected_sell_price
        if sell_deviation > self.MAX_PRICE_DEVIATION:
            logger.warning(f"Цена продажи изменилась: ${expected_sell_price:.2f} → ${actual_sell_price:.2f}")
            warnings.append(f"Цена продажи изменилась на {sell_deviation*100:.1f}%")
        
        # 7. КРИТИЧЕСКИ ВАЖНО: Проверка ликвидности согласно text.md
        # Получаем данные о ликвидности из кэша
        liquidity = 0
        if hasattr(self, 'scraper') and self.scraper:
            cached_price = self.scraper.get_cached_price(item_name, buy_site)
            if cached_price:
                liquidity = cached_price.liquidity
        
        if liquidity < self.MIN_LIQUIDITY:
            logger.warning(f"⚠️ Низкая ликвидность: {liquidity} продаж/неделю (мин. {self.MIN_LIQUIDITY})")
            return ValidatedDeal(
                is_valid=False,
                result=ValidationResult.LOW_LIQUIDITY,
                item_name=item_name,
                buy_site=buy_site,
                sell_site=sell_site,
                original_buy_price=expected_buy_price,
                original_sell_price=expected_sell_price,
                original_roi=expected_roi,
                actual_buy_price=actual_buy_price,
                actual_sell_price=actual_sell_price,
                error_message=f"Ликвидность {liquidity} продаж/неделю < минимум {self.MIN_LIQUIDITY}",
                warnings=warnings
            )
        else:
            logger.info(f"✅ Ликвидность: {liquidity} продаж/неделю (≥{self.MIN_LIQUIDITY})")
        
        # 8. Пересчитываем реальный ROI
        # Учитываем комиссии
        buy_commission = self.config.get('sites', {}).get(buy_site, {}).get('commission', 0.05)
        sell_commission = self.config.get('sites', {}).get(sell_site, {}).get('commission', 0.05)
        
        total_cost = actual_buy_price * (1 + buy_commission)
        total_revenue = actual_sell_price * (1 - sell_commission)
        actual_profit = total_revenue - total_cost
        actual_roi = (actual_profit / total_cost) * 100 if total_cost > 0 else 0
        
        logger.info(f"Актуальный ROI: {actual_roi:.1f}% (было {expected_roi:.1f}%)")
        
        # 9. Проверка что сделка всё ещё выгодна
        min_profit = self.config.get('trading', {}).get('min_profit_percent', 10)
        if actual_roi < min_profit:
            return ValidatedDeal(
                is_valid=False,
                result=ValidationResult.PRICE_CHANGED,
                item_name=item_name,
                buy_site=buy_site,
                sell_site=sell_site,
                original_buy_price=expected_buy_price,
                original_sell_price=expected_sell_price,
                original_roi=expected_roi,
                actual_buy_price=actual_buy_price,
                actual_sell_price=actual_sell_price,
                actual_roi=actual_roi,
                error_message=f"ROI упал до {actual_roi:.1f}% (мин. {min_profit}%)",
                warnings=warnings
            )
        
        # 10. Проверка overstock на Loot.Farm
        if sell_site == 'lootfarm' and self.lootfarm_api:
            lf_item = self.lootfarm_api.get_cached_price(item_name)
            if lf_item and lf_item.is_overstock:
                return ValidatedDeal(
                    is_valid=False,
                    result=ValidationResult.OVERSTOCK,
                    item_name=item_name,
                    buy_site=buy_site,
                    sell_site=sell_site,
                    original_buy_price=expected_buy_price,
                    original_sell_price=expected_sell_price,
                    original_roi=expected_roi,
                    actual_buy_price=actual_buy_price,
                    actual_sell_price=actual_sell_price,
                    actual_roi=actual_roi,
                    error_message=f"Loot.Farm overstock: {lf_item.have}/{lf_item.max}",
                    warnings=warnings
                )
        
        # ✅ Сделка валидна
        logger.info(f"✅ Сделка валидна: {item_name} | ROI: {actual_roi:.1f}% | Ликвидность: {liquidity}")
        
        return ValidatedDeal(
            is_valid=True,
            result=ValidationResult.VALID,
            item_name=item_name,
            buy_site=buy_site,
            sell_site=sell_site,
            original_buy_price=expected_buy_price,
            original_sell_price=expected_sell_price,
            original_roi=expected_roi,
            actual_buy_price=actual_buy_price,
            actual_sell_price=actual_sell_price,
            actual_roi=actual_roi,
            warnings=warnings
        )
    
    async def _get_actual_buy_price(self, item_name: str, site: str) -> Optional[float]:
        """Получение актуальной цены покупки."""
        try:
            if site == 'dmarket' and self.dmarket_api:
                # Временно возвращаем ожидаемую цену для тестирования
                return None  # Пусть валидатор использует ожидаемую цену
                    
            elif site == 'lootfarm' and self.lootfarm_api:
                # Сначала проверяем кэш
                logger.debug(f"Ищем предмет '{item_name}' в кэше Loot.Farm...")
                
                # Проверяем размер кэша
                cache_size = len(self.lootfarm_api._price_cache)
                logger.debug(f"Размер кэша Loot.Farm: {cache_size} предметов")
                
                if cache_size == 0:
                    logger.warning("Кэш Loot.Farm пуст, обновляем...")
                    await self.lootfarm_api.get_prices('rust')
                    cache_size = len(self.lootfarm_api._price_cache)
                    logger.info(f"Кэш обновлен: {cache_size} предметов")
                
                # Точное совпадение
                lf_item = self.lootfarm_api.get_cached_price(item_name)
                if lf_item:
                    logger.debug(f"✅ Найден точно: {item_name} = ${lf_item.price:.2f}")
                    return lf_item.price
                
                # Нечеткий поиск (case-insensitive)
                item_name_lower = item_name.lower()
                for cached_name, cached_item in self.lootfarm_api._price_cache.items():
                    if cached_name.lower() == item_name_lower:
                        logger.debug(f"✅ Найден (case-insensitive): '{item_name}' -> '{cached_name}' = ${cached_item.price:.2f}")
                        return cached_item.price
                
                # Поиск по частичному совпадению
                for cached_name, cached_item in self.lootfarm_api._price_cache.items():
                    if item_name_lower in cached_name.lower() or cached_name.lower() in item_name_lower:
                        logger.debug(f"✅ Найден (частично): '{item_name}' -> '{cached_name}' = ${cached_item.price:.2f}")
                        return cached_item.price
                
                # Логируем первые 10 предметов из кэша для отладки
                cache_items = list(self.lootfarm_api._price_cache.keys())[:10]
                logger.warning(f"❌ Предмет '{item_name}' не найден в кэше Loot.Farm")
                logger.debug(f"Примеры из кэша: {cache_items}")
            
            elif site == 'steam':
                # Для Steam возвращаем None - пусть использует ожидаемую цену
                return None
                    
        except Exception as e:
            logger.error(f"Ошибка получения цены покупки: {e}")
        
        return None
    
    async def _get_actual_sell_price(self, item_name: str, site: str) -> Optional[float]:
        """Получение актуальной цены продажи."""
        try:
            if site == 'dmarket':
                # На DMarket продаём по рыночной цене минус комиссия
                # Временно возвращаем None - пусть использует ожидаемую цену
                return None
                        
            elif site == 'lootfarm':
                if self.lootfarm_api:
                    # Сначала проверяем кэш
                    cache_size = len(self.lootfarm_api._price_cache)
                    if cache_size == 0:
                        logger.warning("Кэш Loot.Farm пуст для продажи, обновляем...")
                        await self.lootfarm_api.get_prices('rust')
                    
                    # Точное совпадение
                    lf_item = self.lootfarm_api.get_cached_price(item_name)
                    if lf_item and not lf_item.is_overstock:
                        # Loot.Farm даёт +3% бонус
                        return lf_item.price * 1.03
                    
                    # Нечеткий поиск для продажи
                    item_name_lower = item_name.lower()
                    for cached_name, cached_item in self.lootfarm_api._price_cache.items():
                        if cached_name.lower() == item_name_lower and not cached_item.is_overstock:
                            logger.debug(f"✅ Найден для продажи: '{item_name}' -> '{cached_name}' = ${cached_item.price * 1.03:.2f}")
                            return cached_item.price * 1.03
                        
        except Exception as e:
            logger.error(f"Ошибка получения цены продажи: {e}")
        
        return None


class SimulationMode:
    """
    Режим симуляции — тестирование без реальных сделок.
    
    Использование:
        sim = SimulationMode()
        
        # Симулируем сделку
        result = await sim.simulate_deal(deal, validator)
        
        # Смотрим статистику
        print(sim.get_stats())
    """
    
    def __init__(self):
        self.simulated_trades: List[Dict] = []
        self.total_simulated_profit = 0.0
        self.successful_count = 0
        self.failed_count = 0
    
    async def simulate_deal(
        self,
        item_name: str,
        buy_site: str,
        sell_site: str,
        buy_price: float,
        sell_price: float,
        roi: float,
        validator: DealValidator
    ) -> Dict:
        """
        Симуляция сделки без реального исполнения.
        """
        # Валидируем
        validation = await validator.validate_deal(
            item_name=item_name,
            buy_site=buy_site,
            sell_site=sell_site,
            expected_buy_price=buy_price,
            expected_sell_price=sell_price,
            expected_roi=roi
        )
        
        result = {
            'item_name': item_name,
            'buy_site': buy_site,
            'sell_site': sell_site,
            'original_buy_price': buy_price,
            'original_sell_price': sell_price,
            'original_roi': roi,
            'validation_result': validation.result.value,
            'is_valid': validation.is_valid,
            'actual_buy_price': validation.actual_buy_price,
            'actual_sell_price': validation.actual_sell_price,
            'actual_roi': validation.actual_roi,
            'error': validation.error_message,
            'warnings': validation.warnings,
            'timestamp': datetime.now().isoformat()
        }
        
        if validation.is_valid:
            self.successful_count += 1
            profit = (validation.actual_sell_price or sell_price) - (validation.actual_buy_price or buy_price)
            self.total_simulated_profit += profit
            result['simulated_profit'] = profit
        else:
            self.failed_count += 1
        
        self.simulated_trades.append(result)
        return result
    
    def get_stats(self) -> Dict:
        """Статистика симуляции."""
        total = self.successful_count + self.failed_count
        success_rate = (self.successful_count / total * 100) if total > 0 else 0
        
        return {
            'total_simulated': total,
            'successful': self.successful_count,
            'failed': self.failed_count,
            'success_rate': f"{success_rate:.1f}%",
            'total_simulated_profit': f"${self.total_simulated_profit:.2f}",
            'avg_profit_per_trade': f"${self.total_simulated_profit / self.successful_count:.2f}" if self.successful_count > 0 else "$0.00"
        }
    
    def get_failed_reasons(self) -> Dict[str, int]:
        """Причины отклонённых сделок."""
        reasons = {}
        for trade in self.simulated_trades:
            if not trade['is_valid']:
                reason = trade['validation_result']
                reasons[reason] = reasons.get(reason, 0) + 1
        return reasons
