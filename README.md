# 🤖 Rust Arbitrage Bot

Автоматический бот для арбитража скинов Rust между DMarket и Loot.Farm.

**Версия:** 1.0.0  
**Дата обновления:** 11 января 2026

---

## 🎯 Поддерживаемые сайты

| Сайт | API | Метод | Статус |
|------|-----|-------|--------|
| DMarket | ✅ Полный API | REST + Ed25519 | **Работает** |
| Loot.Farm | ✅ JSON цены | API + Playwright | **Работает** |
| Tradeit.gg | ❌ | - | Отключен (нет API) |
| Lis-Skins | ❌ | - | Отключен (требует $100) |

---

## 🚀 Как безопасно запустить первый тест

### Шаг 1: Подготовка (5 минут)

```bash
cd rust_arbitrage_bot

# Установка зависимостей
pip install -r requirements.txt

# Установка браузера для Playwright
playwright install chromium
```

### Шаг 2: Проверка конфигурации

Убедись, что в `.env` указаны:
- `DMARKET_PUBLIC_KEY` — твой публичный ключ DMarket
- `DMARKET_SECRET_KEY` — секретный ключ (128 hex символов)
- `TELEGRAM_BOT_TOKEN` — токен Telegram бота
- `TELEGRAM_ADMIN_ID` — твой Telegram ID

### Шаг 3: Тест без денег (симуляция)

```bash
python test_simulation.py
```

Ожидаемый результат:
- 9+ валидных сделок DMarket → Loot.Farm
- ROI 40-55%
- Все Loot.Farm → DMarket отклонены (фейковый ROI)

### Шаг 4: Авторизация на Loot.Farm

```bash
python login_sites.py
```

Откроется браузер — авторизуйся через Steam. Сессия сохранится.

### Шаг 5: Включи test_mode

В `config.json`:
```json
"trading": {
    "test_mode": true,
    ...
}
```

### Шаг 6: Пополни DMarket на $3-5

Минимум для первой сделки — $2.50.

### Шаг 7: Запуск бота

```bash
python main.py
```

### Шаг 8: Тестовая сделка в Telegram

1. Отправь `/test_deal`
2. Бот покажет лучшую сделку
3. Нажми ✅ для подтверждения
4. Бот купит предмет на DMarket (test_mode = только покупка)
5. **Вручную** подтверди трейд в Steam Desktop Authenticator
6. Проверь, что предмет появился

### Шаг 9: После успешного теста

1. Выключи test_mode: `"test_mode": false`
2. Перезапусти бота
3. Нажми ▶️ Старт в Telegram
4. Бот начнёт автоматическую торговлю

---

## 📋 Требования

- Python 3.10+
- Windows 10/11 (или Linux/Mac)
- Steam аккаунт с настроенным SDA
- Баланс от $3 на DMarket
- Telegram бот

---

## ⚙️ Настройка

### Файл .env

```env
TELEGRAM_BOT_TOKEN=8441168945:AAFjcsas9wObkYwh2TQhLaekj5agix2aBCk
TELEGRAM_ADMIN_ID=1945307351

DMARKET_PUBLIC_KEY=fac7f396ef45b11e75d441dbdc013173863a17428bb0e249f6b4d2ffbaf578d1
DMARKET_SECRET_KEY=cf58ac8ed167862dca60d749d6c0b2e3728408d2fc273d7394582d06aad6e13d...

ENCRYPTION_PASSWORD=your_secure_password
```

### DMarket API ключи

1. Зайди на https://dmarket.com/account/api
2. Нажми "Generate trading API keys"
3. Скопируй Public и Secret ключи
4. Secret key = 128 hex символов (64 байта)

---

## 📱 Команды Telegram бота

| Команда | Описание |
|---------|----------|
| `/start` | Главное меню с кнопками |
| `/test_deal` | Тестовая сделка (только покупка) |
| `/balance` | Балансы на сайтах |
| `/profit` | Статистика прибыли |
| `/stop` | Экстренная остановка |

---

## 🔒 Безопасность

### Защита от потери денег:

1. **Валидатор сделок** — отсекает фейковые ROI > 100%
2. **test_mode** — только покупка, без продажи
3. **Таймаут продажи** — 60 сек, потом уведомление
4. **item_location** — отслеживание где предмет
5. **Telegram уведомления** — при любой ошибке

### Где может быть предмет:

- `dmarket` — на балансе DMarket
- `lootfarm` — на балансе Loot.Farm  
- `steam` — в Steam инвентаре
- `sold` — продан

**Предмет НЕ МОЖЕТ потеряться** — он всегда на одном из сайтов.

---

## 🔧 Архитектура

```
rust_arbitrage_bot/
├── main.py                 # Точка входа
├── config.json             # Настройки
├── .env                    # Секреты
├── login_sites.py          # Авторизация
├── test_simulation.py      # Симуляция
├── test_full_flow.py       # Полный тест
│
├── modules/
│   ├── dmarket_api.py      # DMarket API (Ed25519)
│   ├── lootfarm_api.py     # Loot.Farm API
│   ├── trader.py           # Исполнение сделок
│   ├── deal_validator.py   # Валидация сделок
│   ├── telegram_bot.py     # Telegram интерфейс
│   ├── steam_manager.py    # Steam + TOTP
│   ├── analyzer.py         # Анализ арбитража
│   ├── scraper.py          # Парсинг цен
│   ├── database.py         # SQLite
│   └── logger.py           # Логирование
│
└── data/
    ├── database.db         # База сделок
    └── logs/               # Логи
```

---

## 📊 API Endpoints

### DMarket (api.dmarket.com)

| Endpoint | Описание |
|----------|----------|
| `GET /account/v1/balance` | Баланс |
| `GET /exchange/v1/market/items` | Предметы на маркете |
| `POST /exchange/v1/offers-buy` | Покупка |
| `GET /marketplace-api/v1/user-inventory` | Инвентарь |

### Loot.Farm

| Endpoint | Описание |
|----------|----------|
| `GET /fullpriceRUST.json` | Цены Rust (4000+ предметов) |

---

## ⚠️ Важные замечания

1. **Steam подтверждение** — пока вручную через SDA
2. **Начинай с $5** — не рискуй большими суммами
3. **Следи за логами** — все действия записываются
4. **ROI 40-55%** — это реальные цифры для Rust
5. **Не оставляй бота без присмотра** первые 10 сделок

---

## 🐛 Решение проблем

### DMarket ошибка 401/403
- Проверь API ключи в .env
- Secret key должен быть 128 символов
- Синхронизируй время на компьютере

### Loot.Farm не загружается
- Запусти `python login_sites.py`
- Авторизуйся через Steam

### Telegram бот не отвечает
- Проверь TELEGRAM_ADMIN_ID
- Напиши боту /start

### Предмет "застрял"
- Проверь Telegram — там будет уведомление
- Предмет на DMarket или Loot.Farm — продай вручную

---

**Удачной торговли! 🚀**
