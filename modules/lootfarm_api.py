"""
Loot.Farm API клиент.

Loot.Farm предоставляет публичный JSON с ценами.
Для торговли требуется браузерная авторизация (Playwright).
"""

import aiohttp
from typing import Dict, List, Optional
from dataclasses import dataclass
from .logger import logger


@dataclass
class LootFarmItem:
    """Предмет на Loot.Farm."""
    name: str
    price: float  # В USD
    have: int  # Количество в наличии
    max: int  # Максимум для приема
    rate: float  # Курс обмена
    tradable: bool
    
    @property
    def is_overstock(self) -> bool:
        return self.have >= self.max
    
    @property
    def status(self) -> str:
        if self.is_overstock:
            return 'overstock'
        if not self.tradable:
            return 'unavailable'
        return 'normal'


class LootFarmAPI:
    """
    Клиент для Loot.Farm.
    
    Публичные endpoints:
    - https://loot.farm/fullPriceRUST.json - цены Rust
    - https://loot.farm/fullPrice.json - цены CS2
    - https://loot.farm/fullPriceDOTA.json - цены Dota 2
    - https://loot.farm/fullPriceTF.json - цены TF2
    """
    
    PRICE_URLS = {
        'rust': 'https://loot.farm/fullpriceRUST.json',
        'csgo': 'https://loot.farm/fullprice.json',
        'dota2': 'https://loot.farm/fullpriceDOTA.json',
        'tf2': 'https://loot.farm/fullpriceTF2.json'
    }
    
    # Бонус Loot.Farm при продаже (3%)
    SELL_BONUS = 0.03
    
    def __init__(self):
        self.session: Optional[aiohttp.ClientSession] = None
        self._price_cache: Dict[str, LootFarmItem] = {}
    
    async def init(self):
        """Инициализация."""
        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=30)
        )
        logger.info("LootFarm API инициализирован")
    
    async def close(self):
        """Закрытие."""
        if self.session:
            await self.session.close()
    
    async def get_prices(self, game: str = 'rust') -> List[LootFarmItem]:
        """
        Получение цен с Loot.Farm.
        
        Args:
            game: Игра ('rust', 'csgo', 'dota2', 'tf2')
            
        Returns:
            Список предметов с ценами
        """
        url = self.PRICE_URLS.get(game)
        if not url:
            logger.error(f"Unknown game: {game}")
            return []
        
        try:
            async with self.session.get(url) as resp:
                if resp.status != 200:
                    logger.error(f"LootFarm prices error: {resp.status}")
                    return []
                
                data = await resp.json()
                items = []
                
                # Новый формат: список объектов [{name, price, have, max, rate}, ...]
                if isinstance(data, list):
                    for item_data in data:
                        try:
                            name = item_data.get('name', '')
                            price_cents = item_data.get('price', 0)
                            have = item_data.get('have', 0)
                            max_items = item_data.get('max', 100)
                            rate = item_data.get('rate', 100)
                            
                            if price_cents > 0 and name:
                                item = LootFarmItem(
                                    name=name,
                                    price=price_cents / 100,  # центы -> доллары
                                    have=have,
                                    max=max_items,
                                    rate=rate / 100,  # процент -> множитель
                                    tradable=True
                                )
                                items.append(item)
                                self._price_cache[name] = item
                        except Exception as e:
                            logger.debug(f"Skip item: {e}")
                            continue
                
                # Старый формат: словарь {item_name: {price, have, max, ...}}
                elif isinstance(data, dict):
                    for item_name, item_data in data.items():
                        try:
                            if isinstance(item_data, dict):
                                price_cents = item_data.get('price', 0)
                                have = item_data.get('have', 0)
                                max_items = item_data.get('max', 100)
                                rate = item_data.get('rate', 100)
                                tradable = item_data.get('tradable', True)
                                
                                if price_cents > 0:
                                    item = LootFarmItem(
                                        name=item_name,
                                        price=price_cents / 100,
                                        have=have,
                                        max=max_items,
                                        rate=rate / 100 if rate > 10 else rate,
                                        tradable=tradable if isinstance(tradable, bool) else True
                                    )
                                    items.append(item)
                                    self._price_cache[item_name] = item
                        except Exception as e:
                            logger.debug(f"Skip item {item_name}: {e}")
                            continue
                
                logger.info(f"LootFarm: получено {len(items)} цен для {game}")
                return items
                
        except Exception as e:
            logger.error(f"LootFarm API error: {e}")
            return []
    
    def get_cached_price(self, item_name: str) -> Optional[LootFarmItem]:
        """Получение цены из кэша."""
        return self._price_cache.get(item_name)
    
    def calculate_sell_price(self, buy_price: float) -> float:
        """
        Расчет цены продажи с учетом бонуса.
        
        Loot.Farm дает +3% бонус при продаже.
        """
        return buy_price * (1 + self.SELL_BONUS)
    
    def get_arbitrage_opportunities(
        self,
        lootfarm_items: List[LootFarmItem],
        other_prices: Dict[str, float],
        min_profit_percent: float = 10.0
    ) -> List[Dict]:
        """
        Поиск арбитражных возможностей.
        
        Args:
            lootfarm_items: Предметы с Loot.Farm
            other_prices: Цены с другого сайта {item_name: price}
            min_profit_percent: Минимальный процент прибыли
            
        Returns:
            Список возможностей
        """
        opportunities = []
        
        for item in lootfarm_items:
            if item.is_overstock or not item.tradable:
                continue
            
            other_price = other_prices.get(item.name)
            if not other_price:
                continue
            
            # Покупаем на другом сайте, продаем на Loot.Farm
            buy_price = other_price
            sell_price = self.calculate_sell_price(item.price)
            
            profit = sell_price - buy_price
            roi = (profit / buy_price) * 100 if buy_price > 0 else 0
            
            if roi >= min_profit_percent:
                opportunities.append({
                    'item_name': item.name,
                    'buy_price': buy_price,
                    'sell_price': sell_price,
                    'profit': profit,
                    'roi': roi,
                    'lootfarm_have': item.have,
                    'lootfarm_max': item.max
                })
        
        # Сортируем по ROI
        opportunities.sort(key=lambda x: x['roi'], reverse=True)
        return opportunities


# Синглтон
_lootfarm_api: Optional[LootFarmAPI] = None

async def get_lootfarm_api() -> LootFarmAPI:
    """Получение глобального экземпляра."""
    global _lootfarm_api
    if _lootfarm_api is None:
        _lootfarm_api = LootFarmAPI()
        await _lootfarm_api.init()
    return _lootfarm_api
