"""Claude 연결. 모든 질문이 .env의 ANTHROPIC_API_KEY 하나를 함께 씁니다.

요금이 서버 주인에게 나오므로, 하루에 쓸 수 있는 돈을 정해 두고 넘으면 다음 날까지 받지 않습니다.
"""

import os

import anthropic

from app.db import connect

DAILY_BUDGET = float(os.environ.get("DAILY_BUDGET_USD") or 1)  # 달러. 모든 사용자를 합친 금액


def has_key() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def new_client() -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], timeout=30, max_retries=1)


def spent_today() -> float:
    """오늘(UTC) 쓴 돈. 사용자가 대화를 지워도 줄지 않도록 실행 기록과 따로 셉니다."""
    with connect() as db:
        row = db.execute("SELECT cost FROM spending WHERE day = date('now')").fetchone()
    return row[0] if row else 0.0


def add_spending(cost: float) -> None:
    with connect() as db:
        db.execute(
            "INSERT INTO spending VALUES (date('now'), ?)"
            " ON CONFLICT (day) DO UPDATE SET cost = cost + excluded.cost",
            (cost,),
        )
