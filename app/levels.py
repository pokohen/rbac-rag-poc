"""회원 등급과 하루 질문 수. 등급마다 무엇이 다른지는 아래 표 하나에서 정합니다.

성분 주의, 임신 중 주의, 추천 이유 검증처럼 안전에 관한 것은 등급에 따라 다르게 하지 않습니다.
"""

import re
from dataclasses import dataclass

from app.db import connect
from app.users import is_admin


@dataclass(frozen=True)
class Level:
    name: str
    daily_questions: int | None  # None이면 제한 없음
    shown: int  # 추천할 상품 수
    fresh_prices: bool  # 7일 지난 가격을 웹에서 다시 확인할지. 질문에 드는 돈이 가장 많이 늘어나는 기능입니다.
    exact_prices: bool  # 정확한 가격, 할인율, 확인 날짜를 보여줄지. False면 "1만 원대"처럼 가격대만 보여줍니다.


BASIC = Level("일반", daily_questions=10, shown=3, fresh_prices=False, exact_prices=False)
GOLD = Level("골드", daily_questions=50, shown=5, fresh_prices=True, exact_prices=True)
ADMIN = Level("운영", daily_questions=None, shown=5, fresh_prices=True, exact_prices=True)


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


# --- 가격대 ---


def price_band(price: int) -> str:
    """14400 -> 1만 원대, 9900 -> 9천 원대"""
    if price < 1000:
        return "1천 원 미만"
    return f"{price // 10_000}만 원대" if price >= 10_000 else f"{price // 1000}천 원대"


def for_level(result: dict, level: Level) -> dict:
    """등급에 맞는 답. 화면에서만 가리면 개발자 도구로 볼 수 있으므로, 보내기 전에 서버에서 정확한 가격을 뺍니다.

    저장은 정확한 가격으로 하고 보낼 때마다 바꿉니다. 그래서 등급이 바뀌면 지난 대화에도 바로 적용됩니다.
    """
    if level.exact_prices:
        return result
    cards = []
    for card in result["cards"]:
        facts = {name: fact for name, fact in card["facts"].items() if name not in ("price", "list_price")}
        price = card["facts"].get("price")
        cards.append({**card, "facts": facts, "price_band": price_band(int(price["value"])) if price else None})
    return {**result, "cards": cards, "conditions": [rough_budget(c) for c in result["conditions"]]}


def rough_budget(condition: str) -> str:
    """'더 저렴한 걸로'라고 하면 조건이 '~14,399원'이 되어 앞 상품의 가격이 드러납니다. 천 원 단위로 떨어지는 예산만 그대로 둡니다."""
    if not condition.startswith("가격: "):
        return condition

    def rough(found: re.Match) -> str:
        price = int(found[1].replace(",", ""))
        return found[0] if price % 1000 == 0 else price_band(price)

    return re.sub(r"([\d,]+)원", rough, condition)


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
