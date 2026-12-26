"""SQLite 연결. 계정, 로그인 상태, 대화, 실행 기록을 app.db 파일 하나에 저장합니다."""

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

DB_PATH = os.environ.get("DB_PATH") or Path(__file__).parent.parent / "app.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    username      TEXT PRIMARY KEY,
    password_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS admins (
    username TEXT PRIMARY KEY REFERENCES users (username)
);
-- 골드 회원. admins에도 여기에도 없으면 일반 회원입니다.
CREATE TABLE IF NOT EXISTS gold_members (
    username TEXT PRIMARY KEY REFERENCES users (username)
);
-- 회원마다 하루에 한 질문 수
CREATE TABLE IF NOT EXISTS question_counts (
    username TEXT NOT NULL REFERENCES users (username),
    day      TEXT NOT NULL,       -- UTC 날짜
    count    INTEGER NOT NULL,
    PRIMARY KEY (username, day)
);
CREATE TABLE IF NOT EXISTS refresh_tokens (
    token_hash TEXT PRIMARY KEY,  -- 원문은 사용자의 쿠키에만 있습니다
    username   TEXT NOT NULL REFERENCES users (username),
    expires_at INTEGER NOT NULL   -- 유닉스 시각(초)
);
-- 대화 하나가 화면 왼쪽의 탭 하나입니다. AUTOINCREMENT라서 지운 번호를 다시 쓰지 않습니다.
CREATE TABLE IF NOT EXISTS chats (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL REFERENCES users (username),
    title    TEXT NOT NULL
);
-- 상품 찾기: 대화 기록, 실행 기록, 실행 한 번 안의 단계들
CREATE TABLE IF NOT EXISTS product_messages (
    id         INTEGER PRIMARY KEY,
    username   TEXT NOT NULL REFERENCES users (username),
    chat_id    INTEGER REFERENCES chats (id),
    question   TEXT NOT NULL,
    result     TEXT NOT NULL,     -- 화면에 보여준 답과 카드(JSON)
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS runs (
    id         INTEGER PRIMARY KEY,
    username   TEXT NOT NULL REFERENCES users (username),
    chat_id    INTEGER REFERENCES chats (id),
    question   TEXT NOT NULL,
    status     TEXT NOT NULL,
    ms         INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS steps (
    id            INTEGER PRIMARY KEY,
    run_id        INTEGER NOT NULL REFERENCES runs (id),
    name          TEXT NOT NULL,
    attempt       INTEGER NOT NULL,
    ms            INTEGER NOT NULL,
    input_tokens  INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    cost          REAL NOT NULL,  -- 달러
    result        TEXT NOT NULL,  -- 단계의 결과 요약(JSON)
    error         TEXT NOT NULL
);
-- 날마다 Claude에 쓴 돈
CREATE TABLE IF NOT EXISTS spending (
    day  TEXT PRIMARY KEY,  -- UTC 날짜
    cost REAL NOT NULL      -- 달러
);
-- 평가: 버전(label)마다 질문별 결과와 채점
CREATE TABLE IF NOT EXISTS eval_results (
    id         INTEGER PRIMARY KEY,
    label      TEXT NOT NULL,
    question   TEXT NOT NULL,
    result     TEXT NOT NULL,             -- 답과 단계별 기록(JSON)
    judged     TEXT NOT NULL DEFAULT '[]', -- 추천마다 채점한 것(JSON)
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (label, question)
);
"""

# SQL에 값을 넣을 때는 항상 ?를 씁니다. 문자열을 직접 이어 붙이면 SQL 인젝션에 뚫립니다.


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """DB를 열고, 문제없이 끝나면 저장(commit)한 뒤 닫습니다."""
    db = sqlite3.connect(DB_PATH)
    try:
        db.executescript(SCHEMA)
        with db:
            yield db
    finally:
        db.close()


def upgrade() -> None:
    """대화 탭이 없던 때의 DB를 고칩니다. 아이디마다 예전 대화를 탭 하나로 묶습니다."""
    with connect() as db:
        if any(column[1] == "chat_id" for column in db.execute("PRAGMA table_info(runs)")):
            return
        db.execute("BEGIN")  # 중간에 멈추면 모두 되돌립니다.
        for table in ("product_messages", "runs"):
            db.execute(f"ALTER TABLE {table} ADD COLUMN chat_id INTEGER REFERENCES chats (id)")
        db.execute(
            "INSERT INTO chats (username, title) SELECT username, '예전 대화'"
            " FROM (SELECT username FROM product_messages UNION SELECT username FROM runs)"
        )
        for table in ("product_messages", "runs"):
            db.execute(f"UPDATE {table} SET chat_id = (SELECT id FROM chats WHERE chats.username = {table}.username)")
