"""
Telegram бот для управления арбитражем.
Полностью кнопочный интерфейс — никаких команд в чате.
"""

import asyncio
from typing import Dict, Optional, Callable, Any
from datetime import datetime

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, 
    MessageHandler, filters
)

try:
    from telegram.ext import ContextTypes
    DEFAULT_TYPE = ContextTypes.DEFAULT_TYPE
except ImportError:
    from telegram.ext import CallbackContext
    DEFAULT_TYPE = CallbackContext

from .logger import logger


class TelegramBot:
    """Telegram бот с полностью кнопочным интерфейсом."""
    
    def __init__(self, token: str, admin_id: int, arbitrage_bot=None):
        self.token = token
        self.admin_id = admin_id
        self.arbitrage_bot = arbitrage_bot
        self.app: Optional[Application] = None
        self.trading_active = False
        self.auto_mode = True  # Авто-режим 24/7
        self._on_start_callback: Optional[Callable] = None
        self._on_stop_callback: Optional[Callable] = None
        self._pending_test_deal = None
        self._last_message_id = None  # Для обновления меню
    
    def set_callbacks(self, on_start: Callable = None, on_stop: Callable = None):
        self._on_start_callback = on_start
        self._on_stop_callback = on_stop
    
    async def init(self):
        self.app = Application.builder().token(self.token).build()
        self._register_handlers()
        logger.info("Telegram бот инициализирован")

    def _register_handlers(self):
        """Регистрация обработчиков. Только /start для первого запуска."""
        # Единственная команда — для первого запуска
        self.app.add_handler(CommandHandler("start", self.cmd_start))
        # Все остальное — через кнопки
        self.app.add_handler(CallbackQueryHandler(self.handle_callback))
    
    def _is_admin(self, user_id: int) -> bool:
        return user_id == self.admin_id or self.admin_id == 0
    
    async def start(self):
        await self.app.initialize()
        await self.app.start()
        await self.app.updater.start_polling()
        logger.info("Telegram бот запущен")
    
    async def stop(self):
        if self.app:
            await self.app.updater.stop()
            await self.app.stop()
            await self.app.shutdown()
        logger.info("Telegram бот остановлен")

    # === ГЛАВНОЕ МЕНЮ ===
    
    def _get_main_keyboard(self) -> InlineKeyboardMarkup:
        """Главная клавиатура — все управление здесь."""
        # Кнопка старт/стоп
        if self.trading_active:
            trade_btn = "⏹ Остановить торговлю"
            trade_cb = "stop_trading"
        else:
            trade_btn = "▶️ Запустить торговлю"
            trade_cb = "start_trading"
        
        # Авто-режим
        auto_btn = "🔄 Авто 24/7: ВКЛ" if self.auto_mode else "🔄 Авто 24/7: ВЫКЛ"
        
        keyboard = [
            # Баланс — самая важная кнопка, на всю ширину
            [InlineKeyboardButton("💰 БАЛАНС И РЕЖИМ", callback_data="balance")],
            # Управление торговлей
            [InlineKeyboardButton(trade_btn, callback_data=trade_cb)],
            # Вторая строка
            [
                InlineKeyboardButton("📊 Статистика", callback_data="stats"),
                InlineKeyboardButton("⚙️ Настройки", callback_data="settings")
            ],
            # Третья строка
            [
                InlineKeyboardButton(auto_btn, callback_data="toggle_auto"),
                InlineKeyboardButton("🔄 Обновить", callback_data="refresh")
            ],
            # Четвертая строка
            [
                InlineKeyboardButton("📋 Логи", callback_data="logs"),
                InlineKeyboardButton("🧪 Тест сделки", callback_data="test_deal")
            ],
            # Пятая строка
            [
                InlineKeyboardButton("👤 Steam", callback_data="steam_account"),
                InlineKeyboardButton("❓ Помощь", callback_data="help")
            ],
            # Кнопка полной остановки
            [InlineKeyboardButton("🛑 ВЫКЛЮЧИТЬ БОТА", callback_data="shutdown_bot")]
        ]
        return InlineKeyboardMarkup(keyboard)
    
    def _get_status_text(self) -> str:
        """Текст статуса для главного меню."""
        if self.trading_active:
            status = "🟢 Торговля активна"
        else:
            status = "🔴 Торговля остановлена"
        
        auto = "✅" if self.auto_mode else "❌"
        
        return (
            f"🤖 *Rust Arbitrage Bot*\n\n"
            f"Статус: {status}\n"
            f"Авто-режим 24/7: {auto}\n\n"
            f"Выберите действие:"
        )

    async def cmd_start(self, update: Update, context: Any):
        """Единственная команда — показывает главное меню."""
        if not self._is_admin(update.effective_user.id):
            await update.message.reply_text("⛔ Доступ запрещен")
            return
        
        msg = await update.message.reply_text(
            self._get_status_text(),
            reply_markup=self._get_main_keyboard(),
            parse_mode='Markdown'
        )
        self._last_message_id = msg.message_id

    # === ОБРАБОТКА ВСЕХ КНОПОК ===
    
    async def handle_callback(self, update: Update, context: Any):
        """Единый обработчик всех кнопок."""
        query = update.callback_query
        await query.answer()
        
        if not self._is_admin(query.from_user.id):
            await query.edit_message_text("⛔ Доступ запрещен")
            return
        
        data = query.data
        
        # Маршрутизация по callback_data
        handlers = {
            "balance": self._show_balance,
            "start_trading": self._start_trading,
            "stop_trading": self._stop_trading,
            "stats": self._show_stats,
            "settings": self._show_settings,
            "toggle_auto": self._toggle_auto,
            "refresh": self._refresh_menu,
            "logs": self._show_logs,
            "test_deal": self._test_deal,
            "steam_account": self._show_steam,
            "help": self._show_help,
            "shutdown_bot": self._shutdown_bot,
            "back": self._refresh_menu,
            # Настройки
            "set_min_profit": self._set_min_profit_menu,
            "set_min_price": self._set_min_price_menu,
            "set_max_price": self._set_max_price_menu,
            "profit_5": lambda q: self._set_profit(q, 5),
            "profit_10": lambda q: self._set_profit(q, 10),
            "profit_15": lambda q: self._set_profit(q, 15),
            "profit_20": lambda q: self._set_profit(q, 20),
            # Тестовая сделка
            "confirm_test": self._confirm_test_deal,
            "cancel_test": self._cancel_test_deal,
            # Подтверждение выключения
            "confirm_shutdown": self._confirm_shutdown,
            "cancel_shutdown": self._refresh_menu,
        }
        
        handler = handlers.get(data)
        if handler:
            await handler(query)
        elif data.startswith("profit_"):
            value = int(data.split("_")[1])
            await self._set_profit(query, value)
        elif data.startswith("min_price_"):
            value = float(data.split("_")[2])
            await self._set_min_price(query, value)
        elif data.startswith("max_price_"):
            value = float(data.split("_")[2])
            await self._set_max_price(query, value)

    # === БАЛАНС — ГЛАВНАЯ КНОПКА ===
    
    async def _show_balance(self, query):
        """Показать подробную информацию о балансах и режиме."""
        try:
            # Получаем данные
            dmarket_bal = 0.0
            lootfarm_bal = 0.0
            mode_display = "❓ Неизвестно"
            total_profit = 0.0
            current_cycle = 0
            last_profit = 0.0
            
            if self.arbitrage_bot:
                info = await self.arbitrage_bot.get_balances_info()
                dmarket_bal = info.get('dmarket', 0)
                lootfarm_bal = info.get('lootfarm', 0)
                mode_display = info.get('mode_display', '❓')
                total_profit = info.get('total_profit', 0)
                current_cycle = info.get('current_cycle', 0)
            
            total = dmarket_bal + lootfarm_bal
            
            text = (
                f"💰 *БАЛАНСЫ И РЕЖИМ*\n\n"
                f"┌─────────────────────\n"
                f"│ 🔹 DMarket: *${dmarket_bal:.2f}*\n"
                f"│ 🔸 Loot.Farm: *${lootfarm_bal:.2f}*\n"
                f"├─────────────────────\n"
                f"│ 💵 Всего: *${total:.2f}*\n"
                f"└─────────────────────\n\n"
                f"🔄 *Текущий режим:* {mode_display}\n\n"
                f"📊 *Статистика:*\n"
                f"• Общая прибыль: +${total_profit:.2f}\n"
                f"• Текущий цикл: #{current_cycle}\n"
            )
            
            keyboard = [[InlineKeyboardButton("🔙 Главное меню", callback_data="back")]]
            
            await query.edit_message_text(
                text,
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode='Markdown'
            )
        except Exception as e:
            await query.edit_message_text(
                f"❌ Ошибка получения балансов: {e}",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🔙 Назад", callback_data="back")
                ]])
            )

    # === УПРАВЛЕНИЕ ТОРГОВЛЕЙ ===
    
    async def _start_trading(self, query):
        """Запуск торговли."""
        if self.trading_active:
            await query.edit_message_text(
                "⚠️ Торговля уже запущена!",
                reply_markup=self._get_main_keyboard()
            )
            return
        
        self.trading_active = True
        
        if self._on_start_callback:
            asyncio.create_task(self._on_start_callback())
        
        await query.edit_message_text(
            "✅ *Торговля запущена!*\n\n"
            "🔍 Бот ищет выгодные сделки...\n"
            "📬 Уведомления о сделках будут приходить автоматически.",
            reply_markup=self._get_main_keyboard(),
            parse_mode='Markdown'
        )
    
    async def _stop_trading(self, query):
        """Остановка торговли."""
        self.trading_active = False
        
        if self._on_stop_callback:
            await self._on_stop_callback()
        
        await query.edit_message_text(
            "⏹ *Торговля остановлена*\n\n"
            "Нажмите «Запустить торговлю» чтобы продолжить.",
            reply_markup=self._get_main_keyboard(),
            parse_mode='Markdown'
        )

    # === СТАТИСТИКА ===
    
    async def _show_stats(self, query):
        """Показать статистику."""
        stats = {}
        if self.arbitrage_bot and self.arbitrage_bot.database:
            stats = await self.arbitrage_bot.database.get_profit_stats(days=7)
        
        total_trades = stats.get('total_trades', 0) or 0
        total_profit = stats.get('total_profit', 0) or 0
        avg_roi = stats.get('avg_roi', 0) or 0
        successful = stats.get('successful', 0) or 0
        failed = stats.get('failed', 0) or 0
        
        # Добавляем текущую сессию
        session_profit = 0
        session_cycle = 0
        if self.arbitrage_bot:
            session_profit = self.arbitrage_bot.total_profit
            session_cycle = self.arbitrage_bot.current_cycle
        
        text = (
            f"📊 *СТАТИСТИКА*\n\n"
            f"*За последние 7 дней:*\n"
            f"• Всего сделок: {total_trades}\n"
            f"• ✅ Успешных: {successful}\n"
            f"• ❌ Неудачных: {failed}\n"
            f"• 💰 Прибыль: ${total_profit:.2f}\n"
            f"• 📈 Средний ROI: {avg_roi:.1f}%\n\n"
            f"*Текущая сессия:*\n"
            f"• Циклов: {session_cycle}\n"
            f"• Прибыль: ${session_profit:.2f}"
        )
        
        keyboard = [[InlineKeyboardButton("🔙 Главное меню", callback_data="back")]]
        
        await query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )

    # === НАСТРОЙКИ ===
    
    async def _show_settings(self, query):
        """Меню настроек."""
        config = self.arbitrage_bot.config['trading'] if self.arbitrage_bot else {}
        
        min_price = config.get('min_deal_amount_usd', 2.5)
        max_price = config.get('max_deal_amount_usd', 10)
        min_profit = config.get('min_profit_percent', 10)
        
        text = (
            f"⚙️ *НАСТРОЙКИ*\n\n"
            f"💰 Мин. цена сделки: *${min_price:.2f}*\n"
            f"💵 Макс. цена сделки: *${max_price:.2f}*\n"
            f"📈 Мин. прибыль: *{min_profit}%*\n"
            f"⏱ Пауза: *{config.get('pause_between_cycles_sec', 30)} сек*\n\n"
            f"_Рекомендуется начинать с макс. $10_"
        )
        
        keyboard = [
            [InlineKeyboardButton(f"💰 Мин. цена: ${min_price:.2f}", callback_data="set_min_price")],
            [InlineKeyboardButton(f"💵 Макс. цена: ${max_price:.2f}", callback_data="set_max_price")],
            [InlineKeyboardButton(f"📈 Мин. прибыль: {min_profit}%", callback_data="set_min_profit")],
            [InlineKeyboardButton("🔙 Главное меню", callback_data="back")]
        ]
        
        await query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )
    
    async def _set_min_profit_menu(self, query):
        """Выбор минимальной прибыли."""
        keyboard = [
            [
                InlineKeyboardButton("5%", callback_data="profit_5"),
                InlineKeyboardButton("10%", callback_data="profit_10"),
            ],
            [
                InlineKeyboardButton("15%", callback_data="profit_15"),
                InlineKeyboardButton("20%", callback_data="profit_20"),
            ],
            [InlineKeyboardButton("🔙 Назад", callback_data="settings")]
        ]
        
        await query.edit_message_text(
            "📈 *Выберите минимальную прибыль:*",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )
    
    async def _set_profit(self, query, value: int):
        """Установка минимальной прибыли."""
        if self.arbitrage_bot:
            self.arbitrage_bot.config['trading']['min_profit_percent'] = value
            await self._save_config()
        
        await query.edit_message_text(
            f"✅ Минимальная прибыль: *{value}%*\n\n_Настройки сохранены!_",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔙 К настройкам", callback_data="settings")
            ]]),
            parse_mode='Markdown'
        )

    # === МИН. ЦЕНА СДЕЛКИ ===
    
    async def _set_min_price_menu(self, query):
        """Выбор минимальной цены сделки."""
        keyboard = [
            [
                InlineKeyboardButton("$2.00", callback_data="min_price_2.0"),
                InlineKeyboardButton("$2.50", callback_data="min_price_2.5"),
                InlineKeyboardButton("$3.00", callback_data="min_price_3.0"),
            ],
            [
                InlineKeyboardButton("$5.00", callback_data="min_price_5.0"),
                InlineKeyboardButton("$7.00", callback_data="min_price_7.0"),
                InlineKeyboardButton("$10.00", callback_data="min_price_10.0"),
            ],
            [InlineKeyboardButton("🔙 Назад", callback_data="settings")]
        ]
        
        await query.edit_message_text(
            "💰 *Выберите минимальную цену сделки:*\n\n"
            "_Сделки дешевле этой суммы будут игнорироваться_",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )
    
    async def _set_min_price(self, query, value: float):
        """Установка минимальной цены сделки."""
        if self.arbitrage_bot:
            self.arbitrage_bot.config['trading']['min_deal_amount_usd'] = value
            await self._save_config()
        
        await query.edit_message_text(
            f"✅ Мин. цена сделки: *${value:.2f}*\n\n_Настройки сохранены!_",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔙 К настройкам", callback_data="settings")
            ]]),
            parse_mode='Markdown'
        )

    # === МАКС. ЦЕНА СДЕЛКИ ===
    
    async def _set_max_price_menu(self, query):
        """Выбор максимальной цены сделки."""
        keyboard = [
            [
                InlineKeyboardButton("$10", callback_data="max_price_10.0"),
                InlineKeyboardButton("$15", callback_data="max_price_15.0"),
                InlineKeyboardButton("$20", callback_data="max_price_20.0"),
            ],
            [
                InlineKeyboardButton("$30", callback_data="max_price_30.0"),
                InlineKeyboardButton("$50", callback_data="max_price_50.0"),
                InlineKeyboardButton("$100", callback_data="max_price_100.0"),
            ],
            [InlineKeyboardButton("🔙 Назад", callback_data="settings")]
        ]
        
        await query.edit_message_text(
            "💵 *Выберите максимальную цену сделки:*\n\n"
            "_Рекомендуется $10-20 для начала_",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )
    
    async def _set_max_price(self, query, value: float):
        """Установка максимальной цены сделки."""
        if self.arbitrage_bot:
            self.arbitrage_bot.config['trading']['max_deal_amount_usd'] = value
            await self._save_config()
        
        await query.edit_message_text(
            f"✅ Макс. цена сделки: *${value:.2f}*\n\n_Настройки сохранены!_",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔙 К настройкам", callback_data="settings")
            ]]),
            parse_mode='Markdown'
        )

    # === СОХРАНЕНИЕ CONFIG.JSON ===
    
    async def _save_config(self):
        """Сохранение настроек в config.json."""
        import json
        import os
        
        if not self.arbitrage_bot:
            return
        
        try:
            config_path = os.path.join(
                os.path.dirname(os.path.dirname(__file__)), 
                'config.json'
            )
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(self.arbitrage_bot.config, f, indent=4, ensure_ascii=False)
            logger.info("Настройки сохранены в config.json")
        except Exception as e:
            logger.error(f"Ошибка сохранения config.json: {e}")

    # === АВТО-РЕЖИМ ===
    
    async def _toggle_auto(self, query):
        """Переключение авто-режима 24/7."""
        self.auto_mode = not self.auto_mode
        status = "ВКЛЮЧЕН ✅" if self.auto_mode else "ВЫКЛЮЧЕН ❌"
        
        await query.edit_message_text(
            f"🔄 *Авто-режим 24/7: {status}*\n\n"
            f"{'Бот будет работать непрерывно.' if self.auto_mode else 'Бот остановится после текущего цикла.'}",
            reply_markup=self._get_main_keyboard(),
            parse_mode='Markdown'
        )

    # === ЛОГИ ===
    
    async def _show_logs(self, query):
        """Последние сделки."""
        logs = []
        if self.arbitrage_bot and self.arbitrage_bot.database:
            trades = await self.arbitrage_bot.database.get_trades(limit=5)
            for t in trades:
                status_emoji = "✅" if t['status'] == 'completed' else "❌" if t['status'] == 'failed' else "⏳"
                profit = t.get('profit', 0) or 0
                name = t.get('item_name', 'Unknown')[:25]
                logs.append(f"{status_emoji} {name} | ${profit:.2f}")
        
        text = "📋 *ПОСЛЕДНИЕ СДЕЛКИ:*\n\n"
        text += "\n".join(logs) if logs else "Нет сделок"
        
        keyboard = [[InlineKeyboardButton("🔙 Главное меню", callback_data="back")]]
        
        await query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )

    # === ТЕСТОВАЯ СДЕЛКА ===
    
    async def _test_deal(self, query):
        """Поиск и показ тестовой сделки."""
        await query.edit_message_text(
            "🧪 *Поиск лучшей сделки...*",
            parse_mode='Markdown'
        )
        
        try:
            if not self.arbitrage_bot or not self.arbitrage_bot.scraper:
                await query.edit_message_text(
                    "❌ Бот не инициализирован",
                    reply_markup=InlineKeyboardMarkup([[
                        InlineKeyboardButton("🔙 Назад", callback_data="back")
                    ]])
                )
                return
            
            # Получаем цены и сделки
            prices_dict = self.arbitrage_bot.scraper.get_prices_dict()
            balances = await self.arbitrage_bot.scraper.get_all_balances()
            
            deals = self.arbitrage_bot.analyzer.get_top_opportunities(
                prices_dict, balances, limit=5
            )
            
            if not deals:
                await query.edit_message_text(
                    "😕 *Нет доступных сделок*\n\n"
                    "Попробуйте позже или снизьте мин. прибыль.",
                    reply_markup=InlineKeyboardMarkup([[
                        InlineKeyboardButton("🔙 Назад", callback_data="back")
                    ]]),
                    parse_mode='Markdown'
                )
                return
            
            best = deals[0]
            self._pending_test_deal = best
            
            keyboard = [
                [
                    InlineKeyboardButton("✅ Выполнить", callback_data="confirm_test"),
                    InlineKeyboardButton("❌ Отмена", callback_data="cancel_test")
                ]
            ]
            
            await query.edit_message_text(
                f"🧪 *ТЕСТОВАЯ СДЕЛКА*\n\n"
                f"📦 *{best.item_name}*\n\n"
                f"🛒 Купить: {best.buy_site} — ${best.buy_price:.2f}\n"
                f"💰 Продать: {best.sell_site} — ${best.sell_price:.2f}\n"
                f"📈 ROI: {best.roi:.1f}%\n"
                f"💵 Прибыль: ${best.profit:.2f}\n\n"
                f"⚠️ *TEST MODE*: Только покупка, продажа вручную.\n\n"
                f"Выполнить?",
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode='Markdown'
            )
            
        except Exception as e:
            await query.edit_message_text(
                f"❌ Ошибка: {e}",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🔙 Назад", callback_data="back")
                ]])
            )
    
    async def _confirm_test_deal(self, query):
        """Выполнение тестовой сделки."""
        if not self._pending_test_deal:
            await query.edit_message_text(
                "❌ Сделка не найдена",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🔙 Назад", callback_data="back")
                ]])
            )
            return
        
        deal = self._pending_test_deal
        self._pending_test_deal = None
        
        await query.edit_message_text(
            f"⏳ *Выполняю покупку...*\n\n{deal.item_name}",
            parse_mode='Markdown'
        )
        
        try:
            if self.arbitrage_bot and self.arbitrage_bot.trader:
                self.arbitrage_bot.trader.test_mode = True
                result = await self.arbitrage_bot.trader.execute_deal(deal)
                self.arbitrage_bot.trader.test_mode = False
                
                if result.success:
                    text = (
                        f"✅ *Покупка выполнена!*\n\n"
                        f"📦 {deal.item_name}\n"
                        f"💵 Куплено за: ${result.actual_buy_price:.2f}\n"
                        f"📍 Предмет на: {result.item_location}\n\n"
                        f"*Следующие шаги:*\n"
                        f"1. Подтверди трейд (авто)\n"
                        f"2. Продай на {deal.sell_site}"
                    )
                else:
                    text = f"❌ *Ошибка:* {result.error_message}"
            else:
                text = "❌ Trader не инициализирован"
                
        except Exception as e:
            text = f"❌ Ошибка: {e}"
        
        await query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔙 Главное меню", callback_data="back")
            ]]),
            parse_mode='Markdown'
        )
    
    async def _cancel_test_deal(self, query):
        """Отмена тестовой сделки."""
        self._pending_test_deal = None
        await self._refresh_menu(query)

    # === STEAM ===
    
    async def _show_steam(self, query):
        """Информация о Steam аккаунте."""
        configured = False
        steamid = "Не настроен"
        account = "—"
        
        if self.arbitrage_bot and self.arbitrage_bot.steam_manager:
            sm = self.arbitrage_bot.steam_manager
            configured = sm.is_configured()
            if configured:
                steamid = sm.steamid
                account = sm.account_name
        
        status = "✅ Настроен" if configured else "❌ Не настроен"
        
        text = (
            f"👤 *STEAM АККАУНТ*\n\n"
            f"Статус: {status}\n"
            f"Аккаунт: {account}\n"
            f"SteamID: {steamid}\n\n"
            f"🔐 Автоподтверждение: {'✅ Включено' if configured else '❌ Выключено'}"
        )
        
        keyboard = [[InlineKeyboardButton("🔙 Главное меню", callback_data="back")]]
        
        await query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )

    # === ПОМОЩЬ ===
    
    async def _show_help(self, query):
        """Справка."""
        text = (
            "❓ *СПРАВКА*\n\n"
            "*Как работает бот:*\n"
            "1. Сканирует цены DMarket и Loot.Farm\n"
            "2. Находит арбитражные возможности\n"
            "3. Покупает на дешевом сайте\n"
            "4. Автоматически подтверждает трейд\n"
            "5. Продает на дорогом сайте\n\n"
            "*Режимы работы:*\n"
            "• DMarket → Loot.Farm (приоритет)\n"
            "• Loot.Farm → DMarket (если на DM < $2.50)\n\n"
            "*Минимальные требования:*\n"
            "• Баланс от $2.50 на одном из сайтов\n"
            "• Настроенный maFile для Steam"
        )
        
        keyboard = [[InlineKeyboardButton("🔙 Главное меню", callback_data="back")]]
        
        await query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )

    # === ВЫКЛЮЧЕНИЕ БОТА ===
    
    async def _shutdown_bot(self, query):
        """Подтверждение выключения."""
        keyboard = [
            [
                InlineKeyboardButton("✅ Да, выключить", callback_data="confirm_shutdown"),
                InlineKeyboardButton("❌ Отмена", callback_data="cancel_shutdown")
            ]
        ]
        
        await query.edit_message_text(
            "🛑 *Выключить бота полностью?*\n\n"
            "Бот остановится и потребуется перезапуск через консоль.",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )
    
    async def _confirm_shutdown(self, query):
        """Полное выключение бота."""
        self.trading_active = False
        
        if self._on_stop_callback:
            await self._on_stop_callback()
        
        await query.edit_message_text(
            "🛑 *Бот выключен*\n\n"
            "Для перезапуска выполните:\n"
            "`python main.py`",
            parse_mode='Markdown'
        )
        
        # Останавливаем главный бот
        if self.arbitrage_bot:
            self.arbitrage_bot.running = False

    # === ОБНОВЛЕНИЕ МЕНЮ ===
    
    async def _refresh_menu(self, query):
        """Возврат в главное меню."""
        await query.edit_message_text(
            self._get_status_text(),
            reply_markup=self._get_main_keyboard(),
            parse_mode='Markdown'
        )

    # === УВЕДОМЛЕНИЯ ===
    
    async def send_notification(self, text: str):
        """Отправка уведомления админу."""
        if self.app and self.admin_id:
            try:
                await self.app.bot.send_message(
                    chat_id=self.admin_id,
                    text=text,
                    parse_mode='Markdown'
                )
            except Exception as e:
                logger.error(f"Ошибка отправки уведомления: {e}")
    
    async def send_trade_notification(self, trade: Dict):
        """Уведомление о сделке."""
        text = (
            f"✅ *Сделка выполнена!*\n\n"
            f"📦 {trade.get('item_name', 'Unknown')}\n"
            f"🛒 {trade.get('buy_site')} → {trade.get('sell_site')}\n"
            f"💵 ${trade.get('buy_price', 0):.2f} → ${trade.get('sell_price', 0):.2f}\n"
            f"📈 ROI: {trade.get('roi', 0):.1f}%\n"
            f"💰 Прибыль: *${trade.get('profit', 0):.2f}*\n"
            f"⏱ Время: {trade.get('duration', 0):.1f}с"
        )
        await self.send_notification(text)
    
    async def send_error_notification(self, title: str, message: str):
        """Уведомление об ошибке."""
        text = f"❌ *{title}*\n\n{message}"
        await self.send_notification(text)
