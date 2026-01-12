"""
Тест генерации Steam TOTP кода из maFile.
Проверяет, что бот может генерировать 2FA коды автоматически.
"""

import json
import hmac
import hashlib
import time
import struct
import base64
from pathlib import Path


STEAM_CHARS = '23456789BCDFGHJKMNPQRTVWXY'


def generate_steam_code(shared_secret: str) -> str:
    """Генерация Steam Guard кода."""
    timestamp = int(time.time())
    time_buffer = struct.pack('>Q', timestamp // 30)
    
    secret_bytes = base64.b64decode(shared_secret)
    hmac_hash = hmac.new(secret_bytes, time_buffer, hashlib.sha1).digest()
    
    offset = hmac_hash[-1] & 0x0F
    code_int = struct.unpack('>I', hmac_hash[offset:offset+4])[0] & 0x7FFFFFFF
    
    code = ''
    for _ in range(5):
        code += STEAM_CHARS[code_int % len(STEAM_CHARS)]
        code_int //= len(STEAM_CHARS)
    
    return code


def main():
    print("=" * 50)
    print("🔐 ТЕСТ ГЕНЕРАЦИИ STEAM TOTP")
    print("=" * 50)
    
    # Загружаем maFile
    mafile_path = Path("../SDA.1.0.15/maFiles/76561199113719186.maFile")
    
    if not mafile_path.exists():
        # Пробуем альтернативный путь
        mafile_path = Path("C:/Users/buda1337/Documents/автоматизация раст/SDA.1.0.15/maFiles/76561199113719186.maFile")
    
    if not mafile_path.exists():
        print(f"❌ maFile не найден: {mafile_path}")
        return
    
    with open(mafile_path, 'r', encoding='utf-8') as f:
        ma_data = json.load(f)
    
    print(f"\n✅ maFile загружен")
    print(f"   Аккаунт: {ma_data.get('account_name')}")
    print(f"   SteamID: {ma_data.get('Session', {}).get('SteamID')}")
    
    shared_secret = ma_data.get('shared_secret')
    identity_secret = ma_data.get('identity_secret')
    
    if not shared_secret:
        print("❌ shared_secret не найден в maFile")
        return
    
    print(f"   shared_secret: {shared_secret[:10]}...")
    print(f"   identity_secret: {identity_secret[:10]}..." if identity_secret else "   identity_secret: НЕТ")
    
    # Генерируем код
    print("\n🔑 Генерация кода...")
    
    code = generate_steam_code(shared_secret)
    
    print(f"\n   ╔══════════════════╗")
    print(f"   ║  Код: {code}     ║")
    print(f"   ╚══════════════════╝")
    
    # Время до смены кода
    current_time = int(time.time())
    seconds_left = 30 - (current_time % 30)
    print(f"\n   ⏱ Код сменится через {seconds_left} сек")
    
    # Сравнение с SDA
    print("\n" + "=" * 50)
    print("📋 СРАВНИ С SDA:")
    print("=" * 50)
    print(f"   Сгенерированный код: {code}")
    print(f"   Код в SDA должен быть таким же!")
    print("\n   Если коды совпадают — автогенерация работает ✅")
    print("   Если не совпадают — проверь время на компьютере")


if __name__ == "__main__":
    main()
