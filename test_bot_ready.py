"""
Финальная проверка готовности бота к запуску.

Запуск:
    python test_bot_ready.py
"""

import asyncio
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

from modules.logger import setup_logger, logger


async def check_bot_ready():
    """Проверка всех компонентов перед запуском."""
    
    setup_logger()
    
    print("=" * 70)
    print("🔍 ПРОВЕРКА ГОТОВНОСТИ БОТА К ЗАПУСКУ")
    print("=" * 70)
    
    checks = {
        'env_file': False,
        'telegram_token': False,
        'telegram_admin': False,
        'dmarket_keys': False,
        'dmarket_api': False,
        'lootfarm_api': False,
        'steam_mafile': False,
        'database': False,
        'browser': False
    }
    
    # 1. Проверка .env файла
    print("\n📋 1. Проверка конфигурации...")
    
    if Path('.env').exists():
        checks['env_file'] = True
        print("  ✅ .env файл найден")
    else:
        print("  ❌ .env файл не найден!")
    
    # 2. Telegram
    telegram_token = os.getenv('TELEGRAM_BOT_TOKEN', '')
    telegram_admin = os.getenv('TELEGRAM_ADMIN_ID', '')
    
    if telegram_token and len(telegram_token) > 20:
        checks['telegram_token'] = True
        print(f"  ✅ Telegram токен: {telegram_token[:20]}...")
    else:
        print("  ❌ Telegram токен не настроен!")
    
    if telegram_admin and telegram_admin.isdigit():
        checks['telegram_admin'] = True
        print(f"  ✅ Telegram Admin ID: {telegram_admin}")
    else:
        print("  ❌ Telegram Admin ID не настроен!")
    
    # 3. DMarket API
    print("\n📋 2. Проверка DMarket API...")
    
    dm_public = os.getenv('DMARKET_PUBLIC_KEY', '')
    dm_secret = os.getenv('DMARKET_SECRET_KEY', '')
    
    if dm_public and len(dm_public) >= 64:
        print(f"  ✅ Public Key: {dm_public[:20]}...")
    else:
        print("  ❌ DMarket Public Key не настроен!")
    
    if dm_secret and len(dm_secret) >= 64:
        checks['dmarket_keys'] = True
        print(f"  ✅ Secret Key: {dm_secret[:20]}...")
    else:
        print("  ❌ DMarket Secret Key не настроен!")
    
    # Тест API
    if checks['dmarket_keys']:
        try:
            from modules.dmarket_api import DMarketAPI
            api = DMarketAPI()
            await api.init()
            
            if api.is_configured():
                balance = await api.get_balance()
                checks['dmarket_api'] = True
                print(f"  ✅ API работает! Баланс: ${balance.get('usd', 0):.2f}")
            else:
                print("  ❌ API не инициализирован")
            
            await api.close()
        except Exception as e:
            print(f"  ❌ Ошибка API: {e}")
    
    # 4. Loot.Farm API
    print("\n📋 3. Проверка Loot.Farm API...")
    
    try:
        from modules.lootfarm_api import LootFarmAPI
        lf = LootFarmAPI()
        await lf.init()
        
        items = await lf.get_prices(game='rust')
        if items:
            checks['lootfarm_api'] = True
            print(f"  ✅ API работает! Получено {len(items)} цен")
        else:
            print("  ❌ Не удалось получить цены")
        
        await lf.close()
    except Exception as e:
        print(f"  ❌ Ошибка: {e}")
    
    # 5. Steam maFile
    print("\n📋 4. Проверка Steam...")
    
    from utils.helpers import load_config
    try:
        config = load_config('config.json')
        mafile_path = config.get('steam', {}).get('mafile_path', '')
        
        if mafile_path and Path(mafile_path).exists():
            checks['steam_mafile'] = True
            print(f"  ✅ maFile найден: {mafile_path}")
        elif mafile_path:
            # Проверяем зашифрованную версию
            encrypted_path = mafile_path + '.encrypted'
            if Path(encrypted_path).exists():
                checks['steam_mafile'] = True
                print(f"  ✅ maFile (зашифрованный): {encrypted_path}")
            else:
                print(f"  ❌ maFile не найден: {mafile_path}")
        else:
            print("  ❌ Путь к maFile не указан в config.json")
    except Exception as e:
        print(f"  ❌ Ошибка: {e}")
    
    # 6. База данных
    print("\n📋 5. Проверка базы данных...")
    
    try:
        from modules.database import Database
        db = Database()
        await db.connect()
        checks['database'] = True
        print("  ✅ SQLite база данных работает")
        await db.close()
    except Exception as e:
        print(f"  ❌ Ошибка: {e}")
    
    # 7. Playwright
    print("\n📋 6. Проверка браузера (Playwright)...")
    
    try:
        from playwright.async_api import async_playwright
        pw = await async_playwright().start()
        browser = await pw.chromium.launch(headless=True)
        await browser.close()
        await pw.stop()
        checks['browser'] = True
        print("  ✅ Playwright работает")
    except Exception as e:
        print(f"  ❌ Playwright не установлен: {e}")
        print("     Запустите: playwright install chromium")
    
    # ==================== ИТОГИ ====================
    print("\n" + "=" * 70)
    print("📊 ИТОГИ ПРОВЕРКИ")
    print("=" * 70)
    
    passed = sum(checks.values())
    total = len(checks)
    
    for name, status in checks.items():
        emoji = "✅" if status else "❌"
        print(f"  {emoji} {name}")
    
    print(f"\n  Пройдено: {passed}/{total}")
    
    # Критические проверки
    critical = ['dmarket_api', 'lootfarm_api', 'telegram_token']
    critical_passed = all(checks[c] for c in critical)
    
    if critical_passed:
        print("\n" + "=" * 70)
        print("🎉 БОТ ГОТОВ К ЗАПУСКУ!")
        print("=" * 70)
        print("\nСледующие шаги:")
        print("  1. Пополни баланс DMarket (минимум $5)")
        print("  2. Запусти: python login_sites.py (авторизация на сайтах)")
        print("  3. Запусти: python main.py")
        print("  4. В Telegram: /start")
        
        if not checks['steam_mafile']:
            print("\n⚠️ Steam maFile не найден — автоподтверждение трейдов не будет работать")
    else:
        print("\n" + "=" * 70)
        print("⚠️ БОТ НЕ ГОТОВ — исправьте ошибки выше")
        print("=" * 70)
        
        if not checks['dmarket_api']:
            print("\n❌ DMarket API не работает:")
            print("   1. Проверьте ключи в .env")
            print("   2. Убедитесь что ключи правильные (64+ символов)")
        
        if not checks['lootfarm_api']:
            print("\n❌ Loot.Farm API не работает:")
            print("   Проверьте интернет-соединение")
        
        if not checks['telegram_token']:
            print("\n❌ Telegram не настроен:")
            print("   1. Создайте бота через @BotFather")
            print("   2. Добавьте токен в .env")


if __name__ == "__main__":
    asyncio.run(check_bot_ready())
