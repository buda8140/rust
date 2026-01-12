#!/usr/bin/env python3
"""
Тест интеграции с Pulse.tradeon.space.

Проверяет:
1. Авторизацию на Pulse
2. Получение арбитражных возможностей
3. Фильтрацию по ликвидности
4. Интеграцию с основным циклом
5. КРИТИЧНО: Находит ли бот МНОГО альтернатив
"""

import asyncio
import sys
from pathlib import Path

# Добавляем путь к модулям
sys.path.insert(0, str(Path(__file__).parent))

from modules.logger import setup_logger, logger
from modules.scraper import PriceScraper
from modules.analyzer import ArbitrageAnalyzer
from modules.pulse_api import PulseAPI
from utils.helpers import load_config


async def test_pulse_integration():
    """Тест интеграции с Pulse."""
    setup_logger()
    logger.info("=== ТЕСТ ИНТЕГРАЦИИ С PULSE.TRADEON.SPACE ===")
    
    # Загружаем конфиг
    config = load_config('config.json')
    
    # Инициализируем scraper
    scraper = PriceScraper(config)
    await scraper.init()
    
    try:
        # 1. Тест авторизации на Pulse
        logger.info("1. Тестируем авторизацию на Pulse...")
        
        pulse_api = PulseAPI(scraper.context)
        login_success = await pulse_api.login("buda8140@gmail.com", "zx22wk325")
        
        if login_success:
            logger.info("✅ Авторизация на Pulse успешна")
        else:
            logger.error("❌ Авторизация на Pulse не удалась")
            logger.info("Продолжаем тест с тестовыми данными...")
        
        # 2. Тест получения возможностей
        logger.info("2. Получаем арбитражные возможности из Pulse...")
        
        pulse_opportunities = await pulse_api.get_arbitrage_opportunities("rust")
        
        logger.info(f"Получено {len(pulse_opportunities)} возможностей из Pulse")
        
        if pulse_opportunities:
            logger.info("Примеры возможностей из Pulse:")
            for i, opp in enumerate(pulse_opportunities[:10], 1):
                logger.info(f"  {i}. {opp.name}: {opp.buy_site} ${opp.buy_price:.2f} → {opp.sell_site} ${opp.sell_price:.2f} (ROI: {opp.roi:.1f}%, ликвидность: {opp.liquidity})")
        
        # 3. Тест фильтрации по ликвидности
        logger.info("3. Фильтруем по ликвидности (>= 15 продаж/неделю)...")
        
        liquid_opportunities = [opp for opp in pulse_opportunities if opp.is_liquid]
        logger.info(f"Ликвидных возможностей: {len(liquid_opportunities)}")
        
        # 4. Тест интеграции с основным циклом
        logger.info("4. Тестируем интеграцию с основным циклом...")
        
        # Получаем цены через обновленный scraper
        all_prices = await scraper.scrape_all_prices()
        logger.info(f"Всего цен получено: {len(all_prices)}")
        
        # Анализируем возможности
        analyzer = ArbitrageAnalyzer(config)
        prices_dict = scraper.get_prices_dict()
        
        logger.info(f"Предметов в кэше: {len(prices_dict)}")
        
        # Тестовые балансы (как у пользователя)
        test_balances = {'dmarket': 0.0, 'lootfarm': 5.32}
        
        # Тестируем режим Loot.Farm → DMarket
        opportunities = analyzer.get_top_opportunities(
            prices_dict,
            test_balances,
            limit=20,  # Увеличиваем лимит
            buy_site_filter="lootfarm",
            sell_site_filter="dmarket"
        )
        
        logger.info(f"Найдено {len(opportunities)} возможностей через анализатор")
        
        if opportunities:
            logger.info("Топ возможности:")
            for i, opp in enumerate(opportunities[:10], 1):
                logger.info(f"  {i}. {opp}")
        
        # 5. Проверка разнообразия предметов (КРИТИЧНО!)
        logger.info("5. Проверяем разнообразие предметов...")
        
        unique_items = set(opp.item_name for opp in opportunities)
        logger.info(f"Уникальных предметов: {len(unique_items)}")
        
        # Показываем все уникальные предметы
        if unique_items:
            logger.info("Найденные предметы:")
            for i, item in enumerate(sorted(unique_items), 1):
                logger.info(f"  {i}. {item}")
        
        # 6. Проверка доступности по балансу
        logger.info("6. Проверяем доступность по балансу...")
        
        affordable_deals = []
        for opp in opportunities:
            if opp.buy_price <= test_balances.get(opp.buy_site, 0):
                affordable_deals.append(opp)
        
        logger.info(f"Доступных по балансу: {len(affordable_deals)}")
        
        if affordable_deals:
            logger.info("Доступные сделки:")
            for i, opp in enumerate(affordable_deals[:5], 1):
                logger.info(f"  {i}. {opp}")
        
        # 7. Итоги
        logger.info("=== ИТОГИ ТЕСТА ===")
        logger.info(f"✅ Pulse авторизация: {'Да' if login_success else 'Нет'}")
        logger.info(f"✅ Pulse возможности: {len(pulse_opportunities)}")
        logger.info(f"✅ Ликвидные возможности: {len(liquid_opportunities)}")
        logger.info(f"✅ Анализатор возможности: {len(opportunities)}")
        logger.info(f"✅ Уникальные предметы: {len(unique_items)}")
        logger.info(f"✅ Доступные по балансу: {len(affordable_deals)}")
        
        # КРИТИЧЕСКАЯ ПРОВЕРКА
        success_criteria = [
            len(opportunities) >= 5,  # Минимум 5 возможностей
            len(unique_items) >= 3,   # Минимум 3 разных предмета
            len(affordable_deals) >= 2  # Минимум 2 доступные сделки
        ]
        
        if all(success_criteria):
            logger.info("🎉 ТЕСТ ПРОЙДЕН: Бот находит МНОГО альтернатив!")
            logger.info("✅ Больше не будет зацикливаться на одном предмете")
        else:
            logger.warning("⚠️ ТЕСТ НЕ ПРОЙДЕН: Недостаточно альтернатив")
            logger.warning("❌ Бот может зациклиться на одном предмете")
            
            # Диагностика проблем
            if len(opportunities) < 5:
                logger.warning(f"  • Мало возможностей: {len(opportunities)} < 5")
            if len(unique_items) < 3:
                logger.warning(f"  • Мало уникальных предметов: {len(unique_items)} < 3")
            if len(affordable_deals) < 2:
                logger.warning(f"  • Мало доступных сделок: {len(affordable_deals)} < 2")
        
        # 8. Рекомендации
        logger.info("=== РЕКОМЕНДАЦИИ ===")
        
        if not login_success:
            logger.info("🔧 Проверьте авторизацию на Pulse.tradeon.space")
            logger.info("   Откройте браузер и авторизуйтесь вручную")
        
        if len(pulse_opportunities) < 5:
            logger.info("🔧 Pulse дает мало данных - проверьте:")
            logger.info("   • Правильность селекторов таблицы")
            logger.info("   • Фильтры по игре Rust")
            logger.info("   • Настройки сайтов DMarket + Loot.Farm")
        
        if len(unique_items) < 3:
            logger.info("🔧 Мало разнообразия предметов - проверьте:")
            logger.info("   • Работу Pulse API")
            logger.info("   • Дополнительные источники (DMarket, Loot.Farm)")
            logger.info("   • Фильтры по ликвидности")
    
    finally:
        await scraper.close()


if __name__ == "__main__":
    asyncio.run(test_pulse_integration())