"""
Тестирование DMarket API.

Запуск:
    python test_dmarket.py
"""

import asyncio
import os
from dotenv import load_dotenv

# Загружаем .env
load_dotenv()

from modules.dmarket_api import DMarketAPI
from modules.logger import setup_logger, logger


async def test_dmarket():
    """Тестирование всех методов DMarket API."""
    
    setup_logger()
    
    print("=" * 60)
    print("ТЕСТИРОВАНИЕ DMARKET API")
    print("=" * 60)
    
    # Проверяем ключи
    public_key = os.getenv('DMARKET_PUBLIC_KEY', '')
    secret_key = os.getenv('DMARKET_SECRET_KEY', '')
    
    print(f"\nPublic Key: {public_key[:20]}..." if public_key else "Public Key: НЕ ЗАДАН!")
    print(f"Secret Key: {secret_key[:20]}..." if secret_key else "Secret Key: НЕ ЗАДАН!")
    
    if not public_key or not secret_key:
        print("\n❌ API ключи не настроены в .env!")
        return
    
    # Создаем клиент
    api = DMarketAPI(public_key, secret_key)
    await api.init()
    
    print(f"\nAPI configured: {api.is_configured()}")
    
    # 1. Тест баланса
    print("\n" + "-" * 40)
    print("1. БАЛАНС")
    print("-" * 40)
    
    balance = await api.get_balance()
    print(f"USD: ${balance.get('usd', 0):.2f}")
    print(f"DMC: {balance.get('dmc', 0):.2f}")
    
    # 2. Тест получения предметов с маркета
    print("\n" + "-" * 40)
    print("2. ПРЕДМЕТЫ НА МАРКЕТЕ (Rust)")
    print("-" * 40)
    
    items = await api.get_market_items(game='rust', limit=10)
    print(f"Получено предметов: {len(items)}")
    
    for i, item in enumerate(items[:5], 1):
        title = item.get('title', 'N/A')
        price = api.parse_item_price(item)
        offer_id = item.get('extra', {}).get('offerId', 'N/A')[:20]
        print(f"  {i}. {title[:40]} - ${price:.2f} (offer: {offer_id}...)")
    
    # 3. Тест инвентаря
    print("\n" + "-" * 40)
    print("3. ИНВЕНТАРЬ НА DMARKET")
    print("-" * 40)
    
    inventory = await api.get_user_inventory(game='rust', limit=10)
    print(f"Предметов в инвентаре: {len(inventory)}")
    
    for i, item in enumerate(inventory[:5], 1):
        title = item.get('Title', 'N/A')
        asset_id = item.get('AssetID', 'N/A')[:20]
        print(f"  {i}. {title[:40]} (asset: {asset_id}...)")
    
    # 4. Тест активных офферов
    print("\n" + "-" * 40)
    print("4. АКТИВНЫЕ ОФФЕРЫ (на продаже)")
    print("-" * 40)
    
    offers = await api.get_user_offers(limit=10)
    print(f"Активных офферов: {len(offers)}")
    
    for i, offer in enumerate(offers[:5], 1):
        title = offer.get('Title', 'N/A')
        price = offer.get('Price', {}).get('Amount', 0) / 100
        print(f"  {i}. {title[:40]} - ${price:.2f}")
    
    # 5. Тест таргетов (ордеров на покупку)
    print("\n" + "-" * 40)
    print("5. АКТИВНЫЕ ТАРГЕТЫ (ордера на покупку)")
    print("-" * 40)
    
    targets = await api.get_user_targets(limit=10)
    print(f"Активных таргетов: {len(targets)}")
    
    for i, target in enumerate(targets[:5], 1):
        title = target.get('Title', 'N/A')
        price = target.get('Price', {}).get('Amount', 0) / 100
        print(f"  {i}. {title[:40]} - ${price:.2f}")
    
    # Закрываем
    await api.close()
    
    print("\n" + "=" * 60)
    print("ТЕСТИРОВАНИЕ ЗАВЕРШЕНО")
    print("=" * 60)
    
    if balance.get('usd', 0) == 0:
        print("\n⚠️  Баланс = $0. Пополните аккаунт для торговли.")
    else:
        print(f"\n✅ Баланс: ${balance.get('usd', 0):.2f} - можно торговать!")


if __name__ == "__main__":
    asyncio.run(test_dmarket())
