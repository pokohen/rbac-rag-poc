"""사용자마다 따로 등록하는 Claude API 키. 질문한 사람의 키로만 Claude를 부릅니다.

비밀번호는 맞는지 비교만 하면 되니 되돌릴 수 없는 해시로 저장하지만,
API 키는 나중에 꺼내 써야 하므로 되돌릴 수 있는 '암호화'를 합니다.
app.db 파일만 새어 나가면 읽을 수 없습니다. 서버의 JWT_SECRET까지 알아야 풀립니다.
"""

import base64
import hashlib
import hmac

from cryptography.fernet import Fernet, InvalidToken

from app.auth import JWT_SECRET
from app.db import connect

# 같은 비밀값을 두 용도에 그대로 쓰지 않도록, JWT_SECRET에서 암호화용 키를 따로 만들어 냅니다.
_derived = hmac.new(JWT_SECRET.encode(), b"api-key-encryption", hashlib.sha256).digest()
cipher = Fernet(base64.urlsafe_b64encode(_derived))


def save_key(username: str, api_key: str) -> None:
    with connect() as db:
        db.execute(
            "INSERT OR REPLACE INTO api_keys VALUES (?, ?)",
            (username, cipher.encrypt(api_key.encode())),
        )


def load_key(username: str) -> str | None:
    with connect() as db:
        row = db.execute(
            "SELECT encrypted FROM api_keys WHERE username = ?", (username,)
        ).fetchone()
    if row is None:
        return None
    try:
        return cipher.decrypt(row[0]).decode()
    except InvalidToken:  # JWT_SECRET을 바꾸면 예전 키는 풀 수 없으니 다시 등록해야 합니다.
        return None


def delete_key(username: str) -> None:
    with connect() as db:
        db.execute("DELETE FROM api_keys WHERE username = ?", (username,))
