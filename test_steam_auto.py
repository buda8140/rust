"""
Тест автоматического подтверждения трейдов через steampy.

Проверяет:
1. Загрузку maFile
2. Генерацию 2FA кодов
3. Генерацию confirmation keys
4. Вход в Steam (если указаны credentials)
5. Получение списка trade offers
"""

import asyncio
import sys
import os
from pathlib import Path

# Добавляем путь к модулям
sys.path.insert(0, str(Path(__file__).parent))

from dotenv import load_dotenv
from modules.steam_manager import SteamManager, STEAMPY_AVAILABLE
from modules.logger import setup_logger, logger


async def test_steam_manager():
    """Тест Steam Manager."""
    load_dotenv()
    setup_logger()
    
    print("=" * 60)
    print("ТЕСТ STEAM MANAGER - АВТОПОДТВЕРЖДЕНИЕ ТРЕЙДОВ")
    print("=" * 60)
    
    # Конфиг
    config = {
        'steam': {
            'mafile_path': os.getenv('MAFILE_PATH', 
                'C:/Users/buda1337/Documents/автоматизация раст/SDA.1.0.15/maFiles/76561199113719186.maFile'),
            'auto_confirm': True,
            'confirm_interval': 10
        }
    }
    
    # Создаём Steam Manager
    steam = SteamManager(config)
    await steam.init()
    
    print("\n" + "=" * 40)
    print("1. ПРОВЕРКА MAFILE")
    print("=" * 40)
    
    if steam.is_configured():
        print(f"✅ maFile загружен успешно")
        print(f"   Account: {steam.account_name}")
        print(f"   SteamID: {steam.steamid}")
        print(f"   Device ID: {steam.device_id[:30]}...")
        print(f"   shared_secret: {'✓ есть' if steam.shared_secret else '✗ нет'}")
        print(f"   identity_secret: {'✓ есть' if steam.identity_secret else '✗ нет'}")
    else:
        print("❌ maFile не загружен или повреждён")
        return
    
    print("\n" + "=" * 40)
    print("2. ГЕНЕРАЦИЯ 2FA КОДА")
    print("=" * 40)
    
    code = steam.generate_code()
    if code:
        print(f"✅ 2FA код: {code}")
        print("   (Этот код можно использовать для входа в Steam)")
    else:
        print("❌ Не удалось сгенерировать 2FA код")
    
    print("\n" + "=" * 40)
    print("3. ГЕНЕРАЦИЯ CONFIRMATION KEY")
    print("=" * 40)
    
    conf_key, timestamp = steam.generate_confirmation_key('conf')
    if conf_key:
        print(f"✅ Confirmation key: {conf_key[:30]}...")
        print(f"   Timestamp: {timestamp}")
    else:
        print("❌ Не удалось сгенерировать confirmation key")
    
    print("\n" + "=" * 40)
    print("4. ПРОВЕРКА STEAMPY")
    print("=" * 40)
    
    if STEAMPY_AVAILABLE:
        print("✅ steampy установлен и доступен")
        print("   Автоподтверждение трейдов: ВОЗМОЖНО")
    else:
        print("❌ steampy НЕ установлен!")
        print("   Выполните: pip install steampy")
        print("   Автоподтверждение трейдов: НЕВОЗМОЖНО")
        return
    
    print("\n" + "=" * 40)
    print("5. ВХОД В STEAM")
    print("=" * 40)
    
    username = os.getenv('STEAM_USERNAME', '')
    password = os.getenv('STEAM_PASSWORD', '')
    
    if not username or not password:
        print("⚠️ STEAM_USERNAME и STEAM_PASSWORD не указаны в .env")
        print("   Пропускаю тест входа")
    else:
        print(f"Попытка входа как: {username}")
        
        try:
            success = await steam.login_steam_async(username, password)
            
            if success:
                print(f"✅ Вход в Steam успешен!")
                print(f"   Logged in: {steam.is_logged_in()}")
                
                # Пробуем получить подтверждения
                print("\n   Получение ожидающих подтверждений...")
                confirmations = await steam.get_confirmations()
                print(f"   Найдено подтверждений: {len(confirmations)}")
                
                for conf in confirmations[:3]:
                    print(f"   - {conf.description} (type={conf.type})")
            else:
                print("❌ Вход не удался")
                print("   Возможные причины:")
                print("   - Неверный логин/пароль")
                print("   - Steam Guard блокирует вход")
                print("   - Аккаунт заблокирован")
        except Exception as e:
            print(f"❌ Ошибка входа: {e}")
    
    print("\n" + "=" * 40)
    print("6. ИТОГОВЫЙ СТАТУС")
    print("=" * 40)
    
    print(f"maFile: {'✅' if steam.is_configured() else '❌'}")
    print(f"2FA коды: {'✅' if code else '❌'}")
    print(f"steampy: {'✅' if STEAMPY_AVAILABLE else '❌'}")
    print(f"Steam login: {'✅' if steam.is_logged_in() else '❌'}")
    
    if steam.is_configured() and STEAMPY_AVAILABLE:
        print("\n🎉 АВТОПОДТВЕРЖДЕНИЕ ТРЕЙДОВ ГОТОВО К РАБОТЕ!")
        print("   Бот будет автоматически подтверждать все trade offers")
        print("   без ручного вмешательства (24/7)")
    else:
        print("\n⚠️ Автоподтверждение НЕ настроено полностью")
    
    await steam.close()


if __name__ == "__main__":
    asyncio.run(test_steam_manager())
