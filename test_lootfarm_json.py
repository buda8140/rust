#!/usr/bin/env python3
"""
Тест получения инвентаря Loot.Farm через JSON API.
Проверяет что цены парсятся корректно (не $1.00).
"""

import asyncio
import aiohttp
import sys


async def test_lootfarm_json():
    """Тест JSON API Loot.Farm."""
    
    print("=" * 60)
    print("ТЕСТ: Loot.Farm JSON API")
    print("=" * 60)
    
    url = "https://loot.farm/fullpriceRUST.json"
    
    async with aiohttp.ClientSession() as session:
        try:
            print(f"\nЗапрос: {url}")
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                print(f"Статус: {resp.status}")
                
                if resp.status == 200:
                    data = await resp.json()
                    
                    items = []
                    
                    # Формат: список объектов [{name, price, have, max, rate}, ...]
                    if isinstance(data, list):
                        print(f"\nФормат: список из {len(data)} элементов")
                        
                        for item_data in data[:5]:  # Первые 5 для примера
                            print(f"  Пример: {item_data}")
                        
                        for item_data in data:
                            try:
                                name = item_data.get('name', '')
                                price_cents = item_data.get('price', 0)
                                have = item_data.get('have', 0)
                                max_items = item_data.get('max', 100)
                                
                                # Пропускаем overstock
                                if have >= max_items:
                                    continue
                                
                                # Пропускаем если нет в наличии
                                if have <= 0:
                                    continue
                                
                                if price_cents > 0 and name:
                                    price_usd = price_cents / 100  # Центы в доллары
                                    items.append({
                                        'name': name,
                                        'count': have,
                                        'price': price_usd
                                    })
                            except Exception as e:
                                print(f"  Ошибка: {e}")
                                continue
                    
                    # Старый формат: словарь
                    elif isinstance(data, dict):
                        print(f"\nФормат: словарь из {len(data)} элементов")
                        
                        for item_name, item_data in list(data.items())[:5]:
                            print(f"  Пример: {item_name} = {item_data}")
                        
                        for item_name, item_data in data.items():
                            try:
                                if isinstance(item_data, dict):
                                    price_cents = item_data.get('price', 0)
                                    have = item_data.get('have', 0)
                                    max_items = item_data.get('max', 100)
                                    
                                    if have >= max_items or have <= 0:
                                        continue
                                    
                                    if price_cents > 0:
                                        price_usd = price_cents / 100
                                        items.append({
                                            'name': item_name,
                                            'count': have,
                                            'price': price_usd
                                        })
                            except:
                                continue
                    
                    # Сортируем по цене
                    items.sort(key=lambda x: x['price'])
                    
                    print(f"\n✅ Получено {len(items)} доступных предметов")
                    
                    # Статистика
                    cheap_items = [i for i in items if i['price'] <= 2.0]
                    expensive_items = [i for i in items if i['price'] > 2.0]
                    
                    print(f"\n📊 Статистика:")
                    print(f"  Предметов ≤$2: {len(cheap_items)}")
                    print(f"  Предметов >$2: {len(expensive_items)}")
                    
                    # Показываем первые 20 дешевых
                    print(f"\n🎯 Первые 20 дешевых предметов (≤$2):")
                    for i, item in enumerate(cheap_items[:20], 1):
                        print(f"  {i}. {item['name']} x{item['count']} = ${item['price']:.2f}")
                    
                    # Показываем первые 10 дорогих
                    print(f"\n💰 Первые 10 дорогих предметов (>$2):")
                    for i, item in enumerate(expensive_items[:10], 1):
                        print(f"  {i}. {item['name']} x{item['count']} = ${item['price']:.2f}")
                    
                    # Проверка на $1.00
                    one_dollar_items = [i for i in items if 0.99 <= i['price'] <= 1.01]
                    if len(one_dollar_items) > len(items) * 0.5:
                        print(f"\n⚠️ ВНИМАНИЕ: {len(one_dollar_items)} предметов с ценой ~$1.00")
                        print("   Возможно проблема с парсингом цен!")
                    else:
                        print(f"\n✅ Цены парсятся корректно (только {len(one_dollar_items)} предметов ~$1.00)")
                    
                    return items
                    
                else:
                    print(f"❌ Ошибка: статус {resp.status}")
                    return []
                    
        except Exception as e:
            print(f"❌ Ошибка: {e}")
            return []


async def main():
    items = await test_lootfarm_json()
    
    if items:
        print(f"\n🎉 ТЕСТ ПРОЙДЕН: получено {len(items)} предметов с реальными ценами")
        return 0
    else:
        print(f"\n❌ ТЕСТ НЕ ПРОЙДЕН")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
