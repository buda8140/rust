"""
DMarket API клиент с правильной Ed25519 подписью.

Документация: https://docs.dmarket.com/
Base URL: https://api.dmarket.com
"""

import os
import time
import json
import aiohttp
from typing import Dict, List, Optional, Any
from urllib.parse import urlencode
from nacl.signing import SigningKey
from nacl.encoding import HexEncoder

from .logger import logger


class DMarketAPI:
    """
    Клиент DMarket API с Ed25519 подписью.
    
    Использование:
        api = DMarketAPI(public_key, secret_key)
        await api.init()
        
        balance = await api.get_balance()
        items = await api.get_market_items(game='rust', limit=100)
        
        await api.close()
    """
    
    BASE_URL = "https://api.dmarket.com"
    RUST_GAME_ID = "a8db"  # Game ID для Rust
    
    def __init__(self, public_key: str = None, secret_key: str = None):
        """
        Args:
            public_key: Публичный ключ DMarket API
            secret_key: Секретный ключ DMarket API (hex, 64 или 128 символов)
        """
        self.public_key = public_key or os.getenv('DMARKET_PUBLIC_KEY', '')
        self.secret_key = secret_key or os.getenv('DMARKET_SECRET_KEY', '')
        self.session: Optional[aiohttp.ClientSession] = None
        self._signing_key: Optional[SigningKey] = None
        
    async def init(self):
        """Инициализация клиента."""
        self.session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=30)
        )
        
        if self.secret_key:
            self._init_signing_key()
            
        logger.info("DMarket API клиент инициализирован")
    
    async def close(self):
        """Закрытие клиента."""
        if self.session:
            await self.session.close()
    
    def _init_signing_key(self):
        """Инициализация ключа подписи."""
        try:
            # DMarket secret key может быть:
            # - 64 hex символа (32 байта seed)
            # - 128 hex символов (64 байта = seed + public)
            secret_hex = self.secret_key.strip()
            
            if len(secret_hex) == 128:
                # Берем первые 32 байта (seed)
                seed_hex = secret_hex[:64]
            elif len(secret_hex) == 64:
                seed_hex = secret_hex
            else:
                raise ValueError(f"Invalid secret key length: {len(secret_hex)}")
            
            seed_bytes = bytes.fromhex(seed_hex)
            self._signing_key = SigningKey(seed_bytes)
            
            logger.debug("Ed25519 signing key initialized")
            
        except Exception as e:
            logger.error(f"Failed to init signing key: {e}")
            self._signing_key = None
    
    def _sign_request(self, method: str, path: str, body: str = '') -> Dict[str, str]:
        """
        Подпись запроса по спецификации DMarket.
        
        Формат: METHOD + PATH + BODY + TIMESTAMP
        """
        if not self._signing_key:
            raise ValueError("Signing key not initialized")
        
        timestamp = str(int(time.time()))
        
        # Строка для подписи: METHOD + PATH + BODY + TIMESTAMP
        string_to_sign = method.upper() + path + body + timestamp
        
        # Подписываем
        signed = self._signing_key.sign(string_to_sign.encode())
        signature = signed.signature.hex()
        
        return {
            'X-Api-Key': self.public_key,
            'X-Request-Sign': f'dmar ed25519 {signature}',
            'X-Sign-Date': timestamp,
            'Content-Type': 'application/json',
            'Accept': 'application/json'
        }
    
    async def _request(self, method: str, path: str, 
                       params: Dict = None, body: Dict = None,
                       signed: bool = True) -> Dict:
        """
        Выполнение HTTP запроса к DMarket API.
        
        Args:
            method: HTTP метод (GET, POST, DELETE, PATCH)
            path: Путь API (например, /account/v1/balance)
            params: Query параметры
            body: Тело запроса (для POST/PATCH)
            signed: Требуется ли подпись
            
        Returns:
            JSON ответ
        """
        # Формируем URL
        url = self.BASE_URL + path
        
        # Query string
        query_string = ''
        if params:
            query_string = '?' + urlencode(params)
            url += query_string
        
        # Body
        body_str = ''
        if body:
            body_str = json.dumps(body, separators=(',', ':'))
        
        # Headers
        if signed and self._signing_key:
            # Путь для подписи включает query string
            sign_path = path + query_string
            headers = self._sign_request(method, sign_path, body_str)
        else:
            headers = {
                'X-Api-Key': self.public_key,
                'Content-Type': 'application/json',
                'Accept': 'application/json'
            }
        
        # Выполняем запрос
        try:
            async with self.session.request(
                method=method,
                url=url,
                headers=headers,
                data=body_str if body_str else None
            ) as resp:
                
                response_text = await resp.text()
                
                if resp.status == 200:
                    if response_text:
                        return json.loads(response_text)
                    return {}
                elif resp.status == 204:
                    return {}
                else:
                    logger.error(f"DMarket API error: {resp.status} - {response_text[:200]}")
                    return {'error': True, 'status': resp.status, 'message': response_text}
                    
        except Exception as e:
            logger.error(f"DMarket request failed: {e}")
            return {'error': True, 'message': str(e)}

    # ==================== ACCOUNT ====================
    
    async def get_balance(self) -> Dict[str, float]:
        """
        Получение баланса аккаунта.
        
        Returns:
            {'usd': float, 'dmc': float}
        """
        result = await self._request('GET', '/account/v1/balance')
        
        if result.get('error'):
            return {'usd': 0.0, 'dmc': 0.0}
        
        # Баланс в центах, конвертируем в доллары
        return {
            'usd': float(result.get('usd', 0)) / 100,
            'dmc': float(result.get('dmc', 0)) / 100
        }
    
    async def get_user_profile(self) -> Dict:
        """Получение профиля пользователя."""
        return await self._request('GET', '/account/v1/user')

    # ==================== MARKET ====================
    
    async def get_market_items(
        self,
        game: str = 'rust',
        limit: int = 100,
        offset: int = 0,
        order_by: str = 'best_deal',
        order_dir: str = 'desc',
        title: str = None,
        price_from: int = None,
        price_to: int = None,
        currency: str = 'USD'
    ) -> List[Dict]:
        """
        Получение предметов с маркета.
        
        Args:
            game: Игра ('rust', 'csgo', 'dota2', 'tf2')
            limit: Количество (макс 100)
            offset: Смещение для пагинации
            order_by: Сортировка ('best_deal', 'price', 'title')
            order_dir: Направление ('asc', 'desc')
            title: Поиск по названию
            price_from: Мин. цена в центах
            price_to: Макс. цена в центах
            currency: Валюта
            
        Returns:
            Список предметов
        """
        # Правильные Game ID для DMarket
        game_ids = {
            'rust': 'rust',      # Rust использует 'rust'
            'csgo': 'a8db',      # CS2
            'cs2': 'a8db',
            'dota2': '9a92',
            'tf2': 'tf2'
        }
        
        params = {
            'gameId': game_ids.get(game, 'rust'),
            'limit': str(limit),
            'offset': str(offset),
            'orderBy': order_by,
            'orderDir': order_dir,
            'currency': currency
        }
        
        if title:
            params['title'] = title
        if price_from:
            params['priceFrom'] = str(price_from)
        if price_to:
            params['priceTo'] = str(price_to)
        
        result = await self._request('GET', '/exchange/v1/market/items', params=params, signed=False)
        
        if result.get('error'):
            return []
        
        return result.get('objects', [])
    
    async def get_item_offers(self, item_id: str) -> List[Dict]:
        """Получение офферов для конкретного предмета."""
        params = {'itemId': item_id}
        result = await self._request('GET', '/exchange/v1/offers', params=params)
        return result.get('objects', []) if not result.get('error') else []

    # ==================== USER INVENTORY ====================
    
    async def get_user_inventory(
        self,
        game: str = 'rust',
        limit: int = 100,
        offset: int = 0
    ) -> List[Dict]:
        """
        Получение инвентаря пользователя на DMarket.
        
        Returns:
            Список предметов в инвентаре
        """
        game_ids = {
            'rust': 'rust',
            'csgo': 'a8db',
            'cs2': 'a8db',
            'dota2': '9a92',
            'tf2': 'tf2'
        }
        
        params = {
            'GameID': game_ids.get(game, 'rust'),
            'Limit': str(limit),
            'Offset': str(offset),
            'BasicFilters.InMarket': 'false'
        }
        
        result = await self._request('GET', '/marketplace-api/v1/user-inventory', params=params)
        
        if result.get('error'):
            return []
        
        return result.get('Items', [])
    
    async def get_user_offers(self, limit: int = 100) -> List[Dict]:
        """Получение активных офферов пользователя (выставленных на продажу)."""
        params = {'Limit': str(limit)}
        result = await self._request('GET', '/marketplace-api/v1/user-offers', params=params)
        return result.get('Items', []) if not result.get('error') else []

    # ==================== TRADING ====================
    
    async def buy_item(self, offer_id: str, price: Dict) -> Dict:
        """
        Покупка предмета по offer ID.
        
        Args:
            offer_id: ID оффера
            price: {'amount': cents, 'currency': 'USD'}
            
        Returns:
            Результат покупки
        """
        body = {
            'offerId': offer_id,
            'price': price
        }
        
        result = await self._request('POST', '/exchange/v1/offers/buy', body=body)
        
        if result.get('error'):
            logger.error(f"Buy failed: {result}")
            return {'success': False, 'error': result.get('message', 'Unknown error')}
        
        logger.info(f"Item purchased: {offer_id}")
        return {'success': True, 'data': result}
    
    async def create_sell_offer(
        self,
        asset_id: str,
        price_usd: float
    ) -> Dict:
        """
        Выставление предмета на продажу.
        
        Args:
            asset_id: ID предмета из инвентаря
            price_usd: Цена в долларах
            
        Returns:
            Результат создания оффера
        """
        price_cents = int(price_usd * 100)
        
        body = {
            'Offers': [{
                'AssetID': asset_id,
                'Price': {
                    'Currency': 'USD',
                    'Amount': price_cents
                }
            }]
        }
        
        result = await self._request('POST', '/marketplace-api/v1/user-offers/create', body=body)
        
        if result.get('error'):
            logger.error(f"Create offer failed: {result}")
            return {'success': False, 'error': result.get('message', 'Unknown error')}
        
        logger.info(f"Offer created for asset {asset_id} at ${price_usd}")
        return {'success': True, 'data': result}
    
    async def edit_offer_price(self, offer_id: str, new_price_usd: float) -> Dict:
        """Изменение цены оффера."""
        price_cents = int(new_price_usd * 100)
        
        body = {
            'Offers': [{
                'OfferID': offer_id,
                'Price': {
                    'Currency': 'USD',
                    'Amount': price_cents
                }
            }]
        }
        
        result = await self._request('POST', '/marketplace-api/v1/user-offers/edit', body=body)
        return {'success': not result.get('error'), 'data': result}
    
    async def delete_offers(self, offer_ids: List[str]) -> Dict:
        """Удаление офферов (снятие с продажи)."""
        body = {'OfferID': offer_ids}
        result = await self._request('DELETE', '/marketplace-api/v1/user-offers', body=body)
        return {'success': not result.get('error'), 'data': result}

    # ==================== TARGETS (Buy Orders) ====================
    
    async def create_target(
        self,
        title: str,
        price_usd: float,
        amount: int = 1,
        game: str = 'rust',
        attrs: Dict = None
    ) -> Dict:
        """
        Создание таргета (ордера на покупку).
        
        Args:
            title: Название предмета
            price_usd: Цена в долларах
            amount: Количество
            game: Игра
            attrs: Дополнительные атрибуты (phase, floatPartValue, paintSeed)
            
        Returns:
            Результат создания таргета
        """
        game_ids = {
            'rust': 'rust',
            'csgo': 'a8db',
            'cs2': 'a8db',
            'dota2': '9a92',
            'tf2': 'tf2'
        }
        price_cents = int(price_usd * 100)
        
        body = {
            'GameID': game_ids.get(game, 'a8db'),
            'Targets': [{
                'Title': title,
                'Amount': amount,
                'Price': {
                    'Currency': 'USD',
                    'Amount': price_cents
                }
            }]
        }
        
        # Добавляем атрибуты если есть (phase, float, paintSeed)
        if attrs:
            body['Targets'][0]['Attrs'] = attrs
        
        result = await self._request('POST', '/marketplace-api/v1/user-targets/create', body=body)
        
        if result.get('error'):
            return {'success': False, 'error': result.get('message')}
        
        logger.info(f"Target created: {title} at ${price_usd}")
        return {'success': True, 'data': result}
    
    async def get_user_targets(self, limit: int = 100) -> List[Dict]:
        """Получение активных таргетов пользователя."""
        params = {'Limit': str(limit)}
        result = await self._request('GET', '/marketplace-api/v1/user-targets', params=params)
        return result.get('Items', []) if not result.get('error') else []
    
    async def delete_targets(self, target_ids: List[str]) -> Dict:
        """Удаление таргетов."""
        body = {'TargetID': target_ids}
        result = await self._request('DELETE', '/marketplace-api/v1/user-targets', body=body)
        return {'success': not result.get('error'), 'data': result}

    # ==================== DEPOSITS/WITHDRAWALS ====================
    
    async def get_deposit_status(self) -> Dict:
        """Статус депозита предметов."""
        return await self._request('GET', '/marketplace-api/v1/deposit-status')
    
    async def withdraw_to_steam(self, asset_ids: List[str]) -> Dict:
        """
        Вывод предметов в Steam.
        
        Args:
            asset_ids: Список ID предметов для вывода
        """
        body = {'AssetID': asset_ids}
        result = await self._request('POST', '/marketplace-api/v1/withdraw-assets', body=body)
        return {'success': not result.get('error'), 'data': result}

    # ==================== HELPERS ====================
    
    def parse_item_price(self, item: Dict) -> float:
        """Извлечение цены из объекта предмета."""
        try:
            price_data = item.get('price', {})
            if isinstance(price_data, dict):
                return float(price_data.get('USD', 0)) / 100
            return 0.0
        except:
            return 0.0
    
    def is_configured(self) -> bool:
        """Проверка, настроен ли API."""
        return bool(self.public_key and self.secret_key and self._signing_key)


# Синглтон для удобства
_dmarket_api: Optional[DMarketAPI] = None

async def get_dmarket_api() -> DMarketAPI:
    """Получение глобального экземпляра DMarket API."""
    global _dmarket_api
    if _dmarket_api is None:
        _dmarket_api = DMarketAPI()
        await _dmarket_api.init()
    return _dmarket_api
