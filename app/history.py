"""아이디별 대화 기록.

기록에도 권한이 필요합니다. 임원일 때 받은 답변에는 임원용 내용이 들어 있으므로,
등급이 내려간 뒤에는 보여서도, LLM에게 넘어가서도 안 됩니다.
그래서 답변받을 당시의 등급을 함께 저장하고, 지금 등급 이하의 기록만 꺼냅니다.
"""

import json
from dataclasses import dataclass

from app.db import connect
from app.users import User


@dataclass(frozen=True)
class Message:
    question: str
    answer: str
    chunk_ids: list[str]
    created_at: str  # UTC


def save_message(user: User, question: str, answer: str, chunk_ids: list[str]) -> None:
    with connect() as db:
        db.execute(
            "INSERT INTO messages (username, level, question, answer, chunk_ids)"
            " VALUES (?, ?, ?, ?, ?)",
            (user.username, int(user.level), question, answer, json.dumps(chunk_ids)),
        )


def recent_messages(user: User, limit: int) -> list[Message]:
    """최근 기록을 오래된 것부터 돌려줍니다."""
    with connect() as db:
        rows = db.execute(
            "SELECT question, answer, chunk_ids, created_at FROM messages"
            " WHERE username = ? AND level <= ? ORDER BY id DESC LIMIT ?",
            (user.username, int(user.level), limit),
        ).fetchall()
    return [Message(q, a, json.loads(ids), at) for q, a, ids, at in reversed(rows)]


def delete_messages(user: User) -> None:
    """내 기록을 모두 지웁니다. 등급이 내려가 지금은 보이지 않는 기록도 함께 지웁니다."""
    with connect() as db:
        db.execute("DELETE FROM messages WHERE username = ?", (user.username,))


# --- 상품 찾기의 대화. 상품 정보는 등급과 상관없이 모두 볼 수 있어 등급을 저장하지 않습니다. ---


def save_product_message(username: str, question: str, result: dict) -> None:
    with connect() as db:
        db.execute(
            "INSERT INTO product_messages (username, question, result) VALUES (?, ?, ?)",
            (username, question, json.dumps(result, ensure_ascii=False)),
        )


def recent_product_messages(username: str, limit: int) -> list[dict]:
    with connect() as db:
        rows = db.execute(
            "SELECT question, result, created_at FROM product_messages"
            " WHERE username = ? ORDER BY id DESC LIMIT ?",
            (username, limit),
        ).fetchall()
    return [
        {"question": q, "result": json.loads(result), "created_at": at}
        for q, result, at in reversed(rows)
    ]


def delete_product_messages(username: str) -> None:
    with connect() as db:
        db.execute("DELETE FROM product_messages WHERE username = ?", (username,))
