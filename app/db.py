"""SQLite 연결. 계정, 대화 기록, 암호화한 API 키, 로그인 상태, 실행 기록을 app.db 파일 하나에 저장합니다."""

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

DB_PATH = os.environ.get("DB_PATH") or Path(__file__).parent.parent / "app.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    username      TEXT PRIMARY KEY,
    password_hash TEXT NOT NULL,
    level         INTEGER NOT NULL CHECK (level IN (1, 2, 3))
);
CREATE TABLE IF NOT EXISTS admins (
    username TEXT PRIMARY KEY REFERENCES users (username)
);
CREATE TABLE IF NOT EXISTS messages (
    id         INTEGER PRIMARY KEY,
    username   TEXT NOT NULL REFERENCES users (username),
    level      INTEGER NOT NULL,  -- 답변을 받을 당시의 등급
    question   TEXT NOT NULL,
    answer     TEXT NOT NULL,
    chunk_ids  TEXT NOT NULL,     -- 근거 청크 ID 목록(JSON)
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS api_keys (
    username  TEXT PRIMARY KEY REFERENCES users (username),
    encrypted BLOB NOT NULL     -- 암호화한 Claude API 키
);
CREATE TABLE IF NOT EXISTS refresh_tokens (
    token_hash TEXT PRIMARY KEY,  -- 원문은 사용자의 쿠키에만 있습니다
    username   TEXT NOT NULL REFERENCES users (username),
    expires_at INTEGER NOT NULL   -- 유닉스 시각(초)
);
-- 상품 찾기: 대화 기록, 실행 기록, 실행 한 번 안의 단계들
CREATE TABLE IF NOT EXISTS product_messages (
    id         INTEGER PRIMARY KEY,
    username   TEXT NOT NULL REFERENCES users (username),
    question   TEXT NOT NULL,
    result     TEXT NOT NULL,     -- 화면에 보여준 답과 카드(JSON)
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS runs (
    id         INTEGER PRIMARY KEY,
    username   TEXT NOT NULL REFERENCES users (username),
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
