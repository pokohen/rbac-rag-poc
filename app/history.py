"""대화 목록과 대화별 기록. 모든 함수가 아이디를 함께 확인해, 남의 대화는 없는 대화처럼 다룹니다."""

import json

from app.db import connect

TITLE_LENGTH = 40


def create_chat(username: str, question: str) -> dict:
    """첫 질문을 제목으로 씁니다."""
    title = question.strip()[:TITLE_LENGTH] or "새 대화"
    with connect() as db:
        chat_id = db.execute("INSERT INTO chats (username, title) VALUES (?, ?)", (username, title)).lastrowid
    return {"id": chat_id, "title": title}


def list_chats(username: str) -> list[dict]:
    """새로 만든 대화부터."""
    with connect() as db:
        rows = db.execute("SELECT id, title FROM chats WHERE username = ? ORDER BY id DESC", (username,)).fetchall()
    return [{"id": chat_id, "title": title} for chat_id, title in rows]


def find_chat(username: str, chat_id: int) -> dict | None:
    with connect() as db:
        row = db.execute("SELECT id, title FROM chats WHERE id = ? AND username = ?", (chat_id, username)).fetchone()
    return {"id": row[0], "title": row[1]} if row else None


def delete_chat(username: str, chat_id: int) -> bool:
    """대화와 함께, 질문이 남아 있는 실행 기록도 지웁니다."""
    with connect() as db:
        if not db.execute("DELETE FROM chats WHERE id = ? AND username = ?", (chat_id, username)).rowcount:
            return False
        db.execute("DELETE FROM product_messages WHERE chat_id = ?", (chat_id,))
        db.execute("DELETE FROM steps WHERE run_id IN (SELECT id FROM runs WHERE chat_id = ?)", (chat_id,))
        db.execute("DELETE FROM runs WHERE chat_id = ?", (chat_id,))
    return True


def save_message(chat_id: int, question: str, result: dict) -> None:
    """답을 기다리는 사이 지운 대화라면 저장하지 않습니다."""
    with connect() as db:
        db.execute(
            "INSERT INTO product_messages (username, chat_id, question, result)"
            " SELECT username, id, ?, ? FROM chats WHERE id = ?",
            (question, json.dumps(result, ensure_ascii=False), chat_id),
        )


def recent_messages(chat_id: int, limit: int) -> list[dict]:
    """최근 기록을 오래된 것부터 돌려줍니다. 내 대화인지는 find_chat으로 먼저 확인하세요."""
    with connect() as db:
        rows = db.execute(
            "SELECT question, result, created_at FROM product_messages"
            " WHERE chat_id = ? ORDER BY id DESC LIMIT ?",
            (chat_id, limit),
        ).fetchall()
    return [
        {"question": q, "result": json.loads(result), "created_at": at}
        for q, result, at in reversed(rows)
    ]
