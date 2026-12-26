"""아이디별 대화 기록."""

import json

from app.db import connect


def save_message(username: str, question: str, result: dict) -> None:
    with connect() as db:
        db.execute(
            "INSERT INTO product_messages (username, question, result) VALUES (?, ?, ?)",
            (username, question, json.dumps(result, ensure_ascii=False)),
        )


def recent_messages(username: str, limit: int) -> list[dict]:
    """최근 기록을 오래된 것부터 돌려줍니다."""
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


def delete_messages(username: str) -> None:
    with connect() as db:
        db.execute("DELETE FROM product_messages WHERE username = ?", (username,))
