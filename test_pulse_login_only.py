#!/usr/bin/env python3
"""
ТЕСТ ТОЛЬКО ВХОДА В PULSE.TRADEON.SPACE
Проверяем что бот входит в РЕАЛЬНЫЙ аккаунт, а не демо
"""

import asyncio
import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from modules.logger import setup_logger, logger
from modules.scraper import PriceScraper
import json

async def test_pulse_login_only():
    """Тестируем только вход в Pulse"""
    logger.info("🔑 ТЕСТ ВХОДА В PULSE.TRADEON.SPACE")
    logger.info("=" * 50)
    
    # Загружаем конфигурацию
    import os
    config_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'config.json')
    with open(config_path, 'r', encoding='utf-8') as f:
        config = json.load(f)
    
    scraper = None
    
    try:
        # Инициализация
        scraper = PriceScraper(config)
        await scraper.init()
        
        logger.info("🎯 Тестируем вход в Pulse с реальными данными...")
        logger.info("📧 Email: buda8140@gmail.com")
        logger.info("🔐 Password: zx22wk325")
        
        # Получаем Pulse API напрямую
        from modules.pulse_api import get_pulse_api
        pulse_api = await get_pulse_api(scraper.context)
        
        # Пробуем войти
        login_result = await pulse_api.login("buda8140@gmail.com", "zx22wk325")
        
        if login_result:
            logger.info("✅ ВХОД В PULSE УСПЕШЕН!")
            
            # Проверяем что мы в реальном аккаунте
            logger.info("🔍 Проверяем статус аккаунта...")
            
            try:
                # Пробуем получить данные
                opportunities = await pulse_api.get_arbitrage_opportunities()
                
                if opportunities:
                    logger.info(f"📊 Получено {len(opportunities)} возможностей")
                    logger.info("✅ АККАУНТ РАБОТАЕТ!")
                    
                    # Показываем первые 3 возможности
                    for i, opp in enumerate(opportunities[:3], 1):
                        logger.info(f"   {i}. {opp.name}: {opp.buy_site}→{opp.sell_site} ${opp.buy_price:.2f}→${opp.sell_price:.2f}")
                else:
                    logger.warning("⚠️ Возможности не получены - возможно демо режим")
                    
            except Exception as e:
                logger.error(f"❌ Ошибка получения данных: {e}")
        else:
            logger.error("❌ ВХОД В PULSE НЕ УДАЛСЯ!")
            logger.error("🔍 Проверьте скриншоты:")
            logger.error("   - pulse_login_debug.png")
            logger.error("   - pulse_fields_not_found.png") 
            logger.error("   - pulse_button_not_found.png")
            logger.error("   - pulse_after_login.png")
        
        return login_result
        
    except Exception as e:
        logger.error(f"❌ Ошибка в тесте: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    finally:
        if scraper:
            await scraper.close()

async def main():
    """Главная функция"""
    setup_logger()
    
    success = await test_pulse_login_only()
    
    if success:
        logger.info("\n🎉 ТЕСТ ПРОЙДЕН: Pulse вход работает!")
        logger.info("🚀 Можно запускать полный бот")
    else:
        logger.error("\n❌ ТЕСТ НЕ ПРОЙДЕН: Проблемы с входом в Pulse")
        logger.error("🔧 Нужно исправить логику входа")

if __name__ == "__main__":
    asyncio.run(main())