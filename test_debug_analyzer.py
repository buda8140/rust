#!/usr/bin/env python3
"""
ОТЛАДКА АНАЛИЗАТОРА - Проверка почему не находятся возможности
"""

import asyncio
import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from modules.logger import setup_logger, logger
from modules.scraper import PriceScraper
from modules.analyzer import ArbitrageAnalyzer
import json

async def debug_analyzer():
    """Отладка анализатора."""
    logger.info("=" * 60)
    logger.info("ОТЛАДКА АНАЛИЗАТОРА")
    logger.info("=" * 60)
    
    # Загружаем конфигурацию
    with open('config.json', 'r', encoding='utf-8') as f:
        config = json.load(f)
    
    scraper = None
    
    try:
        # Инициализация
        scraper = PriceScraper(config)
        await scraper.init()
        
        logger.info("🔍 Получаем цены...")
        all_prices = await scraper.scrape_all_prices()
        prices_dict = scraper.get_prices_dict()
        
        logger.info(f"📊 Получено цен: {len(all_prices)} (список)")
        logger.info(f"📊 В кэше предметов: {len(prices_dict)} (словарь)")
        
        # Анализируем структуру данных
        logger.info("\n🔍 АНАЛИЗ СТРУКТУРЫ ДАННЫХ:")
        logger.info("-" * 50)
        
        # Показываем первые 5 предметов из кэша
        items_shown = 0
        for item_name, site_prices in prices_dict.items():
            if items_shown >= 5:
                break
            
            logger.info(f"\n📦 Предмет: {item_name}")
            for site, price_obj in site_prices.items():
                logger.info(f"   {site}: buy=${price_obj.buy_price:.2f} sell=${price_obj.sell_price:.2f} status={price_obj.status}")
            
            items_shown += 1
        
        # Ищем предметы с ценами на разных сайтах
        logger.info("\n🔍 ПОИСК ПРЕДМЕТОВ НА НЕСКОЛЬКИХ САЙТАХ:")
        logger.info("-" * 50)
        
        multi_site_items = []
        for item_name, site_prices in prices_dict.items():
            if len(site_prices) >= 2:  # Предмет есть на 2+ сайтах
                multi_site_items.append((item_name, site_prices))
        
        logger.info(f"Предметов на нескольких сайтах: {len(multi_site_items)}")
        
        # Показываем первые 10
        for i, (item_name, site_prices) in enumerate(multi_site_items[:10]):
            logger.info(f"\n{i+1}. {item_name} (на {len(site_prices)} сайтах):")
            
            # Ищем потенциальную прибыль
            sites = list(site_prices.keys())
            best_buy = min(site_prices.values(), key=lambda p: p.buy_price or 999)
            best_sell = max(site_prices.values(), key=lambda p: p.sell_price or 0)
            
            if best_buy.buy_price and best_sell.sell_price and best_buy.buy_price > 0:
                profit = best_sell.sell_price - best_buy.buy_price
                roi = (profit / best_buy.buy_price) * 100
                
                logger.info(f"   Лучшая покупка: {best_buy.site} ${best_buy.buy_price:.2f}")
                logger.info(f"   Лучшая продажа: {best_sell.site} ${best_sell.sell_price:.2f}")
                logger.info(f"   Потенциальная прибыль: ${profit:.2f} (ROI: {roi:.1f}%)")
        
        # Тестируем анализатор
        logger.info("\n🎯 ТЕСТИРУЕМ АНАЛИЗАТОР:")
        logger.info("-" * 50)
        
        analyzer = ArbitrageAnalyzer(config)
        
        # Понижаем минимальный ROI для тестирования
        original_min_roi = analyzer.min_profit_percent
        analyzer.min_profit_percent = 5.0  # Понижаем до 5%
        logger.info(f"Понижаем минимальный ROI с {original_min_roi}% до {analyzer.min_profit_percent}%")
        
        opportunities = analyzer.find_opportunities(prices_dict)
        
        if opportunities:
            logger.info(f"✅ Найдено {len(opportunities)} возможностей с ROI ≥5%")
            
            # Показываем топ-10
            for i, opp in enumerate(opportunities[:10], 1):
                logger.info(f"   {i}. {opp.item_name}: {opp.buy_site}→{opp.sell_site} "
                          f"${opp.buy_price:.2f}→${opp.sell_price:.2f} "
                          f"ROI: {opp.roi:.1f}%")
        else:
            logger.warning("❌ Не найдено возможностей даже с ROI ≥5%")
            
            # Дополнительная диагностика
            logger.info("\n🔍 ДОПОЛНИТЕЛЬНАЯ ДИАГНОСТИКА:")
            
            # Проверяем есть ли вообще предметы с разными ценами
            price_differences = []
            for item_name, site_prices in list(prices_dict.items())[:20]:  # Первые 20
                if len(site_prices) >= 2:
                    prices_list = [(site, p.buy_price or 0, p.sell_price or 0) 
                                  for site, p in site_prices.items() 
                                  if (p.buy_price or 0) > 0 and (p.sell_price or 0) > 0]
                    
                    if len(prices_list) >= 2:
                        min_buy = min(prices_list, key=lambda x: x[1])
                        max_sell = max(prices_list, key=lambda x: x[2])
                        
                        if min_buy[1] > 0 and max_sell[2] > min_buy[1]:
                            diff = max_sell[2] - min_buy[1]
                            roi = (diff / min_buy[1]) * 100
                            price_differences.append((item_name, min_buy, max_sell, roi))
            
            if price_differences:
                logger.info(f"Найдено {len(price_differences)} предметов с разными ценами:")
                for item_name, min_buy, max_sell, roi in price_differences[:5]:
                    logger.info(f"   {item_name}: {min_buy[0]} ${min_buy[1]:.2f} → {max_sell[0]} ${max_sell[2]:.2f} (ROI: {roi:.1f}%)")
            else:
                logger.warning("Не найдено предметов с разными ценами")
        
        return len(opportunities) > 0
        
    except Exception as e:
        logger.error(f"❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    finally:
        if scraper:
            await scraper.close()

async def main():
    """Главная функция."""
    setup_logger()
    await debug_analyzer()

if __name__ == "__main__":
    asyncio.run(main())