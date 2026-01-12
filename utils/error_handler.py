"""Обработка ошибок для Rust Arbitrage Bot."""

import time
import asyncio
from typing import Dict, Callable, Any, Optional
from dataclasses import dataclass, field
from enum import Enum


class ErrorType(Enum):
    """Типы ошибок."""
    SITE_UNAVAILABLE = "site_unavailable"
    ORDER_CANCELLED = "order_cancelled"
    ITEM_OVERSTOCK = "item_overstock"
    STEAM_BAN = "steam_ban"
    INSUFFICIENT_BALANCE = "insufficient_balance"
    TRADE_TIMEOUT = "trade_timeout"
    PRICE_CHANGED = "price_changed"
    API_ERROR = "api_error"
    UNKNOWN = "unknown"


@dataclass
class ErrorConfig:
    """Конфигурация обработки ошибки."""
    retry_count: int = 1
    retry_delay: int = 60
    action: str = "log_and_continue"


ERROR_CONFIGS: Dict[ErrorType, ErrorConfig] = {
    ErrorType.SITE_UNAVAILABLE: ErrorConfig(retry_count=3, retry_delay=300, action="skip_site"),
    ErrorType.ORDER_CANCELLED: ErrorConfig(retry_count=1, retry_delay=0, action="find_alternative"),
    ErrorType.ITEM_OVERSTOCK: ErrorConfig(retry_count=0, retry_delay=86400, action="blacklist_item"),
    ErrorType.STEAM_BAN: ErrorConfig(retry_count=0, retry_delay=0, action="switch_account"),
    ErrorType.INSUFFICIENT_BALANCE: ErrorConfig(retry_count=0, retry_delay=0, action="pause_and_notify"),
    ErrorType.TRADE_TIMEOUT: ErrorConfig(retry_count=2, retry_delay=60, action="retry_trade"),
    ErrorType.PRICE_CHANGED: ErrorConfig(retry_count=1, retry_delay=5, action="recalculate"),
    ErrorType.API_ERROR: ErrorConfig(retry_count=2, retry_delay=30, action="retry"),
    ErrorType.UNKNOWN: ErrorConfig(retry_count=1, retry_delay=60, action="log_and_continue"),
}


class ErrorHandler:
    """Централизованная обработка ошибок."""
    
    def __init__(self, database=None, telegram_bot=None):
        self.database = database
        self.telegram_bot = telegram_bot
        self.disabled_sites: set = set()
        self.blacklisted_items: Dict[str, float] = {}  # item -> expiry timestamp
        self.error_counts: Dict[str, int] = {}
    
    async def handle(self, error_type: ErrorType, context: Dict[str, Any]) -> str:
        """
        Обработка ошибки.
        
        Args:
            error_type: Тип ошибки
            context: Контекст ошибки (site, item, message и т.д.)
            
        Returns:
            Действие: 'continue', 'retry', 'pause', 'stop'
        """
        config = ERROR_CONFIGS.get(error_type, ERROR_CONFIGS[ErrorType.UNKNOWN])
        
        # Логирование в базу
        if self.database:
            await self.database.log_error(
                error_type.value,
                context.get('message', 'No message'),
                context.get('site'),
                context.get('item')
            )
        
        # Уведомление в Telegram
        if self.telegram_bot:
            await self._notify_error(error_type, context)
        
        # Выполнение действия
        return await self._execute_action(config.action, context, config)

    async def _execute_action(self, action: str, context: Dict, config: ErrorConfig) -> str:
        """Выполнение действия по обработке ошибки."""
        
        if action == "skip_site":
            site = context.get('site')
            if site:
                self.disabled_sites.add(site)
                asyncio.create_task(self._reenable_site(site, config.retry_delay))
            return 'continue'
        
        elif action == "find_alternative":
            return 'continue'
        
        elif action == "blacklist_item":
            item = context.get('item')
            if item:
                self.blacklisted_items[item] = time.time() + config.retry_delay
            return 'continue'
        
        elif action == "switch_account":
            return 'pause'
        
        elif action == "pause_and_notify":
            return 'pause'
        
        elif action == "retry_trade" or action == "retry":
            return 'retry'
        
        elif action == "recalculate":
            return 'retry'
        
        return 'continue'
    
    async def _reenable_site(self, site: str, delay: int):
        """Повторное включение сайта после задержки."""
        await asyncio.sleep(delay)
        self.disabled_sites.discard(site)
    
    async def _notify_error(self, error_type: ErrorType, context: Dict):
        """Отправка уведомления об ошибке в Telegram."""
        message = (
            f"⚠️ *Ошибка: {error_type.value}*\n\n"
            f"Сайт: {context.get('site', 'N/A')}\n"
            f"Предмет: {context.get('item', 'N/A')}\n"
            f"Сообщение: {context.get('message', 'N/A')}"
        )
        await self.telegram_bot.send_notification(message)
    
    def is_site_disabled(self, site: str) -> bool:
        """Проверка, отключен ли сайт."""
        return site in self.disabled_sites
    
    def is_item_blacklisted(self, item: str) -> bool:
        """Проверка, в черном списке ли предмет."""
        if item not in self.blacklisted_items:
            return False
        if time.time() > self.blacklisted_items[item]:
            del self.blacklisted_items[item]
            return False
        return True
