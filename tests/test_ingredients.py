from collections import Counter

import pytest

from app.ingredients import INGREDIENTS, Concern, Evidence, find_ingredients


def found(text):
    return {ingredient.id for ingredient in find_ingredients(text)}


def test_ids_and_aliases_are_unique():
    assert len({i.id for i in INGREDIENTS}) == len(INGREDIENTS)
    aliases = Counter(a.replace(" ", "").lower() for i in INGREDIENTS for a in i.aliases)
    assert [alias for alias, count in aliases.items() if count > 1] == []


@pytest.mark.parametrize("ingredient", INGREDIENTS, ids=lambda i: i.id)
def test_every_ingredient_is_explained_with_sources(ingredient):
    assert ingredient.does and ingredient.caution
    assert ingredient.sources and all(s.startswith("https://") for s in ingredient.sources)
    # 도움도 주의도 없다면 추천에 쓸 수 없는 문서입니다.
    assert ingredient.helps or ingredient.caution_for
    # 식약처 함량을 적었다면 고시를 출처로 달아야 합니다.
    if ingredient.notified_amount:
        assert any("law.go.kr" in s for s in ingredient.sources)


@pytest.mark.parametrize("ingredient", INGREDIENTS, ids=lambda i: i.id)
def test_every_alias_finds_its_own_ingredient(ingredient):
    for alias in ingredient.aliases:
        assert found(f"정제수, {alias}, 토코페롤") == {ingredient.id}


@pytest.mark.parametrize("concern", Concern)
def test_every_concern_has_a_helpful_ingredient(concern):
    assert any(concern in i.helps for i in INGREDIENTS)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("스쿠알란 4.5%, 비타민 C 23%, 판테놀", {"squalane", "vitamin-c", "panthenol"}),
        ("병풀추출물, 세라마이드엔피", {"centella", "ceramide"}),
        ("Sodium Hyaluronate, NIACINAMIDE", {"hyaluronic-acid", "niacinamide"}),
        # 이름은 비슷하지만 다른 성분
        ("페녹시에탄올, 세테아릴알코올, 벤질알코올", set()),
        ("디아졸리디닐우레아, 폴리글리세릴-3", set()),
        ("phenoxyethanol, cetearyl alcohol", set()),
        # 자외선 차단 성분이지 살리실산이 아닙니다.
        ("에칠헥실살리실레이트", {"organic-filter"}),
        # 들어 있지 않다는 말
        ("무향료, 무알코올", set()),
        ("향료 무첨가, 에탄올 프리, fragrance-free", set()),
        # 성분 이름처럼 보이는 평범한 말
        ("보습에 필요한 요소", set()),
        ("", set()),
    ],
)
def test_find_ingredients(text, expected):
    assert found(text) == expected


def test_retinol_warns_about_pregnancy():
    assert [i.id for i in INGREDIENTS if i.avoid_in_pregnancy] == ["retinol"]


def test_lab_only_ingredients_are_marked_weak():
    weak = {i.id for i in INGREDIENTS if i.evidence is Evidence.WEAK}
    assert {"heartleaf", "mugwort", "propolis"} <= weak
