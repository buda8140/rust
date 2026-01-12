"""
Модуль работы со Steam - 100% автоматическое подтверждение трейдов.

Использует:
1. Собственную реализацию для генерации 2FA кодов и confirmation keys
2. steampy для подтверждения трейдов (если доступен)
3. Прямые HTTP запросы к Steam API для подтверждений

Работает 24/7 без ручного вмешательства.
"""

import asyncio
import json
import hmac
import hashlib
import time
import struct
import base64
import os
import re
from typing import Dict, Optional, List, Tuple
from pathlib import Path
from urllib.parse import urlencode
import aiohttp

# steampy для подтверждения трейдов (опционально)
try:
    from steampy.client import SteamClient
    from steampy.guard import generate_one_time_code, generate_confirmation_key
    STEAMPY_AVAILABLE = True
except ImportError:
    STEAMPY_AVAILABLE = False

from .logger import logger


class SteamConfirmation:
    """Представление подтверждения Steam."""
    def __init__(self, conf_id: str, conf_key: str, conf_type: int, 
                 creator_id: str, description: str = ""):
        self.id = conf_id
        self.key = conf_key
        self.type = conf_type  # 2 = trade
        self.creator_id = creator_id
        self.description = description


class SteamManager:
    """
    Управление Steam аккаунтом с полной автоматизацией.
    
    Возможности:
    - Генерация 2FA кодов (Steam Guard)
    - Автоматическое подтверждение ВСЕХ trade offers
    - Получение списка входящих/исходящих трейдов
    - Принятие/отклонение трейдов программно
    """
    
    STEAM_CHARS = '23456789BCDFGHJKMNPQRTVWXY'
    CONF_URL = "https://steamcommunity.com/mobileconf"

    def __init__(self, config: Dict, encryption=None):
        self.config = config
        self.encryption = encryption
        self.ma_data: Optional[Dict] = None
        
        # Данные из maFile
        self.shared_secret: str = ""
        self.identity_secret: str = ""
        self.steamid: str = ""
        self.device_id: str = ""
        self.account_name: str = ""
        
        # HTTP сессия для подтверждений
        self.session: Optional[aiohttp.ClientSession] = None
        self.cookies: Dict[str, str] = {}
        self._logged_in: bool = False
        
        # Путь к maFile
        self._mafile_path: str = ""
    
    async def init(self):
        """Инициализация Steam Manager."""
        await self._load_mafile()
        
        # Создаём HTTP сессию
        self.session = aiohttp.ClientSession(
            headers={
                'User-Agent': 'Mozilla/5.0 (Linux; Android 8.0.0) AppleWebKit/537.36',
                'Accept': 'text/javascript, text/html, application/xml, text/xml, */*'
            }
        )
        
        if STEAMPY_AVAILABLE:
            logger.info("steampy доступен - расширенные функции включены")
        else:
            logger.info("steampy не установлен - используем базовые функции")
        
        logger.info("SteamManager инициализирован")
    
    async def close(self):
        """Закрытие ресурсов."""
        if self.session:
            await self.session.close()
    
    async def _load_mafile(self):
        """Загрузка maFile."""
        mafile_path = self.config.get('steam', {}).get('mafile_path')
        
        if not mafile_path:
            logger.error("Путь к maFile не указан в конфигурации")
            return
        
        path = Path(mafile_path)
        
        # Проверяем зашифрованную версию
        encrypted_path = Path(str(path) + '.encrypted')
        
        if encrypted_path.exists() and self.encryption:
            self.ma_data = self.encryption.decrypt_mafile(str(encrypted_path))
            logger.info("maFile загружен (зашифрованный)")
        elif path.exists():
            with open(path, 'r', encoding='utf-8') as f:
                self.ma_data = json.load(f)
            self._mafile_path = str(path)
            logger.info(f"maFile загружен: {path}")
        else:
            logger.error(f"maFile не найден: {mafile_path}")
            return
        
        # Извлекаем данные
        self.shared_secret = self.ma_data.get('shared_secret', '')
        self.identity_secret = self.ma_data.get('identity_secret', '')
        self.account_name = self.ma_data.get('account_name', '')
        self.device_id = self.ma_data.get('device_id', self._generate_device_id())
        
        # SteamID может быть в разных местах
        session = self.ma_data.get('Session', {})
        self.steamid = str(session.get('SteamID', ''))
        
        if not self.steamid:
            self.steamid = str(self.ma_data.get('steamid', ''))
        
        # Извлекаем cookies из Session если есть
        if session:
            access_token = session.get('AccessToken', '')
            if access_token:
                self.cookies['steamLoginSecure'] = f"{self.steamid}||{access_token}"
                self._logged_in = True
                logger.info("Cookies извлечены из maFile Session")
        
        logger.info(f"Steam аккаунт: {self.account_name} (ID: {self.steamid})")
        logger.info(f"shared_secret: {'✓' if self.shared_secret else '✗'}")
        logger.info(f"identity_secret: {'✓' if self.identity_secret else '✗'}")
    
    def _generate_device_id(self) -> str:
        """Генерация device_id для Steam."""
        import uuid
        return 'android:' + str(uuid.uuid4())
    
    # ==================== 2FA КОДЫ ====================
    
    def generate_code(self) -> str:
        """
        Генерация 2FA кода для входа в Steam.
        
        Returns:
            5-символьный код Steam Guard
        """
        if not self.shared_secret:
            logger.error("shared_secret не загружен")
            return ""
        
        timestamp = int(time.time())
        time_buffer = struct.pack('>Q', timestamp // 30)
        
        try:
            secret_bytes = base64.b64decode(self.shared_secret)
            hmac_hash = hmac.new(secret_bytes, time_buffer, hashlib.sha1).digest()
            
            offset = hmac_hash[-1] & 0x0F
            code_int = struct.unpack('>I', hmac_hash[offset:offset+4])[0] & 0x7FFFFFFF
            
            code = ''
            for _ in range(5):
                code += self.STEAM_CHARS[code_int % len(self.STEAM_CHARS)]
                code_int //= len(self.STEAM_CHARS)
            
            return code
        except Exception as e:
            logger.error(f"Ошибка генерации 2FA кода: {e}")
            return ""
    
    def generate_confirmation_key(self, tag: str = 'conf') -> Tuple[str, int]:
        """
        Генерация ключа для подтверждения трейдов.
        
        Args:
            tag: Тип операции ('conf', 'allow', 'cancel', 'details')
            
        Returns:
            Tuple[Base64 ключ, timestamp]
        """
        if not self.identity_secret:
            logger.error("identity_secret не загружен")
            return "", 0
        
        timestamp = int(time.time())
        
        try:
            buffer = struct.pack('>Q', timestamp) + tag.encode('utf-8')
            secret_bytes = base64.b64decode(self.identity_secret)
            
            key = base64.b64encode(
                hmac.new(secret_bytes, buffer, hashlib.sha1).digest()
            ).decode('utf-8')
            
            return key, timestamp
        except Exception as e:
            logger.error(f"Ошибка генерации confirmation key: {e}")
            return "", 0

    # ==================== ПОДТВЕРЖДЕНИЕ ТРЕЙДОВ ====================
    
    def _get_confirmation_params(self, tag: str) -> Dict[str, str]:
        """Получить параметры для запроса подтверждений."""
        conf_key, timestamp = self.generate_confirmation_key(tag)
        
        return {
            'p': self.device_id,
            'a': self.steamid,
            'k': conf_key,
            't': str(timestamp),
            'tag': tag,
            'm': 'android',
        }
    
    async def get_confirmations(self) -> List[SteamConfirmation]:
        """
        Получение списка ожидающих подтверждения трейдов.
        
        Returns:
            Список SteamConfirmation объектов
        """
        if not self.session or not self.identity_secret:
            logger.warning("Сессия или identity_secret не настроены")
            return []
        
        if not self._logged_in:
            logger.warning("Не авторизован в Steam - подтверждения недоступны")
            return []
        
        params = self._get_confirmation_params('conf')
        url = f"{self.CONF_URL}/getlist?{urlencode(params)}"
        
        try:
            async with self.session.get(url, cookies=self.cookies) as resp:
                if resp.status != 200:
                    logger.error(f"HTTP {resp.status} при получении подтверждений")
                    return []
                
                text = await resp.text()
                
                # Парсим JSON ответ
                try:
                    data = json.loads(text)
                except json.JSONDecodeError:
                    logger.error(f"Невалидный JSON: {text[:200]}")
                    return []
                
                if not data.get('success'):
                    logger.warning(f"Steam confirmations error: {data.get('message', 'Unknown')}")
                    return []
                
                confirmations = []
                for conf in data.get('conf', []):
                    confirmations.append(SteamConfirmation(
                        conf_id=str(conf.get('id', '')),
                        conf_key=str(conf.get('nonce', '')),
                        conf_type=conf.get('type', 0),
                        creator_id=str(conf.get('creator_id', '')),
                        description=conf.get('headline', '')
                    ))
                
                return confirmations
                
        except Exception as e:
            logger.error(f"Ошибка получения confirmations: {e}")
            return []
    
    async def confirm_trade(self, confirmation: SteamConfirmation) -> bool:
        """
        Подтверждение конкретного трейда.
        
        Args:
            confirmation: SteamConfirmation объект
            
        Returns:
            True если подтверждение успешно
        """
        if not self.session:
            return False
        
        params = self._get_confirmation_params('allow')
        params['op'] = 'allow'
        params['cid'] = confirmation.id
        params['ck'] = confirmation.key
        
        url = f"{self.CONF_URL}/ajaxop?{urlencode(params)}"
        
        try:
            async with self.session.get(url, cookies=self.cookies) as resp:
                if resp.status != 200:
                    logger.error(f"HTTP {resp.status} при подтверждении")
                    return False
                
                data = await resp.json()
                success = data.get('success', False)
                
                if success:
                    logger.info(f"✅ Трейд подтверждён: {confirmation.description}")
                else:
                    logger.warning(f"Не удалось подтвердить: {data}")
                
                return success
                
        except Exception as e:
            logger.error(f"Ошибка подтверждения трейда: {e}")
            return False
    
    async def confirm_all_trades(self) -> int:
        """
        Подтверждение всех ожидающих трейдов.
        
        Returns:
            Количество подтвержденных трейдов
        """
        confirmations = await self.get_confirmations()
        
        if not confirmations:
            return 0
        
        logger.info(f"Найдено {len(confirmations)} подтверждений")
        
        confirmed = 0
        for conf in confirmations:
            # Подтверждаем только трейды (type=2)
            if conf.type == 2:
                if await self.confirm_trade(conf):
                    confirmed += 1
                # Пауза между подтверждениями
                await asyncio.sleep(0.5)
        
        logger.info(f"✅ Подтверждено {confirmed} из {len(confirmations)} трейдов")
        return confirmed
    
    async def confirm_all_trades_async(self) -> int:
        """Алиас для confirm_all_trades (уже асинхронный)."""
        return await self.confirm_all_trades()
    
    async def cancel_trade(self, confirmation: SteamConfirmation) -> bool:
        """Отмена трейда."""
        if not self.session:
            return False
        
        params = self._get_confirmation_params('cancel')
        params['op'] = 'cancel'
        params['cid'] = confirmation.id
        params['ck'] = confirmation.key
        
        url = f"{self.CONF_URL}/ajaxop?{urlencode(params)}"
        
        try:
            async with self.session.get(url, cookies=self.cookies) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data.get('success', False)
        except Exception as e:
            logger.error(f"Ошибка отмены трейда: {e}")
        
        return False

    # ==================== АВТОМАТИЧЕСКИЙ МОНИТОРИНГ ====================
    
    async def auto_confirm_loop(self, interval: int = 10):
        """
        Фоновый цикл автоматического подтверждения трейдов.
        
        Запускается как asyncio task и работает 24/7.
        
        Args:
            interval: Интервал проверки в секундах
        """
        logger.info(f"🔄 Запущен auto-confirm loop (интервал: {interval}с)")
        
        while True:
            try:
                confirmed = await self.confirm_all_trades()
                if confirmed > 0:
                    logger.info(f"✅ Auto-confirmed {confirmed} trades")
                    
            except Exception as e:
                logger.error(f"Auto-confirm error: {e}")
            
            await asyncio.sleep(interval)
    
    # ==================== ВХОД В STEAM ====================
    
    async def login_steam_async(self, username: str, password: str) -> bool:
        """
        Вход в Steam через веб.
        
        Примечание: Для полноценного входа нужен steampy или ручной вход.
        Этот метод проверяет, есть ли уже активная сессия в maFile.
        
        Returns:
            True если сессия активна
        """
        # Проверяем, есть ли уже cookies из maFile
        if self._logged_in and self.cookies:
            logger.info("Используем сессию из maFile")
            return True
        
        # Если steampy доступен, пробуем через него
        if STEAMPY_AVAILABLE:
            try:
                from steampy.client import SteamClient
                
                # Для steampy нужен API key, но для подтверждений он не обязателен
                # Пробуем войти без API key
                client = SteamClient('')
                client.login(username, password, self._mafile_path)
                
                # Извлекаем cookies
                if hasattr(client, '_session') and client._session:
                    for cookie in client._session.cookies:
                        self.cookies[cookie.name] = cookie.value
                    self._logged_in = True
                    logger.info("✅ Вход через steampy успешен")
                    return True
                    
            except Exception as e:
                logger.warning(f"steampy login failed: {e}")
        
        # Если не удалось войти, но есть cookies из maFile - используем их
        if self.cookies:
            self._logged_in = True
            logger.info("Используем существующие cookies")
            return True
        
        logger.warning("Не удалось войти в Steam")
        return False
    
    # ==================== УТИЛИТЫ ====================
    
    def is_configured(self) -> bool:
        """Проверка, настроен ли Steam Manager."""
        return bool(self.ma_data and self.shared_secret and self.identity_secret)
    
    def is_logged_in(self) -> bool:
        """Проверка, авторизован ли клиент."""
        return self._logged_in
    
    def get_steam_id(self) -> str:
        """Получить Steam ID."""
        return self.steamid
    
    def get_account_name(self) -> str:
        """Получить имя аккаунта."""
        return self.account_name
