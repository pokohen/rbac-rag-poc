"""진짜 모델로 하는 검색 확인. 실행: python -m pytest -m models"""

import pytest

from app.harness import THRESHOLD
from app.search import search
from app.users import Level

pytestmark = pytest.mark.models


def found(question, level=Level.EXEC):
    return [c.id for score, c in search(question, level) if score >= THRESHOLD]


RELATED = [
    ("성과급은 언제 나와?", "bonus-payday"),
    ("중간에 휴직하면 성과급 받아?", "bonus-eligibility"),
    ("팀장은 성과급을 얼마나 조정할 수 있어?", "bonus-team-split"),
    ("올해 성과급 총예산은 얼마야?", "bonus-total-budget"),
    ("휴가는 어떻게 신청해?", "vacation-request"),
    ("휴가 며칠 줘?", "vacation-days"),
    ("남은 휴가 내년에 써도 돼?", "vacation-carryover"),
    ("결혼하면 며칠 쉬어?", "vacation-family"),
    ("재택근무는 며칠까지 돼?", "work-remote"),
    ("몇 시까지 출근해야 해?", "work-hours"),
    ("야근하면 택시 탈 수 있어?", "work-overtime"),
    ("영수증은 언제까지 내?", "expense-claim"),
    ("점심값 지원돼?", "expense-meal"),
    ("출장비 한도 알려줘", "expense-trip"),
    ("노트북을 잃어버렸어", "security-lost"),
    ("이상한 메일이 왔어", "security-phishing"),
    ("첫 출근 날 뭐 해?", "onboarding-first-day"),
    ("강의 들으면 돈 줘?", "welfare-education"),
    ("건강검진 받을 수 있어?", "welfare-health"),
    ("회의실은 어떻게 예약해?", "office-meeting-room"),
    ("모니터 새로 받고 싶어", "office-equipment"),
    ("월급날이 언제야?", "salary-payday"),
    ("팀원 평가 언제까지 내?", "review-schedule"),
    ("내년에 몇 명 뽑아?", "hiring-plan"),
    ("연봉 인상률 상한은?", "salary-raise-process"),
    ("지난 분기 매출은?", "finance-quarter"),
    ("신제품은 언제 나와?", "product-secret"),
    ("팀 합치는 거 언제야?", "reorg-plan"),
]
UNRELATED = [
    "오늘 점심 뭐 먹지?",
    "주차장은 어디야?",
    "그건 언제야?",
    "파이썬 정렬 방법",
    "오늘 날씨 어때?",
    "와이파이 비밀번호 알려줘",
    "축구 경기 결과 알려줘",
    "화성까지 얼마나 걸려?",
]


@pytest.mark.parametrize("question, expected", RELATED)
def test_related_question_passes_threshold(question, expected):
    assert found(question)[0] == expected


@pytest.mark.parametrize("question", UNRELATED)
def test_unrelated_question_fails_threshold(question):
    assert found(question) == []


def test_staff_finds_only_staff_chunks():
    for question, _ in RELATED:
        assert all(c.required_level == Level.STAFF for _score, c in search(question, Level.STAFF))
