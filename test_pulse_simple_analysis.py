#!/usr/bin/env python3
"""
Простой анализ HTML структуры Pulse.tradeon.space.
"""

import asyncio
import sys
from pathlib import Path

# Добавляем путь к модулям
sys.path.insert(0, str(Path(__file__).parent))

from modules.logger import setup_logger, logger
from modules.scraper import PriceScraper
from utils.helpers import load_config


async def simple_pulse_analysis():
    """Простой анализ Pulse."""
    setup_logger()
    logger.info("=== ПРОСТОЙ АНАЛИЗ PULSE ===")
    
    config = load_config('rust_arbitrage_bot/config.json')
    
    # Инициализируем scraper
    scraper = PriceScraper(config)
    await scraper.init()
    
    try:
        page = await scraper.context.new_page()
        
        logger.info("1. Переходим на Pulse...")
        await page.goto("https://pulse.tradeon.space/app/login", timeout=30000)
        await asyncio.sleep(3)
        
        # Авторизация
        logger.info("2. Авторизация...")
        try:
            email_field = await page.query_selector('input[type="email"]')
            password_field = await page.query_selector('input[type="password"]')
            
            if email_field and password_field:
                await email_field.fill("buda8140@gmail.com")
                await password_field.fill("zx22wk325")
                
                login_btn = await page.query_selector('button[type="submit"]')
                if login_btn:
                    await login_btn.click()
                    await asyncio.sleep(5)
                    logger.info("✅ Авторизация выполнена")
        except Exception as e:
            logger.error(f"Ошибка авторизации: {e}")
        
        # Переходим в приложение
        logger.info("3. Переходим в приложение...")
        await page.goto("https://pulse.tradeon.space/app", timeout=30000)
        await asyncio.sleep(8)
        
        # Сохраняем HTML
        logger.info("4. Сохраняем HTML...")
        html_content = await page.content()
        with open('pulse_page.html', 'w', encoding='utf-8') as f:
            f.write(html_content)
        logger.info("✅ HTML сохранен в pulse_page.html")
        
        # Простой анализ
        logger.info("5. Простой анализ структуры...")
        
        # Ищем основные элементы
        grid_elements = await page.query_selector_all('.grid')
        logger.info(f"Найдено .grid элементов: {len(grid_elements)}")
        
        table_elements = await page.query_selector_all('table')
        logger.info(f"Найдено table элементов: {len(table_elements)}")
        
        row_elements = await page.query_selector_all('[class*="row"]')
        logger.info(f"Найдено row элементов: {len(row_elements)}")
        
        # Ищем текст с ценами
        page_text = await page.evaluate('() => document.body.textContent')
        
        # Подсчитываем паттерны
        dollar_count = page_text.count('$')
        ruble_count = page_text.count('₽')
        percent_count = page_text.count('%')
        
        logger.info(f"Найдено символов '$': {dollar_count}")
        logger.info(f"Найдено символов '₽': {ruble_count}")
        logger.info(f"Найдено символов '%': {percent_count}")
        
        # Ищем упоминания предметов
        rust_items = ['AK-47', 'M4A4', 'AWP', 'Glock', 'Carapace', 'Polished', 'Obsidian', 'Elite', 'Rock']
        found_items = []
        for item in rust_items:
            if item in page_text:
                found_items.append(item)
        
        logger.info(f"Найдено Rust предметов: {len(found_items)}")
        if found_items:
            logger.info(f"Предметы: {found_items}")
        
        # Ищем упоминания сайтов
        sites = ['Steam', 'DMarket', 'Loot.Farm', 'LOOT.Farm', 'Tradeit', 'LIS-SKINS']
        found_sites = []
        for site in sites:
            if site in page_text:
                found_sites.append(site)
        
        logger.info(f"Найдено сайтов: {len(found_sites)}")
        if found_sites:
            logger.info(f"Сайты: {found_sites}")
        
        # Пробуем найти данные в .grid
        if grid_elements:
            logger.info("6. Анализируем первый .grid элемент...")
            first_grid = grid_elements[0]
            
            grid_text = await first_grid.text_content()
            logger.info(f"Текст из .grid (первые 500 символов): {grid_text[:500]}")
            
            # Ищем строки в grid
            grid_rows = await first_grid.query_selector_all('*')
            logger.info(f"Элементов внутри .grid: {len(grid_rows)}")
            
            # Анализируем первые несколько строк
            for i, row in enumerate(grid_rows[:10]):
                try:
                    row_text = await row.text_content()
                    if row_text and len(row_text.strip()) > 20:
                        logger.info(f"  Строка {i}: {row_text.strip()[:100]}")
                except:
                    pass
        
        logger.info("=== АНАЛИЗ ЗАВЕРШЕН ===")
        logger.info("Проверьте файл pulse_page.html для детального изучения")
        
        await page.close()
    
    finally:
        await scraper.close()


if __name__ == "__main__":
    asyncio.run(simple_pulse_analysis())