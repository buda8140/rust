#!/usr/bin/env python3
"""
Тест отладки валидации сделок.

Проверяет:
1. Работу валидатора с кэшем Loot.Farm
2. Поиск предметов в кэше
3. Обработку случаев когда предмет есть в API но нет у бота
"""

import asyncio
import sys
from pathlib import Path

# Добавляем путь к модулям
sys.path.insert(0, str(Path(__file__).parent))

from modules.logger import setup_logger, logger
from modules.deal_validator import DealValidator
from modules.lootfarm_api import LootFarmAPI
from modules.dmarket_api import DMarketAPI
from utils.helpers import load_config


async def test_validation_debug():
    """Тест отладки валидации."""
    setup_logger()
    logger.info("=== ТЕСТ ОТЛАДКИ ВАЛИДАЦИИ ===")
    
    # Загружаем конфиг
    config = load_config('config.json')
    
    # Инициализируем API
    lootfarm_api = LootFarmAPI()
    await lootfarm_api.init()
    
    dmarket_api = DMarketAPI()
    await dmarket_api.init()
    
    # Создаем валидатор
    validator = DealValidator(
        dmarket_api=dmarket_api,
        lootfarm_api=lootfarm_api,
        config=config
    )
    
    # Тестовая сделка (та же что была в логах)
    item_name = "Toothed Knife"
    buy_site = "lootfarm"
    sell_site = "dmarket"
    expected_buy_price = 2.92
    expected_sell_price = 9.50
    expected_roi = 194.4
    
    logger.info(f"Тестируем сделку: {item_name}")
    logger.info(f"Покупка: {buy_site} ${expected_buy_price:.2f}")
    logger.info(f"Продажа: {sell_site} ${expected_sell_price:.2f}")
    logger.info(f"ROI: {expected_roi:.1f}%")
    
    # Проверяем размер кэша до валидации
    cache_size_before = len(lootfarm_api._price_cache)
    logger.info(f"Размер кэша Loot.Farm до валидации: {cache_size_before}")
    
    # Валидируем сделку
    validation = await validator.validate_deal(
        item_name=item_name,
        buy_site=buy_site,
        sell_site=sell_site,
        expected_buy_price=expected_buy_price,
        expected_sell_price=expected_sell_price,
        expected_roi=expected_roi
    )
    
    # Проверяем размер кэша после валидации
    cache_size_after = len(lootfarm_api._price_cache)
    logger.info(f"Размер кэша Loot.Farm после валидации: {cache_size_after}")
    
    # Результат валидации
    logger.info(f"Результат валидации: {validation.result.value}")
    logger.info(f"Валидна: {validation.is_valid}")
    
    if validation.is_valid:
        logger.info(f"✅ Актуальная цена покупки: ${validation.actual_buy_price:.2f}")
        logger.info(f"✅ Актуальная цена продажи: ${validation.actual_sell_price:.2f}")
        logger.info(f"✅ Актуальный ROI: {validation.actual_roi:.1f}%")
    else:
        logger.error(f"❌ Ошибка: {validation.error_message}")
    
    if validation.warnings:
        for warning in validation.warnings:
            logger.warning(f"⚠️ {warning}")
    
    # Проверяем что именно есть в кэше для этого предмета
    logger.info("=== АНАЛИЗ КЭША ===")
    
    # Точное совпадение
    exact_match = lootfarm_api.get_cached_price(item_name)
    if exact_match:
        logger.info(f"✅ Точное совпадение: '{item_name}' = ${exact_match.price:.2f}")
    else:
        logger.warning(f"❌ Точное совпадение не найдено: '{item_name}'")
    
    # Поиск похожих названий
    item_name_lower = item_name.lower()
    similar_items = []
    
    for cached_name, cached_item in lootfarm_api._price_cache.items():
        if 'knife' in cached_name.lower() or 'toothed' in cached_name.lower():
            similar_items.append((cached_name, cached_item.price))
    
    if similar_items:
        logger.info(f"Похожие предметы в кэше ({len(similar_items)}):")
        for name, price in similar_items[:10]:  # Показываем первые 10
            logger.info(f"  '{name}' = ${price:.2f}")
    else:
        logger.warning("Похожие предметы не найдены")
    
    # Показываем первые 20 предметов из кэша
    logger.info("=== ПРИМЕРЫ ИЗ КЭША ===")
    cache_items = list(lootfarm_api._price_cache.items())[:20]
    for name, item in cache_items:
        logger.info(f"  '{name}' = ${item.price:.2f}")
    
    # Закрываем ресурсы
    await lootfarm_api.close()
    await dmarket_api.close()
    
    logger.info("=== ТЕСТ ЗАВЕРШЕН ===")


if __name__ == "__main__":
    asyncio.run(test_validation_debug())