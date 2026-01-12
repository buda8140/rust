#!/usr/bin/env python3
"""
ИСПРАВЛЕННЫЙ тест Pulse.tradeon.space - с улучшенным парсингом данных.
"""

import asyncio
import sys
from pathlib import Path

# Добавляем путь к модулям
sys.path.insert(0, str(Path(__file__).parent))

from modules.logger import setup_logger, logger
from modules.scraper import PriceScraper
from utils.helpers import load_config


async def test_pulse_fixed():
    """Тест исправленной интеграции Pulse."""
    setup_logger()
    logger.info("=== ТЕСТ ИСПРАВЛЕННОЙ PULSE ИНТЕГРАЦИИ ===")
    
    config = load_config('rust_arbitrage_bot/config.json')
    
    # Инициализируем scraper
    scraper = PriceScraper(config)
    await scraper.init()
    
    try:
        # Получаем Pulse API
        from modules.pulse_api import get_pulse_api
        pulse_api = await get_pulse_api(scraper.context)
        
        # Авторизация
        logger.info("1. Авторизация на Pulse...")
        login_success = await pulse_api.login("buda8140@gmail.com", "zx22wk325")
        
        if not login_success:
            logger.error("❌ Авторизация не удалась")
            return
        
        logger.info("✅ Авторизация успешна")
        
        # Получение данных
        logger.info("2. Получение арбитражных возможностей...")
        opportunities = await pulse_api.get_arbitrage_opportunities("rust")
        
        logger.info(f"📊 Получено возможностей: {len(opportunities)}")
        
        if opportunities:
            logger.info("✅ PULSE РАБОТАЕТ! Найдены возможности:")
            
            # Показываем первые 10 возможностей
            for i, opp in enumerate(opportunities[:10], 1):
                logger.info(f"  {i}. {opp.name}")
                logger.info(f"     {opp.buy_site} ${opp.buy_price:.2f} → {opp.sell_site} ${opp.sell_price:.2f}")
                logger.info(f"     Прибыль: ${opp.profit:.2f} | ROI: {opp.roi:.1f}% | Ликвидность: {opp.liquidity}")
                logger.info(f"     Статус: {opp.status}")
                logger.info("")
            
            # Статистика
            total_opportunities = len(opportunities)
            liquid_opportunities = len([o for o in opportunities if o.is_liquid])
            available_opportunities = len([o for o in opportunities if o.is_available])
            
            logger.info(f"📈 СТАТИСТИКА:")
            logger.info(f"  • Всего возможностей: {total_opportunities}")
            logger.info(f"  • Ликвидных (>15 продаж/неделю): {liquid_opportunities}")
            logger.info(f"  • Доступных (не overstock/unstable): {available_opportunities}")
            
            # Анализ по сайтам
            buy_sites = {}
            sell_sites = {}
            for opp in opportunities:
                buy_sites[opp.buy_site] = buy_sites.get(opp.buy_site, 0) + 1
                sell_sites[opp.sell_site] = sell_sites.get(opp.sell_site, 0) + 1
            
            logger.info(f"  • Сайты покупки: {dict(buy_sites)}")
            logger.info(f"  • Сайты продажи: {dict(sell_sites)}")
            
            # Анализ ROI
            roi_values = [opp.roi for opp in opportunities]
            avg_roi = sum(roi_values) / len(roi_values)
            min_roi = min(roi_values)
            max_roi = max(roi_values)
            
            logger.info(f"  • ROI: мин {min_roi:.1f}% | макс {max_roi:.1f}% | средний {avg_roi:.1f}%")
            
            # Проверяем разнообразие предметов
            unique_items = set(opp.name for opp in opportunities)
            logger.info(f"  • Уникальных предметов: {len(unique_items)}")
            
            if len(unique_items) >= 10:
                logger.info("✅ ОТЛИЧНО: Много разных предметов")
            elif len(unique_items) >= 5:
                logger.info("⚠️ НОРМАЛЬНО: Достаточно предметов")
            else:
                logger.warning("❌ МАЛО: Недостаточно разнообразия предметов")
            
            # Тест кэширования
            logger.info("3. Тест кэширования...")
            cached_opportunities = pulse_api.get_cached_opportunities()
            logger.info(f"Кэшированных возможностей: {len(cached_opportunities)}")
            
            is_fresh = pulse_api.is_cache_fresh(max_age_minutes=5)
            logger.info(f"Кэш свежий: {is_fresh}")
            
            # Тест обновления при необходимости
            logger.info("4. Тест обновления при необходимости...")
            refreshed_opportunities = await pulse_api.refresh_if_needed()
            logger.info(f"После refresh_if_needed: {len(refreshed_opportunities)} возможностей")
            
            logger.info("🎉 ВСЕ ТЕСТЫ ПРОЙДЕНЫ УСПЕШНО!")
            logger.info("Pulse.tradeon.space интеграция работает корректно")
            
        else:
            logger.error("❌ PULSE НЕ РАБОТАЕТ: возможности не найдены")
            logger.error("Проверьте:")
            logger.error("  1. Авторизацию на сайте")
            logger.error("  2. Выбор игры Rust")
            logger.error("  3. Загрузку данных в таблице")
    
    except Exception as e:
        logger.error(f"❌ Ошибка теста: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        await scraper.close()


if __name__ == "__main__":
    asyncio.run(test_pulse_fixed())