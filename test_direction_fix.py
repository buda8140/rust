#!/usr/bin/env python3
"""
Тест исправления направления сделок - проверяем что Pulse генерирует lootfarm → dmarket
"""

import asyncio
import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from modules.logger import setup_logger, logger
from modules.scraper import PriceScraper
from modules.analyzer import ArbitrageAnalyzer
import json

async def test_direction_fix():
    """Тест исправления направления сделок."""
    logger.info("=" * 60)
    logger.info("ТЕСТ ИСПРАВЛЕНИЯ НАПРАВЛЕНИЯ СДЕЛОК")
    logger.info("=" * 60)
    
    # Загружаем конфигурацию
    with open('config.json', 'r', encoding='utf-8') as f:
        config = json.load(f)
    
    scraper = None
    analyzer = None
    
    try:
        # Инициализация компонентов
        scraper = PriceScraper(config)
        await scraper.init()
        
        analyzer = ArbitrageAnalyzer(config)
        
        logger.info("\n🎯 ТЕСТ: Получение возможностей из Pulse")
        logger.info("-" * 50)
        
        # Получаем возможности из Pulse (без полного сканирования)
        pulse_items = await scraper.pulse_api.get_arbitrage_opportunities('rust')
        
        logger.info(f"Pulse возможностей: {len(pulse_items)}")
        
        if pulse_items:
            logger.info("🔍 Анализ направлений сделок:")
            for i, item in enumerate(pulse_items[:5], 1):
                logger.info(f"   {i}. {item.name}: {item.buy_site} → {item.sell_site} | ${item.buy_price:.2f} → ${item.sell_price:.2f} | ROI: {item.roi:.1f}%")
            
            # Проверяем направления
            lootfarm_to_dmarket = [item for item in pulse_items if item.buy_site == 'lootfarm' and item.sell_site == 'dmarket']
            other_directions = [item for item in pulse_items if not (item.buy_site == 'lootfarm' and item.sell_site == 'dmarket')]
            
            logger.info(f"\n📊 РЕЗУЛЬТАТ:")
            logger.info(f"   Loot.Farm → DMarket: {len(lootfarm_to_dmarket)}")
            logger.info(f"   Другие направления: {len(other_directions)}")
            
            if len(lootfarm_to_dmarket) >= 10:
                logger.info("✅ ИСПРАВЛЕНИЕ РАБОТАЕТ: Pulse генерирует правильные направления!")
            else:
                logger.warning("⚠️ ПРОБЛЕМА: Мало сделок Loot.Farm → DMarket")
        
        logger.info("\n🎯 ТЕСТ: Анализ с фильтрацией")
        logger.info("-" * 50)
        
        # Создаем тестовые балансы
        balances = {
            'lootfarm': 5.32,
            'dmarket': 0.00
        }
        
        # Получаем словарь цен (упрощенный)
        prices_dict = {}
        for item in pulse_items:
            if item.name not in prices_dict:
                prices_dict[item.name] = {}
            
            # Создаем объекты ItemPrice
            from modules.scraper import ItemPrice
            prices_dict[item.name][item.buy_site] = ItemPrice(
                item.name, item.buy_site, item.buy_price, item.sell_price, 
                liquidity=getattr(item, 'liquidity', 50), status='available'
            )
            prices_dict[item.name][item.sell_site] = ItemPrice(
                item.name, item.sell_site, item.sell_price, item.buy_price,
                liquidity=getattr(item, 'liquidity', 50), status='available'
            )
        
        logger.info(f"Создан словарь цен для {len(prices_dict)} предметов")
        
        # Тестируем анализатор с фильтрацией
        opportunities = analyzer.get_top_opportunities(
            prices_dict, 
            balances, 
            limit=20,
            buy_site_filter="lootfarm",
            sell_site_filter="dmarket"
        )
        
        logger.info(f"\n📊 ИТОГОВЫЙ РЕЗУЛЬТАТ:")
        logger.info(f"   Найдено возможностей после фильтрации: {len(opportunities)}")
        
        if len(opportunities) >= 5:
            logger.info("🎉 ИСПРАВЛЕНИЕ УСПЕШНО! Анализатор находит сделки!")
            logger.info("Топ-5 сделок:")
            for i, opp in enumerate(opportunities[:5], 1):
                logger.info(f"   {i}. {opp.item_name}: {opp.buy_site} → {opp.sell_site} | ${opp.buy_price:.2f} → ${opp.sell_price:.2f} | ROI: {opp.roi:.1f}%")
            return True
        else:
            logger.error("❌ ПРОБЛЕМА ОСТАЕТСЯ: Анализатор не находит сделки")
            return False
        
    except Exception as e:
        logger.error(f"❌ Ошибка в тесте: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    finally:
        # Закрытие ресурсов
        if scraper:
            await scraper.close()

async def main():
    """Главная функция."""
    setup_logger()
    
    success = await test_direction_fix()
    
    if success:
        logger.info("\n🚀 ИСПРАВЛЕНИЕ РАБОТАЕТ! Можно запускать main.py")
        sys.exit(0)
    else:
        logger.error("\n❌ ТРЕБУЮТСЯ ДОПОЛНИТЕЛЬНЫЕ ИСПРАВЛЕНИЯ")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())