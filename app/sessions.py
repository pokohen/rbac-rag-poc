"""refresh 토큰: 새로고침하거나 access 토큰이 만료돼도 로그인을 이어 줍니다.

access 토큰(JWT)은 서버가 저장하지 않아 만료 전에 취소하기 어렵습니다. 그래서 15분만 씁니다.
refresh 토큰은 의미 없는 긴 난수이고 DB에서 확인합니다. 그래서 7일이나 써도 로그아웃하면 바로 막힙니다.
DB가 새어 나가도 로그인에 쓸 수 없도록, 원문이 아니라 해시만 저장합니다.
"""

import secrets
import time
from hashlib import sha256

from app.db import connect
from app.users import Level, User

LIFETIME = 7 * 24 * 60 * 60  # 초. 써도 늘어나지 않으므로 7일마다 다시 로그인합니다.


def hash_token(token: str) -> str:
    # 비밀번호와 달리 추측할 수 없는 난수라서, 느린 argon2가 아니라 빠른 해시로 충분합니다.
    return sha256(token.encode()).hexdigest()


def create_session(user: User) -> str:
    token = secrets.token_urlsafe(32)
    now = int(time.time())
    with connect() as db:
        db.execute("DELETE FROM refresh_tokens WHERE expires_at <= ?", (now,))
        db.execute(
            "INSERT INTO refresh_tokens VALUES (?, ?, ?)",
            (hash_token(token), user.username, now + LIFETIME),
        )
    return token


def session_user(token: str) -> User | None:
    """등급은 토큰이 아니라 DB에서 지금 값을 읽습니다. 그래서 바뀐 등급이 이때 적용됩니다."""
    with connect() as db:
        row = db.execute(
            "SELECT username, level FROM refresh_tokens JOIN users USING (username)"
            " WHERE token_hash = ? AND expires_at > ?",
            (hash_token(token), int(time.time())),
        ).fetchone()
    return User(row[0], Level(row[1])) if row else None


def delete_session(token: str) -> None:
    with connect() as db:
        db.execute("DELETE FROM refresh_tokens WHERE token_hash = ?", (hash_token(token),))
