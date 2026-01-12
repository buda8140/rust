"""
Real-time мониторинг цен перед сделкой.

Проверяет:
- Цена не изменилась более чем на X%
- Предмет не стал overstock
- Предмет доступен для покупки/продажи
"""

import asyncio
from typing import Dict, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime, timedelta

from .logger import logger
from .scraper import ItemPrice


@dataclass
class PriceValidation:
    """Результат валидации цены."""
    is_valid: bool
    current_price: Optional[float] = None
    expected_price: Optional[float] = None
    deviation_percent: float = 0.0
    status: str = "normal"
    error_message: Optional[str] = None


class PriceMonitor:
    """
    Мониторинг цен в реальном времени.
    
    Использование:
        monitor = PriceMonitor(scraper, max_deviation=0.05)
        
        validation = await monitor.validate_price(
            item_name="AK-47 | Redline",
            site="dmarket",
            expected_price=15.50
        )
        
        if validation.is_valid:
            # Можно выполнять сделку
            pass
    """
    
    def __init__(self, scraper, max_deviation: float = 0.05, cache_ttl: int = 30):
        """
        Args:
            scraper: Экземпляр PriceScraper
            max_deviation: Максимальное допустимое отклонение цены (5% по умолчанию)
            cache_ttl: Время жизни кэша в секундах
        """
        self.scraper = scraper
        self.max_deviation = max_deviation
        self.cache_ttl = cache_ttl
        self._validation_cache: Dict[str, Tuple[PriceValidation, datetime]] = {}
    
    async def validate_price(
        self,
        item_name: str,
        site: str,
        expected_price: float,
        check_status: bool = True
    ) -> PriceValidation:
        """
        Валидация цены предмета перед сделкой.
        
        Args:
            item_name: Название предмета
            site: Сайт
            expected_price: Ожидаемая цена
            check_status: Проверять ли статус (overstock и т.д.)
            
        Returns:
            PriceValidation с результатом проверки
        """
        cache_key = f"{item_name}:{site}"
        
        # Проверяем кэш
        if cache_key in self._validation_cache:
            cached, timestamp = self._validation_cache[cache_key]
            if datetime.now() - timestamp < timedelta(seconds=self.cache_ttl):
                # Пересчитываем deviation для новой expected_price
                if cached.current_price:
                    deviation = abs(cached.current_price - expected_price) / expected_price
                    cached.deviation_percent = deviation * 100
                    cached.expected_price = expected_price
                    cached.is_valid = deviation <= self.max_deviation and cached.status == 'normal'
                return cached
        
        # Получаем актуальную цену
        try:
            current_price = await self._get_current_price(item_name, site)
            
            if current_price is None:
                return PriceValidation(
                    is_valid=False,
                    expected_price=expected_price,
                    error_message=f"Не удалось получить цену для {item_name} на {site}"
                )
            
            # Рассчитываем отклонение
            deviation = abs(current_price.buy_price - expected_price) / expected_price
            
            # Проверяем статус
            status = current_price.status if check_status else 'normal'
            
            is_valid = (
                deviation <= self.max_deviation and
                status not in ['overstock', 'unstable', 'unavailable']
            )
            
            validation = PriceValidation(
                is_valid=is_valid,
                current_price=current_price.buy_price,
                expected_price=expected_price,
                deviation_percent=deviation * 100,
                status=status,
                error_message=None if is_valid else self._get_error_message(deviation, status)
            )
            
            # Кэшируем результат
            self._validation_cache[cache_key] = (validation, datetime.now())
            
            return validation
            
        except Exception as e:
            logger.error(f"Ошибка валидации цены: {e}")
            return PriceValidation(
                is_valid=False,
                expected_price=expected_price,
                error_message=str(e)
            )

    async def _get_current_price(self, item_name: str, site: str) -> Optional[ItemPrice]:
        """Получение актуальной цены."""
        # Сначала проверяем кэш scraper'а
        cached = self.scraper.get_cached_price(item_name, site)
        
        if cached and self.scraper.is_cache_fresh(item_name, site, self.cache_ttl):
            return cached
        
        # Если кэш устарел - запрашиваем напрямую
        config = self.scraper.config['sites'].get(site, {})
        
        if config.get('has_api'):
            method_name = f'_scrape_{site}_api'
            if hasattr(self.scraper, method_name):
                method = getattr(self.scraper, method_name)
                prices = await method(config)
                
                for price in prices:
                    if price.item_name.lower() == item_name.lower():
                        return price
        
        # Возвращаем кэшированное значение если есть
        return cached
    
    def _get_error_message(self, deviation: float, status: str) -> str:
        """Формирование сообщения об ошибке."""
        messages = []
        
        if deviation > self.max_deviation:
            messages.append(f"Цена изменилась на {deviation*100:.1f}% (макс. {self.max_deviation*100}%)")
        
        if status == 'overstock':
            messages.append("Предмет в overstock")
        elif status == 'unstable':
            messages.append("Нестабильная цена")
        elif status == 'unavailable':
            messages.append("Предмет недоступен")
        
        return "; ".join(messages)
    
    async def validate_deal(
        self,
        item_name: str,
        buy_site: str,
        sell_site: str,
        buy_price: float,
        sell_price: float
    ) -> Tuple[bool, str]:
        """
        Полная валидация сделки.
        
        Returns:
            (is_valid, error_message)
        """
        # Проверяем цену покупки
        buy_validation = await self.validate_price(item_name, buy_site, buy_price)
        if not buy_validation.is_valid:
            return False, f"Покупка: {buy_validation.error_message}"
        
        # Проверяем цену продажи
        sell_validation = await self.validate_price(item_name, sell_site, sell_price)
        if not sell_validation.is_valid:
            return False, f"Продажа: {sell_validation.error_message}"
        
        # Пересчитываем прибыль с актуальными ценами
        if buy_validation.current_price and sell_validation.current_price:
            actual_profit = sell_validation.current_price - buy_validation.current_price
            if actual_profit <= 0:
                return False, f"Сделка стала убыточной: ${actual_profit:.2f}"
        
        return True, ""
    
    def clear_cache(self):
        """Очистка кэша валидации."""
        self._validation_cache.clear()
    
    def get_cache_stats(self) -> Dict:
        """Статистика кэша."""
        now = datetime.now()
        valid_count = sum(
            1 for _, (_, ts) in self._validation_cache.items()
            if now - ts < timedelta(seconds=self.cache_ttl)
        )
        return {
            'total_cached': len(self._validation_cache),
            'valid_cached': valid_count,
            'cache_ttl': self.cache_ttl
        }
