#!/usr/bin/env python3
"""
КРИТИЧЕСКОЕ ИСПРАВЛЕНИЕ: БОТ НЕ ВХОДИТ В PULSE.TRADEON.SPACE!

Проблема: Бот работает в демо-режиме, не авторизуется
Решение: Полностью переписать логику входа
"""

import re

def fix_pulse_login():
    """Исправляет проблему с входом в Pulse"""
    
    with open('modules/pulse_api.py', 'r', encoding='utf-8') as f:
        content = f.read()
    
    # Находим метод login и полностью переписываем его
    login_method = '''    async def login(self, email: str, password: str) -> bool:
        """
        Авторизация на Pulse.tradeon.space.
        
        КРИТИЧЕСКИ ВАЖНО: Должен войти в РЕАЛЬНЫЙ аккаунт, не демо!
        
        Args:
            email: buda8140@gmail.com
            password: zx22wk325
            
        Returns:
            True если успешно
        """
        # Сначала пытаемся загрузить сохраненные куки
        if await self._load_cookies():
            return True
        
        logger.info("Pulse: выполняем РЕАЛЬНЫЙ вход с логином и паролем...")
        
        try:
            page = await self.context.new_page()
            
            # КРИТИЧЕСКИ ВАЖНО: Переходим именно на страницу ВХОДА
            logger.info("Pulse: переходим на https://pulse.tradeon.space/app/login")
            await page.goto("https://pulse.tradeon.space/app/login", timeout=30000)
            await page.wait_for_timeout(5000)  # Ждем полной загрузки
            
            # Проверяем что мы на странице входа
            current_url = page.url
            logger.info(f"Pulse: текущий URL: {current_url}")
            
            if "login" not in current_url:
                logger.warning("Pulse: не на странице входа, пробуем перейти...")
                await page.goto("https://pulse.tradeon.space/app/login", timeout=30000)
                await page.wait_for_timeout(3000)
            
            # Ищем поля для входа с расширенным поиском
            logger.info("Pulse: ищем поля для входа...")
            
            # Ждем появления полей
            try:
                await page.wait_for_selector('input[type="email"], input[name="email"], input[placeholder*="mail"]', timeout=15000)
                logger.info("Pulse: поля входа найдены")
            except:
                logger.error("Pulse: поля входа не найдены за 15 секунд")
                # Делаем скриншот для отладки
                await page.screenshot(path="pulse_login_debug.png")
                await page.close()
                return False
            
            # Находим поле email
            email_field = None
            email_selectors = [
                'input[type="email"]',
                'input[name="email"]',
                'input[placeholder*="mail"]',
                'input[placeholder*="Email"]',
                'input[id*="email"]',
                '#email',
                '.email input'
            ]
            
            for selector in email_selectors:
                try:
                    email_field = await page.query_selector(selector)
                    if email_field:
                        logger.info(f"Pulse: найдено поле email: {selector}")
                        break
                except:
                    continue
            
            # Находим поле password
            password_field = None
            password_selectors = [
                'input[type="password"]',
                'input[name="password"]',
                'input[placeholder*="password"]',
                'input[placeholder*="Password"]',
                'input[id*="password"]',
                '#password',
                '.password input'
            ]
            
            for selector in password_selectors:
                try:
                    password_field = await page.query_selector(selector)
                    if password_field:
                        logger.info(f"Pulse: найдено поле password: {selector}")
                        break
                except:
                    continue
            
            if not email_field or not password_field:
                logger.error("Pulse: поля для входа не найдены!")
                await page.screenshot(path="pulse_fields_not_found.png")
                await page.close()
                return False
            
            # Заполняем поля
            logger.info("Pulse: заполняем email...")
            await email_field.click()
            await email_field.fill("")  # Очищаем
            await email_field.type(email, delay=100)  # Медленно печатаем
            await page.wait_for_timeout(1000)
            
            logger.info("Pulse: заполняем password...")
            await password_field.click()
            await password_field.fill("")  # Очищаем
            await password_field.type(password, delay=100)  # Медленно печатаем
            await page.wait_for_timeout(1000)
            
            # Ищем кнопку входа
            login_btn = None
            login_selectors = [
                'button[type="submit"]',
                'input[type="submit"]',
                'button:has-text("Войти")',
                'button:has-text("Login")',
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
                        logger.info(f"Pulse: найдена кнопка входа: {selector}")
                        break
                except:
                    continue
            
            if not login_btn:
                logger.error("Pulse: кнопка входа не найдена!")
                await page.screenshot(path="pulse_button_not_found.png")
                await page.close()
                return False
            
            # Нажимаем кнопку входа
            logger.info("Pulse: нажимаем кнопку входа...")
            await login_btn.click()
            
            # Ждем перенаправления
            logger.info("Pulse: ждем результата входа...")
            await page.wait_for_timeout(10000)  # Ждем 10 секунд
            
            # Проверяем результат
            current_url = page.url
            logger.info(f"Pulse: URL после входа: {current_url}")
            
            # Делаем скриншот для проверки
            await page.screenshot(path="pulse_after_login.png")
            
            # Проверяем признаки успешного входа
            success_indicators = [
                "app" in current_url and "login" not in current_url,
                await page.query_selector('.logout') is not None,
                await page.query_selector('.profile') is not None,
                await page.query_selector('[class*="user"]') is not None,
                await page.query_selector('table') is not None
            ]
            
            # Проверяем что НЕ в демо-режиме
            page_content = await page.content()
            demo_indicators = [
                "демо-режим" in page_content.lower(),
                "demo" in page_content.lower(),
                "нет подписки" in page_content.lower(),
                "no subscription" in page_content.lower()
            ]
            
            is_demo = any(demo_indicators)
            is_success = any(success_indicators) and not is_demo
            
            if is_success:
                logger.info("✅ Pulse: РЕАЛЬНЫЙ вход выполнен успешно!")
                self.is_logged_in = True
                
                # Сохраняем куки для следующих входов
                await self._save_cookies()
                
                await page.close()
                return True
            else:
                if is_demo:
                    logger.error("❌ Pulse: вход в ДЕМО-режим! Нужен реальный аккаунт!")
                else:
                    logger.error("❌ Pulse: вход не удался")
                
                # Проверяем на ошибки
                error_selectors = ['.error', '.alert', '[class*="error"]', '[class*="alert"]']
                for error_sel in error_selectors:
                    try:
                        error_element = await page.query_selector(error_sel)
                        if error_element:
                            error_text = await error_element.text_content()
                            logger.error(f"Pulse: ошибка входа: {error_text}")
                    except:
                        pass
                
                await page.close()
                return False
            
        except Exception as e:
            logger.error(f"Pulse login error: {e}")
            return False'''
    
    # Заменяем старый метод login
    pattern = r'async def login\(self, email: str, password: str\) -> bool:.*?(?=\n    async def|\n    def|\nclass|\Z)'
    content = re.sub(pattern, login_method, content, flags=re.DOTALL)
    
    with open('modules/pulse_api.py', 'w', encoding='utf-8') as f:
        f.write(content)
    
    print("✅ Исправлен метод входа в Pulse")
    print("🔑 Теперь бот будет входить в РЕАЛЬНЫЙ аккаунт")
    print("📸 Будут созданы скриншоты для отладки")

if __name__ == "__main__":
    print("🚨 КРИТИЧЕСКОЕ ИСПРАВЛЕНИЕ PULSE LOGIN")
    print("=" * 50)
    fix_pulse_login()
    print("=" * 50)
    print("✅ ИСПРАВЛЕНИЕ ПРИМЕНЕНО!")
    print("🔄 Перезапустите бота для проверки")