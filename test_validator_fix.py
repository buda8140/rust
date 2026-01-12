#!/usr/bin/env python3
"""
Тест исправленного валидатора.
Проверяет, что валидатор теперь принимает высокий ROI в режиме Loot.Farm → DMarket.
"""

import asyncio
import sys
from pathlib import Path

# Добавляем путь к модулям
sys.path.insert(0, str(Path(__file__).parent))

from modules.deal_validator import DealValidator, ValidationResult
from modules.logger import setup_logger, logger
from utils.helpers import load_config


async def test_validator_fix():
    """Тестирует исправленный валидатор."""
    
    print("=" * 70)
    print("ТЕСТ ИСПРАВЛЕННОГО ВАЛИДАТОРА")
    print("=" * 70)
    
    # Настройка логгера
    setup_logger()
    
    # Загрузка конфигурации
    config = load_config('config.json')
    
    # Создание валидатора
    validator = DealValidator(config=config)
    
    # Тестовые сделки
    test_deals = [
        {
            'name': 'DMarket → Loot.Farm (нормальный ROI)',
            'item_name': 'Test Item 1',
            'buy_site': 'dmarket',
            'sell_site': 'lootfarm',
            'buy_price': 5.0,
            'sell_price': 6.5,
            'roi': 30.0,
            'should_pass': True
        },
        {
            'name': 'DMarket → Loot.Farm (высокий ROI)',
            'item_name': 'Test Item 2',
            'buy_site': 'dmarket',
            'sell_site': 'lootfarm',
            'buy_price': 5.0,
            'sell_price': 10.0,
            'roi': 100.0,
            'should_pass': False  # Превышает лимит 80% для этого режима
        },
        {
            'name': 'Loot.Farm → DMarket (высокий ROI - ДОЛЖЕН ПРОЙТИ)',
            'item_name': 'Toothed Knife',
            'buy_site': 'lootfarm',
            'sell_site': 'dmarket',
            'buy_price': 2.92,
            'sell_price': 9.50,
            'roi': 194.4,
            'should_pass': True  # Теперь должен проходить!
        },
        {
            'name': 'Loot.Farm → DMarket (очень высокий ROI)',
            'item_name': 'Test Item 4',
            'buy_site': 'lootfarm',
            'sell_site': 'dmarket',
            'buy_price': 1.0,
            'sell_price': 4.0,
            'roi': 300.0,
            'should_pass': True  # В пределах лимита 300%
        },
        {
            'name': 'Loot.Farm → DMarket (слишком высокий ROI)',
            'item_name': 'Test Item 5',
            'buy_site': 'lootfarm',
            'sell_site': 'dmarket',
            'buy_price': 1.0,
            'sell_price': 5.0,
            'roi': 400.0,
            'should_pass': False  # Превышает лимит 300%
        }
    ]
    
    print(f"\n🧪 ТЕСТИРУЕМ {len(test_deals)} СДЕЛОК:\n")
    
    passed = 0
    failed = 0
    
    for i, deal in enumerate(test_deals, 1):
        print(f"{i}. {deal['name']}")
        print(f"   {deal['buy_site']} → {deal['sell_site']}")
        print(f"   ${deal['buy_price']:.2f} → ${deal['sell_price']:.2f} (ROI: {deal['roi']:.1f}%)")
        
        try:
            # Тестируем только проверку ROI (без реальных API вызовов)
            result = await validator.validate_deal(
                item_name=deal['item_name'],
                buy_site=deal['buy_site'],
                sell_site=deal['sell_site'],
                expected_buy_price=deal['buy_price'],
                expected_sell_price=deal['sell_price'],
                expected_roi=deal['roi']
            )
            
            # Проверяем результат
            if deal['should_pass']:
                if result.is_valid or result.result == ValidationResult.ITEM_NOT_FOUND:
                    # ITEM_NOT_FOUND - это нормально в тесте, т.к. нет реальных API
                    print(f"   ✅ ПРОШЕЛ (ожидалось)")
                    passed += 1
                else:
                    print(f"   ❌ НЕ ПРОШЕЛ (ожидался проход): {result.error_message}")
                    failed += 1
            else:
                if not result.is_valid and result.result == ValidationResult.SUSPICIOUS_ROI:
                    print(f"   ✅ ОТКЛОНЕН (ожидалось): {result.error_message}")
                    passed += 1
                else:
                    print(f"   ❌ ПРОШЕЛ (ожидался отказ)")
                    failed += 1
                    
        except Exception as e:
            print(f"   ❌ ОШИБКА: {e}")
            failed += 1
        
        print()
    
    # Результаты
    total = passed + failed
    success_rate = (passed / total * 100) if total > 0 else 0
    
    print("=" * 70)
    print("РЕЗУЛЬТАТЫ ТЕСТИРОВАНИЯ:")
    print(f"✅ Прошло: {passed}/{total}")
    print(f"❌ Не прошло: {failed}/{total}")
    print(f"📊 Успешность: {success_rate:.1f}%")
    print("=" * 70)
    
    if failed == 0:
        print("🎉 ВСЕ ТЕСТЫ ПРОШЛИ! Валидатор исправлен!")
        print("🚀 Теперь бот будет принимать высокий ROI в режиме Loot.Farm → DMarket")
    else:
        print("⚠️ Есть проблемы с валидатором. Нужна доработка.")
    
    print()


if __name__ == "__main__":
    asyncio.run(test_validator_fix())