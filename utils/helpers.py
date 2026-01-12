"""Вспомогательные функции для Rust Arbitrage Bot."""

import os
import json
from pathlib import Path
from typing import Any, Dict, Optional
from dotenv import load_dotenv


def load_env_value(key: str, default: str = None) -> Optional[str]:
    """
    Загрузка значения из переменных окружения.
    
    Args:
        key: Имя переменной
        default: Значение по умолчанию
        
    Returns:
        Значение переменной или default
    """
    load_dotenv()
    return os.getenv(key, default)


def load_config(config_path: str = "config.json") -> Dict[str, Any]:
    """
    Загрузка конфигурации из JSON файла с подстановкой ENV переменных.
    
    Args:
        config_path: Путь к файлу конфигурации
        
    Returns:
        Словарь с конфигурацией
    """
    load_dotenv()
    
    with open(config_path, 'r', encoding='utf-8') as f:
        config = json.load(f)
    
    # Рекурсивная подстановка ENV: значений
    return _substitute_env_values(config)


def _substitute_env_values(obj: Any) -> Any:
    """Рекурсивная подстановка ENV: значений в конфигурации."""
    if isinstance(obj, dict):
        return {k: _substitute_env_values(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [_substitute_env_values(item) for item in obj]
    elif isinstance(obj, str) and obj.startswith("ENV:"):
        env_key = obj[4:]  # Убираем "ENV:"
        return os.getenv(env_key, "")
    return obj


def validate_config(config: Dict) -> bool:
    """
    Валидация конфигурации.
    
    Args:
        config: Словарь конфигурации
        
    Returns:
        True если конфигурация валидна
        
    Raises:
        ValueError: Если конфигурация невалидна
    """
    required_sections = ['sites', 'steam', 'trading', 'risk_management']
    
    for section in required_sections:
        if section not in config:
            raise ValueError(f"Отсутствует секция конфигурации: {section}")
    
    # Проверка trading параметров
    trading = config['trading']
    if trading.get('min_profit_percent', 0) < 0:
        raise ValueError("min_profit_percent не может быть отрицательным")
    if trading.get('max_deal_amount_usd', 0) <= 0:
        raise ValueError("max_deal_amount_usd должен быть положительным")
    
    # Проверка steam
    steam = config['steam']
    if not steam.get('mafile_path'):
        raise ValueError("Не указан путь к maFile")
    
    return True


def format_usd(amount: float) -> str:
    """Форматирование суммы в USD."""
    return f"${amount:.2f}"


def format_percent(value: float) -> str:
    """Форматирование процентов."""
    return f"{value:.1f}%"


def calculate_profit(buy_price: float, sell_price: float, 
                    buy_commission: float, sell_commission: float) -> Dict[str, float]:
    """
    Расчет прибыли от сделки.
    
    Args:
        buy_price: Цена покупки
        sell_price: Цена продажи
        buy_commission: Комиссия при покупке (0.05 = 5%)
        sell_commission: Комиссия при продаже
        
    Returns:
        Dict с total_cost, total_revenue, profit, roi
    """
    total_cost = buy_price * (1 + buy_commission)
    total_revenue = sell_price * (1 - sell_commission)
    profit = total_revenue - total_cost
    roi = (profit / total_cost) * 100 if total_cost > 0 else 0
    
    return {
        'total_cost': total_cost,
        'total_revenue': total_revenue,
        'profit': profit,
        'roi': roi,
        'commission_paid': buy_price * buy_commission + sell_price * sell_commission
    }
