"""상품 찾기의 실행 기록(트레이싱). 단계마다 걸린 시간, 토큰, 비용, 결과를 app.db에 남깁니다.

질문에는 피부 고민이나 임신 같은 민감한 내용이 있을 수 있습니다. 그래서 관리자에게도 누가 물었는지는
보여주지 않고, 사용자가 대화를 지우면 실행 기록도 함께 지웁니다.
"""

import json
from dataclasses import dataclass, field

from app.db import connect


@dataclass
class Step:
    name: str
    attempt: int  # 몇 번째 시도인지. 1이면 처음
    ms: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost: float = 0.0  # 달러
    result: dict = field(default_factory=dict)
    error: str = ""


def save_run(username: str, question: str, status: str, ms: int, steps: list[Step]) -> None:
    with connect() as db:
        run_id = db.execute(
            "INSERT INTO runs (username, question, status, ms) VALUES (?, ?, ?, ?)",
            (username, question, status, ms),
        ).lastrowid
        db.executemany(
            "INSERT INTO steps (run_id, name, attempt, ms, input_tokens, output_tokens, cost, result, error)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (run_id, s.name, s.attempt, s.ms, s.input_tokens, s.output_tokens, s.cost,
                 json.dumps(s.result, ensure_ascii=False), s.error)
                for s in steps
            ],
        )


def recent_runs(limit: int) -> list[dict]:
    """최근 실행부터. 아이디는 넣지 않습니다."""
    with connect() as db:
        runs = db.execute(
            "SELECT id, question, status, ms, created_at FROM runs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        result = []
        for run_id, question, status, ms, created_at in runs:
            steps = [
                Step(*row[:6], result=json.loads(row[6]), error=row[7])
                for row in db.execute(
                    "SELECT name, attempt, ms, input_tokens, output_tokens, cost, result, error"
                    " FROM steps WHERE run_id = ? ORDER BY id", (run_id,)
                )
            ]
            result.append({
                "id": run_id, "question": question, "status": status, "ms": ms,
                "created_at": created_at, "cost": sum(s.cost for s in steps),
                "steps": [vars(s) for s in steps],
            })
    return result


def delete_runs(username: str) -> None:
    with connect() as db:
        db.execute("DELETE FROM steps WHERE run_id IN (SELECT id FROM runs WHERE username = ?)", (username,))
        db.execute("DELETE FROM runs WHERE username = ?", (username,))
