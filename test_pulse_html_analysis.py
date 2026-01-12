#!/usr/bin/env python3
"""
Анализ HTML структуры Pulse для улучшения парсинга.
"""

import asyncio
import sys
from pathlib import Path

# Добавляем путь к модулям
sys.path.insert(0, str(Path(__file__).parent))

from modules.logger import setup_logger, logger
from modules.scraper import PriceScraper
from utils.helpers import load_config


async def analyze_pulse_html():
    """Детальный анализ HTML структуры Pulse."""
    setup_logger()
    logger.info("=== АНАЛИЗ HTML СТРУКТУРЫ PULSE ===")
    
    config = load_config('rust_arbitrage_bot/config.json')
    
    # Инициализируем scraper
    scraper = PriceScraper(config)
    await scraper.init()
    
    try:
        page = await scraper.context.new_page()
        
        # Быстрая авторизация
        logger.info("1. Авторизация...")
        await page.goto("https://pulse.tradeon.space/app/login", timeout=30000)
        await asyncio.sleep(3)
        
        email_field = await page.query_selector('input[type="email"]')
        password_field = await page.query_selector('input[type="password"]')
        
        if email_field and password_field:
            await email_field.fill("buda8140@gmail.com")
            await password_field.fill("zx22wk325")
            
            login_btn = await page.query_selector('button:has-text("Войти")')
            if login_btn:
                await login_btn.click()
                await asyncio.sleep(8)
        
        # Переход в приложение
        await page.goto("https://pulse.tradeon.space/app", timeout=30000)
        await asyncio.sleep(10)  # Больше времени для загрузки
        
        logger.info("2. Детальный анализ структуры...")
        
        # Анализируем структуру данных
        analysis = await page.evaluate('''
            () => {
                const result = {
                    totalText: document.body.textContent.length,
                    grids: [],
                    dataElements: [],
                    priceElements: [],
                    itemElements: []
                };
                
                // Анализируем каждый .grid
                const grids = document.querySelectorAll('.grid');
                grids.forEach((grid, index) => {
                    const gridInfo = {
                        index: index,
                        children: grid.children.length,
                        text: grid.textContent.substring(0, 200),
                        classes: grid.className,
                        hasData: false
                    };
                    
                    // Проверяем наличие данных
                    const text = grid.textContent;
                    if (text.includes('$') && text.includes('Rock')) {
                        gridInfo.hasData = true;
                        gridInfo.fullText = text;
                    }
                    
                    result.grids.push(gridInfo);
                });
                
                // Ищем элементы с ценами
                const allElements = document.querySelectorAll('*');
                allElements.forEach(element => {
                    const text = element.textContent;
                    if (text && text.includes('$') && text.length < 100) {
                        // Проверяем, что это не родительский элемент
                        if (element.children.length === 0 || element.children.length === 1) {
                            result.priceElements.push({
                                tag: element.tagName,
                                class: element.className,
                                text: text.trim(),
                                parent: element.parentElement ? element.parentElement.tagName : null
                            });
                        }
                    }
                });
                
                // Ищем элементы с предметами Rust
                const rustItems = ['Rock', 'Polished', 'Obsidian', 'AK-47', 'M4A4'];
                allElements.forEach(element => {
                    const text = element.textContent;
                    if (text && rustItems.some(item => text.includes(item)) && text.length < 200) {
                        result.itemElements.push({
                            tag: element.tagName,
                            class: element.className,
                            text: text.trim(),
                            parent: element.parentElement ? element.parentElement.tagName : null
                        });
                    }
                });
                
                // Ограничиваем количество элементов для вывода
                result.priceElements = result.priceElements.slice(0, 10);
                result.itemElements = result.itemElements.slice(0, 10);
                
                return result;
            }
        ''')
        
        logger.info(f"Общий размер текста: {analysis['totalText']} символов")
        logger.info(f"Найдено .grid элементов: {len(analysis['grids'])}")
        
        # Анализируем .grid элементы
        logger.info("\\n3. Анализ .grid элементов:")
        for grid in analysis['grids'][:10]:  # Первые 10
            logger.info(f"  Grid {grid['index']}: {grid['children']} детей, данные: {grid['hasData']}")
            if grid['hasData']:
                logger.info(f"    Текст: {grid['text']}")
        
        # Анализируем элементы с ценами
        logger.info("\\n4. Элементы с ценами:")
        for price in analysis['priceElements']:
            logger.info(f"  {price['tag']}.{price['class']}: '{price['text']}'")
        
        # Анализируем элементы с предметами
        logger.info("\\n5. Элементы с предметами:")
        for item in analysis['itemElements']:
            logger.info(f"  {item['tag']}.{item['class']}: '{item['text']}'")
        
        # Специальный поиск данных таблицы
        logger.info("\\n6. Поиск данных таблицы...")
        
        table_data = await page.evaluate('''
            () => {
                const items = [];
                
                // Ищем все элементы, содержащие и цены, и предметы
                const allElements = document.querySelectorAll('*');
                
                allElements.forEach(element => {
                    const text = element.textContent;
                    
                    // Ищем элементы с комбинацией: предмет + цены
                    if (text && text.includes('Rock') && text.includes('$')) {
                        // Разбиваем текст на части
                        const parts = text.split(/\\s+/).filter(part => part.length > 0);
                        
                        let itemName = '';
                        let prices = [];
                        let percentages = [];
                        
                        parts.forEach(part => {
                            if (part.includes('$')) {
                                const price = parseFloat(part.replace('$', ''));
                                if (!isNaN(price)) prices.push(price);
                            } else if (part.includes('%')) {
                                const percent = parseFloat(part.replace('%', ''));
                                if (!isNaN(percent)) percentages.push(percent);
                            } else if (part.includes('Rock') || part.includes('Polished') || part.includes('Obsidian')) {
                                itemName += part + ' ';
                            }
                        });
                        
                        if (itemName && prices.length >= 2) {
                            items.push({
                                name: itemName.trim(),
                                prices: prices,
                                percentages: percentages,
                                rawText: text.substring(0, 100)
                            });
                        }
                    }
                });
                
                return items;
            }
        ''')
        
        logger.info(f"Найдено элементов с данными: {len(table_data)}")
        for i, item in enumerate(table_data[:5]):
            logger.info(f"  {i + 1}. {item['name']}: цены {item['prices']}, % {item['percentages']}")
            logger.info(f"      Raw: {item['rawText']}")
        
        # Сохраняем подробный анализ
        logger.info("\\n7. Сохраняем анализ...")
        
        # Сохраняем JSON с анализом
        import json
        with open('pulse_analysis.json', 'w', encoding='utf-8') as f:
            json.dump(analysis, f, ensure_ascii=False, indent=2)
        
        # Сохраняем паттерны данных
        with open('pulse_patterns.json', 'w', encoding='utf-8') as f:
            json.dump(table_data, f, ensure_ascii=False, indent=2)
        
        logger.info("✅ Анализ сохранен в pulse_analysis.json и pulse_patterns.json")
        
        # Финальные рекомендации
        logger.info("\\n8. Рекомендации для улучшения парсинга:")
        
        if len(table_data) > 0:
            logger.info("✅ Данные найдены! Рекомендации:")
            logger.info("  • Использовать поиск по комбинации предмет + цены")
            logger.info("  • Парсить текст по частям (split по пробелам)")
            logger.info("  • Искать паттерны: название + $цена1 + $цена2 + %ROI")
            logger.info("  • Фильтровать элементы по содержанию известных предметов")
        else:
            logger.warning("⚠️ Данные не найдены в ожидаемом формате")
            logger.warning("  • Возможно, нужно больше времени для загрузки")
            logger.warning("  • Или данные загружаются через отдельные AJAX запросы")
        
        await page.close()
    
    except Exception as e:
        logger.error(f"❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        await scraper.close()


if __name__ == "__main__":
    asyncio.run(analyze_pulse_html())