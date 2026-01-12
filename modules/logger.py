"""Модуль логирования для Rust Arbitrage Bot."""

import sys
from pathlib import Path
from loguru import logger

def setup_logger(log_dir: str = "data/logs", log_level: str = "INFO"):
    """
    Настройка логгера с ротацией файлов.
    
    Args:
        log_dir: Директория для логов
        log_level: Уровень логирования (DEBUG, INFO, WARNING, ERROR)
    """
    # Создаем директорию для логов
    Path(log_dir).mkdir(parents=True, exist_ok=True)
    
    # Удаляем стандартный handler
    logger.remove()
    
    # Консольный вывод с цветами
    logger.add(
        sys.stdout,
        format="<green>{time:HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan> - <level>{message}</level>",
        level=log_level,
        colorize=True
    )
    
    # Файл для всех логов
    logger.add(
        f"{log_dir}/bot_{{time:YYYY-MM-DD}}.log",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
        level="DEBUG",
        rotation="00:00",  # Новый файл каждый день
        retention="30 days",  # Хранить 30 дней
        compression="zip"  # Сжимать старые логи
    )
    
    # Отдельный файл для ошибок
    logger.add(
        f"{log_dir}/errors_{{time:YYYY-MM-DD}}.log",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
        level="ERROR",
        rotation="00:00",
        retention="90 days"
    )
    
    # Файл для сделок
    logger.add(
        f"{log_dir}/trades_{{time:YYYY-MM-DD}}.log",
        format="{time:YYYY-MM-DD HH:mm:ss} | {message}",
        level="INFO",
        filter=lambda record: "TRADE" in record["message"],
        rotation="00:00",
        retention="365 days"
    )
    
    logger.info("Логгер инициализирован")
    return logger

# Экспортируем настроенный логгер
__all__ = ['logger', 'setup_logger']
