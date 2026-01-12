"""Модуль базы данных SQLite для Rust Arbitrage Bot."""

import aiosqlite
from pathlib import Path
from datetime import datetime
from typing import Optional, List, Dict, Any
from .logger import logger


class Database:
    """Асинхронная работа с SQLite базой данных."""
    
    def __init__(self, db_path: str = "data/database.db"):
        self.db_path = db_path
        self.connection: Optional[aiosqlite.Connection] = None
    
    async def connect(self):
        """Подключение к базе данных и создание таблиц."""
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.connection = await aiosqlite.connect(self.db_path)
        self.connection.row_factory = aiosqlite.Row
        await self._create_tables()
        logger.info(f"База данных подключена: {self.db_path}")
    
    async def close(self):
        """Закрытие соединения."""
        if self.connection:
            await self.connection.close()
            logger.info("База данных отключена")
    
    async def _create_tables(self):
        """Создание таблиц базы данных."""
        await self.connection.executescript('''
            -- Таблица сделок
            CREATE TABLE IF NOT EXISTS trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_name TEXT NOT NULL,
                buy_site TEXT NOT NULL,
                sell_site TEXT NOT NULL,
                buy_price REAL NOT NULL,
                sell_price REAL NOT NULL,
                commission_paid REAL NOT NULL,
                profit REAL NOT NULL,
                roi REAL NOT NULL,
                status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                completed_at TIMESTAMP,
                error_message TEXT
            );
            
            -- Таблица балансов
            CREATE TABLE IF NOT EXISTS balances (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                site TEXT NOT NULL UNIQUE,
                balance REAL NOT NULL DEFAULT 0,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            
            -- Таблица ошибок
            CREATE TABLE IF NOT EXISTS errors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                error_type TEXT NOT NULL,
                error_message TEXT NOT NULL,
                site TEXT,
                item_name TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                resolved BOOLEAN DEFAULT FALSE
            );
            
            -- Таблица кэша цен
            CREATE TABLE IF NOT EXISTS price_cache (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_name TEXT NOT NULL,
                site TEXT NOT NULL,
                buy_price REAL,
                sell_price REAL,
                status TEXT DEFAULT 'normal',
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(item_name, site)
            );
            
            -- Индексы
            CREATE INDEX IF NOT EXISTS idx_trades_status ON trades(status);
            CREATE INDEX IF NOT EXISTS idx_trades_created ON trades(created_at);
            CREATE INDEX IF NOT EXISTS idx_price_cache_item ON price_cache(item_name);
            CREATE INDEX IF NOT EXISTS idx_price_cache_updated ON price_cache(updated_at);
        ''')
        await self.connection.commit()
    
    # === TRADES ===
    
    async def add_trade(self, item_name: str, buy_site: str, sell_site: str,
                       buy_price: float, sell_price: float, commission: float,
                       profit: float, roi: float) -> int:
        """Добавить новую сделку."""
        cursor = await self.connection.execute('''
            INSERT INTO trades (item_name, buy_site, sell_site, buy_price, 
                              sell_price, commission_paid, profit, roi)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (item_name, buy_site, sell_site, buy_price, sell_price, 
              commission, profit, roi))
        await self.connection.commit()
        logger.info(f"TRADE: Создана сделка #{cursor.lastrowid} - {item_name}")
        return cursor.lastrowid
    
    async def update_trade_status(self, trade_id: int, status: str, 
                                  error_message: str = None):
        """Обновить статус сделки."""
        completed_at = datetime.now().isoformat() if status == 'completed' else None
        await self.connection.execute('''
            UPDATE trades SET status = ?, completed_at = ?, error_message = ?
            WHERE id = ?
        ''', (status, completed_at, error_message, trade_id))
        await self.connection.commit()
        logger.info(f"TRADE: Сделка #{trade_id} -> {status}")
    
    async def get_trades(self, status: str = None, limit: int = 50) -> List[Dict]:
        """Получить список сделок."""
        if status:
            cursor = await self.connection.execute(
                'SELECT * FROM trades WHERE status = ? ORDER BY created_at DESC LIMIT ?',
                (status, limit))
        else:
            cursor = await self.connection.execute(
                'SELECT * FROM trades ORDER BY created_at DESC LIMIT ?', (limit,))
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]
    
    async def get_profit_stats(self, days: int = 7) -> Dict:
        """Статистика прибыли за период."""
        cursor = await self.connection.execute('''
            SELECT 
                COUNT(*) as total_trades,
                SUM(profit) as total_profit,
                AVG(roi) as avg_roi,
                SUM(CASE WHEN status = 'completed' THEN 1 ELSE 0 END) as successful,
                SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) as failed
            FROM trades 
            WHERE created_at >= datetime('now', ?)
        ''', (f'-{days} days',))
        row = await cursor.fetchone()
        return dict(row) if row else {}

    # === BALANCES ===
    
    async def update_balance(self, site: str, balance: float):
        """Обновить баланс на сайте."""
        await self.connection.execute('''
            INSERT INTO balances (site, balance, updated_at) VALUES (?, ?, ?)
            ON CONFLICT(site) DO UPDATE SET balance = ?, updated_at = ?
        ''', (site, balance, datetime.now().isoformat(), 
              balance, datetime.now().isoformat()))
        await self.connection.commit()
    
    async def get_balance(self, site: str) -> float:
        """Получить баланс на сайте."""
        cursor = await self.connection.execute(
            'SELECT balance FROM balances WHERE site = ?', (site,))
        row = await cursor.fetchone()
        return row['balance'] if row else 0.0
    
    async def get_all_balances(self) -> Dict[str, float]:
        """Получить все балансы."""
        cursor = await self.connection.execute('SELECT site, balance FROM balances')
        rows = await cursor.fetchall()
        return {row['site']: row['balance'] for row in rows}
    
    # === PRICE CACHE ===
    
    async def cache_price(self, item_name: str, site: str, buy_price: float,
                         sell_price: float, status: str = 'normal'):
        """Кэшировать цену предмета."""
        await self.connection.execute('''
            INSERT INTO price_cache (item_name, site, buy_price, sell_price, status, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(item_name, site) DO UPDATE SET 
                buy_price = ?, sell_price = ?, status = ?, updated_at = ?
        ''', (item_name, site, buy_price, sell_price, status, datetime.now().isoformat(),
              buy_price, sell_price, status, datetime.now().isoformat()))
        await self.connection.commit()
    
    async def get_cached_prices(self, item_name: str) -> Dict[str, Dict]:
        """Получить кэшированные цены для предмета."""
        cursor = await self.connection.execute('''
            SELECT site, buy_price, sell_price, status, updated_at
            FROM price_cache WHERE item_name = ?
        ''', (item_name,))
        rows = await cursor.fetchall()
        return {row['site']: dict(row) for row in rows}
    
    async def get_fresh_prices(self, max_age_seconds: int = 30) -> List[Dict]:
        """Получить свежие цены (не старше max_age_seconds)."""
        cursor = await self.connection.execute('''
            SELECT * FROM price_cache 
            WHERE updated_at >= datetime('now', ?)
        ''', (f'-{max_age_seconds} seconds',))
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]
    
    # === ERRORS ===
    
    async def log_error(self, error_type: str, error_message: str,
                       site: str = None, item_name: str = None):
        """Записать ошибку в базу."""
        await self.connection.execute('''
            INSERT INTO errors (error_type, error_message, site, item_name)
            VALUES (?, ?, ?, ?)
        ''', (error_type, error_message, site, item_name))
        await self.connection.commit()
        logger.error(f"DB Error logged: {error_type} - {error_message}")
    
    async def get_recent_errors(self, limit: int = 20) -> List[Dict]:
        """Получить последние ошибки."""
        cursor = await self.connection.execute('''
            SELECT * FROM errors ORDER BY created_at DESC LIMIT ?
        ''', (limit,))
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]
