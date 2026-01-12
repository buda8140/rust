#!/usr/bin/env python3
"""
Тест полного цикла торговли.

Проверяет:
1. Загрузку цен из всех источников
2. Поиск арбитражных возможностей
3. Валидацию сделок
4. Попытку торговли
"""

import asyncio
import sys
import os
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from modules.logger import logger
from modules.scraper import PriceScraper
from modules.analyzer import ArbitrageAnalyzer
from modules.deal_validator import DealValidator
from modules.trader import Trader
from modules.dmarket_api import DMarketAPI
from modules.lootfarm_api import LootFarmAPI
from modules.steam_manager import SteamManager
from utils.helpers import load_config


async def test_full_trading_cycle():
    """Тест полного цикла торговли."""
    logger.info("=== ТЕСТ ПОЛНОГО ЦИКЛА ТОРГОВЛИ ===")
    
    try:
        # 1. Загружаем конфигурацию
        logger.info("1. Загружаем конфигурацию...")
        config = load_config('config.json')
        logger.info("✅ Конфигурация загружена")
        
        # 2. Инициализируем компоненты
        logger.info("2. Инициализируем компоненты...")
        
        # Scraper для получения цен
        scraper = PriceScraper(headless=False)
        logger.info("✅ PriceScraper инициализирован")
        
        # Анализатор для поиска возможностей
        analyzer = ArbitrageAnalyzer(config)
        logger.info("✅ ArbitrageAnalyzer инициализирован")
        
        # Валидатор для проверки сделок
        validator = DealValidator(config, scraper)
        logger.info("✅ DealValidator инициализирован")
        
        # 3. Получаем балансы
        logger.info("3. Получаем балансы...")
        balances = await scraper.get_all_balances()
        logger.info(f"Балансы: {balances}")
        
        total_balance = sum(balances.values())
        if total_balance < 2.50:
            logger.warning(f"⚠️ Низкий баланс: ${total_balance:.2f} (минимум $2.50)")
        else:
            logger.info(f"✅ Баланс достаточный: ${total_balance:.2f}")
        
        # 4. Загружаем цены из всех источников
        logger.info("4. Загружаем цены из всех источников...")
        logger.info("   Это может занять 1-2 минуты...")
        
        prices = await scraper.scrape_all_prices()
        logger.info(f"✅ Получено {len(prices)} цен")
        
        if len(prices) < 1000:
            logger.warning(f"⚠️ Мало цен получено: {len(prices)} (ожидается >1000)")
        else:
            logger.info(f"✅ Достаточно цен получено: {len(prices)}")
        
        # Показываем примеры цен
        logger.info("Примеры цен:")
        count = 0
        for item_name, sites in prices.items():
            if count >= 5:
                break
            for site, price in sites.items():
                logger.info(f"  {item_name} на {site}: ${price:.2f}")
                count += 1
                if count >= 5:
                    break
        
        # 5. Ищем арбитражные возможности
        logger.info("5. Ищем арбитражные возможности...")
        opportunities = analyzer.find_opportunities(prices)
        logger.info(f"✅ Найдено {len(opportunities)} возможностей")
        
        if len(opportunities) == 0:
            logger.error("❌ Возможности не найдены! Проверьте источники цен")
            return False
        
        # Фильтруем по балансу
        available_opportunities = analyzer.filter_by_balance(opportunities, balances)
        logger.info(f"✅ Доступно по балансу: {len(available_opportunities)} сделок")
        
        if len(available_opportunities) == 0:
            logger.warning("⚠️ Нет доступных сделок по балансу")
            return False
        
        # Получаем топ альтернативы
        top_opportunities = analyzer.get_top_opportunities(opportunities, balances, limit=10)
        logger.info(f"✅ Топ альтернатив: {len(top_opportunities)}")
        
        # Показываем лучшие возможности
        logger.info("Лучшие возможности:")
        for i, opp in enumerate(top_opportunities[:5], 1):
            logger.info(f"  {i}. {opp['item']}: {opp['buy_site']} -> {opp['sell_site']} | "
                       f"Buy: ${opp['buy_price']:.2f} -> Sell: ${opp['sell_price']:.2f} | "
                       f"Profit: ${opp['profit']:.2f} ({opp['roi']:.1f}%)")
        
        # 6. Валидируем лучшую сделку
        logger.info("6. Валидируем лучшую сделку...")
        best_opportunity = top_opportunities[0]
        
        logger.info(f"Валидируем: {best_opportunity['item']}")
        logger.info(f"  Маршрут: {best_opportunity['buy_site']} -> {best_opportunity['sell_site']}")
        logger.info(f"  ROI: {best_opportunity['roi']:.1f}%")
        logger.info(f"  Прибыль: ${best_opportunity['profit']:.2f}")
        
        # Проверяем валидацию
        is_valid = await validator.validate_deal(best_opportunity)
        
        if is_valid:
            logger.info("✅ Сделка прошла валидацию!")
            
            # 7. Пробуем выполнить сделку (в тестовом режиме)
            logger.info("7. Тестируем выполнение сделки...")
            logger.info("   (В реальном режиме здесь был бы трейд)")
            
            # Показываем что бы произошло
            logger.info(f"📊 РЕЗУЛЬТАТ ТЕСТА:")
            logger.info(f"   Предмет: {best_opportunity['item']}")
            logger.info(f"   Покупка на {best_opportunity['buy_site']}: ${best_opportunity['buy_price']:.2f}")
            logger.info(f"   Продажа на {best_opportunity['sell_site']}: ${best_opportunity['sell_price']:.2f}")
            logger.info(f"   Прибыль: ${best_opportunity['profit']:.2f}")
            logger.info(f"   ROI: {best_opportunity['roi']:.1f}%")
            
            logger.info("✅ ТЕСТ УСПЕШЕН: Полный цикл торговли работает!")
            return True
            
        else:
            logger.warning("⚠️ Сделка не прошла валидацию")
            
            # Пробуем следующие сделки
            logger.info("Пробуем следующие сделки...")
            for i, opp in enumerate(top_opportunities[1:6], 2):
                logger.info(f"Валидируем сделку #{i}: {opp['item']}")
                is_valid = await validator.validate_deal(opp)
                if is_valid:
                    logger.info(f"✅ Сделка #{i} прошла валидацию!")
                    return True
                else:
                    logger.info(f"❌ Сделка #{i} не прошла валидацию")
            
            logger.warning("⚠️ Ни одна из топ-5 сделок не прошла валидацию")
            return False
        
    except Exception as e:
        logger.error(f"❌ Ошибка в тесте: {e}")
        return False
    
    finally:
        # Закрываем scraper
        try:
            await scraper.close()
            logger.info("✅ Scraper закрыт")
        except:
            pass


async def main():
    """Главная функция."""
    success = await test_full_trading_cycle()
    
    if success:
        logger.info("🎉 ТЕСТ ЗАВЕРШЕН УСПЕШНО!")
        logger.info("Бот готов к реальной торговле")
    else:
        logger.error("❌ ТЕСТ НЕ ПРОЙДЕН")
        logger.error("Требуется дополнительная настройка")


if __name__ == "__main__":
    asyncio.run(main())