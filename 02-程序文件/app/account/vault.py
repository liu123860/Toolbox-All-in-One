# -*- coding: utf-8 -*-
"""敏感字段加密保险箱（本地、离线、绑定 Windows 账户与设备）。

设计：
- 用一个随机 Fernet 密钥加密手机号/邮箱等敏感字段。
- 该密钥本身用 Windows DPAPI 加密后落盘（data/.vault.key），
  DPAPI 绑定「当前 Windows 账户 + 当前设备」，拷贝文件到别的机器/账户无法解密。
- 数据库里只存密文（enc: 前缀），明文不落盘。
- 程序运行时按需解密，明文只在内存中短暂存在。

注意：密码本身不用本模块——密码用 PBKDF2 加盐哈希，不可逆，更安全。
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
from pathlib import Path
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken

PREFIX = "enc:"
KEY_FILENAME = ".vault.key"


class _DATA_BLOB(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD),
                ("pbData", ctypes.POINTER(ctypes.c_byte))]


def _dpapi_protect(data: bytes) -> bytes:
    blob = _DATA_BLOB(len(data), ctypes.cast(ctypes.create_string_buffer(data),
                                             ctypes.POINTER(ctypes.c_byte)))
    out = _DATA_BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(
            ctypes.byref(blob), None, None, None, None, 0, ctypes.byref(out)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


def _dpapi_unprotect(data: bytes) -> bytes:
    blob = _DATA_BLOB(len(data), ctypes.cast(ctypes.create_string_buffer(data),
                                             ctypes.POINTER(ctypes.c_byte)))
    out = _DATA_BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(blob), None, None, None, None, 0, ctypes.byref(out)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(out.pbData)


class Vault:
    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._key_path = self.data_dir / KEY_FILENAME
        self._fernet = Fernet(self._load_or_create_key())

    def _load_or_create_key(self) -> bytes:
        if self._key_path.is_file():
            try:
                return _dpapi_unprotect(self._key_path.read_bytes())
            except Exception:
                # 密钥文件损坏或换机器/账户：无法解密，抛错让上层明确提示，
                # 绝不静默重建（重建会导致已有密文永久无法读取）。
                raise RuntimeError("加密密钥无法解封：可能更换了 Windows 账户或设备")
        key = Fernet.generate_key()
        self._key_path.write_bytes(_dpapi_protect(key))
        return key

    def encrypt(self, value: Optional[str]) -> Optional[str]:
        if value is None or value == "":
            return value
        return PREFIX + self._fernet.encrypt(value.encode("utf-8")).decode("ascii")

    def decrypt(self, value: Optional[str]) -> Optional[str]:
        if value is None or value == "":
            return value
        if not value.startswith(PREFIX):
            # 兼容旧明文数据：原样返回（迁移时会被改写为密文）
            return value
        try:
            return self._fernet.decrypt(value[len(PREFIX):].encode("ascii")).decode("utf-8")
        except InvalidToken:
            raise RuntimeError("敏感字段解密失败：密钥与数据不匹配")

    def is_encrypted(self, value: Optional[str]) -> bool:
        return bool(value and value.startswith(PREFIX))
