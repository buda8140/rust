"""
Скрипт для поиска CSS-селекторов на DMarket.
Использует Playwright для анализа DOM-структуры.

ВАЖНО: DMarket имеет полноценный API, поэтому Playwright нужен только как fallback.
Основная покупка идёт через API с Ed25519 подписью.
"""

import asyncio
from playwright.async_api import async_playwright
import os


async def find_selectors():
    """Находит CSS-селекторы для торговли на DMarket."""
    
    os.makedirs('data', exist_ok=True)
    
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context(
            viewport={'width': 1920, 'height': 1080},
            user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        )
        page = await context.new_page()
        
        print("=" * 60)
        print("DMARKET SELECTOR FINDER (HEADLESS)")
        print("=" * 60)
        
        # 1. Открываем DMarket маркетплейс Rust
        print("\n[1] Открываю dmarket.com/ingame-items/item-list/rust...")
        await page.goto('https://dmarket.com/ingame-items/item-list/rust', timeout=60000, wait_until='domcontentloaded')
        
        print("    Жду загрузки JavaScript...")
        await asyncio.sleep(8)
        
        await page.screenshot(path='data/dmarket_rust.png')
        print("    Скриншот: data/dmarket_rust.png")
        
        # 2. Анализируем DOM
        print("\n[2] Анализирую DOM-структуру...")
        
        # Ищем карточки предметов
        print("\n--- КАРТОЧКИ ПРЕДМЕТОВ ---")
        item_selectors = [
            '[class*="asset"]',
            '[class*="item"]',
            '[class*="card"]',
            '[class*="offer"]',
            '[class*="product"]',
            '[data-qa]',
        ]
        
        for sel in item_selectors:
            try:
                elems = await page.query_selector_all(sel)
                if elems and len(elems) > 0:
                    print(f"    Селектор: {sel} — найдено {len(elems)} элементов")
                    html = await elems[0].evaluate('el => el.outerHTML')
                    classes = await elems[0].evaluate('el => el.className || ""')
                    print(f"    Classes: {classes[:100]}")
                    print(f"    HTML: {html[:300]}...")
                    print()
            except:
                pass
        
        # Ищем кнопки покупки
        print("\n--- КНОПКИ ПОКУПКИ ---")
        buy_selectors = [
            'button:has-text("Buy")',
            'button:has-text("Купить")',
            'button:has-text("Add")',
            '[class*="buy"]',
            '[class*="purchase"]',
            '[data-qa*="buy"]',
        ]
        
        for sel in buy_selectors:
            try:
                elems = await page.query_selector_all(sel)
                for elem in elems[:3]:
                    html = await elem.evaluate('el => el.outerHTML')
                    text = await elem.text_content()
                    if text:
                        text = text.strip()[:50]
                    print(f"    Селектор: {sel}")
                    print(f"    Text: '{text}'")
                    print(f"    HTML: {html[:200]}")
                    print()
            except:
                pass
        
        # Ищем поле поиска
        print("\n--- ПОЛЕ ПОИСКА ---")
        search_selectors = [
            'input[type="search"]',
            'input[placeholder*="Search"]',
            'input[placeholder*="Поиск"]',
            '[class*="search"] input',
            '[data-qa*="search"]',
        ]
        
        for sel in search_selectors:
            try:
                elem = await page.query_selector(sel)
                if elem:
                    html = await elem.evaluate('el => el.outerHTML')
                    placeholder = await elem.evaluate('el => el.placeholder || ""')
                    print(f"    Селектор: {sel}")
                    print(f"    Placeholder: '{placeholder}'")
                    print(f"    HTML: {html[:200]}")
                    print()
            except:
                pass
        
        # Все кнопки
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
                    print(f"    [{i}] Text: '{text}' | Class: {classes[:60]}")
            except:
                pass
        
        # Ищем баланс
        print("\n--- БАЛАНС ---")
        balance_selectors = [
            '[class*="balance"]',
            '[class*="wallet"]',
            '[class*="money"]',
            '[data-qa*="balance"]',
            'span:has-text("$")',
        ]
        
        for sel in balance_selectors:
            try:
                elems = await page.query_selector_all(sel)
                for elem in elems[:3]:
                    text = await elem.text_content()
                    classes = await elem.evaluate('el => el.className || ""')
                    if text:
                        text = text.strip()[:30]
                    if '$' in str(text) or 'balance' in classes.lower():
                        print(f"    Селектор: {sel}")
                        print(f"    Text: '{text}' | Class: {classes[:60]}")
            except:
                pass
        
        # Основные div с классами
        print("\n--- ОСНОВНЫЕ DIV ---")
        all_divs = await page.query_selector_all('div[class]')
        print(f"    Всего div с классами: {len(all_divs)}")
        
        unique_classes = set()
        for div in all_divs[:200]:
            try:
                classes = await div.evaluate('el => el.className || ""')
                for cls in classes.split():
                    if any(keyword in cls.lower() for keyword in ['item', 'card', 'buy', 'price', 'asset', 'market', 'search', 'filter', 'inventory']):
                        unique_classes.add(cls)
            except:
                pass
        
        print(f"    Интересные классы: {sorted(list(unique_classes))[:40]}")
        
        # Input поля
        print("\n--- INPUT ПОЛЯ ---")
        all_inputs = await page.query_selector_all('input')
        print(f"    Всего input: {len(all_inputs)}")
        
        for i, inp in enumerate(all_inputs[:10]):
            try:
                placeholder = await inp.evaluate('el => el.placeholder || ""')
                classes = await inp.evaluate('el => el.className || ""')
                inp_type = await inp.evaluate('el => el.type || ""')
                print(f"    [{i}] Type: {inp_type} | Placeholder: '{placeholder}' | Class: {classes[:50]}")
            except:
                pass
        
        # Сохраняем HTML
        print("\n[3] Сохраняю HTML страницы...")
        html_content = await page.content()
        with open('data/dmarket_page.html', 'w', encoding='utf-8') as f:
            f.write(html_content)
        print(f"    Сохранено: data/dmarket_page.html ({len(html_content)} байт)")
        
        # Поиск по тексту
        print("\n--- ПОИСК ПО ТЕКСТУ ---")
        text_searches = ['Buy', 'Купить', 'Add to cart', 'Price', 'Balance', '$0.00']
        for text in text_searches:
            try:
                elem = await page.query_selector(f'text="{text}"')
                if elem:
                    parent = await elem.evaluate('el => el.parentElement ? el.parentElement.outerHTML.substring(0, 150) : ""')
                    print(f"    '{text}' найден: {parent}...")
            except:
                pass
        
        print("\n" + "=" * 60)
        print("ГОТОВО!")
        print("=" * 60)
        
        await browser.close()


if __name__ == "__main__":
    asyncio.run(find_selectors())
