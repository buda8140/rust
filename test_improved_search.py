#!/usr/bin/env python3
"""
Тест улучшенного поиска предметов на Loot.Farm.

Проверяет:
1. Fuzzy search функции
2. Поиск с большим количеством альтернатив
3. Реальную торговлю с улучшенным поиском
"""

import asyncio
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules.logger import logger
from modules.trader import Trader
from modules.analyzer import ArbitrageDeal


def test_fuzzy_search():
    """Тест функций нечеткого поиска."""
    logger.info("=== ТЕСТ FUZZY SEARCH ===")
    
    # Создаем экземпляр Trader для тестирования функций
    trader = Trader(None, None, None, None, None)
    
    # Тестовые случаи
    test_cases = [
        # (поисковый запрос, название предмета, ожидаемый результат)
        ("AK-47 | Redline", "AK-47 | Redline", True),  # Точное совпадение
        ("AK-47 | Redline", "AK-47 Redline", True),    # Без |
        ("AK-47 | Redline", "AK47 Redline", True),     # Без -
        ("AK-47", "AK-47 | Redline", True),            # Частичное совпадение
        ("Redline", "AK-47 | Redline", True),          # По второй части
        ("Toothed Knife", "Toothed Knife", True),      # Точное совпадение
        ("Toothed", "Toothed Knife", True),            # Частичное
        ("Personal Lighthouse", "Personal Lighthouse", True),  # Точное
        ("Personal", "Personal Lighthouse", True),     # Частичное
        ("Lighthouse", "Personal Lighthouse", True),   # По второй части
        ("Squadron Python", "Squadron Python", True), # Точное
        ("Squadron", "Squadron Python", True),        # Частичное
        ("Random Item", "Completely Different", False), # Не должно совпадать
    ]
    
    logger.info("Тестируем _fuzzy_match:")
    passed = 0
    total = len(test_cases)
    
    for search_term, item_name, expected in test_cases:
        result = trader._fuzzy_match(search_term, item_name)
        status = "✅" if result == expected else "❌"
        logger.info(f"  {status} '{search_term}' vs '{item_name}' -> {result} (ожидалось {expected})")
        if result == expected:
            passed += 1
    
    logger.info(f"Результат fuzzy_match: {passed}/{total} тестов пройдено")
    
    # Тестируем similarity_score
    logger.info("\nТестируем _similarity_score:")
    similarity_cases = [
        ("AK-47 | Redline", "AK-47 | Redline", 1.0),  # Точное совпадение
        ("AK-47 | Redline", "AK-47 Redline", 0.8),    # Высокое сходство
        ("AK-47", "AK-47 | Redline", 0.8),            # Содержит
        ("Toothed Knife", "Toothed Knife", 1.0),      # Точное
        ("Random", "Completely Different", 0.0),       # Низкое сходство
    ]
    
    for search_term, item_name, min_expected in similarity_cases:
        score = trader._similarity_score(search_term, item_name)
        status = "✅" if score >= min_expected else "❌"
        logger.info(f"  {status} '{search_term}' vs '{item_name}' -> {score:.2f} (мин. {min_expected})")
    
    logger.info("=== ТЕСТ FUZZY SEARCH ЗАВЕРШЕН ===\n")


async def test_improved_trading():
    """Тест улучшенной торговли с большим количеством альтернатив."""
    logger.info("=== ТЕСТ УЛУЧШЕННОЙ ТОРГОВЛИ ===")
    
    try:
        # Импортируем основной бот
        from main import RustArbitrageBot
        
        # Создаем бота
        bot = RustArbitrageBot()
        await bot.init()
        
        logger.info("✅ Бот инициализирован")
        
        # Получаем балансы
        balances = await bot.scraper.get_all_balances()
        logger.info(f"Балансы: {balances}")
        
        total_balance = sum(balances.values())
        if total_balance < 2.50:
            logger.warning(f"⚠️ Низкий баланс: ${total_balance:.2f}")
            return False
        
        # Получаем цены
        logger.info("Получаем цены (это займет время)...")
        prices = await bot.scraper.scrape_all_prices()
        logger.info(f"✅ Получено {len(prices)} цен")
        
        # Анализируем возможности с БОЛЬШИМ лимитом
        logger.info("Анализируем возможности с увеличенным лимитом...")
        
        # Определяем режим торговли
        dmarket_balance = balances.get('dmarket', 0)
        lootfarm_balance = balances.get('lootfarm', 0)
        
        if lootfarm_balance > dmarket_balance:
            buy_site = "lootfarm"
            sell_site = "dmarket"
        else:
            buy_site = "dmarket" 
            sell_site = "lootfarm"
        
        logger.info(f"Режим торговли: {buy_site} -> {sell_site}")
        
        # Получаем МНОГО альтернатив
        opportunities = bot.analyzer.get_top_opportunities(
            prices, 
            balances, 
            limit=50,  # Много альтернатив
            buy_site_filter=buy_site,
            sell_site_filter=sell_site
        )
        
        logger.info(f"✅ Найдено {len(opportunities)} возможностей")
        
        if len(opportunities) < 10:
            logger.warning(f"⚠️ Мало альтернатив: {len(opportunities)} (рекомендуется >10)")
        else:
            logger.info(f"✅ Достаточно альтернатив: {len(opportunities)}")
        
        # Показываем топ-10
        logger.info("Топ-10 возможностей:")
        for i, opp in enumerate(opportunities[:10], 1):
            logger.info(f"  {i}. {opp.item_name}: {opp.buy_site} -> {opp.sell_site} | "
                       f"Buy: ${opp.buy_price:.2f} -> Sell: ${opp.sell_price:.2f} | "
                       f"Profit: ${opp.profit:.2f} ({opp.roi:.1f}%)")
        
        # Тестируем улучшенный поиск на первых 5 предметах
        logger.info("\nТестируем улучшенный поиск предметов...")
        
        found_items = 0
        for i, opp in enumerate(opportunities[:5], 1):
            logger.info(f"\nТест {i}/5: {opp.item_name}")
            
            # Создаем тестовую сделку
            test_deal = ArbitrageDeal(
                item_name=opp.item_name,
                buy_site=opp.buy_site,
                sell_site=opp.sell_site,
                buy_price=opp.buy_price,
                sell_price=opp.sell_price,
                buy_commission=0.05,
                sell_commission=0.05,
                profit=opp.profit,
                roi=opp.roi,
                total_cost=opp.buy_price,
                total_revenue=opp.sell_price
            )
            
            # Пробуем найти предмет (только поиск, без покупки)
            try:
                if opp.buy_site == 'lootfarm':
                    # Тестируем поиск на Loot.Farm
                    result = await bot.trader._test_lootfarm_search(test_deal)
                    if result.get('success'):
                        logger.info(f"  ✅ Предмет найден на Loot.Farm")
                        found_items += 1
                    else:
                        logger.info(f"  ❌ Предмет не найден: {result.get('error', 'Неизвестная ошибка')}")
                else:
                    logger.info(f"  ℹ️ Пропускаем (покупка не на Loot.Farm)")
                    
            except Exception as e:
                logger.error(f"  ❌ Ошибка поиска: {e}")
        
        success_rate = found_items / min(5, len(opportunities)) * 100
        logger.info(f"\n📊 РЕЗУЛЬТАТЫ ПОИСКА:")
        logger.info(f"  Найдено предметов: {found_items}/5")
        logger.info(f"  Успешность поиска: {success_rate:.1f}%")
        
        if success_rate >= 40:
            logger.info("✅ ОТЛИЧНО: Высокая успешность поиска")
        elif success_rate >= 20:
            logger.info("⚠️ НОРМАЛЬНО: Средняя успешность поиска")
        else:
            logger.info("❌ ПЛОХО: Низкая успешность поиска")
        
        return success_rate >= 20
        
    except Exception as e:
        logger.error(f"❌ Ошибка в тесте: {e}")
        return False
    
    finally:
        try:
            await bot.scraper.close()
        except:
            pass


async def main():
    """Главная функция."""
    logger.info("🔍 ТЕСТ УЛУЧШЕННОГО ПОИСКА ПРЕДМЕТОВ")
    logger.info("=" * 50)
    
    # 1. Тест функций fuzzy search
    test_fuzzy_search()
    
    # 2. Тест улучшенной торговли
    success = await test_improved_trading()
    
    logger.info("=" * 50)
    if success:
        logger.info("🎉 ТЕСТ ЗАВЕРШЕН УСПЕШНО!")
        logger.info("Улучшенный поиск работает корректно")
    else:
        logger.error("❌ ТЕСТ НЕ ПРОЙДЕН")
        logger.error("Требуется дополнительная настройка поиска")


if __name__ == "__main__":
    asyncio.run(main())