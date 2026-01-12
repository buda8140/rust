"""Модуль шифрования для защиты чувствительных данных."""

import os
import json
import base64
from pathlib import Path
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


class DataEncryption:
    """Шифрование API ключей и maFile с использованием Fernet."""
    
    def __init__(self, password: str, salt_path: str = "data/.salt"):
        """
        Инициализация шифрования.
        
        Args:
            password: Пароль для генерации ключа
            salt_path: Путь к файлу с солью
        """
        self.password = password.encode()
        self.salt_path = salt_path
        self.salt = self._get_or_create_salt()
        self.key = self._derive_key()
        self.fernet = Fernet(self.key)
    
    def _get_or_create_salt(self) -> bytes:
        """Получить или создать соль для шифрования."""
        salt_file = Path(self.salt_path)
        
        if salt_file.exists():
            with open(salt_file, 'rb') as f:
                return f.read()
        else:
            salt = os.urandom(16)
            salt_file.parent.mkdir(parents=True, exist_ok=True)
            with open(salt_file, 'wb') as f:
                f.write(salt)
            return salt
    
    def _derive_key(self) -> bytes:
        """Генерация ключа шифрования из пароля."""
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=self.salt,
            iterations=480000,
        )
        return base64.urlsafe_b64encode(kdf.derive(self.password))
    
    def encrypt(self, data: str) -> str:
        """
        Шифрование строки.
        
        Args:
            data: Строка для шифрования
            
        Returns:
            Зашифрованная строка в base64
        """
        return self.fernet.encrypt(data.encode()).decode()
    
    def decrypt(self, encrypted_data: str) -> str:
        """
        Расшифровка строки.
        
        Args:
            encrypted_data: Зашифрованная строка
            
        Returns:
            Расшифрованная строка
        """
        return self.fernet.decrypt(encrypted_data.encode()).decode()

    def encrypt_file(self, filepath: str, delete_original: bool = True) -> str:
        """
        Шифрование файла.
        
        Args:
            filepath: Путь к файлу
            delete_original: Удалить оригинальный файл после шифрования
            
        Returns:
            Путь к зашифрованному файлу
        """
        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()
        
        encrypted = self.encrypt(content)
        encrypted_path = filepath + '.encrypted'
        
        with open(encrypted_path, 'w', encoding='utf-8') as f:
            f.write(encrypted)
        
        if delete_original:
            os.remove(filepath)
        
        return encrypted_path
    
    def decrypt_file(self, encrypted_path: str) -> dict:
        """
        Расшифровка файла в память (не сохраняет на диск).
        
        Args:
            encrypted_path: Путь к зашифрованному файлу
            
        Returns:
            Расшифрованные данные как dict (для JSON файлов)
        """
        with open(encrypted_path, 'r', encoding='utf-8') as f:
            encrypted = f.read()
        
        decrypted = self.decrypt(encrypted)
        return json.loads(decrypted)
    
    def encrypt_mafile(self, mafile_path: str) -> str:
        """
        Шифрование maFile для Steam Guard.
        
        Args:
            mafile_path: Путь к maFile
            
        Returns:
            Путь к зашифрованному файлу
        """
        return self.encrypt_file(mafile_path, delete_original=True)
    
    def decrypt_mafile(self, encrypted_path: str) -> dict:
        """
        Расшифровка maFile в память.
        
        Args:
            encrypted_path: Путь к зашифрованному maFile
            
        Returns:
            Данные maFile как dict
        """
        return self.decrypt_file(encrypted_path)
    
    def encrypt_api_key(self, api_key: str) -> str:
        """Шифрование API ключа."""
        return self.encrypt(api_key)
    
    def decrypt_api_key(self, encrypted_key: str) -> str:
        """Расшифровка API ключа."""
        return self.decrypt(encrypted_key)
