"""
Скрипт для поиска CSS-селекторов на Loot.Farm.
Использует Playwright для анализа DOM-структуры.
"""

import asyncio
from playwright.async_api import async_playwright
import os


async def find_selectors():
    """Находит CSS-селекторы для торговли на Loot.Farm."""
    
    # Создаём папку data если нет
    os.makedirs('data', exist_ok=True)
    
    async with async_playwright() as p:
        # Запускаем браузер HEADLESS
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            viewport={'width': 1920, 'height': 1080},
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        )
        page = await context.new_page()
        
        print("=" * 60)
        print("LOOT.FARM SELECTOR FINDER (HEADLESS)")
        print("=" * 60)
        
        # 1. Открываем Loot.Farm (главная страница с выбором игры)
        print("\n[1] Открываю loot.farm...")
        await page.goto('https://loot.farm/', timeout=60000, wait_until='domcontentloaded')
        
        # Ждём загрузки JavaScript (SPA)
        print("    Жду загрузки JavaScript...")
        await asyncio.sleep(8)  # Ожидание для SPA
        
        # Делаем скриншот
        await page.screenshot(path='data/lootfarm_main.png')
        print("    Скриншот: data/lootfarm_main.png")
        
        # 2. Анализируем DOM
        print("\n[2] Анализирую DOM-структуру...")
        
        # Ищем кнопку TRADE
        print("\n--- КНОПКА TRADE ---")
        trade_selectors = [
            'button:has-text("TRADE")',
            'button:has-text("Trade")',
            'button:has-text("ОБМЕН")',
            '.trade-button',
            '[class*="trade"]',
            'button.btn',
            'button[class*="btn"]',
            'a:has-text("TRADE")',
        ]
        
        for sel in trade_selectors:
            try:
                elems = await page.query_selector_all(sel)
                for elem in elems[:3]:
                    html = await elem.evaluate('el => el.outerHTML')
                    classes = await elem.evaluate('el => el.className || ""')
                    text = await elem.text_content()
                    if text:
                        text = text.strip()[:50]
                    print(f"    Селектор: {sel}")
                    print(f"    Text: '{text}'")
                    print(f"    Classes: {classes}")
                    print(f"    HTML: {html[:250]}")
                    print()
            except Exception as e:
                pass
        
        # 3. Ищем карточки предметов
        print("\n--- КАРТОЧКИ ПРЕДМЕТОВ ---")
        item_selectors = [
            '[class*="item"]',
            '[class*="card"]',
            '[class*="skin"]',
            '[class*="offer"]',
            'div[class*="Item"]',
        ]
        
        for sel in item_selectors:
            try:
                elems = await page.query_selector_all(sel)
                if elems and len(elems) > 0:
                    print(f"    Селектор: {sel} — найдено {len(elems)} элементов")
                    # Показываем первый
                    html = await elems[0].evaluate('el => el.outerHTML')
                    classes = await elems[0].evaluate('el => el.className || ""')
                    print(f"    Classes: {classes}")
                    print(f"    HTML: {html[:350]}...")
                    print()
            except:
                pass
        
        # 4. Все кнопки
        print("\n--- ВСЕ КНОПКИ ---")
        all_buttons = await page.query_selector_all('button')
        print(f"    Всего кнопок: {len(all_buttons)}")
        
        for i, btn in enumerate(all_buttons[:20]):
            try:
                text = await btn.text_content()
                classes = await btn.evaluate('el => el.className || ""')
                if text:
                    text = text.strip()[:40]
                if text or classes:
                    print(f"    [{i}] Text: '{text}' | Class: {classes[:80]}")
            except:
                pass
        
        # 5. Все div с классами
        print("\n--- ОСНОВНЫЕ DIV ---")
        all_divs = await page.query_selector_all('div[class]')
        print(f"    Всего div с классами: {len(all_divs)}")
        
        # Ищем уникальные классы
        unique_classes = set()
        for div in all_divs[:100]:
            try:
                classes = await div.evaluate('el => el.className || ""')
                for cls in classes.split():
                    if any(keyword in cls.lower() for keyword in ['trade', 'item', 'card', 'btn', 'button', 'inventory', 'panel', 'search']):
                        unique_classes.add(cls)
            except:
                pass
        
        print(f"    Интересные классы: {sorted(unique_classes)[:30]}")
        
        # 6. Все input поля
        print("\n--- INPUT ПОЛЯ ---")
        all_inputs = await page.query_selector_all('input')
        print(f"    Всего input: {len(all_inputs)}")
        
        for i, inp in enumerate(all_inputs[:10]):
            try:
                placeholder = await inp.evaluate('el => el.placeholder || ""')
                classes = await inp.evaluate('el => el.className || ""')
                inp_type = await inp.evaluate('el => el.type || ""')
                print(f"    [{i}] Type: {inp_type} | Placeholder: '{placeholder}' | Class: {classes[:60]}")
            except:
                pass
        
        # 7. Сохраняем HTML
        print("\n[3] Сохраняю HTML страницы...")
        html_content = await page.content()
        with open('data/lootfarm_page.html', 'w', encoding='utf-8') as f:
            f.write(html_content)
        print(f"    Сохранено: data/lootfarm_page.html ({len(html_content)} байт)")
        
        # 8. Ищем конкретные элементы по тексту
        print("\n--- ПОИСК ПО ТЕКСТУ ---")
        text_searches = ['TRADE', 'Trade', 'YOUR ITEMS', 'YOU WILL GET', 'Balance', 'Bonus']
        for text in text_searches:
            try:
                elem = await page.query_selector(f'text="{text}"')
                if elem:
                    parent = await elem.evaluate('el => el.parentElement ? el.parentElement.outerHTML.substring(0, 200) : ""')
                    print(f"    '{text}' найден: {parent}...")
            except:
                pass
        
        print("\n" + "=" * 60)
        print("ГОТОВО!")
        print("=" * 60)
        
        await browser.close()


if __name__ == "__main__":
    asyncio.run(find_selectors())
