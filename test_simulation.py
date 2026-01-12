"""
Тест в режиме симуляции — проверка сделок БЕЗ реальных покупок.

Запуск:
    python test_simulation.py

Этот тест:
1. Находит арбитражные возможности
2. Валидирует каждую сделку (проверяет актуальные цены)
3. Показывает какие сделки РЕАЛЬНО выгодны, а какие — ложные
4. НЕ тратит деньги!
"""

import asyncio
from dotenv import load_dotenv

load_dotenv()

from modules.logger import setup_logger, logger
from modules.dmarket_api import DMarketAPI
from modules.lootfarm_api import LootFarmAPI
from modules.deal_validator import DealValidator, SimulationMode
from utils.helpers import load_config


async def run_simulation():
    """Запуск симуляции арбитража."""
    
    setup_logger()
    
    print("=" * 70)
    print("🧪 СИМУЛЯЦИЯ АРБИТРАЖА (без реальных сделок)")
    print("=" * 70)
    
    # Загружаем конфиг
    config = load_config('config.json')
    
    # Инициализация API
    dmarket = DMarketAPI()
    await dmarket.init()
    
    lootfarm = LootFarmAPI()
    await lootfarm.init()
    
    # Валидатор и симулятор
    validator = DealValidator(
        dmarket_api=dmarket,
        lootfarm_api=lootfarm,
        config=config
    )
    simulator = SimulationMode()
    
    print("\n📊 Загрузка данных...")
    
    # Получаем цены
    dm_items = await dmarket.get_market_items(game='rust', limit=100)
    lf_items = await lootfarm.get_prices(game='rust')
    
    print(f"  DMarket: {len(dm_items)} предметов")
    print(f"  Loot.Farm: {len(lf_items)} предметов")
    
    # Создаём словари цен
    dm_prices = {}
    for item in dm_items:
        title = item.get('title', '')
        price = dmarket.parse_item_price(item)
        if title and price > 0:
            dm_prices[title] = price
    
    lf_prices = {item.name: item for item in lf_items}
    
    # ==================== DMarket → Loot.Farm ====================
    print("\n" + "=" * 70)
    print("📈 СИМУЛЯЦИЯ: DMarket → Loot.Farm")
    print("=" * 70)
    
    dm_to_lf_deals = []
    
    for item_name, dm_price in dm_prices.items():
        lf_item = lf_prices.get(item_name)
        if not lf_item:
            continue
        
        # Покупаем на DMarket (+5% комиссия)
        buy_cost = dm_price * 1.05
        # Продаём на Loot.Farm (+3% бонус, но -5% комиссия)
        sell_revenue = lf_item.price * 0.98  # Более консервативная оценка
        
        profit = sell_revenue - buy_cost
        roi = (profit / buy_cost) * 100 if buy_cost > 0 else 0
        
        if roi > 5:  # Минимум 5% для рассмотрения
            dm_to_lf_deals.append({
                'item_name': item_name,
                'buy_site': 'dmarket',
                'sell_site': 'lootfarm',
                'buy_price': dm_price,
                'sell_price': lf_item.price,
                'roi': roi,
                'lf_have': lf_item.have,
                'lf_max': lf_item.max
            })
    
    # Сортируем по ROI
    dm_to_lf_deals.sort(key=lambda x: x['roi'], reverse=True)
    
    print(f"\n🔍 Найдено {len(dm_to_lf_deals)} потенциальных сделок")
    print("\n🧪 Валидация топ-10 сделок...\n")
    
    for deal in dm_to_lf_deals[:10]:
        result = await simulator.simulate_deal(
            item_name=deal['item_name'],
            buy_site=deal['buy_site'],
            sell_site=deal['sell_site'],
            buy_price=deal['buy_price'],
            sell_price=deal['sell_price'],
            roi=deal['roi'],
            validator=validator
        )
        
        status = "✅" if result['is_valid'] else "❌"
        
        print(f"{status} {deal['item_name'][:40]}")
        print(f"   Исходный ROI: {deal['roi']:.1f}%")
        
        if result['is_valid']:
            print(f"   Актуальный ROI: {result['actual_roi']:.1f}%")
            print(f"   Прибыль: ${result.get('simulated_profit', 0):.2f}")
        else:
            print(f"   ❌ Причина: {result['error']}")
        
        if result['warnings']:
            for w in result['warnings']:
                print(f"   ⚠️ {w}")
        print()
        
        # Небольшая пауза чтобы не спамить API
        await asyncio.sleep(0.5)
    
    # ==================== Loot.Farm → DMarket ====================
    print("\n" + "=" * 70)
    print("📈 СИМУЛЯЦИЯ: Loot.Farm → DMarket")
    print("=" * 70)
    
    lf_to_dm_deals = []
    
    for item_name, lf_item in lf_prices.items():
        if lf_item.is_overstock:
            continue
            
        dm_price = dm_prices.get(item_name)
        if not dm_price:
            continue
        
        # Покупаем на Loot.Farm
        buy_cost = lf_item.price
        # Продаём на DMarket (-5% комиссия)
        sell_revenue = dm_price * 0.95
        
        profit = sell_revenue - buy_cost
        roi = (profit / buy_cost) * 100 if buy_cost > 0 else 0
        
        if roi > 5:
            lf_to_dm_deals.append({
                'item_name': item_name,
                'buy_site': 'lootfarm',
                'sell_site': 'dmarket',
                'buy_price': lf_item.price,
                'sell_price': dm_price,
                'roi': roi
            })
    
    lf_to_dm_deals.sort(key=lambda x: x['roi'], reverse=True)
    
    print(f"\n🔍 Найдено {len(lf_to_dm_deals)} потенциальных сделок")
    print("\n🧪 Валидация топ-10 сделок...\n")
    
    for deal in lf_to_dm_deals[:10]:
        result = await simulator.simulate_deal(
            item_name=deal['item_name'],
            buy_site=deal['buy_site'],
            sell_site=deal['sell_site'],
            buy_price=deal['buy_price'],
            sell_price=deal['sell_price'],
            roi=deal['roi'],
            validator=validator
        )
        
        status = "✅" if result['is_valid'] else "❌"
        
        print(f"{status} {deal['item_name'][:40]}")
        print(f"   Исходный ROI: {deal['roi']:.1f}%")
        
        if result['is_valid']:
            print(f"   Актуальный ROI: {result['actual_roi']:.1f}%")
            print(f"   Прибыль: ${result.get('simulated_profit', 0):.2f}")
        else:
            print(f"   ❌ Причина: {result['error']}")
        
        if result['warnings']:
            for w in result['warnings']:
                print(f"   ⚠️ {w}")
        print()
        
        await asyncio.sleep(0.5)
    
    # ==================== ИТОГИ ====================
    print("\n" + "=" * 70)
    print("📊 ИТОГИ СИМУЛЯЦИИ")
    print("=" * 70)
    
    stats = simulator.get_stats()
    print(f"\n📈 Статистика:")
    print(f"   Всего проверено: {stats['total_simulated']}")
    print(f"   ✅ Валидных: {stats['successful']}")
    print(f"   ❌ Отклонено: {stats['failed']}")
    print(f"   📊 Success rate: {stats['success_rate']}")
    print(f"   💰 Потенциальная прибыль: {stats['total_simulated_profit']}")
    print(f"   💵 Средняя прибыль/сделка: {stats['avg_profit_per_trade']}")
    
    failed_reasons = simulator.get_failed_reasons()
    if failed_reasons:
        print(f"\n❌ Причины отклонения:")
        for reason, count in sorted(failed_reasons.items(), key=lambda x: -x[1]):
            print(f"   • {reason}: {count}")
    
    # Закрываем
    await dmarket.close()
    await lootfarm.close()
    
    print("\n" + "=" * 70)
    print("✅ Симуляция завершена!")
    print("=" * 70)
    
    if stats['successful'] > 0:
        print("\n💡 Рекомендация: Есть валидные сделки!")
        print("   Пополни баланс DMarket и запусти бота.")
    else:
        print("\n⚠️ Нет валидных сделок в данный момент.")
        print("   Попробуй позже — рынок постоянно меняется.")


if __name__ == "__main__":
    asyncio.run(run_simulation())
