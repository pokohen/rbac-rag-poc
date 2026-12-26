"""조건에 맞는 상품 고르기. Claude를 부르지 않고 코드로만 합니다.

1. 꼭 지켜야 하는 조건(종류, 가격, 빼 달라는 성분, 임신)으로 거른다.
2. 남은 상품에 점수를 매긴다. 기준은 질문에 따라 다르다.
   - 피부 타입, 고민, 원하는 성분을 말했으면: 성분 문서와 맞는 정도와, 그 고민을 위해 나온 상품인지를 함께 본다.
   - 원하는 특징(톤업, 산뜻한)만 말했으면: 판매 설명과 맞는 정도.
   - "크림 추천해줘"처럼 아무 말이 없으면: 평점.
성분 문서는 여기서 순위를 다시 매길 때(리랭크) 한 번, 추천 이유를 쓸 때 또 한 번 쓰입니다.
"""

import math
from dataclasses import dataclass

from app import models
from app.ingredients import Concern, Evidence, Ingredient, find_ingredients
from app.products import Product
from app.search import chunk_vector

CATEGORIES = ("크림", "세럼", "토너패드", "클렌징", "선크림")
EVIDENCE_WEIGHT = {Evidence.STRONG: 1.0, Evidence.SOME: 0.6}
# 상품 설명에 이 말이 있으면 그 고민을 다루는 상품으로 봅니다.
CONCERN_WORDS = {
    Concern.DRY: ("건성", "건조", "보습", "수분"),
    Concern.BARRIER: ("장벽",),
    Concern.SENSITIVE: ("민감", "진정", "저자극"),
    Concern.SPOT: ("잡티", "기미", "미백", "브라이트닝", "톤"),
    Concern.WRINKLE: ("주름", "탄력"),
    Concern.OIL: ("지성", "피지", "모공", "유분", "번들", "보송", "산뜻", "매트"),
    Concern.ACNE: ("여드름", "트러블"),
    Concern.TEXTURE: ("각질", "피부결", "모공"),
    Concern.SUN: ("자외선", "SPF"),
}
SKIN_WORDS = {
    Concern.DRY: ("건성",),
    Concern.SENSITIVE: ("민감",),
    Concern.OIL: ("지성",),
    Concern.ACNE: ("여드름", "트러블"),
}
# 성분만 크게 보면(3:1), 흔한 성분 하나 때문에 정작 그 고민을 위해 나온 상품이 밀렸습니다. (docs/evaluation.md)
INGREDIENT_WEIGHT = 2  # 성분이 맞는 정도(0~1)
DESCRIPTION_WEIGHT = 2  # 상품이 내세우는 피부 타입과 특징이 맞는 정도(0~1)
USUAL_RATING = 4.7  # 거의 모든 상품이 4.7~4.9입니다.
USUAL_REVIEWS = 50  # 리뷰가 이보다 적으면 평점을 덜 믿습니다. 리뷰 수를 모르면 이만큼이라고 봅니다.


@dataclass(frozen=True)
class Conditions:
    category: str | None = None
    concerns: tuple[Concern, ...] = ()
    price_min: int | None = None
    price_max: int | None = None
    wanted: tuple[str, ...] = ()
    excluded: tuple[str, ...] = ()
    pregnant: bool = False
    traits: tuple[str, ...] = ()  # 톤업, 산뜻한, 비건처럼 성분도 고민도 아닌 특징

    @property
    def basis(self) -> str:
        """무엇을 기준으로 순위를 매길지"""
        if self.concerns or self.wanted:
            return "성분"
        return "설명" if self.traits else "평점"


def value(product: Product, name: str) -> str:
    return product.facts[name].value if name in product.facts else ""


def known_ingredients(product: Product) -> list[Ingredient]:
    return find_ingredients(value(product, "ingredients"))


def helpful_ingredients(product: Product) -> list[Ingredient]:
    """이 상품에서 '도움을 줄 수 있다'고 말해도 되는 성분. 근거가 부족하거나 제품 종류가 다르면 뺍니다."""
    return [
        i for i in known_ingredients(product)
        if i.helps and i.evidence != Evidence.WEAK
        and (product.category == "클렌징" or not i.rinse_off_only)
    ]


def contains(product: Product, ingredient: str) -> bool:
    """이름이 달라도 같은 성분이면 찾습니다. (예: 비타민C = 아스코빅애씨드)"""
    asked = find_ingredients(ingredient)
    if asked:
        return any(i in known_ingredients(product) for i in asked)
    squash = lambda text: "".join(text.lower().split())  # noqa: E731
    return squash(ingredient) in squash(value(product, "ingredients"))


def broken_condition(product: Product, wanted: Conditions) -> str | None:
    """어긴 조건 하나를 돌려줍니다. 모두 지키면 None.

    가격을 모르는 상품은 여기서 떨어뜨리지 않습니다. 가격을 확인한 다음 다시 검사합니다.
    """
    if wanted.category and product.category != wanted.category:
        return "종류가 다름"
    if price := value(product, "price"):
        if wanted.price_min is not None and int(price) < wanted.price_min:
            return "가격이 조건보다 낮음"
        if wanted.price_max is not None and int(price) > wanted.price_max:
            return "가격이 조건보다 높음"
    if (wanted.excluded or wanted.pregnant) and "ingredients" not in product.facts:
        return "성분을 몰라 뺄 성분이 있는지 확인할 수 없음"
    for ingredient in wanted.excluded:
        if contains(product, ingredient):
            return f"빼 달라는 성분({ingredient})이 있음"
    if wanted.pregnant and any(i.avoid_in_pregnancy for i in known_ingredients(product)):
        return "임신 중 피해야 하는 성분이 있음"
    return None


def rank(
    question: str, products: list[Product], wanted: Conditions, use_ingredients: bool = True
) -> list[tuple[float, Product]]:
    """(점수, 상품)을 점수 높은 순서로 돌려줍니다."""
    fits = [p for p in products if broken_condition(p, wanted) is None]
    if not fits:
        return []
    if wanted.basis == "평점":
        scores = [trusted_rating(p) for p in fits]
    else:
        vector = models.embed(question)
        scores = [
            similarity(vector, p) + DESCRIPTION_WEIGHT * description_fit(p, wanted) + (trusted_rating(p) or USUAL_RATING) / 10
            for p in fits
        ]
    if wanted.basis == "성분" and use_ingredients:
        # 성분을 모르는 상품은 0점이 아니라 평균을 줍니다. 정보가 없는 것은 나쁜 것이 아닙니다.
        found = [ingredient_fit(p, wanted) if "ingredients" in p.facts else None for p in fits]
        known = [score for score in found if score is not None]
        average = sum(known) / len(known) if known else 0.0
        scores = [s + (average if f is None else f) for s, f in zip(scores, found)]
    has_budget = wanted.price_min is not None or wanted.price_max is not None

    def order(pair: tuple[float, Product]) -> tuple[bool, float]:
        # 예산을 말했다면, 가격을 모르는 상품은 가격을 아는 상품 뒤에 둡니다.
        return (not has_budget or "price" in pair[1].facts, pair[0])

    return sorted(zip(scores, fits), key=order, reverse=True)


def product_text(product: Product) -> str:
    names = ("skin_type", "features")
    return " ".join([product.category, product.name, *(value(product, n) for n in names)])


def similarity(vector: list[float], product: Product) -> float:
    other = chunk_vector(product_text(product))
    lengths = math.hypot(*vector) * math.hypot(*other)
    return math.sumprod(vector, other) / lengths if lengths else 0.0


def description_fit(product: Product, wanted: Conditions) -> float:
    """판매 설명이 고민이나 원하는 특징과 맞는 정도(0~1)."""
    skin, text = value(product, "skin_type"), product_text(product)
    points = []
    for concern in wanted.concerns:
        point = float(any(word in text for word in CONCERN_WORDS[concern]))
        if concern in SKIN_WORDS:
            named = any(word in skin for word in SKIN_WORDS[concern])
            open_to_all = not skin or "모든" in skin
            point = (point + (1 if named else 0.5 if open_to_all else 0)) / 2
        points.append(point)
    points += [float(trait in text) for trait in wanted.traits]
    return average_of(points)


def trusted_rating(product: Product) -> float:
    """리뷰가 적을수록 보통 평점(4.7)에 가깝게 당긴 평점. 평점을 모르면 0.

    그대로 쓰면 리뷰 1개짜리 5.0이 리뷰 4만 개짜리 4.9를 이깁니다.
    """
    if "rating" not in product.facts:
        return 0.0
    reviews = int(value(product, "review_count") or USUAL_REVIEWS)
    total = float(value(product, "rating")) * reviews + USUAL_RATING * USUAL_REVIEWS
    return total / (reviews + USUAL_REVIEWS)


def ingredient_fit(product: Product, wanted: Conditions) -> float:
    """성분 문서로 매기는 점수. 근거가 충분한 성분일수록 높고, 조심할 성분이 있으면 깎습니다."""
    ingredients = known_ingredients(product)
    points = [
        max((EVIDENCE_WEIGHT[i.evidence] for i in helpful_ingredients(product) if concern in i.helps), default=0.0)
        for concern in wanted.concerns
    ]
    careful = any(concern in i.caution_for for i in ingredients for concern in wanted.concerns)
    asked = [float(contains(product, name)) for name in wanted.wanted]
    return INGREDIENT_WEIGHT * (average_of(points) - 0.25 * careful + average_of(asked))


def average_of(points: list[float]) -> float:
    return sum(points) / len(points) if points else 0.0
