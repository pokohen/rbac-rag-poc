"""로그인(비밀번호 확인 -> JWT 발급)과 JWT 검증."""

import os
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.users import USERS, Level, User

ALGORITHM = "HS256"  # 고정. 토큰 헤더의 alg 값을 믿고 따라가지 않습니다.
TOKEN_LIFETIME = timedelta(minutes=15)

JWT_SECRET = os.environ.get("JWT_SECRET", "")
if len(JWT_SECRET) < 32:
    raise RuntimeError("JWT_SECRET을 32자 이상으로 설정하세요. (.env.example 참고)")

password_hasher = PasswordHasher()
# 없는 아이디일 때도 똑같이 해시를 계산해, 응답 시간으로 아이디 존재 여부를 알 수 없게 합니다.
DUMMY_HASH = password_hasher.hash("dummy")


def check_password(username: str, password: str) -> User | None:
    user = USERS.get(username)
    try:
        password_hasher.verify(user.password_hash if user else DUMMY_HASH, password)
    except VerifyMismatchError:
        return None
    return user


def create_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.username,
        "level": int(user.level),
        "iat": now,
        "exp": now + TOKEN_LIFETIME,
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=ALGORITHM)


def unauthorized(message: str) -> HTTPException:
    return HTTPException(401, message, headers={"WWW-Authenticate": "Bearer"})


# auto_error=False: 토큰이 없을 때의 응답도 아래에서 직접 401로 통일합니다.
bearer = HTTPBearer(auto_error=False)


def current_level(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> Level:
    """서명이 검증된 토큰에서만 등급을 읽습니다. 요청 본문이나 다른 헤더는 보지 않습니다."""
    if credentials is None:
        raise unauthorized("Not authenticated")
    try:
        payload = jwt.decode(
            credentials.credentials,
            JWT_SECRET,
            algorithms=[ALGORITHM],  # alg=none 등 다른 알고리즘은 여기서 거부됩니다.
            options={"require": ["sub", "level", "iat", "exp"]},
        )
        return Level(payload["level"])
    except (jwt.InvalidTokenError, ValueError):
        raise unauthorized("Not authenticated")
