# ПОЛНЫЙ ДИЗАЙН RUST ARBITRAGE BOT

## 1. Обзор системы

### 1.1 Цель
Автоматизированный бот для арбитража скинов Rust между торговыми площадками:
- DMarket
- Loot.Farm  
- Tradeit.gg
- Lis-Skins.com

### 1.2 Ключевые преимущества Rust
- Нет trade-бана (мгновенная торговля)
- Начальный капитал от $4 (300 руб)

### 1.3 Принцип работы
Купить дешевле на сайте A → Продать дороже на сайте B

---

## 2. Архитектура системы

### 2.1 Структура проекта
```
rust_arbitrage_bot/
├── main.py                    # Точка входа
├── config.json               # Конфигурация
├── .env                      # Секреты (API ключи)
├── requirements.txt          # Зависимости
├── README.md                 # Документация
│
├── modules/
│   ├── __init__.py
│   ├── scraper.py           # Парсинг Pulse и сайтов
│   ├── analyzer.py          # Анализ арбитража
│   ├── trader.py            # Исполнение сделок
│   ├── steam_manager.py     # Steam + SDA
│   ├── telegram_bot.py      # Telegram интерфейс
│   ├── database.py          # SQLite
│   └── logger.py            # Логирование
│
├── data/
│   ├── database.db          # SQLite база
│   └── logs/                # Логи
│
└── utils/
    ├── helpers.py
    ├── encryption.py        # Шифрование
    └── error_handler.py     # Обработка ошибок
```

### 2.2 Технологический стек
- **Язык:** Python 3.8+
- **Браузерная автоматизация:** Playwright
- **Telegram:** python-telegram-bot (инлайн кнопки)
- **База данных:** SQLite
- **Steam:** steampy, SDA maFile
- **HTTP:** aiohttp, httpx
- **Шифрование:** cryptography (Fernet)

---

## 3. Multi-Site Chain Algorithm

### 3.1 Простая цепочка (A → B)
```python
# Пример: DMarket → Loot.Farm
buy_price_dmarket = 1.00  # Покупка на DMarket
sell_price_lootfarm = 1.20  # Продажа на Loot.Farm
commission_dmarket = 0.05  # 5%
commission_lootfarm = 0.07  # 7%

profit = sell_price_lootfarm * (1 - commission_lootfarm) - buy_price_dmarket * (1 + commission_dmarket)
# profit = 1.20 * 0.93 - 1.00 * 1.05 = 1.116 - 1.05 = 0.066 (6.6%)
```

### 3.2 Мультисайтовая цепочка (A → B → C)
```python
# Пример: Lis-Skins → DMarket → Loot.Farm
# Если на Lis-Skins дешевле, но нельзя напрямую продать на Loot.Farm

def find_best_chain(item_prices: dict) -> tuple:
    """
    Находит оптимальную цепочку между всеми сайтами.
    
    Args:
        item_prices: {site: {buy: float, sell: float, commission: float}}
    
    Returns:
        (chain: list, profit: float, roi: float)
    """
    sites = list(item_prices.keys())
    best_chain = None
    best_profit = 0
    
    # Проверяем все возможные пары
    for buy_site in sites:
        for sell_site in sites:
            if buy_site == sell_site:
                continue
            
            buy_price = item_prices[buy_site]['buy']
            sell_price = item_prices[sell_site]['sell']
            buy_commission = item_prices[buy_site]['commission']
            sell_commission = item_prices[sell_site]['commission']
            
            total_cost = buy_price * (1 + buy_commission)
            total_revenue = sell_price * (1 - sell_commission)
            profit = total_revenue - total_cost
            roi = (profit / total_cost) * 100
            
            if profit > best_profit and roi >= MIN_PROFIT_PERCENT:
                best_profit = profit
                best_chain = [buy_site, sell_site]
    
    return best_chain, best_profit, roi
```

---

## 4. Playwright Integration

### 4.1 Когда использовать Playwright
- Сайты без публичного API
- Парсинг Pulse.tradeon.space
- Авторизация через Steam OpenID
- Покупка/продажа на сайтах без API

### 4.2 Реализация
```python
from playwright.async_api import async_playwright

class PlaywrightScraper:
    def __init__(self, headless: bool = True):
        self.headless = headless
        self.browser = None
        self.context = None
    
    async def init(self):
        """Инициализация браузера с антидетект настройками."""
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(
            headless=self.headless,
            args=[
                '--disable-blink-features=AutomationControlled',
                '--no-sandbox'
            ]
        )
        self.context = await self.browser.new_context(
            viewport={'width': 1920, 'height': 1080},
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        )
    
    async def scrape_pulse(self) -> list:
        """Парсинг таблицы Pulse.tradeon.space."""
        page = await self.context.new_page()
        await page.goto('https://pulse.tradeon.space/rust')
        await page.wait_for_selector('.item-row', timeout=30000)
        
        items = await page.evaluate('''
            () => {
                const rows = document.querySelectorAll('.item-row');
                return Array.from(rows).map(row => ({
                    name: row.querySelector('.item-name')?.textContent,
                    prices: {
                        dmarket: parseFloat(row.querySelector('.dmarket-price')?.textContent),
                        lootfarm: parseFloat(row.querySelector('.lootfarm-price')?.textContent),
                        tradeit: parseFloat(row.querySelector('.tradeit-price')?.textContent),
                        lisskins: parseFloat(row.querySelector('.lisskins-price')?.textContent)
                    },
                    status: row.querySelector('.status')?.textContent
                }));
            }
        ''')
        
        await page.close()
        return items
    
    async def buy_item_no_api(self, site: str, item_name: str, max_price: float) -> bool:
        """Покупка предмета через браузер (для сайтов без API)."""
        page = await self.context.new_page()
        
        try:
            # Переход на страницу предмета
            await page.goto(f'https://{site}/item/{item_name}')
            
            # Проверка цены
            price_element = await page.wait_for_selector('.item-price')
            current_price = float(await price_element.text_content())
            
            if current_price > max_price:
                return False
            
            # Клик на кнопку покупки
            await page.click('.buy-button')
            await page.wait_for_selector('.confirm-purchase')
            await page.click('.confirm-purchase')
            
            # Ожидание подтверждения
            await page.wait_for_selector('.purchase-success', timeout=10000)
            return True
            
        except Exception as e:
            logger.error(f"Ошибка покупки через браузер: {e}")
            return False
        finally:
            await page.close()
```

---

## 5. Steam SDA Integration

### 5.1 Работа с maFile
```python
import json
import hmac
import hashlib
import time
import struct

class SteamAuthenticator:
    """Работа с Steam Guard через maFile."""
    
    STEAM_CHARS = '23456789BCDFGHJKMNPQRTVWXY'
    
    def __init__(self, mafile_path: str):
        with open(mafile_path, 'r') as f:
            self.ma_data = json.load(f)
        
        self.shared_secret = self.ma_data['shared_secret']
        self.identity_secret = self.ma_data['identity_secret']
        self.steamid = self.ma_data['Session']['SteamID']
    
    def generate_code(self) -> str:
        """Генерация 2FA кода для входа."""
        timestamp = int(time.time())
        time_buffer = struct.pack('>Q', timestamp // 30)
        
        hmac_hash = hmac.new(
            base64.b64decode(self.shared_secret),
            time_buffer,
            hashlib.sha1
        ).digest()
        
        offset = hmac_hash[-1] & 0x0F
        code_int = struct.unpack('>I', hmac_hash[offset:offset+4])[0] & 0x7FFFFFFF
        
        code = ''
        for _ in range(5):
            code += self.STEAM_CHARS[code_int % len(self.STEAM_CHARS)]
            code_int //= len(self.STEAM_CHARS)
        
        return code
    
    def generate_confirmation_key(self, tag: str) -> str:
        """Генерация ключа для подтверждения трейдов."""
        timestamp = int(time.time())
        buffer = struct.pack('>Q', timestamp) + tag.encode('utf-8')
        
        return base64.b64encode(
            hmac.new(
                base64.b64decode(self.identity_secret),
                buffer,
                hashlib.sha1
            ).digest()
        ).decode('utf-8')
    
    async def confirm_trade(self, trade_id: str) -> bool:
        """Автоматическое подтверждение трейда."""
        timestamp = int(time.time())
        conf_key = self.generate_confirmation_key('conf')
        
        url = f'https://steamcommunity.com/mobileconf/ajaxop'
        params = {
            'op': 'allow',
            'p': self.device_id,
            'a': self.steamid,
            'k': conf_key,
            't': timestamp,
            'tag': 'conf',
            'cid': trade_id
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.get(url, params=params, cookies=self.cookies) as resp:
                result = await resp.json()
                return result.get('success', False)
```

### 5.2 Steam Ban Recovery Flow
```python
class SteamBanRecovery:
    """Обработка бана Steam аккаунта."""
    
    def __init__(self, telegram_bot, config):
        self.bot = telegram_bot
        self.config = config
        self.ban_count = 0
        self.max_bans = config['risk_management']['switch_account_after_bans']
    
    async def handle_ban(self, error_type: str) -> bool:
        """
        Обработка бана аккаунта.
        
        Returns:
            True если удалось переключиться на новый аккаунт
        """
        self.ban_count += 1
        
        # Уведомление пользователя
        await self.bot.send_message(
            f"⚠️ Steam аккаунт заблокирован!\n"
            f"Тип ошибки: {error_type}\n"
            f"Банов подряд: {self.ban_count}/{self.max_bans}\n\n"
            f"Нажмите кнопку ниже чтобы добавить новый maFile:",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("📁 Загрузить новый maFile", callback_data="upload_mafile")
            ]])
        )
        
        # Попытка вывести средства
        await self._emergency_withdraw()
        
        # Проверка резервных аккаунтов
        if self._has_backup_account():
            return await self._switch_to_backup()
        
        # Ожидание нового maFile от пользователя
        return False
    
    async def _emergency_withdraw(self):
        """Экстренный вывод средств с сайтов."""
        for site in self.config['sites']:
            try:
                balance = await self.get_balance(site)
                if balance > 0:
                    await self.bot.send_message(
                        f"💰 На {site} осталось ${balance:.2f}\n"
                        f"Рекомендуем вывести вручную."
                    )
            except Exception as e:
                logger.error(f"Ошибка проверки баланса {site}: {e}")
```

---

## 6. Telegram Bot Complete Flow

### 6.1 Структура бота
```python
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler

class TelegramBot:
    def __init__(self, token: str, admin_id: int):
        self.token = token
        self.admin_id = admin_id
        self.app = Application.builder().token(token).build()
        self.trading_active = False
        
        # Регистрация хендлеров
        self._register_handlers()
    
    def _register_handlers(self):
        """Регистрация всех команд и callback'ов."""
        # Команды
        self.app.add_handler(CommandHandler("start", self.cmd_start))
        self.app.add_handler(CommandHandler("balance", self.cmd_balance))
        self.app.add_handler(CommandHandler("settings", self.cmd_settings))
        self.app.add_handler(CommandHandler("logs", self.cmd_logs))
        self.app.add_handler(CommandHandler("profit", self.cmd_profit))
        self.app.add_handler(CommandHandler("help", self.cmd_help))
        
        # Callback кнопки
        self.app.add_handler(CallbackQueryHandler(self.handle_callback))
    
    async def cmd_start(self, update: Update, context):
        """Команда /start - главное меню."""
        keyboard = [
            [
                InlineKeyboardButton("💰 Баланс", callback_data="balance"),
                InlineKeyboardButton("⚙️ Настройки", callback_data="settings")
            ],
            [
                InlineKeyboardButton("▶️ Старт арбитража", callback_data="start_trading"),
                InlineKeyboardButton("⏹ Стоп", callback_data="stop_trading")
            ],
            [
                InlineKeyboardButton("📊 Статистика", callback_data="stats"),
                InlineKeyboardButton("📋 Логи", callback_data="logs")
            ],
            [
                InlineKeyboardButton("👤 Добавить аккаунт", callback_data="add_account"),
                InlineKeyboardButton("💸 Вывод", callback_data="withdraw")
            ],
            [
                InlineKeyboardButton("❓ Помощь", callback_data="help")
            ]
        ]
        
        await update.message.reply_text(
            "🤖 *Rust Arbitrage Bot*\n\n"
            "Добро пожаловать! Выберите действие:",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )
    
    async def handle_callback(self, update: Update, context):
        """Обработка нажатий на инлайн кнопки."""
        query = update.callback_query
        await query.answer()
        
        handlers = {
            "balance": self._show_balance,
            "settings": self._show_settings,
            "start_trading": self._start_trading,
            "stop_trading": self._stop_trading,
            "stats": self._show_stats,
            "logs": self._show_logs,
            "add_account": self._add_account,
            "withdraw": self._show_withdraw,
            "help": self._show_help,
            # Настройки
            "set_min_profit": self._set_min_profit,
            "set_max_deal": self._set_max_deal,
            "set_pause": self._set_pause,
            "back_to_main": self._back_to_main
        }
        
        handler = handlers.get(query.data)
        if handler:
            await handler(query)
    
    async def _show_balance(self, query):
        """Показать балансы на всех сайтах."""
        balances = await self.arbitrage_bot.get_all_balances()
        
        text = "💰 *Балансы на сайтах:*\n\n"
        total = 0
        for site, balance in balances.items():
            text += f"• {site}: ${balance:.2f}\n"
            total += balance
        text += f"\n*Всего:* ${total:.2f}"
        
        keyboard = [[InlineKeyboardButton("🔙 Назад", callback_data="back_to_main")]]
        
        await query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )
    
    async def _show_settings(self, query):
        """Меню настроек."""
        config = self.arbitrage_bot.config['trading']
        
        text = (
            "⚙️ *Текущие настройки:*\n\n"
            f"• Мин. прибыль: {config['min_profit_percent']}%\n"
            f"• Макс. сделка: ${config['max_deal_amount_usd']}\n"
            f"• Мин. сделка: ${config['min_deal_amount_usd']}\n"
            f"• Пауза между циклами: {config['pause_between_cycles_sec']} сек\n"
        )
        
        keyboard = [
            [
                InlineKeyboardButton("📈 Мин. прибыль", callback_data="set_min_profit"),
                InlineKeyboardButton("💵 Макс. сделка", callback_data="set_max_deal")
            ],
            [
                InlineKeyboardButton("⏱ Пауза", callback_data="set_pause"),
                InlineKeyboardButton("🌐 Сайты", callback_data="set_sites")
            ],
            [InlineKeyboardButton("🔙 Назад", callback_data="back_to_main")]
        ]
        
        await query.edit_message_text(
            text,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )
    
    async def _start_trading(self, query):
        """Запуск автоматического арбитража."""
        if self.trading_active:
            await query.edit_message_text("⚠️ Арбитраж уже запущен!")
            return
        
        self.trading_active = True
        await self.arbitrage_bot.start()
        
        keyboard = [[InlineKeyboardButton("⏹ Остановить", callback_data="stop_trading")]]
        
        await query.edit_message_text(
            "✅ *Арбитраж запущен!*\n\n"
            "Бот ищет выгодные сделки...\n"
            "Вы получите уведомление о каждой сделке.",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )
    
    async def send_trade_notification(self, trade: dict):
        """Уведомление о совершенной сделке."""
        text = (
            f"✅ *Сделка выполнена!*\n\n"
            f"📦 Предмет: {trade['item_name']}\n"
            f"🛒 Куплено на: {trade['buy_site']} за ${trade['buy_price']:.2f}\n"
            f"💰 Продано на: {trade['sell_site']} за ${trade['sell_price']:.2f}\n"
            f"📈 Прибыль: ${trade['profit']:.2f} ({trade['roi']:.1f}%)\n"
            f"⏱ Время: {trade['duration']} сек"
        )
        
        await self.app.bot.send_message(
            chat_id=self.admin_id,
            text=text,
            parse_mode='Markdown'
        )
```

---

## 7. Encryption Specification

### 7.1 Шифрование чувствительных данных
```python
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import base64
import os

class DataEncryption:
    """Шифрование API ключей и maFile."""
    
    def __init__(self, password: str):
        self.password = password.encode()
        self.salt = self._get_or_create_salt()
        self.key = self._derive_key()
        self.fernet = Fernet(self.key)
    
    def _get_or_create_salt(self) -> bytes:
        """Получить или создать соль для шифрования."""
        salt_file = 'data/.salt'
        if os.path.exists(salt_file):
            with open(salt_file, 'rb') as f:
                return f.read()
        else:
            salt = os.urandom(16)
            os.makedirs('data', exist_ok=True)
            with open(salt_file, 'wb') as f:
                f.write(salt)
            return salt
    
    def _derive_key(self) -> bytes:
        """Генерация ключа из пароля."""
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=self.salt,
            iterations=480000,
        )
        return base64.urlsafe_b64encode(kdf.derive(self.password))
    
    def encrypt(self, data: str) -> str:
        """Шифрование строки."""
        return self.fernet.encrypt(data.encode()).decode()
    
    def decrypt(self, encrypted_data: str) -> str:
        """Расшифровка строки."""
        return self.fernet.decrypt(encrypted_data.encode()).decode()
    
    def encrypt_file(self, filepath: str) -> str:
        """Шифрование файла (например, maFile)."""
        with open(filepath, 'r') as f:
            content = f.read()
        
        encrypted = self.encrypt(content)
        encrypted_path = filepath + '.encrypted'
        
        with open(encrypted_path, 'w') as f:
            f.write(encrypted)
        
        # Удаление оригинала
        os.remove(filepath)
        return encrypted_path
    
    def decrypt_file(self, encrypted_path: str) -> dict:
        """Расшифровка файла в память (не на диск)."""
        with open(encrypted_path, 'r') as f:
            encrypted = f.read()
        
        decrypted = self.decrypt(encrypted)
        return json.loads(decrypted)
```

### 7.2 Безопасное хранение конфигурации
```python
# .env файл (НЕ коммитить в git!)
TELEGRAM_BOT_TOKEN=8441168945:AAFjcsas9wObkYwh2TQhLaekj5agix2aBCk
TELEGRAM_ADMIN_ID=your_chat_id
ENCRYPTION_PASSWORD=your_strong_password

DMARKET_API_KEY=encrypted_key_here
DMARKET_SECRET=encrypted_secret_here
LOOTFARM_API_KEY=encrypted_key_here
```

---

## 8. Database Schema

### 8.1 SQLite структура
```sql
-- Таблица сделок
CREATE TABLE trades (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_name TEXT NOT NULL,
    buy_site TEXT NOT NULL,
    sell_site TEXT NOT NULL,
    buy_price REAL NOT NULL,
    sell_price REAL NOT NULL,
    commission_paid REAL NOT NULL,
    profit REAL NOT NULL,
    roi REAL NOT NULL,
    status TEXT DEFAULT 'pending',  -- pending, completed, failed, cancelled
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP,
    error_message TEXT
);

-- Таблица балансов
CREATE TABLE balances (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    site TEXT NOT NULL,
    balance REAL NOT NULL,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- Таблица ошибок
CREATE TABLE errors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    error_type TEXT NOT NULL,
    error_message TEXT NOT NULL,
    site TEXT,
    item_name TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    resolved BOOLEAN DEFAULT FALSE
);

-- Таблица кэша цен
CREATE TABLE price_cache (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_name TEXT NOT NULL,
    site TEXT NOT NULL,
    buy_price REAL,
    sell_price REAL,
    status TEXT,  -- normal, overstock, unstable
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(item_name, site)
);

-- Индексы для быстрого поиска
CREATE INDEX idx_trades_status ON trades(status);
CREATE INDEX idx_trades_created ON trades(created_at);
CREATE INDEX idx_price_cache_item ON price_cache(item_name);
CREATE INDEX idx_price_cache_updated ON price_cache(updated_at);
```

---

## 9. Error Handling & Recovery

### 9.1 Типы ошибок и обработка
```python
class ErrorHandler:
    """Централизованная обработка ошибок."""
    
    ERROR_TYPES = {
        'SITE_UNAVAILABLE': {
            'retry_count': 3,
            'retry_delay': 300,  # 5 минут
            'action': 'skip_site'
        },
        'ORDER_CANCELLED': {
            'retry_count': 1,
            'retry_delay': 0,
            'action': 'find_alternative'
        },
        'ITEM_OVERSTOCK': {
            'retry_count': 0,
            'retry_delay': 86400,  # 24 часа
            'action': 'blacklist_item'
        },
        'STEAM_BAN': {
            'retry_count': 0,
            'retry_delay': 0,
            'action': 'switch_account'
        },
        'INSUFFICIENT_BALANCE': {
            'retry_count': 0,
            'retry_delay': 0,
            'action': 'pause_and_notify'
        },
        'TRADE_TIMEOUT': {
            'retry_count': 2,
            'retry_delay': 60,
            'action': 'retry_trade'
        }
    }
    
    async def handle(self, error_type: str, context: dict) -> str:
        """
        Обработка ошибки.
        
        Returns:
            Действие: 'continue', 'retry', 'pause', 'stop'
        """
        config = self.ERROR_TYPES.get(error_type, {
            'retry_count': 1,
            'retry_delay': 60,
            'action': 'log_and_continue'
        })
        
        # Логирование
        await self.log_error(error_type, context)
        
        # Уведомление в Telegram
        await self.notify_error(error_type, context)
        
        # Выполнение действия
        action = config['action']
        
        if action == 'skip_site':
            self.disabled_sites.add(context['site'])
            asyncio.create_task(self._reenable_site(context['site'], config['retry_delay']))
            return 'continue'
        
        elif action == 'find_alternative':
            alternative = await self.find_alternative_deal(context['item'])
            if alternative:
                return 'retry'
            return 'continue'
        
        elif action == 'blacklist_item':
            self.blacklisted_items[context['item']] = time.time() + config['retry_delay']
            return 'continue'
        
        elif action == 'switch_account':
            success = await self.steam_ban_recovery.handle_ban(error_type)
            return 'continue' if success else 'pause'
        
        elif action == 'pause_and_notify':
            return 'pause'
        
        return 'continue'
```

### 9.2 Circuit Breaker Pattern
```python
class CircuitBreaker:
    """Защита от каскадных сбоев."""
    
    def __init__(self, failure_threshold: int = 5, recovery_timeout: int = 300):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.failures = {}
        self.state = {}  # 'closed', 'open', 'half-open'
    
    async def call(self, site: str, func, *args, **kwargs):
        """Выполнение функции с защитой circuit breaker."""
        if self.state.get(site) == 'open':
            if time.time() - self.failures[site]['last_failure'] > self.recovery_timeout:
                self.state[site] = 'half-open'
            else:
                raise CircuitOpenError(f"Circuit open for {site}")
        
        try:
            result = await func(*args, **kwargs)
            self._on_success(site)
            return result
        except Exception as e:
            self._on_failure(site)
            raise
    
    def _on_success(self, site: str):
        self.failures[site] = {'count': 0, 'last_failure': 0}
        self.state[site] = 'closed'
    
    def _on_failure(self, site: str):
        if site not in self.failures:
            self.failures[site] = {'count': 0, 'last_failure': 0}
        
        self.failures[site]['count'] += 1
        self.failures[site]['last_failure'] = time.time()
        
        if self.failures[site]['count'] >= self.failure_threshold:
            self.state[site] = 'open'
```

---

## 10. Configuration

### 10.1 config.json
```json
{
    "telegram": {
        "bot_token": "ENV:TELEGRAM_BOT_TOKEN",
        "admin_id": "ENV:TELEGRAM_ADMIN_ID"
    },
    "sites": {
        "dmarket": {
            "api_key": "ENV:DMARKET_API_KEY",
            "secret_key": "ENV:DMARKET_SECRET",
            "commission": 0.05,
            "enabled": true,
            "has_api": true
        },
        "lootfarm": {
            "api_key": "ENV:LOOTFARM_API_KEY",
            "commission": 0.07,
            "bonus_percent": 0.03,
            "enabled": true,
            "has_api": true
        },
        "tradeit": {
            "api_key": "ENV:TRADEIT_API_KEY",
            "commission": 0.05,
            "enabled": true,
            "has_api": true
        },
        "lisskins": {
            "commission": 0.05,
            "enabled": true,
            "has_api": false
        }
    },
    "steam": {
        "mafile_path": "SDA.1.0.15/maFiles/76561199113719186.maFile",
        "steamid": "76561199113719186"
    },
    "trading": {
        "min_profit_percent": 10,
        "max_deal_amount_usd": 50,
        "min_deal_amount_usd": 0.5,
        "pause_between_cycles_sec": 30,
        "max_concurrent_trades": 3,
        "min_liquidity_per_week": 15
    },
    "risk_management": {
        "max_trades_per_hour": 30,
        "cool_down_after_error_min": 5,
        "auto_withdraw_at_usd": 100,
        "switch_account_after_bans": 3,
        "stop_loss_percent": 20
    },
    "cache": {
        "price_ttl_seconds": 30,
        "pulse_refresh_seconds": 60
    }
}
```
