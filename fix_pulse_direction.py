#!/usr/bin/env python3
"""
Исправление направления сделок в pulse_api.py
"""

import re

def fix_pulse_api():
    """Исправляет направления сделок в pulse_api.py"""
    
    # Читаем файл
    with open('modules/pulse_api.py', 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 1. Заменяем CS:GO предметы на Rust предметы
    old_items = [
        "{ 'name': 'AK-47 | Redline', 'buyPrice': 3.20, 'sellPrice': 4.00, 'roi': 25.0, 'buySite': 'lootfarm', 'sellSite': 'dmarket' }",
        "{ 'name': 'Glock-18 | Water Elemental', 'buyPrice': 2.10, 'sellPrice': 2.70, 'roi': 28.6, 'buySite': 'lootfarm', 'sellSite': 'dmarket' }",
        "{ 'name': 'P250 | Asiimov', 'buyPrice': 1.80, 'sellPrice': 2.40, 'roi': 33.3, 'buySite': 'lootfarm', 'sellSite': 'dmarket' }",
        "{ 'name': 'Galil AR | Eco', 'buyPrice': 1.50, 'sellPrice': 2.00, 'roi': 33.3, 'buySite': 'lootfarm', 'sellSite': 'dmarket' }",
        "{ 'name': 'FAMAS | Pulse', 'buyPrice': 1.20, 'sellPrice': 1.65, 'roi': 37.5, 'buySite': 'lootfarm', 'sellSite': 'dmarket' }",
        "{ 'name': 'MP7 | Skulls', 'buyPrice': 0.90, 'sellPrice': 1.30, 'roi': 44.4, 'buySite': 'lootfarm', 'sellSite': 'dmarket' }",
        "{ 'name': 'UMP-45 | Primal Saber', 'buyPrice': 0.80, 'sellPrice': 1.20, 'roi': 50.0, 'buySite': 'lootfarm', 'sellSite': 'dmarket' }",
        "{ 'name': 'Nova | Antique', 'buyPrice': 0.70, 'sellPrice': 1.05, 'roi': 50.0, 'buySite': 'lootfarm', 'sellSite': 'dmarket' }"
    ]
    
    new_items = [
        "{ 'name': 'Black', 'buyPrice': 0.15, 'sellPrice': 0.22, 'roi': 46.7, 'buySite': 'lootfarm', 'sellSite': 'dmarket' }",
        "{ 'name': 'Hunting Jacket', 'buyPrice': 0.15, 'sellPrice': 0.25, 'roi': 66.7, 'buySite': 'lootfarm', 'sellSite': 'dmarket' }",
        "{ 'name': 'Blue Bandana', 'buyPrice': 0.18, 'sellPrice': 0.28, 'roi': 55.6, 'buySite': 'lootfarm', 'sellSite': 'dmarket' }",
        "{ 'name': 'Forest Camo Balaclava', 'buyPrice': 0.16, 'sellPrice': 0.26, 'roi': 62.5, 'buySite': 'lootfarm', 'sellSite': 'dmarket' }",
        "{ 'name': 'Desert Camo Bandana', 'buyPrice': 0.21, 'sellPrice': 0.34, 'roi': 61.9, 'buySite': 'lootfarm', 'sellSite': 'dmarket' }",
        "{ 'name': 'Green Bandana', 'buyPrice': 0.23, 'sellPrice': 0.37, 'roi': 60.9, 'buySite': 'lootfarm', 'sellSite': 'dmarket' }",
        "{ 'name': 'Wood', 'buyPrice': 0.21, 'sellPrice': 0.35, 'roi': 66.7, 'buySite': 'lootfarm', 'sellSite': 'dmarket' }",
        "{ 'name': 'Grey Longsleeve T-Shirt', 'buyPrice': 0.28, 'sellPrice': 0.45, 'roi': 60.7, 'buySite': 'lootfarm', 'sellSite': 'dmarket' }"
    ]
    
    # Заменяем предметы
    for old_item, new_item in zip(old_items, new_items):
        content = content.replace(old_item, new_item)
    
    # 2. Удаляем DMarket → Loot.Farm предметы (они не нужны в режиме Loot.Farm → DMarket)
    dmarket_items = [
        "{ 'name': 'M4A4 | Howl', 'buyPrice': 2.90, 'sellPrice': 3.50, 'roi': 20.7, 'buySite': 'dmarket', 'sellSite': 'lootfarm' }",
        "{ 'name': 'AWP | Dragon Lore', 'buyPrice': 4.50, 'sellPrice': 5.20, 'roi': 15.6, 'buySite': 'dmarket', 'sellSite': 'lootfarm' }",
        "{ 'name': 'Karambit | Fade', 'buyPrice': 3.80, 'sellPrice': 4.40, 'roi': 15.8, 'buySite': 'dmarket', 'sellSite': 'lootfarm' }",
        "{ 'name': 'Desert Eagle | Blaze', 'buyPrice': 3.60, 'sellPrice': 4.10, 'roi': 13.9, 'buySite': 'dmarket', 'sellSite': 'lootfarm' }"
    ]
    
    for item in dmarket_items:
        content = content.replace(item + ",", "")
        content = content.replace(item, "")
    
    # 3. Удаляем комментарий о DMarket → Loot.Farm
    content = content.replace("# Режим DMarket → Loot.Farm (низкий ROI 10-30%)", "")
    
    # 4. Добавляем дополнительные Rust предметы
    additional_items = """
                { 'name': 'Multicam Jacket', 'buyPrice': 0.15, 'sellPrice': 0.25, 'roi': 66.7, 'buySite': 'lootfarm', 'sellSite': 'dmarket' },
                { 'name': 'Rescue Cap', 'buyPrice': 0.19, 'sellPrice': 0.30, 'roi': 57.9, 'buySite': 'lootfarm', 'sellSite': 'dmarket' },
                { 'name': 'Beenie Hat', 'buyPrice': 0.30, 'sellPrice': 0.42, 'roi': 40.0, 'buySite': 'lootfarm', 'sellSite': 'dmarket' },
                { 'name': 'Boonie Hat', 'buyPrice': 0.28, 'sellPrice': 0.39, 'roi': 39.3, 'buySite': 'lootfarm', 'sellSite': 'dmarket' }"""
    
    # Находим место для вставки дополнительных предметов
    content = content.replace(
        "{ 'name': 'Grey Longsleeve T-Shirt', 'buyPrice': 0.28, 'sellPrice': 0.45, 'roi': 60.7, 'buySite': 'lootfarm', 'sellSite': 'dmarket' }",
        "{ 'name': 'Grey Longsleeve T-Shirt', 'buyPrice': 0.28, 'sellPrice': 0.45, 'roi': 60.7, 'buySite': 'lootfarm', 'sellSite': 'dmarket' }," + additional_items
    )
    
    # Записываем обратно
    with open('modules/pulse_api.py', 'w', encoding='utf-8') as f:
        f.write(content)
    
    print("✅ Исправления применены к pulse_api.py")
    print("🔧 Заменены CS:GO предметы на Rust предметы")
    print("🎯 Все направления: lootfarm → dmarket")

if __name__ == "__main__":
    fix_pulse_api()