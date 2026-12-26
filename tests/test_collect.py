import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from app import collect, products
from app.collect import Researcher, parse_json, same_product_key, to_facts, to_products
from app.products import Fact, Product, load_products, save_facts, save_product

URL = "https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=A000000000001&x=1"
KNOWN = {"price": Fact("12000", URL), "rating": Fact("4.8", URL)}
ROW = {"goods_no": "A000000000001", "brand": "별빛", "name": "수분 크림", "price": 12000, "rating": 4.8}


@pytest.fixture(autouse=True)
def empty_db(tmp_path, monkeypatch):
    monkeypatch.setattr(products, "DB_PATH", tmp_path / "products.db")


def reply(text, urls=(), stop_reason="end_turn", searches=1):
    results = [SimpleNamespace(url=url) for url in urls]
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=[
            SimpleNamespace(type="web_search_tool_result", content=results),
            SimpleNamespace(type="text", text=text),
        ],
        usage=SimpleNamespace(
            input_tokens=10_000, output_tokens=1_000,
            server_tool_use=SimpleNamespace(web_search_requests=searches),
        ),
    )


def researcher(*replies, budget=1.0):
    replies = iter(replies)
    create = lambda **_: next(replies)  # noqa: E731
    return Researcher(SimpleNamespace(messages=SimpleNamespace(create=create)), budget)


def test_made_up_goods_number_is_rejected():
    made_up = {**ROW, "goods_no": "A000000000009"}
    assert [p.goods_no for p in to_products([ROW, made_up], "크림", {URL})] == ["A000000000001"]


def test_strange_numbers_are_dropped():
    row = {**ROW, "price": 3, "rating": 48, "review_count": "많음", "list_price": True}
    assert to_products([row], "크림", {URL})[0].facts == {}


def test_fact_needs_a_source_from_the_search_results():
    row = {
        "skin_type": {"value": "민감성", "url": "https://a.example/1", "official": True},
        "features": {"value": "지어낸 말", "url": "https://made-up.example", "official": True},
        "ingredients": None,
    }
    facts = to_facts(row, {"https://a.example/1"})
    assert facts == {"skin_type": Fact("민감성", "https://a.example/1", True)}


@pytest.mark.parametrize("broken", [None, "글", 3, [], [None], {"a": 1}])
def test_unexpected_answers_do_not_crash(broken):
    assert to_products(broken, "크림", {URL}) == []
    assert to_facts(broken, {URL}) == {}


def test_parse_json():
    assert parse_json('찾았습니다.\n```json\n[{"a": 1}]\n```') == [{"a": 1}]
    assert parse_json('결과: {"a": [1, 2]} 끝') == {"a": [1, 2]}
    assert parse_json("없습니다") is None


def test_sets_and_sizes_are_the_same_product():
    key = same_product_key("별빛", "수분 크림")
    assert same_product_key("별빛", "[1등] 별빛 수분크림 80ml 더블 기획 (+20ml)") == key
    assert same_product_key("별빛", "수분 크림 어워즈 한정기획 (+패치 9매입)") == key
    assert same_product_key("별빛", "진정 크림") != key


def test_names_are_cleaned_and_vague_choices_are_dropped():
    rows = [{**ROW, "name": "별빛 수분 크림 기획/단품 (28ml/50ml)"}, {**ROW, "name": "크림 3종 중 택 1"}]
    assert [p.name for p in to_products(rows, "크림", {URL})] == ["수분 크림"]


def test_stops_at_the_budget():
    asker = researcher(reply("[]"), reply("[]"), budget=0.06)
    asker.ask("첫 질문")
    assert asker.spent == pytest.approx(0.0115)
    with pytest.raises(collect.BudgetExceeded):
        asker.ask("둘째 질문")


def test_running_requests_count_toward_the_budget():
    """한도에 두 개까지만 들어가면, 한꺼번에 다섯을 물어도 두 개씩 돌고 모두 답을 받습니다."""
    running, most, lock = 0, 0, threading.Lock()

    def create(**_):
        nonlocal running, most
        with lock:
            running += 1
            most = max(most, running)
        time.sleep(0.02)
        with lock:
            running -= 1
        return reply("[]")

    asker = Researcher(SimpleNamespace(messages=SimpleNamespace(create=create)), 0.12)
    with ThreadPoolExecutor(5) as pool:
        answers = list(pool.map(asker.ask, ["질문"] * 5))
    assert len(answers) == 5 and most == 2
    assert asker.reserved == 0


def test_waiting_requests_stop_when_the_money_runs_out():
    def create(**_):
        time.sleep(0.02)
        return reply("[]")

    asker = Researcher(SimpleNamespace(messages=SimpleNamespace(create=create)), 0.06)
    with ThreadPoolExecutor(3) as pool:
        jobs = [pool.submit(asker.ask, "질문") for _ in range(3)]
    assert sorted(type(job.exception()).__name__ for job in jobs) == ["BudgetExceeded", "BudgetExceeded", "NoneType"]


def test_unfinished_answer_is_not_used():
    assert researcher(reply('[{"a": 1}]', stop_reason="max_tokens")).ask("질문")[0] is None


def test_paused_search_continues_and_keeps_urls():
    asker = researcher(reply("", ["https://a.example"], "pause_turn"), reply("[1]", ["https://b.example"]))
    assert asker.ask("질문") == ([1], {"https://a.example", "https://b.example"})


def test_details_are_saved_and_not_researched_again():
    save_product(Product("A000000000001", "크림", "별빛", "수분 크림", KNOWN))
    answer = '{"features": {"value": "촉촉함", "url": "https://a.example", "official": true}}'
    collect.find_details(researcher(reply(answer, ["https://a.example"])))
    [product] = load_products()
    assert product.facts["features"].value == "촉촉함" and product.facts["features"].official
    assert product.facts["price"].checked_at
    assert load_products(only_undetailed=True) == []


def test_missing_rating_is_filled_without_touching_known_values(monkeypatch):
    monkeypatch.setattr(collect, "WORKERS", 1)
    save_product(Product("A000000000001", "크림", "별빛", "수분 크림", {"price": Fact("9900", URL)}))
    rows = [ROW, {**ROW, "goods_no": "A000000000002", "rating": 1.0}]
    answer = reply(json.dumps(rows), [URL, "https://x/?goodsNo=A000000000002"])
    collect.find_details(researcher(reply("{}", ["https://a.example"]), answer))
    [product] = load_products()
    assert (product.facts["price"].value, product.facts["rating"].value) == ("9900", "4.8")


def test_failed_search_is_tried_again_next_time():
    save_product(Product("A000000000001", "크림", "별빛", "수분 크림", KNOWN))
    collect.find_details(researcher(reply("{}", [], searches=0)))
    assert len(load_products(only_undetailed=True)) == 1


def test_find_products_removes_duplicates_and_respects_the_limit(monkeypatch):
    monkeypatch.setattr(collect, "CATEGORIES", {"크림": ["가", "나"]})
    monkeypatch.setattr(collect, "WORKERS", 1)
    rows = [ROW, {**ROW, "goods_no": "A000000000002", "name": "수분 크림 기획"},
            {**ROW, "goods_no": "A000000000003", "name": "진정 크림"},
            {**ROW, "goods_no": "A000000000004", "name": "탄력 크림"}]
    urls = [f"https://x/?goodsNo={r['goods_no']}" for r in rows]
    answer = reply(json.dumps(rows, ensure_ascii=False), urls)
    collect.find_products(researcher(answer, answer), per_category=2)
    assert [p.name for p in load_products()] == ["수분 크림", "진정 크림"]


def test_makeup_and_misplaced_sunscreens_are_dropped():
    names = ["옴므 BB 크림", "CC 크림 옴므", "페이스 앤 바디 선 크림", "옴므 수분 크림"]
    rows = [{**ROW, "goods_no": f"A00000000000{n}", "name": name} for n, name in enumerate(names)]
    urls = {f"https://x/?goodsNo={r['goods_no']}" for r in rows}
    assert [p.name for p in collect.to_products(rows, "크림", urls)] == ["옴므 수분 크림"]
    assert collect.clean_name("아이디얼포맨", "아이디얼 포맨 퍼펙트 올인원") == "퍼펙트 올인원"


def test_men_products_are_counted_apart(monkeypatch):
    """크림이 이미 가득 차 있어도 남성용은 더 모으고, 남성용이 아닌 상품은 저장하지 않습니다."""
    monkeypatch.setattr(collect, "MEN", {"크림": ["가"]})
    save_product(Product("A000000000009", "크림", "별빛", "수분 크림", KNOWN))
    rows = [{**ROW, "goods_no": f"A00000000000{n}", "name": name}
            for n, name in enumerate(["진정 크림", "옴므 크림", "포맨 크림"], 1)]
    answer = reply(json.dumps(rows, ensure_ascii=False), [f"https://x/?goodsNo={r['goods_no']}" for r in rows])
    collect.find_products(researcher(answer), per_category=1, men=True)
    assert [p.name for p in load_products()] == ["수분 크림", "옴므 크림"]


def test_new_facts_replace_old_ones():
    save_product(Product("A000000000001", "크림", "별빛", "수분 크림", {"price": Fact("12000", URL)}))
    save_facts("A000000000001", {"price": Fact("9900", URL)})
    assert load_products()[0].facts["price"].value == "9900"
