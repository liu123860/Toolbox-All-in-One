"""SQLite 数据库层：用户 / 会话 / 审计日志。

安全约定：只存 PBKDF2 加盐哈希，绝不存明文密码。
"""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path
from dataclasses import dataclass
from typing import List, Optional

from app.core.paths import db_path
from app.account.vault import Vault

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    phone TEXT UNIQUE,
    email TEXT UNIQUE,
    password_hash TEXT NOT NULL,
    salt TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'user',       -- user / admin / main_admin / guest
    created_at REAL NOT NULL,
    deleted_at REAL DEFAULT 0                -- 软删除，30 天可恢复
);
CREATE TABLE IF NOT EXISTS sessions(
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    expires_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT DEFAULT '',
    ts REAL NOT NULL
);
"""

SOFT_DELETE_DAYS = 30


@dataclass
class User:
    id: int
    username: str
    phone: Optional[str]
    email: Optional[str]
    role: str
    created_at: float


class Database:
    def __init__(self, path: Optional[str] = None):
        resolved = Path(path) if path else db_path()
        self._conn = sqlite3.connect(str(resolved))
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)
        self._conn.commit()
        # 敏感字段保险箱：密钥 DPAPI 加密落盘，绑定本机本账户
        self._vault = Vault(resolved.parent)

    # ------------------------------------------------ 用户
    def create_user(self, username: str, password_hash: str, salt: str,
                    phone: Optional[str], email: Optional[str], role: str = "user") -> int:
        # 手机号/邮箱加密后落库，明文不落盘
        cur = self._conn.execute(
            "INSERT INTO users(username, phone, email, password_hash, salt, role, created_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (username, self._vault.encrypt(phone), self._vault.encrypt(email),
             password_hash, salt, role, time.time()))
        self._conn.commit()
        return cur.lastrowid

    def find_user_by(self, username: Optional[str] = None, phone: Optional[str] = None,
                     email: Optional[str] = None, include_deleted: bool = False) -> Optional[User]:
        # username 明文精确查找
        if username:
            row = self._conn.execute(
                "SELECT * FROM users WHERE username = ?", (username,)).fetchone()
            if row and (include_deleted or row["deleted_at"] == 0):
                return self._row_to_user(row)
        # phone/email 密文存储：解密后逐个比对（用户量小，开销可忽略）
        all_rows = self._conn.execute("SELECT * FROM users").fetchall()
        for row in all_rows:
            if row["deleted_at"] and not include_deleted:
                continue
            if phone:
                try:
                    if self._vault.decrypt(row["phone"]) == phone:
                        return self._row_to_user(row)
                except RuntimeError:
                    pass
            if email:
                try:
                    if self._vault.decrypt(row["email"]) == email:
                        return self._row_to_user(row)
                except RuntimeError:
                    pass
        return None

    def get_user(self, uid: int) -> Optional[User]:
        row = self._conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
        return self._row_to_user(row) if row else None

    def list_users(self) -> List[User]:
        rows = self._conn.execute(
            "SELECT * FROM users WHERE deleted_at = 0 ORDER BY created_at").fetchall()
        return [self._row_to_user(r) for r in rows]

    def update_password(self, uid: int, password_hash: str, salt: str) -> None:
        self._conn.execute(
            "UPDATE users SET password_hash = ?, salt = ? WHERE id = ?",
            (password_hash, salt, uid))
        self._conn.commit()

    def soft_delete_user(self, uid: int) -> None:
        self._conn.execute("UPDATE users SET deleted_at = ? WHERE id = ?", (time.time(), uid))
        self._conn.commit()

    # ------------------------------------------------ 管理界面所需（阶段 4）
    def list_deleted_users(self) -> List[User]:
        rows = self._conn.execute(
            "SELECT * FROM users WHERE deleted_at > 0 ORDER BY deleted_at DESC").fetchall()
        return [self._row_to_user(r) for r in rows]

    def restore_user(self, uid: int) -> None:
        self._conn.execute("UPDATE users SET deleted_at = 0 WHERE id = ?", (uid,))
        self._conn.commit()

    def list_audit(self, limit: int = 300) -> List[dict]:
        rows = self._conn.execute(
            "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def raw_user(self, uid: int) -> Optional[dict]:
        """仅供管理界面做角色/状态判断，不对外提供任何修改用户资料的接口。"""
        row = self._conn.execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
        return dict(row) if row else None

    def close(self) -> None:
        self._conn.close()

    def has_admin(self) -> bool:
        row = self._conn.execute(
            "SELECT COUNT(*) AS c FROM users WHERE role IN ('admin','main_admin')"
            " AND deleted_at = 0").fetchone()
        return row["c"] > 0

    # ------------------------------------------------ 会话（15 天免登录）
    def save_session(self, token: str, user_id: int, days: float) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO sessions(token, user_id, expires_at) VALUES(?,?,?)",
            (token, user_id, time.time() + days * 86400))
        self._conn.commit()

    def load_session(self, token: str) -> Optional[User]:
        row = self._conn.execute(
            "SELECT user_id, expires_at FROM sessions WHERE token = ?", (token,)).fetchone()
        if not row or row["expires_at"] < time.time():
            return None
        return self.get_user(row["user_id"])

    def clear_session(self, token: str) -> None:
        self._conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        self._conn.commit()

    # ------------------------------------------------ 审计
    def audit(self, actor: str, action: str, detail: str = "") -> None:
        self._conn.execute(
            "INSERT INTO audit_log(actor, action, detail, ts) VALUES(?,?,?,?)",
            (actor, action, detail, time.time()))
        self._conn.commit()

    def _row_to_user(self, row: sqlite3.Row) -> User:
        # 读取时解密，供界面/校验使用；明文只在内存里短暂存在
        def dec(v):
            try:
                return self._vault.decrypt(v)
            except RuntimeError:
                return v
        return User(row["id"], row["username"], dec(row["phone"]), dec(row["email"]),
                    row["role"], row["created_at"])
