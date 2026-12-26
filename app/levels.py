"""회원 등급과 하루 질문 수. 등급마다 무엇이 다른지는 아래 표 하나에서 정합니다.

성분 주의, 임신 중 주의, 추천 이유 검증처럼 안전에 관한 것은 등급에 따라 다르게 하지 않습니다.
"""

from dataclasses import dataclass

from app.db import connect
from app.users import is_admin


@dataclass(frozen=True)
class Level:
    name: str
    daily_questions: int | None  # None이면 제한 없음
    shown: int  # 추천할 상품 수
    fresh_prices: bool  # 하루 지난 가격을 웹에서 다시 확인할지. 질문에 드는 돈이 가장 많이 늘어나는 기능입니다.


BASIC = Level("일반", daily_questions=10, shown=3, fresh_prices=False)
GOLD = Level("골드", daily_questions=50, shown=5, fresh_prices=True)
ADMIN = Level("관리자", daily_questions=None, shown=5, fresh_prices=True)


def level_of(username: str) -> Level:
    """토큰에 담지 않고 매번 DB에서 읽습니다. 그래서 등급을 바꾸면 다음 질문부터 바로 적용됩니다."""
    if is_admin(username):
        return ADMIN
    with connect() as db:
        row = db.execute("SELECT 1 FROM gold_members WHERE username = ?", (username,)).fetchone()
    return GOLD if row else BASIC


def set_gold(username: str, gold: bool) -> bool:
    """골드로 올리거나 일반으로 내립니다. 없는 아이디나 관리자면 아무것도 바꾸지 않고 False."""
    with connect() as db:
        member = db.execute(
            "SELECT 1 FROM users WHERE username = ? AND username NOT IN (SELECT username FROM admins)", (username,)
        ).fetchone()
        if not member:
            return False
        if gold:
            db.execute("INSERT OR IGNORE INTO gold_members VALUES (?)", (username,))
        else:
            db.execute("DELETE FROM gold_members WHERE username = ?", (username,))
    return True


# --- 하루 질문 수 (UTC 날짜 기준이라 한국 시간 오전 9시에 다시 채워집니다) ---


def asked_today(username: str) -> int:
    """대화를 지워도 줄지 않도록 대화 기록과 따로 셉니다."""
    with connect() as db:
        row = db.execute(
            "SELECT count FROM question_counts WHERE username = ? AND day = date('now')", (username,)
        ).fetchone()
    return row[0] if row else 0


def take_question(username: str, limit: int | None) -> bool:
    """질문 하나를 셉니다. 한도에 닿았으면 세지 않고 False.

    확인과 더하기를 SQL 한 문장으로 합니다. 나누면 동시에 보낸 질문들이 한도를 함께 넘을 수 있습니다.
    """
    with connect() as db:
        counted = db.execute(
            "INSERT INTO question_counts VALUES (?, date('now'), 1)"
            " ON CONFLICT (username, day) DO UPDATE SET count = count + 1 WHERE ? IS NULL OR count < ?",
            (username, limit, limit),
        )
    return counted.rowcount == 1


def give_back_question(username: str) -> None:
    """서버 사정으로 답하지 못한 질문은 세지 않습니다."""
    with connect() as db:
        db.execute(
            "UPDATE question_counts SET count = count - 1"
            " WHERE username = ? AND day = date('now') AND count > 0",
            (username,),
        )
