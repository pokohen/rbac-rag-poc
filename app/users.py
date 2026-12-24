"""사용자 계정. SQLite 파일(app.db)에 저장하며, 비밀번호는 원문이 아니라 argon2 해시만 남깁니다."""

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

DB_PATH = os.environ.get("DB_PATH") or Path(__file__).parent.parent / "app.db"

password_hasher = PasswordHasher()
# 없는 아이디일 때도 똑같이 해시를 계산해, 응답 시간으로 아이디 존재 여부를 알기 어렵게 합니다.
DUMMY_HASH = password_hasher.hash("dummy")


class Level(IntEnum):
    """권한 등급. 숫자가 클수록 더 많이 볼 수 있습니다."""

    STAFF = 1  # 일반
    LEAD = 2  # 팀장
    EXEC = 3  # 임원


@dataclass(frozen=True)
class User:
    username: str
    level: Level


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """DB를 열고, 문제없이 끝나면 저장(commit)한 뒤 닫습니다."""
    db = sqlite3.connect(DB_PATH)
    try:
        with db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS users (
                    username      TEXT PRIMARY KEY,
                    password_hash TEXT NOT NULL,
                    level         INTEGER NOT NULL CHECK (level IN (1, 2, 3))
                )"""
            )
            yield db
    finally:
        db.close()


# SQL에 값을 넣을 때는 항상 ?를 씁니다. 문자열을 직접 이어 붙이면 SQL 인젝션에 뚫립니다.


def create_user(username: str, password: str, level: Level = Level.STAFF) -> bool:
    """계정을 만듭니다. 이미 있는 아이디면 아무것도 바꾸지 않고 False."""
    password_hash = password_hasher.hash(password)
    try:
        with connect() as db:
            db.execute(
                "INSERT INTO users VALUES (?, ?, ?)", (username, password_hash, int(level))
            )
    except sqlite3.IntegrityError:
        return False
    return True


def check_password(username: str, password: str) -> User | None:
    with connect() as db:
        row = db.execute(
            "SELECT password_hash, level FROM users WHERE username = ?", (username,)
        ).fetchone()
    try:
        password_hasher.verify(row[0] if row else DUMMY_HASH, password)
    except VerifyMismatchError:
        return None
    return User(username, Level(row[1])) if row else None


def set_level(username: str, level: Level) -> bool:
    """등급을 바꿉니다. 없는 아이디면 False. HTTP API로는 부를 수 없습니다."""
    with connect() as db:
        cursor = db.execute(
            "UPDATE users SET level = ? WHERE username = ?", (int(level), username)
        )
    return cursor.rowcount == 1


def list_users() -> list[User]:
    with connect() as db:
        rows = db.execute("SELECT username, level FROM users ORDER BY username").fetchall()
    return [User(username, Level(level)) for username, level in rows]
