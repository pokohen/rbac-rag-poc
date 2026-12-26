"""기초화장품 설명. 문서의 모양과, 근거와 다른 설명이 화면에 나오지 않는지 확인합니다."""

import pytest

from app import finder
from app.finder import FORBIDDEN, NO_GUIDE
from app.guide import GUIDES
from tests.test_finder import ASK, FakeClaude, find, product_db  # noqa: F401

DOCS = {guide.id: guide for guide in GUIDES}


def explain(items, claims=(), intro="세럼은 묽고 크림은 되직해요.", order=False, covered=True):
    claude = FakeClaude(understand={**ASK, "kind": "explain"})
    claude.answers[finder.EXPLAIN_RULES] = {
        "covered": covered, "about_order": order, "intro": intro,
        "items": [{"id": i, "text": t} for i, t in items],
    }
    claude.answers[finder.CHECK_EXPLANATION_RULES] = {
        "claims": [{"quote": q, "evidence": "자료에 없음", "verdict": "근거 없음"} for q in claims]
    }
    return find(claude)[0]


def test_guides_are_complete():
    assert len(DOCS) == len(GUIDES)
    steps = [g.step for g in GUIDES if g.step]
    assert len(set(steps)) == len(steps)
    for guide in GUIDES:
        assert guide.what and guide.tip and all(s.startswith("https://") for s in guide.sources)
        assert not FORBIDDEN.search(guide.what)


def test_order_follows_the_documents_not_claude():
    result = explain([("sunscreen", "마지막"), ("order", "원칙"), ("cream", "보습"), ("cleansing", "세안")], order=True)
    assert result.status == "explain" and not result.cards
    assert [(g["name"], g["ordered"]) for g in result.guide] == [
        ("클렌징(세안제)", True), ("크림", True), ("선크림", True), ("바르는 순서의 원칙", False)
    ]


def test_ungrounded_text_is_replaced_by_the_document():
    result = explain(
        [("serum", "세럼은 주름을 없애 줘요."), ("cream", "크림은 되직해요.")],
        claims=["세럼은 주름을 없애 줘요", "세럼은 묽고 크림은 되직해요"],
    )
    assert [g["text"] for g in result.guide] == [DOCS["serum"].what, "크림은 되직해요."]
    assert result.answer == finder.GUIDE_INTRO


def test_forbidden_words_are_replaced_without_asking():
    result = explain([("cream", "크림이 아토피를 치료해요.")])
    assert result.guide[0]["text"] == DOCS["cream"].what


@pytest.mark.parametrize("items, covered", [([("cream", "크림")], False), ([("made-up", "지어냄")], True), ([], True)])
def test_says_so_when_the_documents_do_not_cover_it(items, covered):
    result = explain(items, covered=covered)
    assert (result.answer, result.guide) == (NO_GUIDE, [])


def test_pregnancy_warning_is_always_added():
    assert "임신" in explain([("retinol", "저녁에 발라요.")]).notices[0]
    assert explain([("cream", "크림은 되직해요.")]).notices == []


@pytest.mark.parametrize(
    "text, expected",
    [("마무리하세요.}]},", "마무리하세요."), ('발라요."}', "발라요."), (" 크림[보습] 발라요. ", "크림[보습] 발라요."),
     ('이름은 "세럼"', '이름은 "세럼"')],
)
def test_json_leftovers_are_removed(text, expected):
    assert finder.clean(text) == expected
