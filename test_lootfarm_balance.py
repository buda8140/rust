#!/usr/bin/env python3
"""
Тест получения баланса Loot.Farm.
Проверяет, что бот правильно читает баланс после пополнения.
"""

import asyncio
import sys
from pathlib import Path

# Добавляем путь к модулям
sys.path.insert(0, str(Path(__file__).parent))

from modules.scraper import PriceScraper
from modules.logger import setup_logger, logger
from utils.helpers import load_config


async def test_lootfarm_balance():
    """Тестирует получение баланса Loot.Farm."""
    
    print("=" * 60)
    print("ТЕСТ БАЛАНСА LOOT.FARM")
    print("=" * 60)
    
    # Настройка логгера
    setup_logger()
    
    # Загрузка конфигурации
    config = load_config('config.json')
    
    # Создание scraper
    scraper = PriceScraper(config)
    
    try:
        # Инициализация
        await scraper.init()
        logger.info("Scraper инициализирован")
        
        # Получение баланса Loot.Farm
        logger.info("Получаю баланс Loot.Farm...")
        balance = await scraper.get_lootfarm_balance()
        
        print(f"\n✅ РЕЗУЛЬТАТ:")
        print(f"💰 Баланс Loot.Farm: ${balance:.2f}")
        
        if balance > 0:
            print(f"✅ УСПЕХ: Баланс получен корректно!")
            print(f"📝 Ожидаемый баланс: $5.32")
            print(f"📝 Полученный баланс: ${balance:.2f}")
            
            if abs(balance - 5.32) < 0.1:
                print(f"🎯 ИДЕАЛЬНО: Баланс соответствует ожидаемому!")
            else:
                print(f"⚠️ ВНИМАНИЕ: Баланс отличается от ожидаемого")
        else:
            print(f"❌ ОШИБКА: Баланс = $0.00")
            print(f"🔍 Проверь:")
            print(f"   1. Авторизован ли ты на loot.farm?")
            print(f"   2. Есть ли реальный баланс на сайте?")
            print(f"   3. Запусти: python login_sites.py")
        
        # Получение всех балансов
        print(f"\n📊 ВСЕ БАЛАНСЫ:")
        all_balances = await scraper.get_all_balances()
        
        total = 0
        for site, bal in all_balances.items():
            print(f"   {site}: ${bal:.2f}")
            total += bal
        
        print(f"   ИТОГО: ${total:.2f}")
        
    except Exception as e:
        logger.error(f"Ошибка теста: {e}")
        print(f"❌ ОШИБКА: {e}")
    
    finally:
        await scraper.close()
        print(f"\n" + "=" * 60)
        print(