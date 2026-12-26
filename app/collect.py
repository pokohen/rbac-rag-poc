"""상품 수집 (터미널 전용). 실행: python -m app.collect --per-category 20 --budget 4

올리브영에 직접 접속하지 않습니다. Claude의 웹 검색으로 공개된 검색 결과를 읽습니다.
    1단계: 종류마다 올리브영 상품 찾기 (이름, 가격, 평점). 누구나 쓰는 상품과 남성용을 따로 찾는다
    2단계: 상품마다 공식 사이트에서 상세 정보 찾기 (피부 타입, 특징, 성분, 사용법)
           가격이나 평점이 빠졌으면 올리브영에서 한 번 더 찾기
요금은 .env의 ANTHROPIC_API_KEY로 나옵니다. 중간에 멈춰도 다시 실행하면 이어서 합니다.
"""

import argparse
import json
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor

import anthropic
from dotenv import load_dotenv

from app.ingredients import find_ingredients
from app.products import DETAIL_FIELDS, SHOP_FIELDS, Fact, Product
from app.products import load_products, save_facts, save_product

MODEL = "claude-haiku-5-5"
# 달러. 입력과 출력은 100만 토큰, 검색은 1번 기준입니다.
INPUT_PRICE, OUTPUT_PRICE, SEARCH_PRICE = 0.10, 0.50, 0.01
MAX_CALL_COST = 0.05  # 한 번 부를 때 넉넉히 잡은 금액. 부르기 전에 이만큼 떼어 둡니다.
MAX_PRICE_COST = 0.02  # 가격 찾기는 검색을 한 번만 하므로 적게 듭니다(보통 0.011달러).
SHOP = "oliveyoung.co.kr"
WORKERS = 16
MAKEUP = re.compile(r"(?<![a-z])(?:BB|CC)(?![a-z])|비비\s?크림|씨씨\s?크림|쿠션|파운데이션|컨실러", re.IGNORECASE)
SEARCH_TOOL = {
    "type": "web_search_20260318", "name": "web_search",
    # 코드로 결과를 거르는 기능을 끕니다. 켜 두면 검색이 입력 오류로 실패할 때가 있었습니다.
    "allowed_callers": ["direct"],
}

CATEGORIES = {
    "올인원": ["남성 올인원 로션", "남자 올인원 에센스 옴므", "포맨 올인원 젤", "남성 올인원 크림", "옴므 올인원 플루이드",
            "지성 피부 남성 올인원", "민감성 피부 남성 올인원"],
    "스킨": ["남성 스킨", "남자 토너", "애프터쉐이브 스킨", "옴므 스킨 토너", "포맨 토너", "면도 후 진정 스킨"],
    "크림": ["민감성 피부 수분크림", "건성 피부 보습 크림", "지성 피부 수분 젤크림", "장벽 세라마이드 크림",
           "탄력 주름개선 크림", "시카 진정 크림", "판테놀 크림", "재생 크림 저자극", "히알루론산 수분크림"],
    "세럼": ["비타민C 잡티 세럼", "히알루론산 수분 세럼", "나이아신아마이드 세럼", "레티놀 주름 세럼",
           "진정 앰플", "모공 피지 세럼"],
    "토너패드": ["진정 토너패드", "각질 모공 토너패드", "수분 토너패드", "비타민 잡티 토너패드",
             "민감성 저자극 패드", "티트리 여드름 패드", "어성초 패드", "PHA 패드"],
    "클렌징": ["약산성 클렌징폼", "민감성 클렌징폼", "클렌징오일", "클렌징밤", "클렌징워터", "여드름성 피부 클렌저"],
    "선크림": ["민감성 무기자차 선크림", "지성 피부 선크림", "건성 촉촉한 선크림", "선세럼", "톤업 선크림", "선스틱"],
}

# 누구나 쓰는 상품이 이미 가득 찬 종류에서, 남성용이라고 적힌 상품을 따로 더 찾습니다.
MEN = {
    "크림": ["포맨 수분 크림", "남성 로션", "옴므 크림"],
    "클렌징": ["포맨 클렌징폼", "남성 쉐이빙 클렌징폼", "옴므 폼클렌저"],
    "선크림": ["남성 선크림 포맨", "맨 선스크린", "옴므 선크림"],  # 남성용이 거의 없습니다. 세럼은 찾지 못해 뺐습니다.
}

FIND_PRODUCTS = """웹 검색으로 올리브영의 "{query}" 상품을 찾으세요. 검색은 한 번이면 충분합니다.
얼굴에 쓰는 "{category}" 종류만, 서로 다른 상품으로 10개까지 고르세요. 기획전이나 검색 페이지는 빼세요.
검색 결과에 실제로 적힌 값만 쓰고, 없으면 null로 두세요. 추측하지 마세요.
price는 지금 파는 값(할인가), list_price는 할인 전 정가입니다. 어느 쪽인지 모르면 price에만 쓰세요.
마지막에 JSON 배열 하나만 출력하세요:
[{{"goods_no": "주소의 goodsNo 값", "brand": "", "name": "용량과 [광고 문구]를 뺀 상품명", "size": "",
"price": 숫자, "list_price": 숫자, "rating": 숫자, "review_count": 숫자}}]"""

FIND_DETAILS = """화장품 "{brand} {name}"({category})의 상세 정보를 웹 검색으로 찾으세요.
브랜드 공식 사이트를 먼저 찾고, 없으면 판매처를 쓰세요. 이름이 비슷한 다른 제품과 헷갈리지 마세요.
검색 결과에 실제로 적힌 내용만 쓰고, 없으면 null로 두세요. 추측하지 마세요.
마지막에 JSON 하나만 출력하세요. 네 항목은 각각 {{"value": "짧은 한국어", "url": "출처", "official": 공식 사이트면 true}} 또는 null입니다.
{{"skin_type": 맞는 피부 타입, "features": 특징, "ingredients": 들어 있는 성분 이름을 쉼표로 15개까지,
"how_to_use": 사용법}}
skin_type은 판매 설명에 적힌 것만 쓰고, 고객 리뷰에서 짐작하지 마세요.
ingredients는 제품이 내세우는 성분과 효과가 있는 성분부터 쓰세요. 향료, 변성알코올, 자외선 차단 성분이 있으면 꼭 넣으세요.
정제수, 용제, 점도 조절제 같은 바탕 성분은 빼고, '무첨가'라고 적힌 성분도 넣지 마세요."""

FIND_PRICE = """웹 검색으로 올리브영의 "{brand} {name}"(상품 번호 {goods_no})을 한 번만 검색하세요.
검색 결과에 실제로 적힌 값만 쓰고, 없으면 null로 두세요. 추측하거나 다른 상품의 값을 쓰지 마세요.
price는 지금 파는 값(할인가), list_price는 할인 전 정가입니다. 어느 쪽인지 모르면 price에만 쓰세요.
설명 없이 JSON 배열 하나만 출력하세요:
[{{"goods_no": "주소의 goodsNo 값", "brand": "{brand}", "name": "{name}",
"price": 숫자, "list_price": 숫자, "rating": 숫자, "review_count": 숫자}}]"""


class BudgetExceeded(Exception):
    pass


class Researcher:
    """Claude에게 웹 검색을 시키고, 쓴 돈을 셉니다. 한도를 넘으면 더 부르지 않습니다."""

    def __init__(self, client: anthropic.Anthropic, budget: float):
        self.client = client
        self.budget = budget
        self.spent = 0.0
        self.input_tokens = self.output_tokens = 0
        self.reserved = 0.0  # 지금 돌고 있는 요청들이 쓸 돈
        self.changed = threading.Condition()  # 위의 숫자들을 지키는 잠금

    def find_price(self, product: Product) -> Product | None:
        """올리브영 검색 결과에서 이 상품의 가격과 평점을 찾습니다.

        적힌 숫자를 옮기기만 하면 되므로 추론을 끄고 검색도 한 번만 합니다(약 7초 -> 2초).
        지시만으로는 검색을 건너뛸 때가 있어 tool_choice로 반드시 검색하게 합니다.
        """
        response = self.call(
            MAX_PRICE_COST,
            model=MODEL,
            max_tokens=4000,
            thinking={"type": "disabled"},
            output_config={"effort": "low"},
            messages=[{"role": "user", "content": FIND_PRICE.format(
                brand=product.brand, name=product.name, goods_no=product.goods_no
            )}],
            tools=[{**SEARCH_TOOL, "max_uses": 1, "allowed_domains": [SHOP]}],
            tool_choice={"type": "tool", "name": SEARCH_TOOL["name"]},
        )
        if response.stop_reason != "end_turn":
            return None
        found = to_products(parse_json(answer_text(response)), product.category, result_urls(response.content))
        return next((p for p in found if p.goods_no == product.goods_no), None)

    def ask(self, prompt: str, **search_options) -> tuple[object, set[str]]:
        """(답변의 JSON, 검색 결과에 실제로 나온 주소들). JSON이 없으면 None."""
        question = {"role": "user", "content": prompt}
        messages, urls = [question], set()
        for _ in range(3):
            response = self.call(
                model=MODEL,
                max_tokens=16000,
                output_config={"effort": "low"},
                messages=messages,
                tools=[{**SEARCH_TOOL, "max_uses": 3, **search_options}],
            )
            urls |= result_urls(response.content)
            if response.stop_reason != "pause_turn":
                break
            messages = [question, {"role": "assistant", "content": response.content}]
        if response.stop_reason != "end_turn":
            return None, urls
        return parse_json(answer_text(response)), urls

    def call(self, max_cost: float = MAX_CALL_COST, **request):
        """max_cost만큼 떼어 두고 부릅니다. 동시에 도는 요청까지 합쳐도 한도 안일 때만 부릅니다. 남이 떼어 둔 돈 때문에 모자라면 끝나기를 기다립니다."""
        with self.changed:
            while self.spent + self.reserved + max_cost > self.budget:
                if not self.reserved:  # 기다려도 돌아올 돈이 없습니다.
                    raise BudgetExceeded
                self.changed.wait()
            self.reserved += max_cost
        response = None
        try:
            response = self.client.messages.create(**request)
            return response
        finally:
            with self.changed:
                self.reserved = max(0.0, round(self.reserved - max_cost, 6))  # 소수 오차가 남으면 끝없이 기다립니다.
                if response:
                    self.spent += call_cost(response.usage)
                    self.input_tokens += response.usage.input_tokens
                    self.output_tokens += response.usage.output_tokens
                self.changed.notify_all()


def call_cost(usage) -> float:
    searches = usage.server_tool_use.web_search_requests if usage.server_tool_use else 0
    tokens = usage.input_tokens * INPUT_PRICE + usage.output_tokens * OUTPUT_PRICE
    return tokens / 1_000_000 + searches * SEARCH_PRICE


def answer_text(response) -> str:
    return "".join(b.text for b in response.content if b.type == "text")


def result_urls(content) -> set[str]:
    return {
        result.url
        for block in content
        if block.type == "web_search_tool_result" and isinstance(block.content, list)
        for result in block.content
    }


def parse_json(text: str) -> object:
    """글 속의 JSON 하나를 꺼냅니다. 설명이 앞뒤에 붙어 있어도 됩니다."""
    fenced = re.findall(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    for part in [*reversed(fenced), *re.findall(r"\[.*\]|\{.*\}", text, re.DOTALL)]:
        try:
            return json.loads(part)
        except json.JSONDecodeError:
            continue
    return None


def goods_number(url: str) -> str | None:
    found = re.search(r"[?&]goodsNo=(A\d+)", url)
    return found[1] if found else None


def clean_name(brand: str, name: str) -> str:
    """브랜드, 용량, 기획 세트 표시를 뺀 상품 이름."""
    name = re.sub(r"\[.*?\]|\(.*?\)", " ", name)
    name = re.sub(r"\d+(?:\.\d+)?\s*(?:ml|g|매|입|개|ea)\b|\d+\s*\+\s*\d+", " ", name, flags=re.IGNORECASE)
    name = re.sub(r"더블|기획/단품|기획|세트|단품|증정|증량|한정|어워즈|본품|리필|대용량", " ", name)
    spaced = r"\s*".join(re.escape(letter) for letter in "".join(brand.split()))  # '아이디얼포맨' = '아이디얼 포맨'
    name = re.sub(rf"^\s*{spaced}(?=\s)", " ", name)
    return re.sub(r"\s+", " ", name).strip(" /+")


def same_product_key(brand: str, name: str) -> str:
    """기획 세트나 용량만 다른 상품을 하나로 봅니다."""
    return re.sub(r"\W", "", brand + clean_name(brand, name)).lower()


def number(value: object, low: float, high: float) -> str | None:
    """숫자이고 말이 되는 범위일 때만 씁니다."""
    if isinstance(value, bool) or not isinstance(value, int | float) or not low <= value <= high:
        return None
    return f"{value:g}" if value < 1000 else str(int(value))


def to_products(rows: object, category: str, urls: set[str]) -> list[Product]:
    """검색 결과에 실제로 있는 상품 번호만 받아들입니다."""
    real = {goods_number(url) for url in urls} - {None}
    products = []
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict) or row.get("goods_no") not in real:
            continue
        if not (row.get("name") and row.get("brand")):
            continue
        brand = str(row["brand"]).strip()
        name = clean_name(brand, str(row["name"]))
        if not name or re.search(r"택\s*\d", name):  # '3종 중 택 1'은 어느 상품인지 정할 수 없습니다.
            continue
        if MAKEUP.search(name) or (category != "선크림" and re.search(r"선\s?(?:크림|스틱|세럼)|선스크린", name)):
            continue  # 색조이거나, 다른 종류로 잘못 찾은 선크림
        product = Product(row["goods_no"], category, brand, name)
        values = {
            "price": number(row.get("price"), 500, 1_000_000),
            "list_price": number(row.get("list_price"), 500, 1_000_000),
            "rating": number(row.get("rating"), 1, 5),
            "review_count": number(row.get("review_count"), 1, 10_000_000),
            "size": str(row["size"]).strip() if row.get("size") else None,
        }
        product.facts.update({k: Fact(v, product.url) for k, v in values.items() if v})
        products.append(product)
    return products


def to_facts(row: object, urls: set[str]) -> dict[str, Fact]:
    """출처가 실제 검색 결과에 있는 값만 받아들입니다."""
    facts = {}
    for name in DETAIL_FIELDS:
        item = row.get(name) if isinstance(row, dict) else None
        if isinstance(item, dict) and item.get("value") and item.get("url") in urls:
            facts[name] = Fact(str(item["value"]).strip(), item["url"], item.get("official") is True)
    return facts


def find_products(researcher: Researcher, per_category: int, men: bool = False) -> None:
    """men이면 남성용이라고 적힌 상품만 세고, 그런 상품만 저장합니다."""
    wanted = MEN if men else CATEGORIES
    saved = load_products()
    seen = {same_product_key(p.brand, p.name) for p in saved}
    counts = {c: sum(p.category == c and (p.for_men or not men) for p in saved) for c in wanted}
    jobs = [(c, q) for c, queries in wanted.items() if counts[c] < per_category for q in queries]

    def search(job):
        category, query = job
        prompt = FIND_PRODUCTS.format(query=query, category=category)
        found = attempt(query, lambda: researcher.ask(prompt, allowed_domains=[SHOP]))
        return to_products(found[0], category, found[1]) if found else []

    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(search, jobs))
    # 질문마다 돌아가며 하나씩 골라, 한 가지 피부 고민으로 쏠리지 않게 합니다.
    for rank in range(10):
        for products in results:
            if rank >= len(products):
                continue
            product = products[rank]
            key = same_product_key(product.brand, product.name)
            if men and not product.for_men:
                continue
            if key in seen or counts[product.category] >= per_category:
                continue
            seen.add(key)
            counts[product.category] += 1
            save_product(product)


def find_details(researcher: Researcher, limit: int | None = None) -> None:
    def research(product: Product) -> None:
        names = {"brand": product.brand, "name": product.name}
        prompt = FIND_DETAILS.format(**names, category=product.category)
        found = attempt(product.name, lambda: researcher.ask(prompt, blocked_domains=[SHOP]))
        if found and found[1]:  # 검색 자체가 실패했으면 다음 실행 때 다시 조사합니다.
            save_facts(product.goods_no, to_facts(*found), detailed=True)

    def recheck_price(product: Product) -> None:
        found = attempt(product.name, lambda: researcher.find_price(product))
        if found:
            save_facts(product.goods_no, {k: f for k, f in found.facts.items() if k not in product.facts})

    products = load_products(only_undetailed=True)[:limit]
    with ThreadPoolExecutor(WORKERS) as pool:
        jobs = [pool.submit(research, p) for p in products]
        jobs += [
            pool.submit(recheck_price, p) for p in products if not {"price", "rating"} <= p.facts.keys()
        ]
    for job in jobs:
        job.result()  # 예상하지 못한 오류는 숨기지 않습니다.


def attempt(label: str, work):
    """하나가 실패해도 나머지는 계속합니다."""
    try:
        return work()
    except BudgetExceeded:
        return None
    except anthropic.APIError as error:
        print(f"실패: {label} ({type(error).__name__})")
        return None


def report() -> None:
    products = load_products()
    print(f"\n상품 {len(products)}개")
    if not products:
        return
    for name in (*SHOP_FIELDS, *DETAIL_FIELDS):
        facts = [p.facts[name] for p in products if name in p.facts]
        official = f" (공식 {sum(f.official for f in facts)})" if name in DETAIL_FIELDS else ""
        print(f"  {name:<13}{len(facts):>4}  {len(facts) / len(products):>4.0%}{official}")
    linked = sum(
        bool(find_ingredients(p.facts["ingredients"].value)) for p in products if "ingredients" in p.facts
    )
    print(f"  성분 문서와 연결 {linked}  {linked / len(products):.0%}")
    for category in CATEGORIES:
        found = [p for p in products if p.category == category]
        print(f"  {category}: {len(found)}개 (남성용 {sum(p.for_men for p in found)}개)")


def main() -> None:
    parser = argparse.ArgumentParser(description="올리브영 스킨케어 상품 수집")
    parser.add_argument("--per-category", type=int, default=20, help="종류마다 모을 상품 수")
    parser.add_argument("--men", type=int, default=8, help="크림, 클렌징처럼 공용인 종류마다 모을 남성용 상품 수")
    parser.add_argument("--budget", type=float, default=4.0, help="이번 실행에서 쓸 최대 금액(달러)")
    parser.add_argument("--details", type=int, help="이번에 상세 조사할 상품 수 (기본: 전부)")
    parser.add_argument("--report", action="store_true", help="수집하지 않고 현황만 보기")
    args = parser.parse_args()
    if not args.report:
        load_dotenv()
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise SystemExit(".env에 ANTHROPIC_API_KEY가 필요합니다.")
        with anthropic.Anthropic(api_key=key, timeout=120, max_retries=2) as client:
            researcher = Researcher(client, args.budget)
            find_products(researcher, args.per_category)
            find_products(researcher, args.men, men=True)
            find_details(researcher, args.details)
        print(f"쓴 돈: 약 ${researcher.spent:.2f}")
    report()


if __name__ == "__main__":
    main()
