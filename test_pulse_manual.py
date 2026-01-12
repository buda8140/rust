#!/usr/bin/env python3
"""
РУЧНОЙ тест Pulse - пошаговая отладка с сохранением HTML.
"""

import asyncio
import sys
from pathlib import Path

# Добавляем путь к модулям
sys.path.insert(0, str(Path(__file__).parent))

from modules.logger import setup_logger, logger
from modules.scraper import PriceScraper
from utils.helpers import load_config


async def manual_pulse_test():
    """Ручной тест с детальной отладкой."""
    setup_logger()
    logger.info("=== РУЧНОЙ ТЕСТ PULSE ===")
    
    config = load_config('rust_arbitrage_bot/config.json')
    
    # Инициализируем scraper
    scraper = PriceScraper(config)
    await scraper.init()
    
    try:
        page = await scraper.context.new_page()
        
        # Шаг 1: Переход на страницу входа
        logger.info("1. Переходим на страницу входа...")
        await page.goto("https://pulse.tradeon.space/app/login", timeout=30000)
        await asyncio.sleep(3)
        
        # Шаг 2: Авторизация
        logger.info("2. Выполняем авторизацию...")
        
        # Расширенный поиск полей входа
        email_field = None
        password_field = None
        
        # Пробуем разные селекторы для email
        email_selectors = [
            'input[type="email"]',
            'input[name="email"]',
            'input[placeholder*="mail"]',
            'input[placeholder*="Email"]',
            'input[id*="email"]',
            'input[class*="email"]'
        ]
        
        for selector in email_selectors:
            try:
                email_field = await page.query_selector(selector)
                if email_field:
                    logger.info(f"✅ Найдено поле email: {selector}")
                    break
            except:
                continue
        
        # Пробуем разные селекторы для password
        password_selectors = [
            'input[type="password"]',
            'input[name="password"]',
            'input[placeholder*="password"]',
            'input[placeholder*="Password"]',
            'input[id*="password"]',
            'input[class*="password"]'
        ]
        
        for selector in password_selectors:
            try:
                password_field = await page.query_selector(selector)
                if password_field:
                    logger.info(f"✅ Найдено поле password: {selector}")
                    break
            except:
                continue
        
        if email_field and password_field:
            await email_field.fill("buda8140@gmail.com")
            await password_field.fill("zx22wk325")
            logger.info("✅ Поля заполнены")
            
            # Расширенный поиск кнопки входа
            login_btn = None
            login_selectors = [
                'button[type="submit"]',
                'input[type="submit"]',
                'button:has-text("Login")',
                'button:has-text("Войти")',
                'button:has-text("Sign in")',
                'button:has-text("Log in")',
                '.login-btn',
                '.submit-btn',
                '#login-btn',
                'form button'
            ]
            
            for selector in login_selectors:
                try:
                    login_btn = await page.query_selector(selector)
                    if login_btn:
                        logger.info(f"✅ Найдена кнопка входа: {selector}")
                        break
                except:
                    continue
            
            if login_btn:
                await login_btn.click()
                await asyncio.sleep(8)  # Увеличиваем время ожидания
                logger.info("✅ Авторизация выполнена")
                
                # Проверяем успешность входа
                current_url = page.url
                logger.info(f"URL после входа: {current_url}")
                
                if "app" not in current_url:
                    logger.warning("⚠️ Возможно, вход не удался, но продолжаем...")
            else:
                logger.error("❌ Кнопка входа не найдена")
                
                # Отладочная информация
                all_buttons = await page.query_selector_all('button')
                logger.info(f"Всего кнопок на странице: {len(all_buttons)}")
                for i, btn in enumerate(all_buttons[:5]):
                    try:
                        btn_text = await btn.text_content()
                        logger.info(f"  Кнопка {i}: '{btn_text}'")
                    except:
                        pass
                return
        else:
            logger.error("❌ Поля входа не найдены")
            
            # Отладочная информация
            all_inputs = await page.query_selector_all('input')
            logger.info(f"Всего полей input на странице: {len(all_inputs)}")
            for i, inp in enumerate(all_inputs[:5]):
                try:
                    inp_type = await inp.get_attribute('type')
                    inp_name = await inp.get_attribute('name')
                    inp_placeholder = await inp.get_attribute('placeholder')
                    logger.info(f"  Input {i}: type='{inp_type}' name='{inp_name}' placeholder='{inp_placeholder}'")
                except:
                    pass
            return
        
        # Шаг 3: Переход в приложение
        logger.info("3. Переходим в приложение...")
        await page.goto("https://pulse.tradeon.space/app", timeout=30000)
        await asyncio.sleep(5)
        
        # Шаг 4: Проверяем что игра Rust выбрана
        logger.info("4. Проверяем выбор игры Rust...")
        page_text = await page.evaluate('() => document.body.textContent')
        
        if 'Rust' in page_text:
            logger.info("✅ Игра Rust найдена на странице")
        else:
            logger.warning("⚠️ Игра Rust не найдена, пробуем выбрать...")
            
            # Пробуем найти селектор игры
            game_selectors = [
                'button:has-text("Rust")',
                'select option:has-text("Rust")',
                '[class*="game"] button:has-text("Rust")'
            ]
            
            for selector in game_selectors:
                try:
                    element = await page.query_selector(selector)
                    if element:
                        await element.click()
                        await asyncio.sleep(2)
                        logger.info(f"✅ Выбрана игра Rust через {selector}")
                        break
                except:
                    continue
        
        # Шаг 5: Ждем загрузки данных
        logger.info("5. Ждем загрузки данных...")
        
        # Ждем появления реальных данных
        data_loaded = False
        for attempt in range(30):  # 30 секунд
            await asyncio.sleep(1)
            
            # Проверяем признаки загруженных данных
            page_text = await page.evaluate('() => document.body.textContent')
            dollar_count = page_text.count('$')
            percent_count = page_text.count('%')
            
            # Ищем предметы Rust
            rust_items = ['AK-47', 'M4A4', 'AWP', 'Glock', 'Rock', 'Polished', 'Carapace', 'Obsidian']
            found_items = [item for item in rust_items if item in page_text]
            
            logger.info(f"  Попытка {attempt + 1}/30: $ = {dollar_count}, % = {percent_count}, предметы = {len(found_items)}")
            
            if dollar_count > 10 and percent_count > 5 and len(found_items) > 0:
                logger.info("✅ Данные загружены!")
                data_loaded = True
                break
        
        if not data_loaded:
            logger.warning("⚠️ Данные не загрузились полностью, но продолжаем...")
        
        # Шаг 6: Сохраняем HTML для анализа
        logger.info("6. Сохраняем HTML...")
        html_content = await page.content()
        with open('pulse_full_page.html', 'w', encoding='utf-8') as f:
            f.write(html_content)
        logger.info("✅ HTML сохранен в pulse_full_page.html")
        
        # Шаг 7: Анализируем структуру
        logger.info("7. Анализируем структуру страницы...")
        
        # Ищем основные элементы
        analysis = await page.evaluate('''
            () => {
                const result = {
                    grids: 0,
                    tables: 0,
                    rows: 0,
                    items: [],
                    prices: [],
                    percentages: []
                };
                
                // Считаем элементы
                result.grids = document.querySelectorAll('.grid').length;
                result.tables = document.querySelectorAll('table').length;
                result.rows = document.querySelectorAll('[class*="row"]').length;
                
                // Ищем цены
                const text = document.body.textContent;
                const priceMatches = text.match(/\\$[0-9]+\\.?[0-9]*/g);
                if (priceMatches) {
                    result.prices = priceMatches.slice(0, 10); // Первые 10
                }
                
                // Ищем проценты
                const percentMatches = text.match(/[0-9]+\\.?[0-9]*%/g);
                if (percentMatches) {
                    result.percentages = percentMatches.slice(0, 10); // Первые 10
                }
                
                // Ищем предметы
                const rustItems = ['AK-47', 'M4A4', 'AWP', 'Glock', 'Rock', 'Polished', 'Carapace', 'Obsidian'];
                for (const item of rustItems) {
                    if (text.includes(item)) {
                        result.items.push(item);
                    }
                }
                
                return result;
            }
        ''')
        
        logger.info(f"Найдено:")
        logger.info(f"  • .grid элементов: {analysis['grids']}")
        logger.info(f"  • table элементов: {analysis['tables']}")
        logger.info(f"  • row элементов: {analysis['rows']}")
        logger.info(f"  • Цены: {analysis['prices']}")
        logger.info(f"  • Проценты: {analysis['percentages']}")
        logger.info(f"  • Предметы Rust: {analysis['items']}")
        
        # Шаг 8: Пробуем извлечь данные
        logger.info("8. Пробуем извлечь данные...")
        
        extracted_data = await page.evaluate('''
            () => {
                const items = [];
                
                // Метод 1: Поиск в .grid элементах
                const grids = document.querySelectorAll('.grid');
                grids.forEach((grid, gridIndex) => {
                    const gridText = grid.textContent;
                    
                    // Ищем паттерны: название + цены + ROI
                    const lines = gridText.split('\\n').filter(line => line.trim().length > 10);
                    
                    lines.forEach(line => {
                        // Паттерн: предмет с ценами и процентами
                        const match = line.match(/([A-Za-z0-9\\s\\|\\-\\.]+?).*?([0-9]+\\.?[0-9]*).*?\\$.*?([0-9]+\\.?[0-9]*).*?\\$.*?([0-9]+\\.?[0-9]*).*?%/);
                        if (match) {
                            const [, name, price1, price2, roi] = match;
                            items.push({
                                source: `grid-${gridIndex}`,
                                name: name.trim(),
                                price1: parseFloat(price1),
                                price2: parseFloat(price2),
                                roi: parseFloat(roi)
                            });
                        }
                    });
                });
                
                // Метод 2: Поиск в таблицах
                const tables = document.querySelectorAll('table');
                tables.forEach((table, tableIndex) => {
                    const rows = table.querySelectorAll('tr');
                    rows.forEach((row, rowIndex) => {
                        const cells = row.querySelectorAll('td, th');
                        if (cells.length >= 3) {
                            const cellTexts = Array.from(cells).map(cell => cell.textContent.trim());
                            
                            // Ищем строки с предметами
                            const hasItem = cellTexts.some(text => 
                                text.includes('AK-47') || text.includes('M4A4') || 
                                text.includes('AWP') || text.includes('Glock')
                            );
                            
                            if (hasItem) {
                                items.push({
                                    source: `table-${tableIndex}-row-${rowIndex}`,
                                    cells: cellTexts
                                });
                            }
                        }
                    });
                });
                
                return items;
            }
        ''')
        
        logger.info(f"Извлечено данных: {len(extracted_data)}")
        for i, item in enumerate(extracted_data[:5]):  # Показываем первые 5
            logger.info(f"  {i + 1}. {item}")
        
        # Шаг 9: Финальная оценка
        logger.info("9. Финальная оценка...")
        
        if len(extracted_data) > 0:
            logger.info("✅ ДАННЫЕ НАЙДЕНЫ! Pulse интеграция может работать")
            logger.info("Рекомендации:")
            logger.info("  • Увеличить время ожидания загрузки данных")
            logger.info("  • Улучшить паттерны парсинга")
            logger.info("  • Добавить обработку разных форматов данных")
        else:
            logger.warning("⚠️ ДАННЫЕ НЕ НАЙДЕНЫ")
            logger.warning("Возможные причины:")
            logger.warning("  • Данные загружаются через AJAX после парсинга")
            logger.warning("  • Нужны дополнительные действия для загрузки")
            logger.warning("  • Изменилась структура сайта")
        
        logger.info("=== ТЕСТ ЗАВЕРШЕН ===")
        logger.info("Проверьте файл pulse_full_page.html для детального анализа")
        
        await page.close()
    
    except Exception as e:
        logger.error(f"❌ Ошибка: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        await scraper.close()


if __name__ == "__main__":
    asyncio.run(manual_pulse_test())