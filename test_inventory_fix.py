#!/usr/bin/env python3
"""
Быстрый тест исправления парсинга инвентаря Loot.Farm.
Проверяет что JSON API работает и цены парсятся корректно.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from modules.logger import setup_logger, logger
from modules.lootfarm_inventory import get_lootfarm_inventory_json
import aiohttp


async def test_inventory():
    """Тест получения инвентаря."""
    
    setup_logger()
    logger.info("=" * 60)
    logger.info("ТЕСТ: Исправление парсинга инвентаря Loot.Farm")
    logger.info("=" * 60)
    
    async with aiohttp.ClientSession() as session:
        # Получаем инвентарь через JSON API
        inventory = await get_lootfarm_inventory_json(session)
        
        if not inventory:
            logger.error("❌ Не удалось получить инвентарь")
            return False
        
        logger.info(f"✅ Получено {len(inventory)} предметов")
        
        # Статистика
        cheap_items = [i for i in inventory if i['price'] <= 2.0]
        expensive_items = [i for i in inventory if i['price'] > 2.0]
        one_dollar_items = [i for i in inventory if 0.99 <= i['price'] <= 1.01]
        
        logger.info(f"\n📊 Статистика:")
        logger.info(f"  Предметов ≤$2: {len(cheap_items)}")
        logger.info(f"  Предметов >$2: {len(expensive_items)}")
        logger.info(f"  Предметов ~$1.00: {len(one_dollar_items)}")
        
        # Показываем первые 10 дешевых
        logger.info(f"\n🎯 Первые 10 дешевых предметов (≤$2):")
        for i, item in enumerate(cheap_items[:10], 1):
            logger.info(f"  {i}. {item['name']} x{item['count']} = ${item['price']:.2f}")
        
        # Проверка на $1.00
        if len(one_dollar_items) > len(inventory) * 0.5:
            logger.error(f"❌ ПРОБЛЕМА: {len(one_dollar_items)} предметов с ценой ~$1.00")
            logger.error("   Цены парсятся некорректно!")
            return False
        else:
            logger.info(f"\n✅ Цены парсятся корректно!")
            return True


async def main():
    success = await test_inventory()
    
    if success:
        logger.info("\n🎉 ТЕСТ ПРОЙДЕН!")
        logger.info("Инвентарь Loot.Farm получен с реальными ценами")
        return 0
    else:
        logger.error("\n❌ ТЕСТ НЕ ПРОЙДЕН")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
