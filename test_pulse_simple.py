#!/usr/bin/env python3
"""
Простой тест Pulse - проверка основной функциональности.
"""

import asyncio
import sys
from pathlib import Path

# Добавляем путь к модулям
sys.path.insert(0, str(Path(__file__).parent))

from modules.logger import setup_logger, logger
from modules.scraper import PriceScraper
from utils.helpers import load_config


async def simple_pulse_test():
    """Простой тест Pulse."""
    setup_logger()
    logger.info("=== ПРОСТОЙ ТЕСТ PULSE ===")
    
    config = load_config('rust_arbitrage_bot/config.json')
    
    # Инициализируем scraper
    scraper = PriceScraper(config)
    await scraper.init()
    
    try:
        # Тестируем через scraper
        logger.info("1. Тестируем получение цен через scraper...")
        
        prices = await scraper.scrape_all_prices()
        logger.info(f"Получено цен: {len(prices)}")
        
        # Анализируем источники
        pulse_prices = [p for p in prices if 'pulse' in str(p).lower()]
        other_prices = [p for p in prices if 'pulse' not in str(p).lower()]
        
        logger.info(f"Цены от Pulse: {len(pulse_prices)}")
        logger.info(f"Цены от других источников: {len(other_prices)}")
        
        # Показываем примеры
        if prices:
            logger.info("\\nПримеры цен:")
            for i, price in enumerate(prices[:10]):
                logger.info(f"  {i+1}. {price.item_name} на {price.site}: ${price.buy_price:.2f}")
        
        # Получаем словарь цен для анализатора
        logger.info("\\n2. Тестируем анализатор...")
        prices_dict = scraper.get_prices_dict()
        logger.info(f"Предметов в словаре: {len(prices_dict)}")
        
        # Показываем структуру
        if prices_dict:
            sample_item = list(prices_dict.keys())[0]
            sample_sites = list(prices_dict[sample_item].keys())
            logger.info(f"Пример предмета: {sample_item}")
            logger.info(f"Доступные сайты: {sample_sites}")
        
        # Тестируем анализатор
        from modules.analyzer import ArbitrageAnalyzer
        analyzer = ArbitrageAnalyzer(config)
        
        opportunities = analyzer.find_opportunities(prices_dict)
        logger.info(f"\\n3. Найдено арбитражных возможностей: {len(opportunities)}")
        
        if opportunities:
            logger.info("Лучшие возможности:")
            for i, opp in enumerate(opportunities[:5]):
                logger.info(f"  {i+1}. {opp}")
        
        # Тестируем с балансами
        logger.info("\\n4. Тестируем с балансами...")
        balances = await scraper.get_all_balances()
        logger.info(f"Балансы: {balances}")
        
        available_opportunities = analyzer.get_top_opportunities(
            prices_dict, 
            balances, 
            limit=10
        )
        
        logger.info(f"Доступных возможностей: {len(available_opportunities)}")
        
        if available_opportunities:
            logger.info("Доступные возможности:")
            for i, opp in enumerate(available_opportunities[:3]):
                logger.info(f"  {i+1}. {opp}")
        
        # Финальная оценка
        logger.info("\\n=== РЕЗУЛЬТАТ ТЕСТА ===")
        
        if len(prices) >= 10:
            logger.info("✅ ОТЛИЧНО: Много цен получено")
        elif len(prices) >= 5:
            logger.info("⚠️ НОРМАЛЬНО: Достаточно цен")
        else:
            logger.warning("❌ ПЛОХО: Мало цен")
        
        if len(opportunities) >= 5:
            logger.info("✅ ОТЛИЧНО: Много возможностей найдено")
        elif len(opportunities) >= 1:
            logger.info("⚠️ НОРМАЛЬНО: Есть возможности")
        else:
            logger.warning("❌ ПЛОХО: Возможности не найдены")
        
        if len(available_opportunities) >= 1:
            logger.info("✅ ОТЛИЧНО: Есть доступные сделки")
        else:
            logger.warning("❌ ПЛОХО: Нет доступных сделок")
        
        # Проверяем разнообразие
        unique_items = set(p.item_name for p in prices)
        if len(unique_items) >= 10:
            logger.info("✅ ОТЛИЧНО: Много разных предметов")
        elif len(unique_items) >= 5:
            logger.info("⚠️ НОРМАЛЬНО: Достаточно предметов")
        else:
            logger.warning("❌ ПЛОХО: Мало разных предметов")
        
        logger.info("\\n=== ТЕСТ ЗАВЕРШЕН ===")
    
    except Exception as e:
        logger.error(f"❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        await scraper.close()


if __name__ == "__main__":
    asyncio.run(simple_pulse_test())