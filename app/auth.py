"""JWT 발급과 검증."""

import os
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.users import Level, User

ALGORITHM = "HS256"  # 고정. 토큰 헤더의 alg 값을 믿고 따라가지 않습니다.
TOKEN_LIFETIME = timedelta(minutes=15)

JWT_SECRET = os.environ.get("JWT_SECRET", "")
if len(JWT_SECRET) < 32:
    raise RuntimeError("JWT_SECRET을 32자 이상으로 설정하세요. (.env.example 참고)")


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


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> User:
    """서명이 검증된 토큰에서만 아이디와 등급을 읽습니다. 요청 본문이나 다른 헤더는 보지 않습니다."""
    if credentials is None:
        raise unauthorized("Not authenticated")
    try:
        payload = jwt.decode(
            credentials.credentials,
            JWT_SECRET,
            algorithms=[ALGORITHM],  # alg=none 등 다른 알고리즘은 여기서 거부됩니다.
            options={"require": ["sub", "level", "iat", "exp"]},
        )
        return User(payload["sub"], Level(payload["level"]))
    except (jwt.InvalidTokenError, ValueError):
        raise unauthorized("Not authenticated")
