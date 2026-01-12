#!/usr/bin/env python3
"""
Отладочный тест Pulse - пошаговый анализ.
"""

import asyncio
import sys
from pathlib import Path

# Добавляем путь к модулям
sys.path.insert(0, str(Path(__file__).parent))

from modules.logger import setup_logger, logger
from modules.scraper import PriceScraper
from utils.helpers import load_config


async def debug_pulse():
    """Отладочный тест Pulse."""
    setup_logger()
    logger.info("=== ОТЛАДКА PULSE ===")
    
    config = load_config('rust_arbitrage_bot/config.json')
    
    # Инициализируем scraper
    scraper = PriceScraper(config)
    await scraper.init()
    
    try:
        page = await scraper.context.new_page()
        
        logger.info("1. Переходим на главную Pulse...")
        await page.goto("https://pulse.tradeon.space", timeout=30000)
        await asyncio.sleep(3)
        
        current_url = page.url
        title = await page.title()
        logger.info(f"URL: {current_url}")
        logger.info(f"Title: {title}")
        
        # Проверяем что загрузилось
        body_text = await page.evaluate('() => document.body.textContent.substring(0, 200)')
        logger.info(f"Содержимое страницы: {body_text}")
        
        # Ищем форму входа
        logger.info("2. Ищем форму входа...")
        
        # Пробуем разные варианты
        login_links = await page.query_selector_all('a[href*="login"], button:has-text("Войти"), button:has-text("Login")')
        logger.info(f"Найдено ссылок на вход: {len(login_links)}")
        
        if login_links:
            logger.info("Кликаем на первую ссылку входа...")
            await login_links[0].click()
            await asyncio.sleep(3)
            
            current_url = page.url
            logger.info(f"Новый URL: {current_url}")
        
        # Ищем поля входа
        email_fields = await page.query_selector_all('input[type="email"], input[name="email"], input[placeholder*="mail"]')
        password_fields = await page.query_selector_all('input[type="password"], input[name="password"]')
        
        logger.info(f"Найдено полей email: {len(email_fields)}")
        logger.info(f"Найдено полей password: {len(password_fields)}")
        
        if email_fields and password_fields:
            logger.info("3. Заполняем форму...")
            await email_fields[0].fill("buda8140@gmail.com")
            await password_fields[0].fill("zx22wk325")
            
            # Ищем кнопку входа
            submit_buttons = await page.query_selector_all('button[type="submit"], input[type="submit"], button:has-text("Войти"), button:has-text("Login")')
            logger.info(f"Найдено кнопок отправки: {len(submit_buttons)}")
            
            if submit_buttons:
                logger.info("Нажимаем кнопку входа...")
                await submit_buttons[0].click()
                await asyncio.sleep(5)
                
                current_url = page.url
                logger.info(f"URL после входа: {current_url}")
                
                # Проверяем успешность входа
                if "app" in current_url or "dashboard" in current_url:
                    logger.info("✅ Вход успешен!")
                    
                    # Сохраняем HTML приложения
                    html_content = await page.content()
                    with open('pulse_app.html', 'w', encoding='utf-8') as f:
                        f.write(html_content)
                    logger.info("✅ HTML приложения сохранен в pulse_app.html")
                    
                    # Быстрый анализ
                    page_text = await page.evaluate('() => document.body.textContent')
                    
                    # Ищем ключевые элементы
                    has_grid = '.grid' in html_content
                    has_table = '<table' in html_content
                    has_dollars = '$' in page_text
                    has_rubles = '₽' in page_text
                    has_percents = '%' in page_text
                    
                    logger.info(f"Есть .grid: {has_grid}")
                    logger.info(f"Есть table: {has_table}")
                    logger.info(f"Есть $: {has_dollars}")
                    logger.info(f"Есть ₽: {has_rubles}")
                    logger.info(f"Есть %: {has_percents}")
                    
                    # Ищем предметы
                    rust_items = ['AK-47', 'M4A4', 'AWP', 'Carapace', 'Polished', 'Obsidian']
                    found_items = [item for item in rust_items if item in page_text]
                    logger.info(f"Найдено предметов: {found_items}")
                    
                else:
                    logger.error("❌ Вход не удался")
                    
                    # Сохраняем HTML для анализа
                    html_content = await page.content()
                    with open('pulse_login_failed.html', 'w', encoding='utf-8') as f:
                        f.write(html_content)
                    logger.info("HTML ошибки сохранен в pulse_login_failed.html")
            else:
                logger.error("Кнопка входа не найдена")
        else:
            logger.error("Поля входа не найдены")
            
            # Сохраняем HTML для анализа
            html_content = await page.content()
            with open('pulse_no_login_form.html', 'w', encoding='utf-8') as f:
                f.write(html_content)
            logger.info("HTML без формы входа сохранен в pulse_no_login_form.html")
        
        await page.close()
    
    except Exception as e:
        logger.error(f"Ошибка: {e}")
    finally:
        await scraper.close()


if __name__ == "__main__":
    asyncio.run(debug_pulse())