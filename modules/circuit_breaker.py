"""
Circuit Breaker для защиты от каскадных сбоев.

Паттерн Circuit Breaker предотвращает повторные вызовы к неработающим сервисам,
давая им время на восстановление.

Состояния:
- CLOSED: Нормальная работа, запросы проходят
- OPEN: Сервис недоступен, запросы блокируются
- HALF_OPEN: Пробный режим, один запрос для проверки
"""

import time
import asyncio
from typing import Dict, Callable, Any, Optional
from dataclasses import dataclass, field
from enum import Enum
from .logger import logger


class CircuitState(Enum):
    """Состояния Circuit Breaker."""
    CLOSED = "closed"      # Нормальная работа
    OPEN = "open"          # Заблокирован
    HALF_OPEN = "half_open"  # Пробный режим


@dataclass
class CircuitStats:
    """Статистика для одного circuit."""
    failure_count: int = 0
    success_count: int = 0
    last_failure_time: float = 0
    last_success_time: float = 0
    state: CircuitState = CircuitState.CLOSED
    consecutive_failures: int = 0


class CircuitBreaker:
    """
    Circuit Breaker для защиты от каскадных сбоев.
    
    Использование:
        cb = CircuitBreaker(failure_threshold=5, recovery_timeout=300)
        
        try:
            result = await cb.call('dmarket', some_async_function, arg1, arg2)
        except CircuitOpenError:
            # Сервис временно недоступен
            pass
    """
    
    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: int = 300,
        half_open_max_calls: int = 1
    ):
        """
        Args:
            failure_threshold: Количество ошибок для открытия circuit
            recovery_timeout: Время в секундах до попытки восстановления
            half_open_max_calls: Количество пробных вызовов в HALF_OPEN
        """
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_max_calls = half_open_max_calls
        self._circuits: Dict[str, CircuitStats] = {}
        self._half_open_calls: Dict[str, int] = {}
    
    def _get_circuit(self, key: str) -> CircuitStats:
        """Получить или создать circuit для ключа."""
        if key not in self._circuits:
            self._circuits[key] = CircuitStats()
        return self._circuits[key]
    
    def get_state(self, key: str) -> CircuitState:
        """Получить текущее состояние circuit."""
        circuit = self._get_circuit(key)
        
        # Проверяем, не пора ли перейти в HALF_OPEN
        if circuit.state == CircuitState.OPEN:
            if time.time() - circuit.last_failure_time > self.recovery_timeout:
                circuit.state = CircuitState.HALF_OPEN
                self._half_open_calls[key] = 0
                logger.info(f"Circuit {key}: OPEN -> HALF_OPEN")
        
        return circuit.state
    
    def is_available(self, key: str) -> bool:
        """Проверить, доступен ли сервис."""
        state = self.get_state(key)
        
        if state == CircuitState.CLOSED:
            return True
        elif state == CircuitState.HALF_OPEN:
            # Разрешаем ограниченное количество вызовов
            return self._half_open_calls.get(key, 0) < self.half_open_max_calls
        else:
            return False

    async def call(self, key: str, func: Callable, *args, **kwargs) -> Any:
        """
        Выполнить функцию с защитой Circuit Breaker.
        
        Args:
            key: Идентификатор сервиса (например, 'dmarket')
            func: Асинхронная функция для вызова
            *args, **kwargs: Аргументы функции
            
        Returns:
            Результат функции
            
        Raises:
            CircuitOpenError: Если circuit открыт
        """
        state = self.get_state(key)
        
        if state == CircuitState.OPEN:
            raise CircuitOpenError(f"Circuit '{key}' is OPEN. Try again later.")
        
        if state == CircuitState.HALF_OPEN:
            self._half_open_calls[key] = self._half_open_calls.get(key, 0) + 1
        
        try:
            result = await func(*args, **kwargs)
            self._on_success(key)
            return result
        except Exception as e:
            self._on_failure(key, e)
            raise
    
    def _on_success(self, key: str):
        """Обработка успешного вызова."""
        circuit = self._get_circuit(key)
        circuit.success_count += 1
        circuit.last_success_time = time.time()
        circuit.consecutive_failures = 0
        
        if circuit.state == CircuitState.HALF_OPEN:
            # Успешный вызов в HALF_OPEN - закрываем circuit
            circuit.state = CircuitState.CLOSED
            logger.info(f"Circuit {key}: HALF_OPEN -> CLOSED (recovered)")
    
    def _on_failure(self, key: str, error: Exception):
        """Обработка неудачного вызова."""
        circuit = self._get_circuit(key)
        circuit.failure_count += 1
        circuit.last_failure_time = time.time()
        circuit.consecutive_failures += 1
        
        logger.warning(f"Circuit {key}: failure #{circuit.consecutive_failures} - {error}")
        
        if circuit.state == CircuitState.HALF_OPEN:
            # Ошибка в HALF_OPEN - снова открываем
            circuit.state = CircuitState.OPEN
            logger.warning(f"Circuit {key}: HALF_OPEN -> OPEN (failed recovery)")
        
        elif circuit.consecutive_failures >= self.failure_threshold:
            # Достигнут порог ошибок - открываем circuit
            circuit.state = CircuitState.OPEN
            logger.warning(f"Circuit {key}: CLOSED -> OPEN (threshold reached)")
    
    def reset(self, key: str):
        """Сбросить circuit в начальное состояние."""
        if key in self._circuits:
            self._circuits[key] = CircuitStats()
            logger.info(f"Circuit {key}: RESET")
    
    def reset_all(self):
        """Сбросить все circuits."""
        self._circuits.clear()
        self._half_open_calls.clear()
        logger.info("All circuits RESET")
    
    def get_stats(self, key: str) -> Dict:
        """Получить статистику circuit."""
        circuit = self._get_circuit(key)
        return {
            'state': circuit.state.value,
            'failure_count': circuit.failure_count,
            'success_count': circuit.success_count,
            'consecutive_failures': circuit.consecutive_failures,
            'last_failure': circuit.last_failure_time,
            'last_success': circuit.last_success_time
        }
    
    def get_all_stats(self) -> Dict[str, Dict]:
        """Получить статистику всех circuits."""
        return {key: self.get_stats(key) for key in self._circuits}


class CircuitOpenError(Exception):
    """Исключение при открытом Circuit Breaker."""
    pass


# Глобальный экземпляр для использования во всем приложении
circuit_breaker = CircuitBreaker(
    failure_threshold=5,
    recovery_timeout=300,  # 5 минут
    half_open_max_calls=1
)
