#!/usr/bin/env python3
"""
Скрипт для добавления сохранения куки в pulse_api.py
"""

import re

def fix_pulse_cookies():
    """Добавляет сохранение куки в pulse_api.py"""
    
    # Читаем файл
    with open('modules/pulse_api.py', 'r', encoding='utf-8') as f:
        content = f.read()
    
    # 1. Добавляем _cookies_file в __init__ если его нет
    if '_cookies_file' not in content:
        init_pattern = r'(def __init__\(self, context: BrowserContext\):\s+self\.context = context\s+self\.is_logged_in = False\s+self\._items_cache: List\[PulseItem\] = \[\]\s+self\._last_update: Optional\[datetime\] = None)'
        init_replacement = r'\1\n        self._cookies_file = "data/pulse_cookies.json"  # Файл для сохранения куки'
        content = re.sub(init_pattern, init_replacement, content, flags=re.MULTILINE | re.DOTALL)
    
    # 2. Добавляем методы для работы с куки если их нет
    if '_load_cookies' not in content:
        # Находим место после __init__
        init_end = content.find('async def login(')
        if init_end != -1:
            cookies_methods = '''
    async def _load_cookies(self) -> bool:
        """Загружает сохраненные куки."""
        try:
            import os
            import json
            
            if not os.path.exists(self._cookies_file):
                return False
            
            with open(self._cookies_file, 'r', encoding='utf-8') as f:
                cookies = json.load(f)
            
            # Добавляем куки в контекст
            await self.context.add_cookies(cookies)
            
            # Проверяем что куки действительны
            page = await self.context.new_page()
            await page.goto(self.DASHBOARD_URL, timeout=30000)
            await page.wait_for_timeout(3000)
            
            # Проверяем признаки успешного входа
            current_url = page.url
            success_indicators = [
                "app" in current_url,
                "dashboard" in current_url,
                await page.query_selector('.logout, .profile, .user-menu, [class*="user"]') is not None,
            ]
            
            await page.close()
            
            if any(success_indicators):
                logger.info("✅ Pulse: куки загружены, авторизация восстановлена")
                self.is_logged_in = True
                return True
            else:
                logger.info("⚠️ Pulse: куки устарели, требуется повторный вход")
                return False
                
        except Exception as e:
            logger.debug(f"Pulse: ошибка загрузки куки: {e}")
            return False
    
    async def _save_cookies(self):
        """Сохраняет текущие куки."""
        try:
            import os
            import json
            
            # Создаем папку data если не существует
            os.makedirs(os.path.dirname(self._cookies_file), exist_ok=True)
            
            # Получаем куки из контекста
            cookies = await self.context.cookies()
            
            # Сохраняем только куки для pulse.tradeon.space
            pulse_cookies = [cookie for cookie in cookies if 'pulse.tradeon.space' in cookie.get('domain', '')]
            
            with open(self._cookies_file, 'w', encoding='utf-8') as f:
                json.dump(pulse_cookies, f, indent=2)
            
            logger.info(f"✅ Pulse: куки сохранены ({len(pulse_cookies)} шт.)")
            
        except Exception as e:
            logger.debug(f"Pulse: ошибка сохранения куки: {e}")

'''
            content = content[:init_end] + cookies_methods + '\n    ' + content[init_end:]
    
    # 3. Добавляем загрузку куки в начало login если ее нет
    if 'await self._load_cookies()' not in content:
        login_start_pattern = r'(async def login\(self, email: str, password: str\) -> bool:\s+"""[^"]*"""\s+)'
        login_start_replacement = r'\1# Сначала пытаемся загрузить сохраненные куки\n        if await self._load_cookies():\n            return True\n        \n        logger.info("Pulse: выполняем вход с логином и паролем...")\n        \n        '
        content = re.sub(login_start_pattern, login_start_replacement, content, flags=re.MULTILINE | re.DOTALL)
    
    # 4. Добавляем сохранение куки после успешного входа
    if 'await self._save_cookies()' not in content:
        success_pattern = r'(self\.is_logged_in = True\s+)(await page\.close\(\))'
        success_replacement = r'\1\n                    # Сохраняем куки для следующих входов\n                    await self._save_cookies()\n                    \n                    \2'
        content = re.sub(success_pattern, success_replacement, content, flags=re.MULTILINE)
    
    # Записываем обратно
    with open('modules/pulse_api.py', 'w', encoding='utf-8') as f:
        f.write(content)
    
    print("✅ Добавлено сохранение куки в pulse_api.py")
    print("🔄 Теперь Pulse не будет перезаходить каждый раз")

if __name__ == "__main__":
    fix_pulse_cookies()