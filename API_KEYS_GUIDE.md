# 🔑 Инструкция по получению API ключей

**Обновлено:** 11 января 2026

## DMarket (ОБЯЗАТЕЛЬНО)

### Получение API ключа:

1. Зайди на https://dmarket.com
2. Авторизуйся через Steam
3. Перейди в Настройки - Trading API
4. Нажми "Generate trading API keys"
5. Скопируй Public Key и Secret Key

### Формат ключей:

- Public Key: 64 hex символа
- Secret Key: 128 hex символов

### Добавление в .env:

```
DMARKET_PUBLIC_KEY=твой_public_key
DMARKET_SECRET_KEY=твой_secret_key
```

## Loot.Farm (НЕ НУЖЕН)

Для получения цен API ключ НЕ нужен.
Публичный endpoint: https://loot.farm/fullpriceRUST.json

## Steam (maFile)

maFile находится в папке SDA.1.0.15/maFiles/
Путь указывается в config.json

## Telegram Bot

1. Создай бота через @BotFather
2. Получи Chat ID через @userinfobot
3. Добавь в .env
