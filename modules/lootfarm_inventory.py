"""
Модуль для получения инвентаря Loot.Farm.

ОСНОВНОЙ МЕТОД: JSON API (fullpriceRUST.json) - надежный и быстрый
Цены в JSON хранятся в ЦЕНТАХ!
"""

import asyncio
import aiohttp
from typing import Dict, List, Optional
from .logger import logger


async def get_lootfarm_inventory_json(session: aiohttp.ClientSession) -> List[Dict]:
    """
    Получение инвентаря через JSON API Loot.Farm.
    
    Использует публичный API fullpriceRUST.json для получения цен.
    Цены в JSON хранятся в ЦЕНТАХ!
    
    Returns:
        Список предметов: [{'name': str, 'count': int, 'price': float}, ...]
    """
    try:
        url = "https://loot.farm/fullpriceRUST.json"
        
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
            if resp.status == 200:
                data = await resp.json()
                items = []
                
                # Формат: список объектов [{name, price, have, max, rate}, ...]
                if isinstance(data, list):
                    for item_data in data:
                        try:
                            name = item_data.get('name', '')
                            price_cents = item_data.get('price', 0)
                            have = item_data.get('have', 0)
                            max_items = item_data.get('max', 100)
                            
                            # Пропускаем overstock
                            if have >= max_items:
                                continue
                            
                            # Пропускаем если нет в наличии
                            if have <= 0:
                                continue
                            
                            if price_cents > 0 and name:
                                price_usd = price_cents / 100  # Центы в доллары
                                items.append({
                                    'name': name,
                                    'count': have,
                                    'price': price_usd
                                })
                        except:
                            continue
                
                # Старый формат: словарь {item_name: {price, have, max, ...}}
                elif isinstance(data, dict):
                    for item_name, item_data in data.items():
                        try:
                            if isinstance(item_data, dict):
                                price_cents = item_data.get('price', 0)
                                have = item_data.get('have', 0)
                                max_items = item_data.get('max', 100)
                                
                                # Пропускаем overstock
                                if have >= max_items:
                                    continue
                                
                                # Пропускаем если нет в наличии
                                if have <= 0:
                                    continue
                                
                                if price_cents > 0:
                                    price_usd = price_cents / 100
                                    items.append({
                                        'name': item_name,
                                        'count': have,
                                        'price': price_usd
                                    })
                        except:
                            continue
                
                # Сортируем по цене (дешевые первые - для фильтра ≤$2)
                items.sort(key=lambda x: x['price'])
                
                logger.info(f"Loot.Farm JSON API: получено {len(items)} доступных предметов")
                return items
            else:
                logger.warning(f"Loot.Farm JSON API: статус {resp.status}")
                
    except Exception as e:
        logger.error(f"Loot.Farm JSON API error: {e}")
    
    return []


async def get_lootfarm_inventory_browser(context) -> List[Dict]:
    """
    Резервный метод: получение инвентаря через браузер.
    """
    try:
        page = await context.new_page()
        
        await page.goto('https://loot.farm/', timeout=30000, wait_until='domcontentloaded')
        await asyncio.sleep(5)
        
        # Выбираем игру Rust
        rust_selector = await page.query_selector('#bLoadGame [data-game="252490"]')
        if rust_selector:
            await rust_selector.click()
            await asyncio.sleep(3)
            logger.info("Loot.Farm: выбрана игра Rust")
        
        await asyncio.sleep(5)
        
        # Парсим предметы
        bot_inventory = await page.evaluate('''
            () => {
                const items = [];
                const seen = new Set();
                
                const selectors = [
                    '.botside .itemwrap',
                    '.oitems .itemwrap', 
                    '.oitems .itemblock',
                    '.botside [data-name]'
                ];
                
                selectors.forEach(selector => {
                    document.querySelectorAll(selector).forEach((item) => {
                        try {
                            let name = item.getAttribute('data-name') || 
                                      item.querySelector('[data-name]')?.getAttribute('data-name') || '';
                            name = name.trim();
                            
                            if (!name || seen.has(name)) return;
                            
                            // Количество
                            let count = 1;
                            const countEl = item.querySelector('.count');
                            if (countEl) {
                                const match = countEl.textContent.match(/x?(\\d+)/i);
                                if (match) count = parseInt(match[1]) || 1;
                            }
                            
                            // Цена (data-price в центах)
                            let price = 0;
                            const dataPrice = item.getAttribute('data-price');
                            if (dataPrice) {
                                price = parseFloat(dataPrice) / 100;
                            }
                            
                            if (name && price > 0) {
                                seen.add(name);
                                items.push({ name, count, price });
                            }
                        } catch (e) {}
                    });
                });
                
                items.sort((a, b) => a.price - b.price);
                return items;
            }
        ''')
        
        await page.close()
        
        logger.info(f"Loot.Farm браузер: получено {len(bot_inventory)} предметов")
        return bot_inventory
        
    except Exception as e:
        logger.error(f"Loot.Farm browser error: {e}")
        return []
