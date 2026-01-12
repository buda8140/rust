"""
Скрипт для авторизации на сайтах.
Запусти ОДИН РАЗ перед использованием бота!
"""

import asyncio
from pathlib import Path
from playwright.async_api import async_playwright


async def login_to_all_sites():
    """Открывает браузер для авторизации на всех сайтах."""
    
    print("=" * 50)
    print("АВТОРИЗАЦИЯ НА ТОРГОВЫХ ПЛОЩАДКАХ")
    print("=" * 50)
    print()
    
    user_data_dir = Path("data/browser_sessions")
    user_data_dir.mkdir(parents=True, exist_ok=True)
    
    playwright = await async_playwright().start()
    
    context = await playwright.chromium.launch_persistent_context(
        user_data_dir=str(user_data_dir),
        headless=False,
        viewport={'width': 1400, 'height': 900},
        args=['--disable-blink-features=AutomationControlled']
    )
    
    # Только рабочие сайты (без Lis-Skins)
    sites = [
        ("DMarket", "https://dmarket.com"),
        ("Loot.Farm", "https://loot.farm"),
        ("Tradeit.gg", "https://tradeit.gg"),
    ]
    
    for name, url in sites:
        print(f"\n>>> Открываю {name}...")
        page = await context.new_page()
        await page.goto(url)
        
        print(f">>> Авторизуйся на {name} через Steam")
        input(f">>> Нажми Enter когда авторизуешься: ")
        
        await page.close()
        print(f"✓ {name} - OK!")
    
    print("\n" + "=" * 50)
    print("ГОТОВО! Сессии сохранены.")
    print("Запускай бота: python main.py")
    print("=" * 50)
    
    # Корректное закрытие
    try:
        await context.close()
    except:
        pass
    
    try:
        await playwright.stop()
    except:
        pass


if __name__ == "__main__":
    asyncio.run(login_to_all_sites())
