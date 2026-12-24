"""사용자 계정. SQLite 파일(app.db)에 저장하며, 비밀번호는 원문이 아니라 argon2 해시만 남깁니다."""

import sqlite3
from dataclasses import dataclass
from enum import IntEnum

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.db import connect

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


def set_master(password: str) -> None:
    """관리자 계정 master를 만들거나, 이미 있으면 비밀번호를 바꿉니다. 서버를 켤 때 부릅니다."""
    if check_password("master", password):  # 비밀번호가 그대로면 로그인 상태도 그대로 둡니다.
        add_admin("master")
        return
    with connect() as db:
        db.execute(
            "INSERT INTO users VALUES ('master', ?, ?) "
            "ON CONFLICT (username) DO UPDATE SET password_hash = excluded.password_hash",
            (password_hasher.hash(password), int(Level.EXEC)),
        )
        # 예전 비밀번호로 로그인해 둔 곳은 모두 로그아웃시킵니다.
        db.execute("DELETE FROM refresh_tokens WHERE username = 'master'")
    add_admin("master")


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
    """등급을 바꿉니다. 없는 아이디면 False. 터미널 명령과 관리자의 비밀 방에서만 부릅니다."""
    with connect() as db:
        cursor = db.execute(
            "UPDATE users SET level = ? WHERE username = ?", (int(level), username)
        )
    return cursor.rowcount == 1


def list_users() -> list[User]:
    with connect() as db:
        rows = db.execute("SELECT username, level FROM users ORDER BY username").fetchall()
    return [User(username, Level(level)) for username, level in rows]


def add_admin(username: str) -> bool:
    """관리자로 지정합니다. 없는 아이디면 False. 터미널에서만 할 수 있습니다."""
    with connect() as db:
        cursor = db.execute(
            "INSERT OR REPLACE INTO admins SELECT username FROM users WHERE username = ?",
            (username,),
        )
    return cursor.rowcount == 1


def remove_admin(username: str) -> bool:
    with connect() as db:
        cursor = db.execute("DELETE FROM admins WHERE username = ?", (username,))
    return cursor.rowcount == 1


def is_admin(username: str) -> bool:
    with connect() as db:
        row = db.execute("SELECT 1 FROM admins WHERE username = ?", (username,)).fetchone()
    return row is not None
