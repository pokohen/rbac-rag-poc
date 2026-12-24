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
