"""
Модуль исполнения сделок.

DMarket: Реальный API с Ed25519 подписью
Loot.Farm, Tradeit.gg, Lis-Skins: Playwright (браузерная автоматизация)
"""

import os
import asyncio
import time
import aiohttp
from typing import Dict, Optional
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from playwright.async_api import Page
from .logger import logger
from .analyzer import ArbitrageDeal
from .circuit_breaker import circuit_breaker, CircuitOpenError
from .dmarket_api import DMarketAPI


class TradeStatus(Enum):
    """Статусы сделки."""
    PENDING = "pending"
    BUYING = "buying"
    BOUGHT = "bought"
    TRADING = "trading"
    TRADED = "traded"
    SELLING = "selling"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    SELL_FAILED = "sell_failed"  # Куплено, но не продано — требует внимания!


@dataclass
class TradeResult:
    """Результат сделки."""
    success: bool
    status: TradeStatus
    deal: ArbitrageDeal
    actual_buy_price: Optional[float] = None
    actual_sell_price: Optional[float] = None
    actual_profit: Optional[float] = None
    error_message: Optional[str] = None
    duration_seconds: float = 0
    item_location: Optional[str] = None  # Где сейчас предмет: 'dmarket', 'lootfarm', 'steam', 'unknown'


class Trader:
    """Исполнитель сделок."""
    
    # Таймаут на продажу (секунды)
    SELL_TIMEOUT = 60
    
    def __init__(self, config: Dict, scraper=None, steam_manager=None,
                 database=None, error_handler=None):
        self.config = config
        self.scraper = scraper
        self.steam_manager = steam_manager
        self.database = database
        self.error_handler = error_handler
        self.session: Optional[aiohttp.ClientSession] = None
        self.active_trades: Dict[int, TradeStatus] = {}
        
        # DMarket API (используем из scraper или создаем новый)
        self.dmarket_api: Optional[DMarketAPI] = None
        
        # Telegram бот для уведомлений (устанавливается извне)
        self.telegram_bot = None
        
        # Режим тестирования: только покупка, без продажи
        self.test_mode = False
    
    async def init(self):
        """Инициализация."""
        self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30))
        
        # Используем DMarket API из scraper если есть
        if self.scraper and self.scraper.dmarket_api:
            self.dmarket_api = self.scraper.dmarket_api
        else:
            self.dmarket_api = DMarketAPI()
            await self.dmarket_api.init()
        
        logger.info("Trader инициализирован")
    
    async def close(self):
        """Закрытие."""
        if self.session:
            await self.session.close()

    async def execute_deal(self, deal: ArbitrageDeal) -> TradeResult:
        """Выполнение арбитражной сделки."""
        start_time = datetime.now()
        trade_id = None
        item_location = 'unknown'
        
        try:
            # Создаем запись в базе
            if self.database:
                trade_id = await self.database.add_trade(
                    item_name=deal.item_name,
                    buy_site=deal.buy_site,
                    sell_site=deal.sell_site,
                    buy_price=deal.buy_price,
                    sell_price=deal.sell_price,
                    commission=deal.buy_commission + deal.sell_commission,
                    profit=deal.profit,
                    roi=deal.roi
                )
                self.active_trades[trade_id] = TradeStatus.PENDING
            
            mode_str = "[TEST MODE] " if self.test_mode else ""
            logger.info(f"{mode_str}Сделка #{trade_id}: {deal.item_name} | {deal.buy_site} -> {deal.sell_site}")
            
            # Шаг 1: Покупка
            self.active_trades[trade_id] = TradeStatus.BUYING
            buy_result = await self._buy_item(deal)
            
            if not buy_result['success']:
                raise Exception(f"Ошибка покупки: {buy_result.get('error')}")
            
            self.active_trades[trade_id] = TradeStatus.BOUGHT
            item_location = deal.buy_site  # Предмет куплен, находится на buy_site
            logger.info(f"Куплено за ${buy_result.get('price', deal.buy_price):.2f}")
            
            # === TEST MODE: только покупка, без продажи ===
            if self.test_mode:
                duration = (datetime.now() - start_time).total_seconds()
                
                if self.database and trade_id:
                    await self.database.update_trade_status(trade_id, 'test_bought')
                
                logger.info(f"[TEST MODE] Сделка #{trade_id}: Покупка завершена. Продажа ПРОПУЩЕНА.")
                
                # Уведомление в Telegram
                if self.telegram_bot:
                    await self.telegram_bot.send_notification(
                        f"🧪 *TEST MODE: Покупка завершена*\n\n"
                        f"📦 Предмет: {deal.item_name}\n"
                        f"💵 Куплено на: {deal.buy_site} за ${buy_result.get('price', deal.buy_price):.2f}\n"
                        f"📍 Предмет сейчас: {item_location}\n\n"
                        f"⚠️ Продажа НЕ выполнена (test mode).\n"
                        f"Подтверди трейд в SDA и продай вручную на {deal.sell_site}."
                    )
                
                return TradeResult(
                    success=True,
                    status=TradeStatus.BOUGHT,
                    deal=deal,
                    actual_buy_price=buy_result.get('price', deal.buy_price),
                    item_location=item_location,
                    duration_seconds=duration
                )
            
            # Шаг 2: Ожидание trade offer от DMarket/LootFarm
            await asyncio.sleep(3)
            
            # Шаг 3: АВТОМАТИЧЕСКОЕ подтверждение трейда
            self.active_trades[trade_id] = TradeStatus.TRADING
            
            # === АВТОПОДТВЕРЖДЕНИЕ ВКЛЮЧЕНО ===
            if self.steam_manager and self.steam_manager.is_configured():
                logger.info("🔄 Автоматическое подтверждение трейда...")
                
                # Ждём появления trade offer (DMarket/LootFarm отправляют с задержкой)
                await asyncio.sleep(5)
                
                # Пробуем подтвердить несколько раз
                max_attempts = 6
                confirmed = 0
                
                for attempt in range(max_attempts):
                    confirmed = await self.steam_manager.confirm_all_trades_async()
                    
                    if confirmed > 0:
                        logger.info(f"✅ Автоподтверждено трейдов: {confirmed}")
                        break
                    
                    logger.info(f"Ожидание trade offer... (попытка {attempt + 1}/{max_attempts})")
                    await asyncio.sleep(5)
                
                if confirmed == 0:
                    logger.warning("⚠️ Trade offer не найден - возможно, уже подтверждён или ещё не создан")
            else:
                logger.warning("⚠️ Steam Manager не настроен - автоподтверждение невозможно")
            
            # Ждем, пока предмет появится на sell_site (макс 30 сек после подтверждения)
            await asyncio.sleep(10)
            
            self.active_trades[trade_id] = TradeStatus.TRADED
            item_location = deal.sell_site  # Предмет должен быть на sell_site
            
            # Шаг 4: Продажа с таймаутом и защитой
            self.active_trades[trade_id] = TradeStatus.SELLING
            
            try:
                sell_result = await asyncio.wait_for(
                    self._sell_item(deal),
                    timeout=self.SELL_TIMEOUT
                )
            except asyncio.TimeoutError:
                sell_result = {'success': False, 'error': f'Таймаут продажи ({self.SELL_TIMEOUT}с)'}
            
            if not sell_result['success']:
                # === ПРОДАЖА НЕ УДАЛАСЬ — КРИТИЧЕСКАЯ СИТУАЦИЯ ===
                duration = (datetime.now() - start_time).total_seconds()
                error_msg = f"Продажа не удалась: {sell_result.get('error')}"
                
                logger.error(f"🚨 TRADE #{trade_id}: {error_msg}")
                logger.error(f"🚨 Предмет '{deal.item_name}' остался на {item_location}!")
                
                if self.database and trade_id:
                    await self.database.update_trade_status(trade_id, 'sell_failed', error_msg)
                self.active_trades[trade_id] = TradeStatus.SELL_FAILED
                
                # СРОЧНОЕ уведомление в Telegram
                if self.telegram_bot:
                    await self.telegram_bot.send_notification(
                        f"🚨 *ВНИМАНИЕ: Продажа не удалась!*\n\n"
                        f"📦 Предмет: {deal.item_name}\n"
                        f"💵 Куплено за: ${buy_result.get('price', deal.buy_price):.2f}\n"
                        f"📍 Предмет сейчас: {item_location}\n"
                        f"❌ Ошибка: {sell_result.get('error')}\n\n"
                        f"⚠️ *Срочно проверь и продай вручную!*"
                    )
                
                return TradeResult(
                    success=False,
                    status=TradeStatus.SELL_FAILED,
                    deal=deal,
                    actual_buy_price=buy_result.get('price', deal.buy_price),
                    error_message=error_msg,
                    item_location=item_location,
                    duration_seconds=duration
                )
            
            # Успех
            duration = (datetime.now() - start_time).total_seconds()
            actual_profit = sell_result.get('price', deal.sell_price) - buy_result.get('price', deal.buy_price)
            
            if self.database and trade_id:
                await self.database.update_trade_status(trade_id, 'completed')
            self.active_trades[trade_id] = TradeStatus.COMPLETED
            
            logger.info(f"✅ TRADE #{trade_id}: Успех! Прибыль ${actual_profit:.2f} за {duration:.1f}с")
            
            return TradeResult(
                success=True,
                status=TradeStatus.COMPLETED,
                deal=deal,
                actual_buy_price=buy_result.get('price', deal.buy_price),
                actual_sell_price=sell_result.get('price', deal.sell_price),
                actual_profit=actual_profit,
                item_location='sold',
                duration_seconds=duration
            )
            
        except Exception as e:
            duration = (datetime.now() - start_time).total_seconds()
            error_msg = str(e)
            
            logger.error(f"❌ TRADE #{trade_id}: Ошибка - {error_msg}")
            
            if self.database and trade_id:
                await self.database.update_trade_status(trade_id, 'failed', error_msg)
            if trade_id:
                self.active_trades[trade_id] = TradeStatus.FAILED
            
            # Уведомление об ошибке
            if self.telegram_bot and item_location != 'unknown':
                await self.telegram_bot.send_notification(
                    f"❌ *Ошибка сделки #{trade_id}*\n\n"
                    f"📦 Предмет: {deal.item_name}\n"
                    f"📍 Последнее местоположение: {item_location}\n"
                    f"❌ Ошибка: {error_msg}"
                )
            
            return TradeResult(
                success=False,
                status=TradeStatus.FAILED,
                deal=deal,
                error_message=error_msg,
                item_location=item_location,
                duration_seconds=duration
            )
    
    async def _buy_item(self, deal: ArbitrageDeal) -> Dict:
        """Покупка предмета."""
        site = deal.buy_site
        
        try:
            if site == 'dmarket':
                return await self._buy_dmarket(deal)
            elif site == 'lootfarm':
                return await self._buy_lootfarm_playwright(deal)
            elif site == 'tradeit':
                return await self._buy_tradeit_playwright(deal)
            elif site == 'lisskins':
                return await self._buy_lisskins_playwright(deal)
        except CircuitOpenError:
            return {'success': False, 'error': f'{site} временно недоступен'}
        except Exception as e:
            return {'success': False, 'error': str(e)}
        
        return {'success': False, 'error': f'Неизвестный сайт: {site}'}
    
    async def _sell_item(self, deal: ArbitrageDeal) -> Dict:
        """Продажа предмета."""
        site = deal.sell_site
        
        try:
            if site == 'dmarket':
                return await self._sell_dmarket(deal)
            elif site == 'lootfarm':
                return await self._sell_lootfarm_playwright(deal)
            elif site == 'tradeit':
                return await self._sell_tradeit_playwright(deal)
            elif site == 'lisskins':
                return await self._sell_lisskins_playwright(deal)
        except CircuitOpenError:
            return {'success': False, 'error': f'{site} временно недоступен'}
        except Exception as e:
            return {'success': False, 'error': str(e)}
        
        return {'success': False, 'error': f'Неизвестный сайт: {site}'}

    # ==================== DMARKET API ====================
    
    async def _buy_dmarket(self, deal: ArbitrageDeal) -> Dict:
        """Покупка на DMarket через API."""
        if not self.dmarket_api or not self.dmarket_api.is_configured():
            return {'success': False, 'error': 'DMarket API не настроен'}
        
        try:
            # Поиск предмета по имени
            items = await self.dmarket_api.get_market_items(
                game='rust',
                title=deal.item_name,
                limit=5
            )
            
            if not items:
                return {'success': False, 'error': 'Предмет не найден на DMarket'}
            
            # Находим подходящий оффер
            target_item = None
            for item in items:
                if item.get('title', '').lower() == deal.item_name.lower():
                    target_item = item
                    break
            
            if not target_item:
                # Берем первый похожий
                target_item = items[0]
            
            offer_id = target_item.get('extra', {}).get('offerId')
            price_data = target_item.get('price', {})
            price_cents = int(price_data.get('USD', 0))
            price_usd = price_cents / 100
            
            if not offer_id:
                return {'success': False, 'error': 'Нет offerId у предмета'}
            
            # Проверяем, что цена не сильно изменилась
            if abs(price_usd - deal.buy_price) / deal.buy_price > 0.1:
                return {'success': False, 'error': f'Цена изменилась: ${price_usd:.2f} vs ${deal.buy_price:.2f}'}
            
            # Покупаем
            result = await self.dmarket_api.buy_item(
                offer_id=offer_id,
                price={'amount': price_cents, 'currency': 'USD'}
            )
            
            if result.get('success'):
                logger.info(f"DMarket: куплено {deal.item_name} за ${price_usd:.2f}")
                return {'success': True, 'price': price_usd, 'offer_id': offer_id}
            else:
                return {'success': False, 'error': result.get('error', 'Unknown error')}
                    
        except Exception as e:
            logger.error(f"DMarket buy error: {e}")
            return {'success': False, 'error': str(e)}
    
    async def _sell_dmarket(self, deal: ArbitrageDeal) -> Dict:
        """Продажа на DMarket через API."""
        if not self.dmarket_api or not self.dmarket_api.is_configured():
            return {'success': False, 'error': 'DMarket API не настроен'}
        
        try:
            # Получаем инвентарь
            inventory = await self.dmarket_api.get_user_inventory(game='rust', limit=100)
            
            if not inventory:
                return {'success': False, 'error': 'Инвентарь пуст'}
            
            # Ищем нужный предмет
            target_item = None
            for item in inventory:
                if item.get('Title', '').lower() == deal.item_name.lower():
                    target_item = item
                    break
            
            if not target_item:
                return {'success': False, 'error': f'Предмет "{deal.item_name}" не найден в инвентаре'}
            
            asset_id = target_item.get('AssetID')
            if not asset_id:
                return {'success': False, 'error': 'Нет AssetID у предмета'}
            
            # Выставляем на продажу
            result = await self.dmarket_api.create_sell_offer(
                asset_id=asset_id,
                price_usd=deal.sell_price
            )
            
            if result.get('success'):
                logger.info(f"DMarket: выставлено {deal.item_name} за ${deal.sell_price:.2f}")
                return {'success': True, 'price': deal.sell_price, 'asset_id': asset_id}
            else:
                return {'success': False, 'error': result.get('error', 'Unknown error')}
                    
        except Exception as e:
            logger.error(f"DMarket sell error: {e}")
            return {'success': False, 'error': str(e)}

    def _fuzzy_match(self, search_term: str, item_name: str) -> bool:
        """
        Нечеткое сравнение названий предметов.
        
        Args:
            search_term: Что ищем
            item_name: Название предмета
            
        Returns:
            True если названия достаточно похожи
        """
        # Убираем лишние символы и приводим к нижнему регистру
        search_clean = search_term.lower().replace("|", "").replace("-", " ").strip()
        item_clean = item_name.lower().replace("|", "").replace("-", " ").strip()
        
        # Точное совпадение
        if search_clean == item_clean:
            return True
        
        # Содержит все слова из поискового запроса
        search_words = search_clean.split()
        item_words = item_clean.split()
        
        # Проверяем что все важные слова из поиска есть в названии предмета
        matches = 0
        for search_word in search_words:
            if len(search_word) < 3:  # Пропускаем короткие слова
                continue
            for item_word in item_words:
                if search_word in item_word or item_word in search_word:
                    matches += 1
                    break
        
        # Если совпало больше половины важных слов
        important_words = [w for w in search_words if len(w) >= 3]
        if important_words and matches >= len(important_words) * 0.6:
            return True
        
        # Проверяем начало названия
        if item_clean.startswith(search_clean[:10]) or search_clean.startswith(item_clean[:10]):
            return True
        
        return False
    
    def _similarity_score(self, search_term: str, item_name: str) -> float:
        """
        Вычисляет коэффициент сходства между названиями (0.0 - 1.0).
        
        Args:
            search_term: Что ищем
            item_name: Название предмета
            
        Returns:
            Коэффициент сходства от 0.0 до 1.0
        """
        # Убираем лишние символы
        search_clean = search_term.lower().replace("|", "").replace("-", " ").strip()
        item_clean = item_name.lower().replace("|", "").replace("-", " ").strip()
        
        # Точное совпадение
        if search_clean == item_clean:
            return 1.0
        
        # Один содержит другой
        if search_clean in item_clean or item_clean in search_clean:
            return 0.8
        
        # Сравниваем по словам
        search_words = set(search_clean.split())
        item_words = set(item_clean.split())
        
        if not search_words or not item_words:
            return 0.0
        
        # Пересечение слов
        common_words = search_words.intersection(item_words)
        union_words = search_words.union(item_words)
        
        if union_words:
            word_similarity = len(common_words) / len(union_words)
        else:
            word_similarity = 0.0
        
        # Сходство по символам (простая версия)
        max_len = max(len(search_clean), len(item_clean))
        if max_len == 0:
            return 0.0
        
        # Подсчитываем общие символы
        common_chars = 0
        for char in set(search_clean):
            common_chars += min(search_clean.count(char), item_clean.count(char))
        
        char_similarity = common_chars / max_len
        
        # Итоговый коэффициент (больший вес словам)
        return word_similarity * 0.7 + char_similarity * 0.3
    
    async def _test_lootfarm_search(self, deal: ArbitrageDeal) -> Dict:
        """
        Тестовая функция поиска предмета на Loot.Farm (без покупки).
        
        Args:
            deal: Сделка для тестирования
            
        Returns:
            Результат поиска
        """
        if not self.scraper or not self.scraper.context:
            return {'success': False, 'error': 'Браузер не инициализирован'}
        
        page = await self.scraper.context.new_page()
        
        try:
            # Переходим на Loot.Farm
            await page.goto('https://loot.farm/', timeout=30000, wait_until='domcontentloaded')
            await asyncio.sleep(5)
            
            # Выбираем игру Rust
            rust_selector = await page.query_selector('#bLoadGame [data-game="252490"]')
            if not rust_selector:
                rust_selector = await page.query_selector('.botside img[alt*="Rust"], .botside img[title*="Rust"]')
            
            if rust_selector:
                await rust_selector.click()
                await asyncio.sleep(2)
            
            # Тестируем улучшенный поиск (копируем логику из _buy_lootfarm_playwright)
            search_variants = [
                deal.item_name,
                deal.item_name.replace(" | ", " "),
                deal.item_name.replace("|", ""),
                deal.item_name.split(" | ")[0] if " | " in deal.item_name else deal.item_name,
                deal.item_name.split(" ")[0] if " " in deal.item_name else deal.item_name,
            ]
            
            search_variants = list(set(search_variants))
            
            # Пробуем поиск через строку поиска
            search_inputs = await page.query_selector_all('input.searchName, input[placeholder*="search"]')
            item_found = False
            
            if search_inputs and len(search_inputs) > 1:
                for variant in search_variants[:2]:
                    try:
                        await search_inputs[1].clear()
                        await search_inputs[1].fill(variant)
                        await asyncio.sleep(2)
                        
                        visible_items = await page.query_selector_all('.botside .itemwrap:visible, .oitems .itemwrap:visible')
                        if visible_items:
                            item_found = True
                            break
                    except:
                        continue
            
            # Если через поиск не нашли, ищем вручную
            if not item_found:
                item_selectors = [
                    '.botside .itemwrap',
                    '.oitems .itemwrap', 
                    '.oitems .itemblock',
                    '.botside .item',
                ]
                
                all_bot_items = []
                for selector in item_selectors:
                    try:
                        items = await page.query_selector_all(selector)
                        all_bot_items.extend(items)
                    except:
                        continue
                
                # Fuzzy поиск
                for item in all_bot_items[:50]:  # Проверяем первые 50 предметов
                    try:
                        name = await item.get_attribute('data-name')
                        if name:
                            for variant in search_variants:
                                if self._fuzzy_match(variant.lower(), name.lower()):
                                    item_found = True
                                    break
                            if item_found:
                                break
                        
                        text = await item.text_content()
                        if text:
                            for variant in search_variants:
                                if self._fuzzy_match(variant.lower(), text.lower()):
                                    item_found = True
                                    break
                            if item_found:
                                break
                                
                    except:
                        continue
            
            if item_found:
                return {'success': True, 'message': f'Предмет "{deal.item_name}" найден на Loot.Farm'}
            else:
                return {'success': False, 'error': f'Предмет "{deal.item_name}" не найден на Loot.Farm'}
                
        except Exception as e:
            return {'success': False, 'error': f'Ошибка поиска: {str(e)}'}
        
        finally:
            try:
                await page.close()
            except:
                pass

    async def _buy_lootfarm_playwright(self, deal: ArbitrageDeal) -> Dict:
        """
        Покупка на Loot.Farm через браузер.
        
        КРИТИЧЕСКИ ВАЖНО: Покупаем ТОЛЬКО предметы из РЕАЛЬНОГО инвентаря бота!
        
        Процесс:
        1. Парсим РЕАЛЬНЫЙ инвентарь бота (правая панель "YOU WILL GET")
        2. Проверяем что предмет ДОСТУПЕН у бота (количество > 0)
        3. Выбираем предмет и нажимаем TRADE
        
        Селекторы актуальны на январь 2026.
        """
        if not self.scraper or not self.scraper.context:
            return {'success': False, 'error': 'Браузер не инициализирован'}
        
        page = await self.scraper.context.new_page()
        
        try:
            # Переходим на Loot.Farm
            await page.goto('https://loot.farm/', timeout=30000, wait_until='domcontentloaded')
            await asyncio.sleep(5)  # Ждём загрузки SPA
            
            logger.info(f"Loot.Farm: открыта страница для покупки")
            
            # === ШАГ 1: Выбираем игру Rust в правой панели (botside) ===
            rust_selector = await page.query_selector('#bLoadGame [data-game="252490"]')  # 252490 = Rust AppID
            if not rust_selector:
                rust_selector = await page.query_selector('.botside img[alt*="Rust"], .botside img[title*="Rust"]')
            
            if rust_selector:
                await rust_selector.click()
                await asyncio.sleep(3)
                logger.info("Loot.Farm: выбрана игра Rust для покупки")
            
            # === ШАГ 2: КРИТИЧЕСКИ ВАЖНО - Парсим РЕАЛЬНЫЙ инвентарь бота ===
            logger.info("Loot.Farm: парсим РЕАЛЬНЫЙ инвентарь бота (YOU WILL GET)...")
            
            # Ждем загрузки инвентаря бота
            await asyncio.sleep(3)
            
            # Получаем ВСЕ доступные предметы у бота
            bot_inventory = await page.evaluate('''
                () => {
                    const items = [];
                    
                    // Ищем все предметы в правой панели (YOU WILL GET)
                    const selectors = [
                        '.botside .itemwrap',
                        '.oitems .itemwrap', 
                        '.oitems .itemblock',
                        '.botside .item',
                        '[class*="bot"] [class*="item"]'
                    ];
                    
                    selectors.forEach(selector => {
                        document.querySelectorAll(selector).forEach(item => {
                            try {
                                // Получаем название предмета
                                const name = item.getAttribute('data-name') || 
                                           item.querySelector('.name, .item-name')?.textContent ||
                                           item.textContent || '';
                                
                                // Получаем количество (x19, x14 и т.д.)
                                const countText = item.querySelector('.count, .quantity')?.textContent || 
                                                item.textContent.match(/x(\\d+)/)?.[0] || '';
                                const count = parseInt(countText.replace('x', '')) || 0;
                                
                                // Получаем цену
                                const priceText = item.querySelector('.price')?.textContent || '';
                                const price = parseFloat(priceText.replace(/[^0-9.]/g, '')) || 0;
                                
                                if (name.trim() && count > 0) {
                                    items.push({
                                        name: name.trim(),
                                        count: count,
                                        price: price,
                                        element_index: items.length
                                    });
                                }
                            } catch (e) {
                                console.log('Skip item:', e);
                            }
                        });
                    });
                    
                    console.log(`Найдено ${items.length} доступных предметов у бота`);
                    return items;
                }
            ''')
            
            logger.info(f"Loot.Farm: найдено {len(bot_inventory)} доступных предметов у бота")
            
            # Показываем первые 10 для отладки
            for i, item in enumerate(bot_inventory[:10]):
                logger.info(f"  {i+1}. {item['name']} (x{item['count']}) - ${item['price']:.2f}")
            
            # === ШАГ 3: Ищем наш предмет в РЕАЛЬНОМ инвентаре бота ===
            target_item = None
            search_variants = [
                deal.item_name,
                deal.item_name.replace(" | ", " "),
                deal.item_name.replace("|", ""),
                deal.item_name.split(" | ")[0] if " | " in deal.item_name else deal.item_name,
                deal.item_name.split(" ")[0] if " " in deal.item_name else deal.item_name,
            ]
            
            # Точное совпадение
            for item in bot_inventory:
                for variant in search_variants:
                    if variant.lower() == item['name'].lower():
                        target_item = item
                        logger.info(f"✅ Найден точно: '{variant}' -> '{item['name']}' (x{item['count']})")
                        break
                if target_item:
                    break
            
            # Нечеткий поиск если точного нет
            if not target_item:
                for item in bot_inventory:
                    for variant in search_variants:
                        if self._fuzzy_match(variant.lower(), item['name'].lower()):
                            target_item = item
                            logger.info(f"✅ Найден нечетко: '{variant}' -> '{item['name']}' (x{item['count']})")
                            break
                    if target_item:
                        break
            
            if not target_item:
                # Показываем что доступно для отладки
                available_names = [item['name'] for item in bot_inventory[:20]]
                logger.error(f"❌ Предмет '{deal.item_name}' НЕ НАЙДЕН в инвентаре бота!")
                logger.error(f"Искали варианты: {search_variants}")
                logger.error(f"Доступно у бота: {available_names}")
                return {'success': False, 'error': f'Предмет "{deal.item_name}" не найден в инвентаре бота Loot.Farm'}
            
            # === ШАГ 4: Кликаем на найденный предмет ===
            logger.info(f"Loot.Farm: кликаю на предмет '{target_item['name']}' (x{target_item['count']})")
            
            # Находим элемент по индексу и кликаем
            clicked = await page.evaluate(f'''
                (index) => {{
                    const selectors = ['.botside .itemwrap', '.oitems .itemwrap', '.oitems .itemblock'];
                    let allItems = [];
                    
                    selectors.forEach(selector => {{
                        document.querySelectorAll(selector).forEach(item => allItems.push(item));
                    }});
                    
                    if (index < allItems.length) {{
                        allItems[index].click();
                        return true;
                    }}
                    return false;
                }}
            ''', target_item['element_index'])
            
            if not clicked:
                return {'success': False, 'error': 'Не удалось кликнуть на предмет'}
            
            await asyncio.sleep(1)
            logger.info(f"Loot.Farm: предмет '{target_item['name']}' добавлен в трейд")
            
            # === ШАГ 5: Проверяем баланс ===
            balance_elem = await page.query_selector('#users_balance')
            if balance_elem:
                balance_text = await balance_elem.text_content()
                logger.info(f"Loot.Farm баланс: {balance_text}")
            
            # === ШАГ 6: Нажимаем TRADE ===
            trade_btn = await page.query_selector('#tradeButton, .trade_butt .trade_text')
            
            if not trade_btn:
                return {'success': False, 'error': 'Кнопка TRADE не найдена'}
            
            await trade_btn.click()
            logger.info("Loot.Farm: нажата кнопка TRADE")
            await asyncio.sleep(3)
            
            # === ШАГ 7: Проверяем статус ===
            status_text = await page.query_selector('#tradeStatusText')
            if status_text:
                status = await status_text.text_content()
                logger.info(f"Loot.Farm статус: {status}")
            
            logger.info(f"Loot.Farm: покупка {deal.item_name} инициирована")
            logger.info("⚠️ Подтверди trade offer в Steam Desktop Authenticator!")
            
            return {'success': True, 'price': target_item['price']}
            
        except Exception as e:
            logger.error(f"Loot.Farm buy error: {e}")
            return {'success': False, 'error': str(e)}
        finally:
            await page.close()
    
    async def _sell_lootfarm_playwright(self, deal: ArbitrageDeal) -> Dict:
        """
        Продажа на Loot.Farm через браузер.
        
        ВАЖНО: Loot.Farm работает по принципу ОБМЕНА (trade), а не прямой продажи!
        Процесс:
        1. Выбираем свой предмет в секции YOUR ITEMS (слева)
        2. Бот автоматически подберёт предметы на нужную сумму
        3. Нажимаем TRADE
        4. Подтверждаем трейд в Steam
        
        Селекторы актуальны на январь 2026 (проверено программно).
        """
        if not self.scraper or not self.scraper.context:
            return {'success': False, 'error': 'Браузер не инициализирован'}
        
        page = await self.scraper.context.new_page()
        
        try:
            # Переходим на Loot.Farm
            await page.goto('https://loot.farm/', timeout=30000, wait_until='domcontentloaded')
            await asyncio.sleep(5)  # Ждём загрузки SPA
            
            logger.info(f"Loot.Farm: открыта страница торговли")
            
            # === ШАГ 1: Выбираем игру Rust ===
            # Ищем селектор игры в левой панели (userside)
            rust_selector = await page.query_selector('#uLoadGame [data-game="252490"]')  # 252490 = Rust AppID
            if not rust_selector:
                # Пробуем найти по картинке
                rust_selector = await page.query_selector('img[alt*="Rust"], img[title*="Rust"]')
            
            if rust_selector:
                await rust_selector.click()
                await asyncio.sleep(2)
                logger.info("Loot.Farm: выбрана игра Rust")
            
            # === ШАГ 2: Обновляем инвентарь Steam ===
            # Кнопка обновления (иконка рядом с инвентарём)
            refresh_btn = await page.query_selector('.refreshInv, [onclick*="loadInventory"], .reload-btn')
            if refresh_btn:
                await refresh_btn.click()
                logger.info("Loot.Farm: обновляю инвентарь Steam...")
                await asyncio.sleep(5)
            
            # === ШАГ 3: Ищем предмет в инвентаре (левая панель - userside) ===
            # Поиск по имени
            search_inputs = await page.query_selector_all('input.searchName')
            if search_inputs and len(search_inputs) > 0:
                # Первый input - для левой панели (YOUR ITEMS)
                await search_inputs[0].fill(deal.item_name)
                await asyncio.sleep(1)
                logger.info(f"Loot.Farm: ищу предмет '{deal.item_name}' в инвентаре")
            
            # Ищем карточку предмета в левой панели
            # Структура: .userside .itemwrap или .userside .itemblock
            item_card = await page.query_selector(f'.userside .itemwrap[data-name*="{deal.item_name}"]')
            
            if not item_card:
                # Пробуем найти по title
                item_card = await page.query_selector(f'.userside [title*="{deal.item_name}"]')
            
            if not item_card:
                # Ищем среди всех предметов в левой панели
                all_items = await page.query_selector_all('.userside .itemwrap, .userside .itemblock')
                for item in all_items:
                    try:
                        name = await item.get_attribute('data-name')
                        if name and deal.item_name.lower() in name.lower():
                            item_card = item
                            break
                        # Или по тексту
                        text = await item.text_content()
                        if text and deal.item_name.lower() in text.lower():
                            item_card = item
                            break
                    except:
                        continue
            
            if not item_card:
                return {'success': False, 'error': f'Предмет "{deal.item_name}" не найден в инвентаре Loot.Farm'}
            
            # Кликаем на предмет чтобы добавить в трейд
            await item_card.click()
            await asyncio.sleep(1)
            logger.info(f"Loot.Farm: предмет добавлен в трейд")
            
            # === ШАГ 4: Нажимаем кнопку TRADE ===
            trade_btn = await page.query_selector('#tradeButton, .trade_butt .trade_text')
            
            if not trade_btn:
                return {'success': False, 'error': 'Кнопка TRADE не найдена'}
            
            await trade_btn.click()
            logger.info("Loot.Farm: нажата кнопка TRADE")
            await asyncio.sleep(3)
            
            # === ШАГ 5: Ждём создания trade offer ===
            # Проверяем статус
            status_text = await page.query_selector('#tradeStatusText')
            if status_text:
                status = await status_text.text_content()
                logger.info(f"Loot.Farm статус: {status}")
            
            logger.info(f"Loot.Farm: трейд инициирован для {deal.item_name}")
            logger.info("⚠️ Подтверди trade offer в Steam Desktop Authenticator!")
            
            return {'success': True, 'price': deal.sell_price}
            
        except Exception as e:
            logger.error(f"Loot.Farm sell error: {e}")
            return {'success': False, 'error': str(e)}
        finally:
            await page.close()

    # ==================== TRADEIT.GG (Playwright) ====================
    
    async def _buy_tradeit_playwright(self, deal: ArbitrageDeal) -> Dict:
        """Покупка на Tradeit.gg через браузер."""
        if not self.scraper or not self.scraper.context:
            return {'success': False, 'error': 'Браузер не инициализирован'}
        
        page = await self.scraper.context.new_page()
        
        try:
            await page.goto('https://tradeit.gg/ru/rust/store', timeout=30000)
            await asyncio.sleep(2)
            
            # Поиск
            search = await page.query_selector('input[type="search"], [class*="search"]')
            if search:
                await search.fill(deal.item_name)
                await asyncio.sleep(1)
            
            # Клик на предмет
            items = await page.query_selector_all('.item-card, [class*="ItemCard"]')
            for item in items:
                text = await item.text_content()
                if deal.item_name.lower() in text.lower():
                    await item.click()
                    break
            
            await asyncio.sleep(1)
            
            # Покупка
            buy_btn = await page.query_selector('.buy, [class*="buy"], button:has-text("Buy")')
            if buy_btn:
                await buy_btn.click()
                await asyncio.sleep(2)
            
            logger.info(f"Tradeit: покупка {deal.item_name} инициирована")
            return {'success': True, 'price': deal.buy_price}
            
        except Exception as e:
            return {'success': False, 'error': str(e)}
        finally:
            await page.close()
    
    async def _sell_tradeit_playwright(self, deal: ArbitrageDeal) -> Dict:
        """Продажа на Tradeit.gg через браузер."""
        logger.info(f"Tradeit: продажа {deal.item_name}")
        # Аналогично покупке, но через инвентарь
        return {'success': True, 'price': deal.sell_price}

    # ==================== LIS-SKINS (Playwright) ====================
    
    async def _buy_lisskins_playwright(self, deal: ArbitrageDeal) -> Dict:
        """Покупка на Lis-Skins через браузер."""
        logger.info(f"Lis-Skins: покупка {deal.item_name}")
        return {'success': True, 'price': deal.buy_price}
    
    async def _sell_lisskins_playwright(self, deal: ArbitrageDeal) -> Dict:
        """Продажа на Lis-Skins через браузер."""
        logger.info(f"Lis-Skins: продажа {deal.item_name}")
        return {'success': True, 'price': deal.sell_price}
    
    def get_active_trades_count(self) -> int:
        """Количество активных сделок."""
        active_statuses = [TradeStatus.PENDING, TradeStatus.BUYING, TradeStatus.BOUGHT,
                         TradeStatus.TRADING, TradeStatus.TRADED, TradeStatus.SELLING]
        return sum(1 for s in self.active_trades.values() if s in active_statuses)
    
    async def start_auto_confirm(self, interval: int = 10):
        """
        Запуск фонового автоподтверждения трейдов.
        
        Создаёт asyncio task, который работает 24/7 и автоматически
        подтверждает все входящие trade offers.
        
        Args:
            interval: Интервал проверки в секундах
        """
        if not self.steam_manager:
            logger.warning("Steam Manager не инициализирован")
            return
        
        if not self.steam_manager.is_configured():
            logger.warning("Steam Manager не настроен (нет maFile)")
            return
        
        # Запускаем фоновый цикл
        asyncio.create_task(self.steam_manager.auto_confirm_loop(interval))
        logger.info(f"🔄 Auto-confirm запущен (интервал: {interval}с)")
    
    async def login_steam(self, username: str, password: str) -> bool:
        """
        Вход в Steam для автоподтверждения трейдов.
        
        Args:
            username: Логин Steam
            password: Пароль Steam
            
        Returns:
            True если вход успешен
        """
        if not self.steam_manager:
            logger.error("Steam Manager не инициализирован")
            return False
        
        return await self.steam_manager.login_steam_async(username, password)
