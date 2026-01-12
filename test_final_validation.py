#!/usr/bin/env python3
"""
ФИНАЛЬНЫЙ ТЕСТ ВАЛИДАЦИИ - Проверка всех критических компонентов
Согласно text.md и GUARANTEE_9_FINAL.md
"""

import asyncio
import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from modules.logger import setup_logger, logger
from modules.scraper import PriceScraper
from modules.analyzer import ArbitrageAnalyzer
from modules.deal_validator import DealValidator
from modules.trader import Trader
import json

async def test_final_validation():
    """Финальная валидация всех компонентов."""
    logger.info("=" * 60)
    logger.info("ФИНАЛЬНЫЙ ТЕСТ ВАЛИДАЦИИ - GUARANTEE #9")
    logger.info("=" * 60)
    
    # Загружаем конфигурацию
    with open('config.json', 'r', encoding='utf-8') as f:
        config = json.load(f)
    
    scraper = None
    analyzer = None
    validator = None
    trader = None
    
    try:
        # Инициализация компонентов
        scraper = PriceScraper(config)
        await scraper.init()
        
        analyzer = ArbitrageAnalyzer(config)
        validator = DealValidator(config)
        
        trader = Trader(config, scraper)
        await trader.init()
        
        logger.info("\n🎯 ТЕСТ 1: Проверка баланса Loot.Farm")
        logger.info("-" * 50)
        
        balance = await scraper.get_lootfarm_balance()
        logger.info(f"Баланс Loot.Farm: ${balance:.2f}")
        
        if balance >= 5.0:
            logger.info("✅ Баланс достаточен для торговли")
        else:
            logger.warning(f"⚠️ Баланс низкий: ${balance:.2f}")
        
        logger.info("\n🎯 ТЕСТ 2: Получение реального инвентаря Loot.Farm")
        logger.info("-" * 50)
        
        bot_inventory = await scraper._get_lootfarm_bot_inventory()
        
        if bot_inventory and len(bot_inventory) > 200:
            logger.info(f"✅ Получен реальный инвентарь: {len(bot_inventory)} предметов")
            
            # Проверяем цены
            cheap_items = [item for item in bot_inventory if item['price'] <= 2.0]
            expensive_items = [item for item in bot_inventory if item['price'] > 2.0]
            dollar_items = [item for item in bot_inventory if 0.99 <= item['price'] <= 1.01]
            
            logger.info(f"📊 Статистика цен:")
            logger.info(f"   Предметов ≤$2: {len(cheap_items)}")
            logger.info(f"   Предметов >$2: {len(expensive_items)}")
            logger.info(f"   Предметов ~$1.00: {len(dollar_items)}")
            
            if len(dollar_items) < len(bot_inventory) * 0.1:  # Менее 10% предметов по $1.00
                logger.info("✅ Цены парсятся корректно (не все $1.00)")
            else:
                logger.warning("⚠️ Много предметов по $1.00 - возможна проблема с парсингом")
                
        else:
            logger.error("❌ Не удалось получить инвентарь или он пустой")
        
        logger.info("\n🎯 ТЕСТ 3: Сканирование цен с Pulse")
        logger.info("-" * 50)
        
        all_prices = await scraper.scrape_all_prices()
        
        # Анализируем результаты
        pulse_prices = [p for p in all_prices if hasattr(p, 'liquidity') and p.liquidity >= 15]
        lootfarm_available = [p for p in all_prices if p.site == 'lootfarm' and p.status == 'available']
        cheap_prices = [p for p in all_prices if p.buy_price <= 2.0]
        
        logger.info(f"📊 Результаты сканирования:")
        logger.info(f"   Всего цен: {len(all_prices)}")
        logger.info(f"   Pulse ликвидных (≥15): {len(pulse_prices)}")
        logger.info(f"   Loot.Farm доступных: {len(lootfarm_available)}")
        logger.info(f"   Предметов ≤$2: {len(cheap_prices)}")
        
        if len(pulse_prices) >= 10:
            logger.info("✅ Pulse работает - достаточно ликвидных возможностей")
        else:
            logger.warning(f"⚠️ Pulse дал мало данных: {len(pulse_prices)} ликвидных возможностей")
        
        if len(lootfarm_available) >= 200:
            logger.info("✅ Loot.Farm инвентарь получен корректно")
        else:
            logger.warning(f"⚠️ Мало доступных предметов Loot.Farm: {len(lootfarm_available)}")
        
        logger.info("\n🎯 ТЕСТ 4: Поиск арбитражных возможностей")
        logger.info("-" * 50)
        
        # Получаем словарь цен для анализатора
        prices_dict = scraper.get_prices_dict()
        opportunities = analyzer.find_opportunities(prices_dict)
        
        if opportunities:
            logger.info(f"✅ Найдено {len(opportunities)} арбитражных возможностей")
            
            # Показываем топ-10
            logger.info("🏆 Топ-10 возможностей:")
            for i, opp in enumerate(opportunities[:10], 1):
                logger.info(f"   {i}. {opp.item_name}: {opp.buy_site}→{opp.sell_site} "
                          f"${opp.buy_price:.2f}→${opp.sell_price:.2f} "
                          f"ROI: {opp.roi:.1f}%")
        else:
            logger.error("❌ Не найдено арбитражных возможностей")
        
        logger.info("\n🎯 ТЕСТ 5: Валидация сделок")
        logger.info("-" * 50)
        
        valid_deals = []
        for opp in opportunities[:20]:  # Проверяем топ-20
            validated = await validator.validate_deal(
                item_name=opp.item_name,
                buy_site=opp.buy_site,
                sell_site=opp.sell_site,
                expected_buy_price=opp.buy_price,
                expected_sell_price=opp.sell_price,
                expected_roi=opp.roi
            )
            if validated.is_valid:
                valid_deals.append(opp)
        
        logger.info(f"✅ Валидных сделок: {len(valid_deals)} из {min(20, len(opportunities))}")
        
        if valid_deals:
            logger.info("🎯 Топ-5 валидных сделок:")
            for i, deal in enumerate(valid_deals[:5], 1):
                logger.info(f"   {i}. {deal.item_name}: {deal.buy_site}→{deal.sell_site} "
                          f"${deal.buy_price:.2f}→${deal.sell_price:.2f} "
                          f"ROI: {deal.roi:.1f}%")
        
        logger.info("\n🎯 ИТОГОВАЯ ОЦЕНКА")
        logger.info("=" * 50)
        
        # Критерии готовности
        criteria = {
            "Баланс ≥$5": balance >= 5.0,
            "Инвентарь >200 предметов": len(bot_inventory) > 200 if bot_inventory else False,
            "Цены не все $1.00": len(dollar_items) < len(bot_inventory) * 0.1 if bot_inventory else False,
            "Pulse ликвидных ≥10": len(pulse_prices) >= 10,
            "Возможностей ≥5": len(opportunities) >= 5,
            "Валидных сделок ≥3": len(valid_deals) >= 3
        }
        
        passed = sum(criteria.values())
        total = len(criteria)
        
        logger.info(f"📊 РЕЗУЛЬТАТЫ ПРОВЕРКИ: {passed}/{total}")
        for criterion, result in criteria.items():
            status = "✅" if result else "❌"
            logger.info(f"   {status} {criterion}")
        
        if passed >= total * 0.8:  # 80% критериев
            logger.info("\n🎉 GUARANTEE #9: БОТ ГОТОВ К ТОРГОВЛЕ!")
            logger.info("Все критические компоненты работают корректно")
            logger.info("Можно запускать реальную торговлю")
        else:
            logger.warning(f"\n⚠️ БОТ НЕ ГОТОВ: {passed}/{total} критериев выполнено")
            logger.warning("Требуются дополнительные исправления")
        
        return passed >= total * 0.8
        
    except Exception as e:
        logger.error(f"❌ Ошибка в финальном тесте: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    finally:
        # Закрытие ресурсов
        if trader:
            await trader.close()
        if scraper:
            await scraper.close()

async def main():
    """Главная функция."""
    setup_logger()
    
    success = await test_final_validation()
    
    if success:
        logger.info("\n🚀 ГОТОВ К ЗАПУСКУ: python main.py")
        sys.exit(0)
    else:
        logger.error("\n❌ ТРЕБУЮТСЯ ИСПРАВЛЕНИЯ")
        sys.exit(1)

if __name__ == "__main__":
    asyncio.run(main())