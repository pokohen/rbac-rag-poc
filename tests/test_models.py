"""진짜 모델로 하는 검색 확인. 실행: python -m pytest -m models"""

import pytest

from app.harness import THRESHOLD
from app.search import search
from app.users import Level

pytestmark = pytest.mark.models


def found(question, level=Level.EXEC):
    return [c.id for score, c in search(question, level) if score >= THRESHOLD]


@pytest.mark.parametrize(
    "question, expected",
    [
        ("성과급은 언제 나와?", "bonus-payday"),
        ("팀장은 성과급을 얼마나 조정할 수 있어?", "bonus-team-split"),
        ("올해 성과급 총예산은 얼마야?", "bonus-total-budget"),
        ("휴가는 어떻게 신청해?", "vacation-request"),
        ("팀원 평가 언제까지 내?", "review-schedule"),
        ("팀 합치는 거 언제야?", "reorg-plan"),  # 단어가 거의 겹치지 않는 질문
    ],
)
def test_related_question_passes_threshold(question, expected):
    assert found(question)[0] == expected


@pytest.mark.parametrize("question", ["오늘 점심 뭐 먹지?", "주차장은 어디야?", "그건 언제야?"])
def test_unrelated_question_fails_threshold(question):
    assert found(question) == []


def test_staff_cannot_find_exec_chunk():
    assert found("올해 성과급 총예산은 얼마야?", Level.STAFF) == []
