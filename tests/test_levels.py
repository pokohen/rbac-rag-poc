"""회원 등급: 하루 질문 수, 추천 상품 수, 가격 확인, 회원 관리."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app import finder, levels, llm
from app.db import connect
from app.main import app
from app.products import save_product
from app.users import add_admin, remove_admin
from tests.test_finder import FakeClaude, ask_api, item, make_prices_old, product_db, signed_in  # noqa: F401

client = TestClient(app)


def me(headers):
    return client.get("/me", headers=headers).json()


def set_level(admin, username, level):
    return client.put(f"/admin/members/{username}", json={"level": level}, headers=admin)


@pytest.fixture(scope="module")
def admin():
    headers = signed_in("level_admin")
    add_admin("level_admin")
    return headers


def test_new_member_starts_as_basic():
    assert me(signed_in("level1")) == {
        "username": "level1", "level": "일반", "daily_questions": 10, "questions_left": 10,
    }


@pytest.mark.parametrize("name, level, status, expected", [
    ("join_basic", {"level": "일반"}, 201, "일반"), ("join_gold", {"level": "골드"}, 201, "골드"),
    ("join_none", {}, 201, "일반"), ("join_admin", {"level": "운영"}, 422, None),
])
def test_level_is_chosen_when_signing_up(name, level, status, expected):
    """운영은 고를 수 없고, 계정도 만들어지지 않습니다."""
    account = {"username": name, "password": "my-password-1"}
    assert client.post("/signup", json={**account, **level}).status_code == status
    login = client.post("/login", json=account)
    assert login.status_code == (200 if expected else 401)
    if expected:
        assert me({"Authorization": f"Bearer {login.json()['access_token']}"})["level"] == expected


def test_signing_up_again_cannot_raise_the_level():
    headers = signed_in("join_twice")
    again = {"username": "join_twice", "password": "my-password-1", "level": "골드"}
    assert client.post("/signup", json=again).status_code == 409
    assert me(headers)["level"] == "일반"


def test_daily_limit_survives_deleting_chats_and_resets_the_next_day(monkeypatch):
    headers, claude = signed_in("level2"), FakeClaude()
    chat_id = ask_api(monkeypatch, headers)[1][0]["chat"]["id"]
    client.delete(f"/chats/{chat_id}", headers=headers)
    assert me(headers)["questions_left"] == 9
    while levels.take_question("level2", 10):
        pass
    status, (body,) = ask_api(monkeypatch, headers, claude)
    assert (status, body["detail"]) == (429, "Daily question limit exceeded") and not claude.calls
    assert client.get("/chats", headers=headers).json() == []  # 빈 대화를 남기지 않습니다
    assert ask_api(monkeypatch, signed_in("level3"))[0] == 200  # 다른 회원은 그대로
    with connect() as db:
        db.execute("UPDATE question_counts SET day = date('now', '-1 day')")
    assert me(headers)["questions_left"] == 10


def test_simultaneous_questions_cannot_pass_the_limit():
    signed_in("level4")
    with ThreadPoolExecutor(8) as pool:
        taken = list(pool.map(lambda _: levels.take_question("level4", 10), range(30)))
    assert sum(taken) == levels.asked_today("level4") == 10


def test_questions_we_could_not_answer_are_not_counted(monkeypatch):
    headers = signed_in("level5")
    failing = FakeClaude(understand=finder.AgentError("x"))
    assert ask_api(monkeypatch, headers, failing)[1][-1]["result"]["status"] == "unavailable"
    assert ask_api(monkeypatch, headers, chat_id=999999)[0] == 404
    monkeypatch.setattr(llm, "DAILY_BUDGET", 0)
    assert ask_api(monkeypatch, headers)[1][0]["detail"] == "Daily budget exceeded"
    assert me(headers)["questions_left"] == 10


def test_level_changes_apply_to_the_next_question(monkeypatch, admin):
    for number in range(10, 16):
        save_product(item(number))
    make_prices_old()
    headers = signed_in("level6")

    def ask():
        claude = FakeClaude(search=[])
        claude.answers[None] = lambda _: []  # 웹 검색에서 새 가격을 찾지 못함
        cards = ask_api(monkeypatch, headers, claude)[1][-1]["result"]["cards"]
        return len(cards), claude.count(None)

    assert ask() == (3, 0)  # 일반: 3개, 저장된 가격
    assert set_level(admin, "level6", "골드").status_code == 204
    assert ask() == (5, 5)  # 골드: 5개, 가격을 다시 확인
    assert me(headers)["level"] == "골드" and me(headers)["questions_left"] == 48
    assert set_level(admin, "level6", "일반").status_code == 204
    assert me(headers)["questions_left"] == 8


def test_admin_has_no_limit(monkeypatch, admin):
    while levels.asked_today("level_admin") < 60:
        assert levels.take_question("level_admin", None)
    assert ask_api(monkeypatch, admin)[0] == 200
    assert me(admin)["level"] == "운영" and me(admin)["questions_left"] is None


def test_safety_is_the_same_for_every_level(monkeypatch, admin):
    save_product(item(20, ingredients="레티놀, 세라마이드"))
    headers, results = signed_in("level7"), []
    for level in ("일반", "골드"):
        set_level(admin, "level7", level)
        claude = FakeClaude(understand={"kind": "recommend", "category": "크림", "concerns": ["건조"], "price_min": None,
                                        "price_max": None, "wanted": [], "excluded": [], "pregnant": True, "traits": [], "men_only": False, "routine": False})
        result = ask_api(monkeypatch, headers, claude)[1][-1]["result"]
        assert claude.count(finder.VERIFY_RULES) == len(result["cards"]) > 0
        assert "레티놀" not in json.dumps(result["cards"], ensure_ascii=False)
        results.append(result["notices"])
    assert results[0] == results[1] == [finder.CHECK_LABEL, finder.ASK_DOCTOR]


def test_members_cannot_change_levels():
    headers = signed_in("level8")
    denied = set_level(headers, "level8", "골드")
    missing = client.get("/no-such-page", headers=headers)
    assert denied.status_code == missing.status_code == 404 and denied.content == missing.content
    assert me(headers)["level"] == "일반"


def test_admins_are_not_made_or_changed_on_the_web(admin):
    signed_in("level9")
    assert set_level(admin, "level9", "운영").status_code == 422
    assert set_level(admin, "level_admin", "일반").status_code == 404
    assert set_level(admin, "no_such_user", "골드").status_code == 404
    members = {m["username"]: m["level"] for m in client.get("/admin/members", headers=admin).json()}
    assert members["level9"] == "일반" and members["level_admin"] == "운영"


def test_removed_admin_goes_back_to_the_old_level(admin):
    headers = signed_in("level10")
    set_level(admin, "level10", "골드")
    add_admin("level10")
    assert me(headers)["level"] == "운영"
    remove_admin("level10")
    assert me(headers)["level"] == "골드"


# --- 가격대 ---


@pytest.mark.parametrize("price, band", [
    (900, "1천 원 미만"), (9900, "9천 원대"), (10000, "1만 원대"), (14400, "1만 원대"), (128000, "12만 원대"),
])
def test_price_band(price, band):
    assert levels.price_band(price) == band


@pytest.mark.parametrize("condition, shown", [
    ("가격: ~20,000원", "가격: ~20,000원"),  # 손님이 말한 예산
    ("가격: ~14,399원", "가격: ~1만 원대"),  # '더 저렴한 걸로'에서 나온 값: 앞 상품이 14,400원이라는 뜻
    ("가격: 20,000원~29,999원", "가격: 20,000원~2만 원대"), ("고민: 건조", "고민: 건조"),
])
def test_budget_does_not_reveal_a_price(condition, shown):
    assert levels.rough_budget(condition) == shown


def test_basic_members_never_receive_exact_prices(monkeypatch, admin):
    """답에도, 저장된 대화에도 정확한 가격이 없습니다. 골드가 되면 같은 대화에서 보이고, 내려가면 다시 가려집니다."""
    save_product(item(30, price="14400", list_price="18000"))
    headers = signed_in("level_price")
    lines = ask_api(monkeypatch, headers, FakeClaude())[1]
    chat = f"/chats/{lines[0]['chat']['id']}"

    def saved():
        return client.get(chat, headers=headers).json()[0]["result"]

    for result in (lines[-1]["result"], saved()):
        text = json.dumps(result, ensure_ascii=False)
        assert "14400" not in text and "18000" not in text and "15000" not in text
        assert {card["price_band"] for card in result["cards"]} == {"1만 원대"}
        assert all(card["url"] for card in result["cards"])  # 올리브영 링크는 그대로
    set_level(admin, "level_price", "골드")
    prices = [card["facts"]["price"]["value"] for card in saved()["cards"]]
    assert "14400" in prices and all(card["facts"]["price"]["checked_at"] for card in saved()["cards"])
    set_level(admin, "level_price", "일반")
    assert "14400" not in json.dumps(saved())
