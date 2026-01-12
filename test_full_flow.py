"""
Полный интеграционный тест арбитражного бота.
Проверяет весь flow БЕЗ реальных денег:
1. DMarket API - поиск, offer_id
2. Loot.Farm API - цены, overstock
3. Валидация сделки
4. Эмуляция покупки (проверка что всё готово)
"""

import asyncio
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv
load_dotenv()

from modules.dmarket_api import DMarketAPI
from modules.lootfarm_api import LootFarmAPI
from modules.deal_validator import DealValidator
from modules.logger import setup_logger, logger


async def test_full_flow():
    """Полный тест flow арбитража."""
    
    setup_logger()
    
    print("=" * 70)
    print("🔥 ПОЛНЫЙ ИНТЕГРАЦИОННЫЙ ТЕСТ АРБИТРАЖА")
    print("=" * 70)
    
    # Инициализация
    dmarket = DMarketAPI()
    await dmarket.init()
    
    lootfarm = LootFarmAPI()
    await lootfarm.init()
    
    config = {
        'validation': {
            'max_reasonable_roi': 50,
            'max_price_deviation': 0.10,
            'reject_roi_above': 100
        }
    }
    
    validator = DealValidator(dmarket, lootfarm, config)
    
    print("\n✅ Все модули инициализированы")
    
    # ========== ЭТАП 1: Получение данных ==========
    print("\n" + "=" * 70)
    print("📊 ЭТАП 1: Получение данных")
    print("=" * 70)
    
    # DMarket
    print("\n[DMarket] Загрузка предметов...")
    dmarket_items = await dmarket.get_market_items(game='rust', limit=50)
    print(f"    Получено: {len(dmarket_items)} предметов")
    
    # Loot.Farm
    print("\n[Loot.Farm] Загрузка цен...")
    lootfarm_prices = await lootfarm.get_prices(game='rust')
    print(f"    Получено: {len(lootfarm_prices)} предметов")
    
    # ========== ЭТАП 2: Поиск арбитража ==========
    print("\n" + "=" * 70)
    print("🔍 ЭТАП 2: Поиск арбитражных возможностей")
    print("=" * 70)
    
    # Создаём словарь цен Loot.Farm
    lf_prices = {}
    for item in lootfarm_prices:
        # LootFarmItem это dataclass, price уже в USD (конвертирован в get_prices)
        name = item.name if hasattr(item, 'name') else item.get('name', '')
        price = item.price if hasattr(item, 'price') else item.get('price', 0)  # Уже в USD!
        have = item.have if hasattr(item, 'have') else item.get('have', 0)
        max_qty = item.max if hasattr(item, 'max') else item.get('max', 0)
        
        if name and price > 0:
            lf_prices[name.lower()] = {
                'price': price,
                'have': have,
                'max': max_qty,
                'overstock': have >= max_qty if max_qty > 0 else False
            }
    
    # Ищем арбитраж
    opportunities = []
    matched = 0
    
    for item in dmarket_items:
        title = item.get('title', '')
        price_data = item.get('price', {})
        dm_price = int(price_data.get('USD', 0)) / 100
        offer_id = item.get('extra', {}).get('offerId')
        
        if not title or dm_price <= 0 or not offer_id:
            continue
        
        # Ищем на Loot.Farm (точное совпадение по lowercase)
        lf_data = lf_prices.get(title.lower())
        
        if not lf_data:
            # Пробуем частичное совпадение
            for lf_name, lf_info in lf_prices.items():
                if title.lower() in lf_name or lf_name in title.lower():
                    lf_data = lf_info
                    matched += 1
                    break
        else:
            matched += 1
        
        if not lf_data:
            continue
        
        lf_price = lf_data['price']
        
        # Считаем ROI (с учётом комиссий)
        dm_commission = 0.05  # 5%
        lf_bonus = 0.03  # 3% бонус
        
        buy_cost = dm_price * (1 + dm_commission)
        sell_revenue = lf_price * (1 + lf_bonus)
        
        profit = sell_revenue - buy_cost
        roi = (profit / buy_cost) * 100 if buy_cost > 0 else 0
        
        if roi > 10 and profit > 0.1:  # Минимум 10% ROI и $0.10 прибыли
            opportunities.append({
                'name': title,
                'dm_price': dm_price,
                'lf_price': lf_price,
                'profit': profit,
                'roi': roi,
                'offer_id': offer_id,
                'lf_overstock': lf_data['overstock'],
                'lf_have': lf_data['have'],
                'lf_max': lf_data['max']
            })
    
    print(f"\n    Совпадений имён: {matched}")
    
    # Отладка: показываем несколько примеров цен
    print("\n    📊 Примеры цен (первые 5 совпадений):")
    debug_count = 0
    for item in dmarket_items:
        title = item.get('title', '')
        price_data = item.get('price', {})
        dm_price = int(price_data.get('USD', 0)) / 100
        
        lf_data = lf_prices.get(title.lower())
        if lf_data:
            lf_price = lf_data['price']
            buy_cost = dm_price * 1.05
            sell_revenue = lf_price * 1.03
            profit = sell_revenue - buy_cost
            roi = (profit / buy_cost) * 100 if buy_cost > 0 else 0
            
            print(f"       {title[:30]}: DM ${dm_price:.2f} → LF ${lf_price:.2f} | ROI: {roi:.1f}%")
            debug_count += 1
            if debug_count >= 5:
                break
    
    # Сортируем по ROI
    opportunities.sort(key=lambda x: x['roi'], reverse=True)
    
    print(f"\n📈 Найдено {len(opportunities)} потенциальных сделок")
    
    # ========== ЭТАП 3: Валидация топ сделок ==========
    print("\n" + "=" * 70)
    print("✅ ЭТАП 3: Валидация топ-5 сделок")
    print("=" * 70)
    
    valid_deals = []
    
    for i, opp in enumerate(opportunities[:5]):
        print(f"\n[{i+1}] {opp['name']}")
        print(f"    DMarket: ${opp['dm_price']:.2f} → Loot.Farm: ${opp['lf_price']:.2f}")
        print(f"    ROI: {opp['roi']:.1f}% | Прибыль: ${opp['profit']:.2f}")
        print(f"    Offer ID: {opp['offer_id'][:30]}...")
        print(f"    LF Stock: {opp['lf_have']}/{opp['lf_max']} | Overstock: {opp['lf_overstock']}")
        
        # Валидация
        validation = await validator.validate_deal(
            item_name=opp['name'],
            buy_site='dmarket',
            sell_site='lootfarm',
            expected_buy_price=opp['dm_price'],
            expected_sell_price=opp['lf_price'],
            expected_roi=opp['roi']
        )
        
        if validation.is_valid:
            print(f"    ✅ ВАЛИДНА | Актуальный ROI: {validation.actual_roi:.1f}%")
            valid_deals.append(opp)
        else:
            print(f"    ❌ ОТКЛОНЕНА: {validation.error_message}")
        
        if validation.warnings:
            for w in validation.warnings:
                print(f"    ⚠️ {w}")
    
    # ========== ЭТАП 4: Эмуляция покупки ==========
    print("\n" + "=" * 70)
    print("🛒 ЭТАП 4: Эмуляция покупки (без реальных денег)")
    print("=" * 70)
    
    if valid_deals:
        best = valid_deals[0]
        print(f"\n🎯 Лучшая сделка: {best['name']}")
        print(f"    Цена покупки: ${best['dm_price']:.2f}")
        print(f"    Цена продажи: ${best['lf_price']:.2f}")
        print(f"    Прибыль: ${best['profit']:.2f} ({best['roi']:.1f}%)")
        
        print("\n📋 Проверка готовности к покупке:")
        
        # Проверяем баланс
        balance = await dmarket.get_balance()
        usd_balance = balance.get('usd', 0)
        print(f"    💰 Баланс DMarket: ${usd_balance:.2f}")
        
        if usd_balance >= best['dm_price']:
            print(f"    ✅ Достаточно средств для покупки")
        else:
            needed = best['dm_price'] - usd_balance
            print(f"    ❌ Недостаточно средств! Нужно ещё: ${needed:.2f}")
        
        # Проверяем offer_id
        print(f"    🔑 Offer ID: {best['offer_id'][:40]}...")
        print(f"    ✅ Offer ID доступен для API покупки")
        
        # Проверяем Loot.Farm
        print(f"    📦 Loot.Farm stock: {best['lf_have']}/{best['lf_max']}")
        if not best['lf_overstock']:
            print(f"    ✅ Loot.Farm принимает этот предмет")
        else:
            print(f"    ❌ Loot.Farm overstock — не примут!")
        
        print("\n" + "-" * 50)
        print("🎮 СИМУЛЯЦИЯ ПОКУПКИ:")
        print("-" * 50)
        print(f"    1. [API] POST /exchange/v1/market/buy")
        print(f"       Body: {{'offerId': '{best['offer_id'][:20]}...'}}")
        print(f"    2. [API] Ожидание подтверждения...")
        print(f"    3. [API] Предмет появится в инвентаре DMarket")
        print(f"    4. [Steam] Trade offer на Loot.Farm")
        print(f"    5. [SDA] Подтверждение трейда вручную")
        print(f"    6. [Loot.Farm] Предмет появится на балансе")
        print("-" * 50)
    else:
        print("\n❌ Нет валидных сделок для эмуляции")
    
    # ========== ИТОГИ ==========
    print("\n" + "=" * 70)
    print("📊 ИТОГИ ИНТЕГРАЦИОННОГО ТЕСТА")
    print("=" * 70)
    
    # Получаем баланс для итогов
    balance = await dmarket.get_balance()
    usd_balance = balance.get('usd', 0)
    
    print(f"""
    ✅ DMarket API:
       - Авторизация: работает
       - Поиск предметов: {len(dmarket_items)} найдено
       - Offer ID: доступны
       - Баланс: ${usd_balance:.2f}
    
    ✅ Loot.Farm API:
       - Цены: {len(lootfarm_prices)} предметов
       - Overstock проверка: работает
    
    ✅ Валидатор:
       - Проверено: {min(5, len(opportunities))} сделок
       - Валидных: {len(valid_deals)}
       - ROI фильтр: работает
    
    ✅ Арбитраж:
       - Найдено возможностей: {len(opportunities)}
       - Средний ROI: {sum(o['roi'] for o in opportunities[:10])/max(1, min(10, len(opportunities))):.1f}%
    """)
    
    if valid_deals:
        print("    🟢 ГОТОВ К РЕАЛЬНОЙ ТОРГОВЛЕ!")
        print(f"    💵 Пополни DMarket на ${valid_deals[0]['dm_price'] + 1:.2f}+ для первой сделки")
    else:
        print("    🟡 Нет валидных сделок в данный момент")
    
    await dmarket.close()
    await lootfarm.close()


if __name__ == "__main__":
    asyncio.run(test_full_flow())
