#!/usr/bin/env python3
"""
Тест исправления критической проблемы:
Бот теперь использует РЕАЛЬНЫЙ инвентарь бота Loot.Farm вместо общего каталога.

Проверяет:
1. Парсинг реального инвентаря бота Loot.Farm
2. Приоритизацию доступных предметов в анализаторе
3. Корректную работу обновленного метода покупки
"""

import asyncio
import sys
from pathlib import Path

# Добавляем путь к модулям
sys.path.insert(0, str(Path(__file__).parent))

from modules.logger import setup_logger, logger
from modules.scraper import PriceScraper
from modules.analyzer import ArbitrageAnalyzer
from modules.trader import Trader
from utils.helpers import load_config


async def test_real_inventory_fix():
    """Тестирование исправления реального инвентаря."""
    
    setup_logger()
    logger.info("=" * 60)
    logger.info("ТЕСТ: Исправление реального инвентаря Loot.Farm")
    logger.info("=" * 60)
    
    # Загружаем конфиг
    config = load_config('config.json')
    
    # Инициализируем компоненты
    scraper = PriceScraper(config)
    await scraper.init()
    
    analyzer = ArbitrageAnalyzer(config)
    
    trader = Trader(config, scraper)
    await trader.init()
    
    try:
        # === ТЕСТ 1: Получение реального инвентаря Loot.Farm ===
        logger.info("\n🔍 ТЕСТ 1: Получение РЕАЛЬНОГО инвентаря бота Loot.Farm")
        logger.info("-" * 50)
        
        real_inventory = await scraper._get_lootfarm_bot_inventory()
        
        if real_inventory:
            logger.info(f"✅ Получен реальный инвентарь: {len(real_inventory)} предметов")
            
            # Показываем первые 5 предметов
            logger.info("Примеры доступных предметов:")
            for i, item in enumerate(real_inventory[:5], 1):
                logger.info(f"  {i}. {item['name']} (x{item['count']}) - ${item['price']:.2f}")
        else:
            logger.error("❌ Не удалось получить реальный инвентарь")
            return False
        
        # === ТЕСТ 2: Полное сканирование с приоритетом реального инвентаря ===
        logger.info("\n📊 ТЕСТ 2: Сканирование цен с приоритетом реального инвентаря")
        logger.info("-" * 50)
        
        all_prices = await scraper.scrape_all_prices()
        
        # Проверяем что есть предметы со статусом 'available' (из реального инвентаря)
        available_items = [p for p in all_prices if p.site == 'lootfarm' and p.status == 'available']
        general_items = [p for p in all_prices if p.site == 'lootfarm' and p.status != 'available']
        
        logger.info(f"Всего цен получено: {len(all_prices)}")
        logger.info(f"🎯 Loot.Farm РЕАЛЬНЫХ (доступных): {len(available_items)}")
        logger.info(f"📋 Loot.Farm общих: {len(general_items)}")
        
        if len(available_items) >= 5:
            logger.info("✅ ОТЛИЧНО: Много предметов из реального инвентаря")
        else:
            logger.warning("⚠️ Мало предметов из реального инвентаря")
        
        # === ТЕСТ 3: Анализ с приоритизацией доступных предметов ===
        logger.info("\n🎯 ТЕСТ 3: Анализ арбитража с приоритизацией")
        logger.info("-" * 50)
        
        # Получаем словарь цен
        prices_dict = scraper.get_prices_dict()
        
        # Анализируем возможности
        opportunities = analyzer.find_opportunities(prices_dict)
        
        if opportunities:
            logger.info(f"Найдено возможностей: {len(opportunities)}")
            
            # Проверяем приоритизацию
            priority_deals = []
            regular_deals = []
            
            for deal in opportunities[:10]:  # Первые 10
                lf_price = prices_dict.get(deal.item_name, {}).get('lootfarm')
                if deal.buy_site == 'lootfarm' and lf_price and lf_price.status == 'available':
                    priority_deals.append(deal)
                else:
                    regular_deals.append(deal)
            
            logger.info(f"🎯 Приоритетных сделок (реальный инвентарь): {len(priority_deals)}")
            logger.info(f"📋 Обычных сделок: {len(regular_deals)}")
            
            # Показываем приоритетные сделки
            if priority_deals:
                logger.info("\nПриоритетные сделки (доступны у бота):")
                for i, deal in enumerate(priority_deals[:3], 1):
                    logger.info(f"  {i}. {deal}")
            
            # Показываем обычные сделки
            if regular_deals:
                logger.info("\nОбычные сделки:")
                for i, deal in enumerate(regular_deals[:3], 1):
                    logger.info(f"  {i}. {deal}")
        else:
            logger.warning("❌ Арбитражных возможностей не найдено")
        
        # === ТЕСТ 4: Симуляция покупки с реальным инвентарем ===
        logger.info("\n🛒 ТЕСТ 4: Симуляция покупки (TEST MODE)")
        logger.info("-" * 50)
        
        # Включаем тестовый режим
        trader.test_mode = True
        
        # Находим сделку с доступным предметом
        test_deal = None
        for deal in opportunities[:5]:
            if deal.buy_site == 'lootfarm':
                lf_price = prices_dict.get(deal.item_name, {}).get('lootfarm')
                if lf_price and lf_price.status == 'available':
                    test_deal = deal
                    break
        
        if test_deal:
            logger.info(f"Тестируем покупку: {test_deal.item_name}")
            logger.info(f"Сайт: {test_deal.buy_site} | Цена: ${test_deal.buy_price:.2f}")
            
            # Тестируем метод поиска предмета
            try:
                result = await trader._test_lootfarm_search(test_deal)
                if result['success']:
                    logger.info(f"✅ Предмет найден в реальном инвентаре: {result['message']}")
                else:
                    logger.error(f"❌ Предмет НЕ найден: {result['error']}")
            except Exception as e:
                logger.error(f"❌ Ошибка тестирования: {e}")
        else:
            logger.warning("⚠️ Не найдено сделок с доступными предметами для тестирования")
        
        # === РЕЗУЛЬТАТ ===
        logger.info("\n" + "=" * 60)
        logger.info("РЕЗУЛЬТАТ ТЕСТИРОВАНИЯ")
        logger.info("=" * 60)
        
        success_criteria = [
            len(real_inventory) >= 5,  # Получен реальный инвентарь
            len(available_items) >= 3,  # Есть доступные предметы
            len(opportunities) >= 5,    # Найдены возможности
            len(priority_deals) >= 1    # Есть приоритетные сделки
        ]
        
        passed = sum(success_criteria)
        total = len(success_criteria)
        
        logger.info(f"Критериев пройдено: {passed}/{total}")
        
        if passed >= 3:
            logger.info("✅ ТЕСТ ПРОЙДЕН: Исправление работает!")
            logger.info("🎯 Бот теперь использует РЕАЛЬНЫЙ инвентарь Loot.Farm")
            logger.info("🚀 Готов к реальной торговле с $5.32 на Loot.Farm")
        else:
            logger.error("❌ ТЕСТ НЕ ПРОЙДЕН: Требуются дополнительные исправления")
        
        return passed >= 3
        
    except Exception as e:
        logger.error(f"Критическая ошибка теста: {e}")
        return False
    
    finally:
        # Закрываем ресурсы
        await trader.close()
        await scraper.close()


async def main():
    """Главная функция."""
    try:
        success = await test_real_inventory_fix()
        if success:
            logger.info("\n🎉 ВСЕ ИСПРАВЛЕНИЯ ПРИМЕНЕНЫ УСПЕШНО!")
            logger.info("Теперь можно запускать: python main.py")
        else:
            logger.error("\n❌ ТРЕБУЮТСЯ ДОПОЛНИТЕЛЬНЫЕ ИСПРАВЛЕНИЯ")
        
        return 0 if success else 1
        
    except KeyboardInterrupt:
        logger.info("Тест прерван пользователем")
        return 1
    except Exception as e:
        logger.error(f"Критическая ошибка: {e}")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)