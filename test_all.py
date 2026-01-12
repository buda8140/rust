"""
Полное тестирование всех компонентов бота.

Запуск:
    python test_all.py
"""

import asyncio
import os
from dotenv import load_dotenv

load_dotenv()

from modules.logger import setup_logger, logger
from modules.dmarket_api import DMarketAPI
from modules.lootfarm_api import LootFarmAPI


async def test_all():
    """Тестирование всех API."""
    
    setup_logger()
    
    print("=" * 70)
    print("ПОЛНОЕ ТЕСТИРОВАНИЕ RUST ARBITRAGE BOT")
    print("=" * 70)
    
    results = {
        'dmarket': False,
        'lootfarm': False,
        'arbitrage': False
    }
    
    # ==================== DMARKET ====================
    print("\n" + "=" * 70)
    print("1. DMARKET API")
    print("=" * 70)
    
    dmarket = DMarketAPI()
    await dmarket.init()
    
    if dmarket.is_configured():
        print("✅ API ключи настроены")
        
        balance = await dmarket.get_balance()
        print(f"💰 Баланс: ${balance.get('usd', 0):.2f}")
        
        # Получаем больше предметов для лучшего сравнения
        items = await dmarket.get_market_items(game='rust', limit=100)
        print(f"📦 Предметов на маркете: {len(items)}")
        
        if items:
            results['dmarket'] = True
            print("\nТоп-5 предметов:")
            for i, item in enumerate(items[:5], 1):
                price = dmarket.parse_item_price(item)
                print(f"  {i}. {item.get('title', 'N/A')[:40]} - ${price:.2f}")
    else:
        print("❌ API ключи не настроены!")
    
    # ==================== LOOT.FARM ====================
    print("\n" + "=" * 70)
    print("2. LOOT.FARM API")
    print("=" * 70)
    
    lootfarm = LootFarmAPI()
    await lootfarm.init()
    
    lf_items = await lootfarm.get_prices(game='rust')
    print(f"📦 Предметов с ценами: {len(lf_items)}")
    
    if lf_items:
        results['lootfarm'] = True
        
        # Статистика
        normal = sum(1 for i in lf_items if i.status == 'normal')
        overstock = sum(1 for i in lf_items if i.status == 'overstock')
        
        print(f"  ✅ Доступно: {normal}")
        print(f"  ⚠️ Overstock: {overstock}")
        
        print("\nТоп-5 предметов:")
        for i, item in enumerate(sorted(lf_items, key=lambda x: x.price, reverse=True)[:5], 1):
            status = "🔴" if item.is_overstock else "🟢"
            print(f"  {i}. {status} {item.name[:40]} - ${item.price:.2f} ({item.have}/{item.max})")
    
    # ==================== АРБИТРАЖ ====================
    print("\n" + "=" * 70)
    print("3. ПОИСК АРБИТРАЖНЫХ ВОЗМОЖНОСТЕЙ")
    print("=" * 70)
    
    if results['dmarket'] and results['lootfarm']:
        # Создаем словарь цен DMarket
        dmarket_prices = {}
        for item in items:
            title = item.get('title', '')
            price = dmarket.parse_item_price(item)
            if title and price > 0:
                dmarket_prices[title] = price
        
        # Ищем арбитраж: покупаем на DMarket, продаем на Loot.Farm
        print("\n📊 DMarket → Loot.Farm:")
        
        opportunities = []
        for lf_item in lf_items:
            if lf_item.is_overstock or not lf_item.tradable:
                continue
            
            dm_price = dmarket_prices.get(lf_item.name)
            if not dm_price:
                continue
            
            # Покупаем на DMarket (+ 5% комиссия)
            buy_cost = dm_price * 1.05
            # Продаем на Loot.Farm (+ 3% бонус)
            sell_revenue = lf_item.price * 1.03
            
            profit = sell_revenue - buy_cost
            roi = (profit / buy_cost) * 100 if buy_cost > 0 else 0
            
            if roi > 5:  # Минимум 5% для отображения
                opportunities.append({
                    'name': lf_item.name,
                    'dm_price': dm_price,
                    'lf_price': lf_item.price,
                    'profit': profit,
                    'roi': roi
                })
        
        opportunities.sort(key=lambda x: x['roi'], reverse=True)
        
        if opportunities:
            results['arbitrage'] = True
            print(f"\n🎯 Найдено {len(opportunities)} возможностей (ROI > 5%):\n")
            
            for i, opp in enumerate(opportunities[:10], 1):
                emoji = "🔥" if opp['roi'] > 15 else "✅" if opp['roi'] > 10 else "📈"
                print(f"  {i}. {emoji} {opp['name'][:35]}")
                print(f"      DMarket: ${opp['dm_price']:.2f} → Loot.Farm: ${opp['lf_price']:.2f}")
                print(f"      Прибыль: ${opp['profit']:.2f} ({opp['roi']:.1f}%)")
                print()
        else:
            print("  ❌ Выгодных сделок не найдено")
        
        # Обратное направление: Loot.Farm → DMarket
        print("\n📊 Loot.Farm → DMarket:")
        
        reverse_opps = []
        for lf_item in lf_items:
            dm_price = dmarket_prices.get(lf_item.name)
            if not dm_price:
                continue
            
            # Покупаем на Loot.Farm
            buy_cost = lf_item.price
            # Продаем на DMarket (- 5% комиссия)
            sell_revenue = dm_price * 0.95
            
            profit = sell_revenue - buy_cost
            roi = (profit / buy_cost) * 100 if buy_cost > 0 else 0
            
            if roi > 5:
                reverse_opps.append({
                    'name': lf_item.name,
                    'lf_price': lf_item.price,
                    'dm_price': dm_price,
                    'profit': profit,
                    'roi': roi
                })
        
        reverse_opps.sort(key=lambda x: x['roi'], reverse=True)
        
        if reverse_opps:
            print(f"\n🎯 Найдено {len(reverse_opps)} возможностей:\n")
            for i, opp in enumerate(reverse_opps[:5], 1):
                print(f"  {i}. {opp['name'][:35]}")
                print(f"      Loot.Farm: ${opp['lf_price']:.2f} → DMarket: ${opp['dm_price']:.2f}")
                print(f"      Прибыль: ${opp['profit']:.2f} ({opp['roi']:.1f}%)")
        else:
            print("  ❌ Выгодных сделок не найдено")
    
    else:
        print("⚠️ Недостаточно данных для анализа арбитража")
    
    # Закрываем
    await dmarket.close()
    await lootfarm.close()
    
    # ==================== ИТОГИ ====================
    print("\n" + "=" * 70)
    print("ИТОГИ ТЕСТИРОВАНИЯ")
    print("=" * 70)
    
    for name, status in results.items():
        emoji = "✅" if status else "❌"
        print(f"  {emoji} {name.upper()}")
    
    if all(results.values()):
        print("\n🎉 Все компоненты работают! Бот готов к запуску.")
    else:
        print("\n⚠️ Некоторые компоненты требуют настройки.")
    
    print("\n" + "=" * 70)


if __name__ == "__main__":
    asyncio.run(test_all())
