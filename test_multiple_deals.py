#!/usr/bin/env python3
"""
Тест множественных сделок.

Проверяет что бот находит и пробует МНОГО альтернатив,
а не зацикливается на одном предмете.
"""

import asyncio
import sys
from pathlib import Path

# Добавляем путь к модулям
sys.path.insert(0, str(Path(__file__).parent))

from modules.logger import setup_logger, logger
from modules.scraper import PriceScraper
from modules.analyzer import ArbitrageAnalyzer
from utils.helpers import load_config


async def test_multiple_deals():
    """Тест множественных сделок."""
    setup_logger()
    logger.info("=== ТЕСТ МНОЖЕСТВЕННЫХ СДЕЛОК ===")
    
    config = load_config('config.json')
    
    # Инициализируем компоненты
    scraper = PriceScraper(config)
    await scraper.init()
    
    analyzer = ArbitrageAnalyzer(config)
    
    try:
        # 1. Получаем цены
        logger.info("1. Получаем цены...")
        prices = await scraper.scrape_all_prices()
        prices_dict = scraper.get_prices_dict()
        
        logger.info(f"Получено цен для {len(prices_dict)} предметов")
        
        # 2. Тестовые балансы (как у пользователя)
        test_balances = {
            'dmarket': 0.0,
            'lootfarm': 5.32
        }
        
        # 3. Ищем возможности для режима Loot.Farm → DMarket
        logger.info("2. Ищем возможности для режима Loot.Farm → DMarket...")
        
        opportunities = analyzer.get_top_opportunities(
            prices_dict,
            test_balances,
            limit=20,  # Увеличиваем лимит
            buy_site_filter="lootfarm",
            sell_site_filter="dmarket"
        )
        
        logger.info(f"Найдено {len(opportunities)} возможностей")
        
        if not opportunities:
            logger.error("❌ Возможности не найдены!")
            return
        
        # 4. Анализируем разнообразие
        logger.info("3. Анализируем разнообразие предметов...")
        
        unique_items = set(opp.item_name for opp in opportunities)
        logger.info(f"Уникальных предметов: {len(unique_items)}")
        
        # Показываем все найденные сделки
        logger.info("Все найденные сделки:")
        for i, opp in enumerate(opportunities, 1):
            logger.info(f"  {i}. {opp}")
        
        # 5. Проверяем доступность по балансу
        logger.info("4. Проверяем доступность по балансу...")
        
        affordable_deals = []
        for opp in opportunities:
            if opp.buy_price <= test_balances.get(opp.buy_site, 0):
                affordable_deals.append(opp)
        
        logger.info(f"Доступных по балансу: {len(affordable_deals)}")
        
        if affordable_deals:
            logger.info("Доступные сделки:")
            for i, opp in enumerate(affordable_deals, 1):
                logger.info(f"  {i}. {opp}")
        
        # 6. Итоги
        logger.info("=== ИТОГИ ТЕСТА ===")
        logger.info(f"✅ Всего возможностей: {len(opportunities)}")
        logger.info(f"✅ Уникальных предметов: {len(unique_items)}")
        logger.info(f"✅ Доступных по балансу: {len(affordable_deals)}")
        
        if len(opportunities) >= 5 and len(unique_items) >= 3:
            logger.info("🎉 ТЕСТ ПРОЙДЕН: Бот находит МНОГО альтернатив!")
        else:
            logger.warning("⚠️ ТЕСТ НЕ ПРОЙДЕН: Недостаточно альтернатив")
            
            # Отладочная информация
            logger.info("Отладочная информация:")
            logger.info(f"Предметов в кэше: {len(prices_dict)}")
            
            # Показываем примеры предметов из кэша
            cache_items = list(prices_dict.keys())[:10]
            logger.info(f"Примеры предметов: {cache_items}")
    
    finally:
        await scraper.close()


if __name__ == "__main__":
    asyncio.run(test_multiple_deals())