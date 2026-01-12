"""
Rust Arbitrage Bot - Автоматический арбитраж скинов Rust

Главный файл запуска бота.
"""

import asyncio
import signal
import sys
from pathlib import Path

# Добавляем путь к модулям
sys.path.insert(0, str(Path(__file__).parent))

from dotenv import load_dotenv
import os

from modules.logger import setup_logger, logger
from modules.database import Database
from modules.scraper import PriceScraper
from modules.analyzer import ArbitrageAnalyzer
from modules.trader import Trader
from modules.steam_manager import SteamManager
from modules.telegram_bot import TelegramBot
from modules.circuit_breaker import circuit_breaker, CircuitOpenError
from modules.price_monitor import PriceMonitor
from modules.deal_validator import DealValidator, ValidationResult
from modules.lootfarm_api import LootFarmAPI
from utils.helpers import load_config, validate_config
from utils.encryption import DataEncryption
from utils.error_handler import ErrorHandler, ErrorType


class RustArbitrageBot:
    """Главный класс бота для арбитража скинов Rust."""
    
    # Константы для умной работы с балансами
    MIN_BALANCE_FOR_TRADE = 2.50  # Минимум для сделки
    CRITICAL_LOW_BALANCE = 2.00   # Критически низкий баланс
    LOW_BALANCE_CYCLES_LIMIT = 3  # Циклов до автоотключения
    BALANCE_REPORT_INTERVAL = 10  # Циклов между отчётами о балансе (≈5 мин)
    
    def __init__(self):
        self.config = None
        self.database = None
        self.scraper = None
        self.analyzer = None
        self.trader = None
        self.steam_manager = None
        self.telegram_bot = None
        self.error_handler = None
        self.encryption = None
        self.price_monitor = None
        self.deal_validator = None  # Валидатор сделок
        self.lootfarm_api = None  # Loot.Farm API
        
        self.running = False
        self.trading_active = False
        self.current_cycle = 0
        self.total_profit = 0.0
        
        # Умная работа с балансами
        self.low_balance_cycles = 0  # Счётчик циклов с низким балансом
        self.current_mode = "unknown"  # "dmarket_to_loot", "loot_to_dmarket", "waiting"
        self.last_balance_report_cycle = 0  # Последний цикл с отчётом
    
    async def init(self):
        """Инициализация всех компонентов."""
        # Загрузка переменных окружения
        load_dotenv()
        
        # Настройка логгера
        setup_logger()
        logger.info("=" * 50)
        logger.info("Rust Arbitrage Bot - Запуск")
        logger.info("=" * 50)
        
        # Загрузка конфигурации
        self.config = load_config('config.json')
        validate_config(self.config)
        logger.info("Конфигурация загружена")
        
        # Шифрование
        encryption_password = os.getenv('ENCRYPTION_PASSWORD', 'default_password')
        self.encryption = DataEncryption(encryption_password)
        
        # База данных
        self.database = Database()
        await self.database.connect()
        
        # Обработчик ошибок
        self.error_handler = ErrorHandler(database=self.database)
        
        # Парсер цен
        self.scraper = PriceScraper(self.config, self.database)
        await self.scraper.init()
        
        # Анализатор арбитража
        self.analyzer = ArbitrageAnalyzer(self.config, self.error_handler)
        
        # Steam Manager
        self.steam_manager = SteamManager(self.config, self.encryption)
        await self.steam_manager.init()
        
        # Трейдер
        self.trader = Trader(
            self.config, 
            self.scraper, 
            self.steam_manager, 
            self.database,
            self.error_handler
        )
        await self.trader.init()
        
        # Монитор цен
        self.price_monitor = PriceMonitor(
            self.scraper,
            max_deviation=0.05,  # 5% максимальное отклонение
            cache_ttl=30
        )
        
        # Loot.Farm API
        self.lootfarm_api = LootFarmAPI()
        await self.lootfarm_api.init()
        
        # Валидатор сделок (КРИТИЧЕСКИ ВАЖНО!)
        self.deal_validator = DealValidator(
            dmarket_api=self.scraper.dmarket_api,
            lootfarm_api=self.lootfarm_api,
            config=self.config
        )

        # Telegram бот
        telegram_token = os.getenv('TELEGRAM_BOT_TOKEN', '')
        telegram_admin_id = int(os.getenv('TELEGRAM_ADMIN_ID', '0'))
        
        self.telegram_bot = TelegramBot(telegram_token, telegram_admin_id, self)
        await self.telegram_bot.init()
        
        # Устанавливаем callbacks
        self.telegram_bot.set_callbacks(
            on_start=self.start_trading,
            on_stop=self.stop_trading
        )
        
        # Связываем error_handler с telegram
        self.error_handler.telegram_bot = self.telegram_bot
        
        # Связываем trader с telegram для уведомлений
        self.trader.telegram_bot = self.telegram_bot
        
        # Инициализируем test_mode из конфига
        self.trader.test_mode = self.config['trading'].get('test_mode', False)
        
        logger.info("Все компоненты инициализированы")
    
    async def start(self):
        """Запуск бота."""
        self.running = True
        
        # === АВТОМАТИЧЕСКИЙ ВХОД В STEAM ===
        steam_username = os.getenv('STEAM_USERNAME', '')
        steam_password = os.getenv('STEAM_PASSWORD', '')
        auto_confirm = self.config.get('steam', {}).get('auto_confirm', True)
        
        if steam_username and steam_password and auto_confirm:
            logger.info("🔐 Автоматический вход в Steam...")
            
            login_success = await self.steam_manager.login_steam_async(
                steam_username, 
                steam_password
            )
            
            if login_success:
                logger.info("✅ Steam: вход выполнен успешно")
                
                # Запускаем фоновое автоподтверждение трейдов
                confirm_interval = self.config.get('steam', {}).get('confirm_interval', 10)
                await self.trader.start_auto_confirm(interval=confirm_interval)
                
                logger.info("🔄 Автоподтверждение трейдов ВКЛЮЧЕНО (24/7)")
            else:
                logger.warning("⚠️ Steam: вход не удался - автоподтверждение ОТКЛЮЧЕНО")
                logger.warning("Трейды нужно будет подтверждать вручную в SDA")
        else:
            if not auto_confirm:
                logger.info("ℹ️ Автоподтверждение отключено в конфиге")
            else:
                logger.warning("⚠️ Steam credentials не указаны в .env")
                logger.warning("Добавьте STEAM_USERNAME и STEAM_PASSWORD для автоподтверждения")
        
        # Запускаем Telegram бота
        await self.telegram_bot.start()
        
        # Отправляем уведомление о запуске
        auto_confirm_status = "✅ ВКЛЮЧЕНО" if (self.steam_manager and self.steam_manager.is_logged_in()) else "❌ ОТКЛЮЧЕНО"
        
        await self.telegram_bot.send_notification(
            f"🚀 *Rust Arbitrage Bot запущен!*\n\n"
            f"🔄 Автоподтверждение трейдов: {auto_confirm_status}\n\n"
            "Используйте /start для управления."
        )
        
        logger.info("Бот запущен и готов к работе")
        
        # Держим бота запущенным
        while self.running:
            await asyncio.sleep(1)
    
    async def stop(self):
        """Остановка бота."""
        logger.info("Остановка бота...")
        
        self.running = False
        self.trading_active = False
        
        # Отправляем уведомление
        if self.telegram_bot:
            await self.telegram_bot.send_notification("🛑 *Бот остановлен*")
            await self.telegram_bot.stop()
        
        # Закрываем ресурсы
        if self.trader:
            await self.trader.close()
        if self.scraper:
            await self.scraper.close()
        if self.lootfarm_api:
            await self.lootfarm_api.close()
        if self.steam_manager:
            await self.steam_manager.close()
        if self.database:
            await self.database.close()
        
        logger.info("Бот остановлен")
    
    async def start_trading(self):
        """Запуск автоматического арбитража."""
        if self.trading_active:
            return
        
        self.trading_active = True
        logger.info("Арбитраж запущен")
        
        await self.telegram_bot.send_notification("🟢 *Арбитраж активирован*")
        
        # Запускаем цикл арбитража
        asyncio.create_task(self._trading_loop())
    
    async def stop_trading(self):
        """Остановка арбитража."""
        self.trading_active = False
        logger.info("Арбитраж остановлен")
    
    async def _trading_loop(self):
        """Главный цикл арбитража."""
        pause = self.config['trading'].get('pause_between_cycles_sec', 30)
        
        while self.trading_active and self.running:
            try:
                await self._execute_cycle()
            except Exception as e:
                logger.error(f"Ошибка в цикле арбитража: {e}")
                await self.error_handler.handle(
                    ErrorType.UNKNOWN,
                    {'message': str(e)}
                )
            
            # Пауза между циклами
            await asyncio.sleep(pause)
        
        logger.info("Цикл арбитража завершен")

    def _determine_trading_mode(self, balances: dict) -> str:
        """
        Определяет режим торговли на основе балансов.
        
        Returns:
            "dmarket_to_loot" - покупка на DMarket, продажа на Loot.Farm
            "loot_to_dmarket" - покупка на Loot.Farm, продажа на DMarket
            "waiting" - недостаточно средств
        """
        dmarket_balance = balances.get('dmarket', 0)
        lootfarm_balance = balances.get('lootfarm', 0)
        
        # Приоритет: DMarket → Loot.Farm (как в видео)
        if dmarket_balance >= self.MIN_BALANCE_FOR_TRADE:
            return "dmarket_to_loot"
        elif lootfarm_balance >= self.MIN_BALANCE_FOR_TRADE:
            return "loot_to_dmarket"
        else:
            return "waiting"
    
    def _get_mode_display(self, mode: str) -> str:
        """Человекочитаемое название режима."""
        modes = {
            "dmarket_to_loot": "DMarket → Loot.Farm",
            "loot_to_dmarket": "Loot.Farm → DMarket",
            "waiting": "⏳ Ожидание пополнения",
            "unknown": "❓ Определяется..."
        }
        return modes.get(mode, mode)

    async def _check_and_report_balances(self, balances: dict, force: bool = False):
        """Проверка балансов и отправка отчёта в Telegram."""
        dmarket_balance = balances.get('dmarket', 0)
        lootfarm_balance = balances.get('lootfarm', 0)
        total = dmarket_balance + lootfarm_balance
        
        # Определяем режим
        new_mode = self._determine_trading_mode(balances)
        mode_changed = new_mode != self.current_mode
        self.current_mode = new_mode
        
        # Отправляем отчёт каждые N циклов или при смене режима
        cycles_since_report = self.current_cycle - self.last_balance_report_cycle
        should_report = force or mode_changed or cycles_since_report >= self.BALANCE_REPORT_INTERVAL
        
        if should_report and self.telegram_bot:
            self.last_balance_report_cycle = self.current_cycle
            
            mode_display = self._get_mode_display(self.current_mode)
            
            await self.telegram_bot.send_notification(
                f"💰 *Балансы (цикл #{self.current_cycle}):*\n\n"
                f"• DMarket: ${dmarket_balance:.2f}\n"
                f"• Loot.Farm: ${lootfarm_balance:.2f}\n"
                f"• Всего: ${total:.2f}\n\n"
                f"🔄 Режим: {mode_display}"
            )
        
        return new_mode

    async def _handle_low_balance(self, balances: dict) -> bool:
        """
        Обработка низкого баланса.
        
        Returns:
            True если нужно остановить бота
        """
        dmarket_balance = balances.get('dmarket', 0)
        lootfarm_balance = balances.get('lootfarm', 0)
        total = dmarket_balance + lootfarm_balance
        
        if total < self.CRITICAL_LOW_BALANCE:
            self.low_balance_cycles += 1
            logger.warning(f"⚠️ Низкий баланс: ${total:.2f} (цикл {self.low_balance_cycles}/{self.LOW_BALANCE_CYCLES_LIMIT})")
            
            if self.low_balance_cycles >= self.LOW_BALANCE_CYCLES_LIMIT:
                # Критическая ситуация - останавливаем бота
                logger.error(f"🛑 Критически низкий баланс {self.LOW_BALANCE_CYCLES_LIMIT} циклов подряд!")
                
                if self.telegram_bot:
                    await self.telegram_bot.send_notification(
                        f"⚠️ *КРИТИЧНО: баланс < ${self.CRITICAL_LOW_BALANCE:.2f} на всех сайтах уже {self.LOW_BALANCE_CYCLES_LIMIT} цикла!*\n\n"
                        f"💰 Текущие балансы:\n"
                        f"• DMarket: ${dmarket_balance:.2f}\n"
                        f"• Loot.Farm: ${lootfarm_balance:.2f}\n\n"
                        f"📝 Пополни DMarket или Loot.Farm минимум $3–5\n\n"
                        f"🛑 *Бот остановлен.*\n"
                        f"Запусти снова после пополнения: /start"
                    )
                
                # Останавливаем торговлю
                self.trading_active = False
                return True
        else:
            # Баланс в норме - сбрасываем счётчик
            self.low_balance_cycles = 0
        
        return False

    async def _execute_cycle(self):
        """Выполнение одного цикла арбитража."""
        self.current_cycle += 1
        logger.info(f"--- Цикл #{self.current_cycle} ---")
        
        # 1. Получение балансов
        logger.info("Шаг 1: Проверка балансов...")
        balances = await self.scraper.get_all_balances()
        dmarket_balance = balances.get('dmarket', 0)
        lootfarm_balance = balances.get('lootfarm', 0)
        total_balance = dmarket_balance + lootfarm_balance
        
        logger.info(f"Балансы: DMarket ${dmarket_balance:.2f} | Loot.Farm ${lootfarm_balance:.2f} | Всего ${total_balance:.2f}")
        
        # 2. Проверка критически низкого баланса
        if await self._handle_low_balance(balances):
            return  # Бот остановлен
        
        # 3. Определение режима и отчёт
        mode = await self._check_and_report_balances(balances)
        
        if mode == "waiting":
            logger.info("⏳ Недостаточно средств для торговли. Ожидание пополнения...")
            return
        
        logger.info(f"🔄 Режим: {self._get_mode_display(mode)}")
        
        # 4. Сканирование цен
        logger.info("Шаг 2: Сканирование цен...")
        try:
            prices = await circuit_breaker.call('pulse', self.scraper.scrape_all_prices)
        except CircuitOpenError:
            logger.warning("Pulse временно недоступен, используем кэш")
            prices = list(self.scraper._price_cache.values())
        
        if not prices:
            logger.warning("Не удалось получить цены")
            return
        
        # Получаем словарь цен
        prices_dict = self.scraper.get_prices_dict()
        logger.info(f"Получено цен для {len(prices_dict)} предметов")
        
        # 5. Поиск арбитражных возможностей с учётом режима
        logger.info("Шаг 3: Анализ арбитражных возможностей...")
        
        # Фильтруем по режиму
        if mode == "dmarket_to_loot":
            buy_site = "dmarket"
            sell_site = "lootfarm"
            available_balance = dmarket_balance
        else:  # loot_to_dmarket
            buy_site = "lootfarm"
            sell_site = "dmarket"
            available_balance = lootfarm_balance
        
        opportunities = self.analyzer.get_top_opportunities(
            prices_dict, 
            balances, 
            limit=50,  # МНОГО альтернатив для максимальных шансов найти доступный предмет
            buy_site_filter=buy_site,
            sell_site_filter=sell_site
        )
        
        if not opportunities:
            logger.info("Выгодных сделок не найдено")
            return
        
        logger.info(f"Найдено {len(opportunities)} возможностей")
        
        # 6. Фильтрация по доступному балансу
        affordable_deals = []
        for opp in opportunities:
            if opp.buy_price <= available_balance:
                affordable_deals.append(opp)
            else:
                logger.info(f"⏭️ Пропущена сделка {opp.item_name} на ${opp.buy_price:.2f} (недостаточно средств: ${available_balance:.2f})")
        
        if not affordable_deals:
            logger.info("Нет сделок в пределах доступного баланса")
            return
        
        # Показываем ВСЕ доступные сделки (не только первую)
        logger.info(f"Доступные сделки ({len(affordable_deals)}):")
        for i, opp in enumerate(affordable_deals[:10], 1):  # Показываем первые 10
            logger.info(f"  {i}. {opp}")
        
        # 7. Проверка лимитов
        max_concurrent = self.config['trading'].get('max_concurrent_trades', 3)
        active_count = self.trader.get_active_trades_count()
        
        if active_count >= max_concurrent:
            logger.info(f"Достигнут лимит активных сделок: {active_count}/{max_concurrent}")
            return
        
        # 8. Пробуем сделки по очереди (МНОГО альтернатив!)
        max_attempts = min(20, len(affordable_deals))  # Увеличиваем до 20 попыток
        logger.info(f"Пробуем {max_attempts} лучших сделок...")
        
        for i, deal in enumerate(affordable_deals[:max_attempts], 1):
            logger.info(f"Шаг 4.{i}: Валидация сделки: {deal.item_name}")
            
            validation = await self.deal_validator.validate_deal(
                item_name=deal.item_name,
                buy_site=deal.buy_site,
                sell_site=deal.sell_site,
                expected_buy_price=deal.buy_price,
                expected_sell_price=deal.sell_price,
                expected_roi=deal.roi
            )
            
            if validation.is_valid:
                logger.info(f"✅ Сделка #{i} валидна: {deal.item_name}")
                
                # Логируем предупреждения
                if validation.warnings:
                    for warning in validation.warnings:
                        logger.warning(f"⚠️ {warning}")
                
                # 9. Выполнение сделки
                logger.info(f"Шаг 5: Выполнение сделки #{i}: {deal}")
                
                result = await self.trader.execute_deal(deal)
                
                if result.success:
                    self.total_profit += result.actual_profit or 0
                    logger.info(f"TRADE: Сделка успешна! Прибыль: ${result.actual_profit:.2f} | Всего: ${self.total_profit:.2f}")
                    
                    # Уведомление в Telegram
                    await self.telegram_bot.send_trade_notification({
                        'item_name': deal.item_name,
                        'buy_site': deal.buy_site,
                        'sell_site': deal.sell_site,
                        'buy_price': result.actual_buy_price,
                        'sell_price': result.actual_sell_price,
                        'profit': result.actual_profit,
                        'roi': deal.roi,
                        'duration': result.duration_seconds
                    })
                    
                    # Успешная сделка - выходим из цикла
                    break
                else:
                    logger.error(f"TRADE: Сделка #{i} не удалась: {result.error_message}")
                    
                    # Если предмет недоступен - пробуем следующий
                    if "не найден" in result.error_message.lower() or "недоступен" in result.error_message.lower():
                        logger.info(f"Предмет {deal.item_name} недоступен, пробуем следующий...")
                        continue
                    else:
                        # Другая ошибка - уведомляем и пробуем следующий
                        await self.telegram_bot.send_error_notification(
                            "Ошибка сделки",
                            f"Предмет: {deal.item_name}\nОшибка: {result.error_message}"
                        )
                        continue  # Пробуем следующую сделку
            else:
                logger.warning(f"❌ Сделка #{i} отклонена: {validation.error_message}")
                # Пробуем следующую сделку
                continue
        else:
            # Если все сделки не удались
            logger.warning(f"Все {max_attempts} проверенных сделок отклонены или не удались")
            
            if len(affordable_deals) > max_attempts:
                logger.info(f"Осталось еще {len(affordable_deals) - max_attempts} непроверенных сделок")
                logger.info("В следующем цикле попробуем другие варианты")
        
        logger.info(f"--- Конец цикла #{self.current_cycle} ---")
    
    async def get_balances_info(self) -> dict:
        """Получение информации о балансах для команды /balances."""
        balances = await self.scraper.get_all_balances()
        mode = self._determine_trading_mode(balances)
        
        return {
            'dmarket': balances.get('dmarket', 0),
            'lootfarm': balances.get('lootfarm', 0),
            'total': sum(balances.values()),
            'mode': mode,
            'mode_display': self._get_mode_display(mode),
            'total_profit': self.total_profit,
            'current_cycle': self.current_cycle
        }


async def main():
    """Главная функция запуска."""
    bot = RustArbitrageBot()
    
    # Обработка сигналов для graceful shutdown
    loop = asyncio.get_event_loop()
    
    def signal_handler():
        logger.info("Получен сигнал остановки")
        asyncio.create_task(bot.stop())
    
    # Регистрируем обработчики сигналов (только для Unix)
    if sys.platform != 'win32':
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, signal_handler)
    
    try:
        await bot.init()
        await bot.start()
    except KeyboardInterrupt:
        logger.info("Прервано пользователем")
    except Exception as e:
        logger.error(f"Критическая ошибка: {e}")
        raise
    finally:
        await bot.stop()


if __name__ == "__main__":
    asyncio.run(main())
