#!/usr/bin/env python3
"""
БЫСТРЫЙ ТЕСТ ИСПРАВЛЕНИЙ - Проверка пересечений без Pulse
"""

import asyncio
import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from modules.logger import setup_logger, logger
from modules.scraper import PriceScraper, ItemPrice
from modules.analyzer import ArbitrageAnalyzer
import json

async def test_quick_fix():
    """Быстрый тест исправлений."""
    logger.info("=" * 60)
    logger.info("БЫСТРЫЙ ТЕСТ ИСПРАВЛЕНИЙ")
    logger.info("=" * 60)
    
    # Загружаем конфигурацию
    with open('config.json', 'r', encoding='utf-8') as f:
        config = json.load(f)
    
    try:
        # Создаем тестовые данные с пересечениями
        logger.info("🔧 СОЗДАЕМ ТЕСТОВЫЕ ДАННЫЕ С ПЕРЕСЕЧЕНИЯМИ:")
        logger.info("-" * 50)
        
        # Имитируем кэш цен с пересечениями
        test_cache = {}
        
        # Предметы из реального инвентаря Loot.Farm (создаем выгодные сделки lootfarm→dmarket)
        rust_items = [
            {'name': 'Black', 'lf_price': 0.18, 'steam_price': 0.15, 'dmarket_price': 0.35},
            {'name': 'Hunting Jacket', 'lf_price': 0.18, 'steam_price': 0.15, 'dmarket_price': 0.40},
            {'name': 'Blue Bandana', 'lf_price': 0.21, 'steam_price': 0.18, 'dmarket_price': 0.45},
            {'name': 'Wood', 'lf_price': 0.25, 'steam_price': 0.21, 'dmarket_price': 0.50},
            {'name': 'Green Bandana', 'lf_price': 0.27, 'steam_price': 0.23, 'dmarket_price': 0.55}
        ]
        
        for item in rust_items:
            test_cache[item['name']] = {
                'lootfarm': ItemPrice(
                    item_name=item['name'],
                    site='lootfarm',
                    buy_price=item['lf_price'],
                    sell_price=item['lf_price'] * 1.03,
                    status='available',  # КРИТИЧЕСКИ ВАЖНО: доступен у бота
                    liquidity=25
                ),
                'steam': ItemPrice(
                    item_name=item['name'],
                    site='steam',
                    buy_price=item['steam_price'],
                    sell_price=item['steam_price'] * 0.95,
                    status='normal',
                    liquidity=30
                ),
                'dmarket': ItemPrice(
                    item_name=item['name'],
                    site='dmarket',
                    buy_price=item['dmarket_price'] * 1.05,
                    sell_price=item['dmarket_price'],
                    status='normal',
                    liquidity=20
                )
            }
        
        logger.info(f"✅ Создано {len(test_cache)} предметов с пересечениями")
        
        # Показываем структуру данных
        logger.info("\n🔍 СТРУКТУРА ТЕСТОВЫХ ДАННЫХ:")
        logger.info("-" * 50)
        
        for item_name, site_prices in test_cache.items():
            logger.info(f"\n📦 {item_name}:")
            for site, price_obj in site_prices.items():
                logger.info(f"   {site}: buy=${price_obj.buy_price:.2f} sell=${price_obj.sell_price:.2f} status={price_obj.status}")
        
        # Тестируем анализатор
        logger.info("\n🎯 ТЕСТИРУЕМ АНАЛИЗАТОР:")
        logger.info("-" * 50)
        
        analyzer = ArbitrageAnalyzer(config)
        
        # Понижаем ROI и минимальную сумму для тестирования
        analyzer.min_profit_percent = 5.0
        analyzer.min_deal_amount = 0.1  # Понижаем с $2.50 до $0.10
        logger.info(f"Минимальный ROI: {analyzer.min_profit_percent}%")
        logger.info(f"Минимальная сумма сделки: ${analyzer.min_deal_amount:.2f}")
        
        opportunities = analyzer.find_opportunities(test_cache)
        
        if opportunities:
            logger.info(f"🎉 НАЙДЕНО {len(opportunities)} ВОЗМОЖНОСТЕЙ!")
            
            # Показываем все найденные возможности
            for i, opp in enumerate(opportunities, 1):
                available_mark = "🎯" if opp.buy_site == 'lootfarm' else "📋"
                logger.info(f"   {available_mark} {i}. {opp.item_name}: {opp.buy_site}→{opp.sell_site} "
                          f"${opp.buy_price:.2f}→${opp.sell_price:.2f} "
                          f"ROI: {opp.roi:.1f}% Profit: ${opp.profit:.2f}")
            
            # Проверяем доступные в Loot.Farm
            lf_available = [opp for opp in opportunities if opp.buy_site == 'lootfarm']
            logger.info(f"\n🎯 Доступных в Loot.Farm: {len(lf_available)}")
            
            if len(opportunities) >= 5:
                logger.info("✅ ТЕСТ ПРОЙДЕН: Найдено достаточно возможностей!")
                return True
            else:
                logger.warning(f"⚠️ Мало возможностей: {len(opportunities)} < 5")
                return False
        else:
            logger.error("❌ НЕ НАЙДЕНО ВОЗМОЖНОСТЕЙ")
            
            # Дополнительная диагностика
            logger.info("\n🔍 ДОПОЛНИТЕЛЬНАЯ ДИАГНОСТИКА:")
            
            for item_name, site_prices in test_cache.items():
                logger.info(f"\n{item_name}:")
                
                sites = list(site_prices.keys())
                for buy_site in sites:
                    for sell_site in sites:
                        if buy_site != sell_site:
                            buy_price_obj = site_prices[buy_site]
                            sell_price_obj = site_prices[sell_site]
                            
                            buy_price = buy_price_obj.buy_price
                            sell_price = sell_price_obj.sell_price
                            
                            if buy_price and sell_price and buy_price > 0:
                                # Рассчитываем с комиссиями как в анализаторе
                                buy_commission = 0.05  # 5%
                                sell_commission = 0.05  # 5%
                                sell_bonus = 0.03 if sell_site == 'lootfarm' else 0.0
                                
                                total_cost = buy_price * (1 + buy_commission)
                                total_revenue = sell_price * (1 - sell_commission) * (1 + sell_bonus)
                                profit = total_revenue - total_cost
                                roi = (profit / total_cost) * 100 if total_cost > 0 else 0
                                
                                status_mark = "🎯" if buy_site == 'lootfarm' and buy_price_obj.status == 'available' else "📋"
                                
                                logger.info(f"   {status_mark} {buy_site}→{sell_site}: "
                                          f"${buy_price:.2f}→${sell_price:.2f} "
                                          f"cost=${total_cost:.3f} rev=${total_revenue:.3f} "
                                          f"ROI: {roi:.1f}% Profit: ${profit:.3f}")
            
            return False
        
    except Exception as e:
        logger.error(f"❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()
        return False

async def main():
    """Главная функция."""
    setup_logger()
    
    success = await test_quick_fix()
    
    if success:
        logger.info("\n🚀 ИСПРАВЛЕНИЯ РАБОТАЮТ!")
        logger.info("Можно запускать полный тест")
    else:
        logger.error("\n❌ ТРЕБУЮТСЯ ДОПОЛНИТЕЛЬНЫЕ ИСПРАВЛЕНИЯ")

if __name__ == "__main__":
    asyncio.run(main())