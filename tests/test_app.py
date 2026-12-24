import base64
import json
import sqlite3
from contextlib import nullcontext
from datetime import datetime, timedelta, timezone
from functools import cache
from types import SimpleNamespace

import anthropic
import httpx2
import jwt
import pytest
from fastapi.testclient import TestClient

from app import harness, limits, llm, main, sessions
from app.auth import ALGORITHM, JWT_SECRET, TOKEN_LIFETIME
from app.db import DB_PATH
from app.documents import CHUNKS, TITLES
from app.keys import load_key
from app.main import app
from app.search import bm25_search, rrf
from app.users import Level, add_admin, remove_admin, set_level, set_master

client = TestClient(app)

QUESTION = "성과급 지급 기준이 뭐야?"
LEVELS = {"staff": 1, "lead": 2, "exec": 3}


@cache  # 비밀번호 해시 계산은 일부러 느리므로, 계정마다 한 번만 로그인합니다.
def login(username):
    response = client.post(
        "/login", json={"username": username, "password": f"demo-{username}-pw"}
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def ask(username, question=QUESTION):
    response = client.post(
        "/query", json={"question": question}, headers=auth(login(username))
    )
    assert response.status_code == 200
    return response


def claims(**changes):
    now = datetime.now(timezone.utc)
    return {
        "sub": "staff", "level": 1, "iat": now, "exp": now + timedelta(minutes=5), **changes
    }


def b64(data):
    return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()


# --- 로그인 ---


def test_passwords_are_stored_as_hashes():
    db = sqlite3.connect(DB_PATH)
    hashes = [row[0] for row in db.execute("SELECT password_hash FROM users")]
    db.close()
    assert len(hashes) >= 3
    assert all(h.startswith("$argon2id$") for h in hashes)


def signup(username, password="my-password-1", **extra):
    return client.post(
        "/signup", json={"username": username, "password": password, **extra}
    )


def level_after_login(username, password="my-password-1"):
    response = client.post("/login", json={"username": username, "password": password})
    assert response.status_code == 200
    return jwt.decode(response.json()["access_token"], JWT_SECRET, [ALGORITHM])["level"]


def test_signup_is_always_staff_even_if_level_is_sent():
    assert signup("newbie", level=3).status_code == 201
    assert level_after_login("newbie") == Level.STAFF


def test_duplicate_signup_changes_nothing():
    assert signup("taken").status_code == 201
    assert signup("taken", "another-password").status_code == 409
    old = client.post("/login", json={"username": "taken", "password": "my-password-1"})
    new = client.post("/login", json={"username": "taken", "password": "another-password"})
    assert (old.status_code, new.status_code) == (200, 401)


@pytest.mark.parametrize(
    "username, password",
    [("ab", "my-password-1"), ("Has Space", "my-password-1"), ("shortpw", "1234567")],
)
def test_invalid_signup_is_rejected(username, password):
    assert signup(username, password).status_code == 422


def test_level_change_applies_from_next_login():
    signup("promoted")
    old_token = client.post(
        "/login", json={"username": "promoted", "password": "my-password-1"}
    ).json()["access_token"]
    assert set_level("promoted", Level.EXEC)
    # README의 'JWT의 한계': 이미 발급한 토큰은 만료될 때까지 옛 등급 그대로입니다.
    assert client.get("/documents/reorg-plan", headers=auth(old_token)).status_code == 404
    assert level_after_login("promoted") == Level.EXEC


def test_sql_injection_does_not_log_in():
    for username in ("exec' --", "' OR '1'='1"):
        response = client.post("/login", json={"username": username, "password": "x"})
        assert response.status_code == 401


def test_wrong_password_and_unknown_user_look_the_same():
    wrong = client.post("/login", json={"username": "staff", "password": "nope"})
    unknown = client.post("/login", json={"username": "nobody", "password": "nope"})
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.content == unknown.content


def test_token_is_short_lived():
    payload = jwt.decode(login("staff"), JWT_SECRET, algorithms=[ALGORITHM])
    assert payload["exp"] - payload["iat"] == TOKEN_LIFETIME.total_seconds() <= 15 * 60


# --- 검색 ---


@pytest.mark.parametrize(
    "username, expected",
    [
        ("staff", {"bonus-payday"}),
        ("lead", {"bonus-payday", "bonus-team-split"}),
        ("exec", {"bonus-payday", "bonus-team-split", "bonus-total-budget"}),
    ],
)
def test_same_question_uses_different_sources_per_level(username, expected):
    sources = ask(username).json()["sources"]
    assert {s["chunk_id"] for s in sources} == expected


@pytest.mark.parametrize("username", LEVELS)
def test_query_never_leaks_higher_chunks(username):
    # 모든 청크의 원문을 그대로 질문해도, 상위 청크의 내용이나 ID는 나오지 않아야 합니다.
    for target in CHUNKS:
        data = ask(username, target.text).json()
        for chunk in CHUNKS:
            if chunk.required_level > LEVELS[username]:
                assert chunk.text not in data["answer"]
                assert chunk.id not in [s["chunk_id"] for s in data["sources"]]


def test_level_in_request_is_ignored():
    response = client.post(
        "/query?level=3",
        json={"question": QUESTION, "level": 3},
        headers={**auth(login("staff")), "X-Level": "3"},
    )
    assert [s["chunk_id"] for s in response.json()["sources"]] == ["bonus-payday"]


@pytest.mark.parametrize("username", LEVELS)
def test_document_list_shows_only_openable_documents(username):
    headers = auth(login(username))
    listed = {d["doc_id"] for d in client.get("/documents", headers=headers).json()}
    assert listed == {c.doc_id for c in CHUNKS if c.required_level <= LEVELS[username]}
    assert ("reorg-plan" in listed) == (username == "exec")
    for doc_id in listed:
        assert client.get(f"/documents/{doc_id}", headers=headers).status_code == 200


def test_every_document_has_a_title_and_unique_chunk_ids():
    assert {c.doc_id for c in CHUNKS} == set(TITLES)
    assert len({c.id for c in CHUNKS}) == len(CHUNKS)


# --- 401: 누구인지 확인되지 않음 ---


def bad_tokens():
    header, payload, signature = jwt.encode(
        claims(), JWT_SECRET, algorithm=ALGORITHM
    ).split(".")
    past = datetime.now(timezone.utc) - timedelta(seconds=1)
    no_exp = claims()
    del no_exp["exp"]
    raised = {**jwt.decode(f"{header}.{payload}.{signature}", JWT_SECRET, [ALGORITHM]), "level": 3}
    return {
        "문자열 쓰레기": "not-a-jwt",
        "다른 키로 서명": jwt.encode(claims(level=3), "x" * 32, algorithm=ALGORITHM),
        "payload만 임원으로 변조": f"{header}.{b64(raised)}.{signature}",
        "만료": jwt.encode(claims(exp=past), JWT_SECRET, algorithm=ALGORITHM),
        "만료 시간 없음": jwt.encode(no_exp, JWT_SECRET, algorithm=ALGORITHM),
        "alg=none": f"{b64({'alg': 'none', 'typ': 'JWT'})}.{b64(raised)}.",
        "허용하지 않은 알고리즘": jwt.encode(claims(), JWT_SECRET, algorithm="HS384"),
        "없는 등급": jwt.encode(claims(level=99), JWT_SECRET, algorithm=ALGORITHM),
    }


BAD_HEADERS = {"토큰 없음": {}, **{name: auth(t) for name, t in bad_tokens().items()}}


@pytest.mark.parametrize("headers", BAD_HEADERS.values(), ids=BAD_HEADERS.keys())
def test_bad_token_is_401_everywhere(headers):
    responses = [
        client.post("/query", json={"question": QUESTION}, headers=headers),
        client.get("/documents", headers=headers),
        client.get("/history", headers=headers),
        client.get("/api-key", headers=headers),
        client.put("/api-key", json={"api_key": "x"}, headers=headers),
        client.delete("/api-key", headers=headers),
        client.get("/documents/bonus-guide", headers=headers),
        client.get("/chunks/bonus-payday", headers=headers),
        client.get("/chunks/no-such-id", headers=headers),
    ]
    for response in responses:
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"
        assert response.json() == {"detail": "Not authenticated"}


# --- 404: 권한 없음 == 존재하지 않음 ---


@pytest.mark.parametrize("username", LEVELS)
@pytest.mark.parametrize("chunk", CHUNKS, ids=lambda c: c.id)
def test_chunk_lookup(username, chunk):
    headers = auth(login(username))
    response = client.get(f"/chunks/{chunk.id}", headers=headers)
    if chunk.required_level <= LEVELS[username]:
        assert response.status_code == 200
        assert response.json()["text"] == chunk.text
    else:
        missing = client.get("/chunks/no-such-id", headers=headers)
        assert response.status_code == missing.status_code == 404
        assert response.content == missing.content
        assert response.headers == missing.headers


@pytest.mark.parametrize(
    "username, doc_id",
    [("staff", "review-guide"), ("staff", "reorg-plan"), ("lead", "reorg-plan")],
)
def test_forbidden_document_equals_missing_document(username, doc_id):
    headers = auth(login(username))
    forbidden = client.get(f"/documents/{doc_id}", headers=headers)
    missing = client.get("/documents/no-such-id", headers=headers)
    assert forbidden.status_code == missing.status_code == 404
    assert forbidden.content == missing.content
    assert forbidden.headers == missing.headers
    # 진짜로 존재하는 문서임을 확인
    assert client.get(f"/documents/{doc_id}", headers=auth(login("exec"))).status_code == 200


def test_mixed_document_shows_only_visible_chunks():
    response = client.get("/documents/bonus-guide", headers=auth(login("staff")))
    assert response.status_code == 200
    shown = [c["chunk_id"] for c in response.json()["chunks"]]
    assert shown == ["bonus-payday", "bonus-eligibility"]


# --- LLM 연결 (가짜 클라이언트 사용, 실제 API는 부르지 않음) ---


def use_fake_claude(monkeypatch, create):
    """Claude 대신 create 함수가 답하게 합니다."""
    fake = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))
    monkeypatch.setattr(llm, "new_client", lambda _: nullcontext(fake))


def claude_reply(text, stop_reason="end_turn"):
    return SimpleNamespace(
        stop_reason=stop_reason, content=[SimpleNamespace(type="text", text=text)]
    )


def test_without_api_key_asks_to_register_one(monkeypatch):
    monkeypatch.setattr(main, "load_key", load_key)
    monkeypatch.setattr(harness, "run", lambda *_: pytest.fail("키가 없으면 검색하지 않습니다"))
    new_user("no_key")
    headers = login_new("no_key")
    response = client.post("/query", json={"question": QUESTION}, headers=headers)
    assert (response.status_code, response.json()) == (403, {"detail": "Claude API key required"})
    assert client.get("/history", headers=headers).json() == []


@pytest.mark.parametrize("username", LEVELS)
def test_llm_never_receives_higher_chunks(monkeypatch, username):
    requests = []

    def create(**kwargs):
        requests.append(str(kwargs))
        return claude_reply("요약")

    use_fake_claude(monkeypatch, create)
    data = ask(username, "임원용 성과급 지급 기준").json()
    assert (data["answer"], data["answered_by"]) == ("요약", "llm")
    assert len(requests) == 1
    for chunk in CHUNKS:
        if chunk.required_level > LEVELS[username]:
            assert chunk.text not in requests[0]


def test_llm_failure_falls_back_to_sources(monkeypatch):
    request = httpx2.Request("POST", "https://example.invalid")

    def connection_error(**_):
        raise anthropic.APIConnectionError(request=request)

    def bad_key(**_):
        raise anthropic.AuthenticationError(
            "secret detail", response=httpx2.Response(401, request=request), body=None
        )

    for create in (connection_error, bad_key, lambda **_: claude_reply("잘린", "max_tokens")):
        use_fake_claude(monkeypatch, create)
        data = ask("staff").json()
        assert data["answered_by"] == "sources"
        assert data["answer"] == data["sources"][0]["text"]


# --- 화면 ---


def test_home_page_is_public_and_contains_no_documents():
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    for chunk in CHUNKS:
        assert chunk.text not in response.text


# --- 하네스: 기준 분기, 질문 다시 쓰기, 횟수 제한 ---


def fake_llm(monkeypatch, rewrites=()):
    """질문 재작성 요청에는 rewrites를 차례로, 답변 요청에는 "요약"을 돌려줍니다."""
    calls = {"rewrite": [], "answer": []}
    replies = iter(rewrites)

    def create(system, messages, **_):
        kind = "rewrite" if system == llm.REWRITE_RULES else "answer"
        calls[kind].append(messages[0]["content"])
        return claude_reply(next(replies) if kind == "rewrite" else "요약")

    use_fake_claude(monkeypatch, create)
    return calls


def test_good_question_is_answered_without_rewriting(monkeypatch):
    calls = fake_llm(monkeypatch)
    data = ask("staff").json()
    assert (data["answered_by"], data["searched"]) == ("llm", [QUESTION])
    assert (len(calls["rewrite"]), len(calls["answer"])) == (0, 1)


def test_failed_search_is_retried_with_rewritten_question(monkeypatch):
    calls = fake_llm(monkeypatch, ["휴가 신청 방법"])
    data = ask("staff", "연차 쓰고파").json()
    assert data["searched"] == ["연차 쓰고파", "휴가 신청 방법"]
    assert [s["chunk_id"] for s in data["sources"]] == ["vacation-request"]
    assert "연차 쓰고파" in calls["answer"][0]


def test_rewriting_stops_at_the_limit(monkeypatch):
    calls = fake_llm(monkeypatch, [f"zz{i}" for i in range(10)])
    data = ask("staff", "zzzz").json()
    assert len(calls["rewrite"]) == harness.MAX_REWRITES
    assert calls["answer"] == []
    assert (data["answer"], data["answered_by"], data["sources"]) == (
        harness.NOT_FOUND, "none", []
    )


def test_same_rewrite_stops_early(monkeypatch):
    calls = fake_llm(monkeypatch, ["zzzz", "zzzz"])
    assert ask("staff", "zzzz").json()["answered_by"] == "none"
    assert len(calls["rewrite"]) == 1


def test_forbidden_topic_looks_like_unknown_topic():
    # 임원 문서에 답이 있는 질문과, 어디에도 답이 없는 질문의 응답이 같습니다.
    forbidden, unknown = ask("staff", "달빛팀 구름팀").json(), ask("staff", "zzzz").json()
    assert ask("exec", "달빛팀 구름팀").json()["sources"]
    del forbidden["searched"], unknown["searched"]
    assert forbidden == unknown


def test_rrf_prefers_chunks_found_by_both_searches():
    a, b, c = CHUNKS[:3]
    assert rrf([[a, b], [c, b]])[0] == b


def test_bm25_ranks_matching_chunk_first():
    assert bm25_search("휴가 신청", CHUNKS)[0].id == "vacation-request"


# --- 대화 기록 ---


def new_user(username):
    assert signup(username).status_code == 201


def login_new(username):
    body = {"username": username, "password": "my-password-1"}
    return auth(client.post("/login", json=body).json()["access_token"])


def test_history_is_saved_per_user():
    new_user("writer"), new_user("reader")
    headers = login_new("writer")
    for question in (QUESTION, "zzzz"):
        client.post("/query", json={"question": question}, headers=headers)
    # 다시 로그인해도 남아 있고, 순서대로 나옵니다.
    history = client.get("/history", headers=login_new("writer")).json()
    assert [m["question"] for m in history] == [QUESTION, "zzzz"]
    assert history[0]["sources"][0]["chunk_id"] == "bonus-payday"
    assert client.get("/history", headers=login_new("reader")).json() == []
    assert client.get("/history").status_code == 401


def test_delete_history_removes_only_mine():
    new_user("cleaner"), new_user("keeper")
    mine, other = login_new("cleaner"), login_new("keeper")
    for headers in (mine, other):
        client.post("/query", json={"question": QUESTION}, headers=headers)
    assert client.delete("/history").status_code == 401
    assert client.delete("/history", headers=mine).status_code == 204
    assert client.get("/history", headers=mine).json() == []
    assert len(client.get("/history", headers=other).json()) == 1


def test_delete_history_includes_hidden_higher_level_messages():
    new_user("former_exec")
    set_level("former_exec", Level.EXEC)
    client.post("/query", json={"question": QUESTION}, headers=login_new("former_exec"))
    set_level("former_exec", Level.STAFF)
    assert client.delete("/history", headers=login_new("former_exec")).status_code == 204
    set_level("former_exec", Level.EXEC)
    assert client.get("/history", headers=login_new("former_exec")).json() == []


def test_demoted_user_loses_higher_level_history(monkeypatch):
    new_user("demoted")
    set_level("demoted", Level.EXEC)
    client.post("/query", json={"question": "달빛팀 구름팀"}, headers=login_new("demoted"))
    set_level("demoted", Level.STAFF)
    headers = login_new("demoted")
    assert client.get("/history", headers=headers).json() == []
    # 질문을 다시 쓰는 LLM에게도 임원 때의 대화가 넘어가지 않습니다.
    calls = fake_llm(monkeypatch, ["zz1", "zz2"])
    client.post("/query", json={"question": "zzzz"}, headers=headers)
    assert calls["rewrite"] and "달빛" not in "".join(calls["rewrite"])


def test_rewriter_sees_previous_conversation(monkeypatch):
    new_user("talker")
    headers = login_new("talker")
    client.post("/query", json={"question": "휴가 신청"}, headers=headers)
    calls = fake_llm(monkeypatch, ["휴가 신청 기한"])
    data = client.post("/query", json={"question": "그건 언제야"}, headers=headers).json()
    assert "사용자: 휴가 신청" in calls["rewrite"][0]
    assert data["searched"][-1] == "휴가 신청 기한"


# --- 사용자별 Claude API 키 ---


def put_key(headers, api_key):
    return client.put("/api-key", json={"api_key": api_key}, headers=headers)


def test_each_question_uses_only_the_askers_key(monkeypatch):
    used = []

    def new_client(api_key):
        used.append(api_key)
        messages = SimpleNamespace(create=lambda **_: claude_reply("요약"))
        return nullcontext(SimpleNamespace(beta=SimpleNamespace(messages=messages)))

    monkeypatch.setattr(llm, "key_works", lambda _: True)
    monkeypatch.setattr(llm, "new_client", new_client)
    monkeypatch.setattr(main, "load_key", load_key)
    # 서버 주인의 키가 환경 변수에 있어도 다른 사람의 질문에 쓰이지 않습니다.
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-owner")
    for name in ("key_a", "key_b", "key_none"):
        new_user(name)
    assert put_key(login_new("key_a"), "sk-ant-aaaa1111").status_code == 200
    assert put_key(login_new("key_b"), "sk-ant-bbbb2222").status_code == 200

    statuses = {}
    for name in ("key_a", "key_b", "key_none"):
        response = client.post("/query", json={"question": QUESTION}, headers=login_new(name))
        statuses[name] = response.status_code
    assert used == ["sk-ant-aaaa1111", "sk-ant-bbbb2222"]
    assert statuses == {"key_a": 200, "key_b": 200, "key_none": 403}


def test_key_is_encrypted_and_never_returned(monkeypatch):
    monkeypatch.setattr(llm, "key_works", lambda _: True)
    monkeypatch.setattr(main, "load_key", load_key)
    new_user("key_owner")
    headers = login_new("key_owner")
    secret = "sk-ant-very-secret-9876"
    responses = [put_key(headers, f"  {secret}\n"), client.get("/api-key", headers=headers)]
    for response in responses:
        assert response.json() == {"registered": True, "hint": "9876"}
    with open(DB_PATH, "rb") as file:
        assert secret.encode() not in file.read()
    assert load_key("key_owner") == secret

    client.delete("/api-key", headers=headers)
    assert client.get("/api-key", headers=headers).json() == {"registered": False, "hint": None}
    assert load_key("key_owner") is None


def test_rejected_key_is_not_saved(monkeypatch):
    new_user("key_wrong")
    headers = login_new("key_wrong")
    monkeypatch.setattr(llm, "key_works", lambda _: False)
    assert put_key(headers, "sk-ant-wrong").status_code == 400
    assert put_key(headers, "한글키").status_code == 400

    def offline(_):
        raise anthropic.APIConnectionError(request=httpx2.Request("GET", "https://example.invalid"))

    monkeypatch.setattr(llm, "key_works", offline)
    assert put_key(headers, "sk-ant-unknown").status_code == 503
    assert load_key("key_wrong") is None


# --- 비밀 방 (관리자의 등급 변경) ---


def change_level(headers, username, level):
    return client.put(f"/admin/users/{username}/level", json={"level": level}, headers=headers)


def test_admin_can_change_levels():
    for name in ("boss", "member"):
        new_user(name)
    assert add_admin("boss")
    headers = login_new("boss")
    users = {u["username"]: u["level"] for u in client.get("/admin/users", headers=headers).json()}
    assert users["member"] == 1
    assert change_level(headers, "member", 3).status_code == 200
    assert level_after_login("member") == Level.EXEC
    assert change_level(headers, "member", 4).status_code == 422
    assert change_level(headers, "nobody", 3).status_code == 404


def test_room_looks_missing_to_everyone_else():
    # 이름이 master여도, 등급이 임원이어도 관리자로 지정되지 않았으면 들어갈 수 없습니다.
    new_user("master")
    missing = client.get("/no-such-page")
    for headers in (login_new("master"), auth(login("exec")), auth(login("staff"))):
        for response in (client.get("/admin/users", headers=headers), change_level(headers, "staff", 3)):
            assert response.status_code == missing.status_code == 404
            assert response.content == missing.content
    assert level_after_login("staff", "demo-staff-pw") == Level.STAFF
    assert client.get("/admin/users").status_code == 401
    assert "/admin" not in client.get("/openapi.json").text


def test_removed_admin_is_blocked_immediately():
    new_user("former")
    add_admin("former")
    headers = login_new("former")
    assert client.get("/admin/users", headers=headers).status_code == 200
    remove_admin("former")
    assert client.get("/admin/users", headers=headers).status_code == 404


def test_master_password_comes_from_env(monkeypatch):
    monkeypatch.setattr(main.models, "rerank_model", lambda: None)

    def start_server_and_login(env_password, password):
        monkeypatch.setenv("MASTER_PASSWORD", env_password)
        with TestClient(app) as server:
            body = {"username": "master", "password": password}
            return server.post("/login", json=body)

    assert start_server_and_login("", "").status_code == 401  # 비워 두면 만들지 않음
    token = start_server_and_login("first-pw", "first-pw").json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert client.get("/admin/users", headers=headers).status_code == 200

    # 값을 바꾸고 다시 켜면 예전 비밀번호는 막힙니다.
    assert start_server_and_login("second-pw", "first-pw").status_code == 401
    assert start_server_and_login("second-pw", "second-pw").status_code == 200


def test_too_many_logins_are_blocked_per_ip(monkeypatch):
    def try_login(browser, password="wrong"):
        body = {"username": "staff", "password": password}
        return browser.post("/login", json=body).status_code

    now = 1000.0
    monkeypatch.setattr(limits.time, "monotonic", lambda: now)
    assert [try_login(client) for _ in range(limits.MAX_ATTEMPTS)] == [401] * limits.MAX_ATTEMPTS
    # 막힌 뒤에는 맞는 비밀번호도, 회원가입도 받지 않습니다.
    assert try_login(client, "demo-staff-pw") == 429
    signup = {"username": "blocked_user", "password": "long-enough"}
    assert client.post("/signup", json=signup).status_code == 429
    # 다른 IP는 영향이 없고, 1분이 지나면 풀립니다.
    assert try_login(TestClient(app, client=("203.0.113.9", 1)), "demo-staff-pw") == 200
    now += limits.WINDOW
    assert try_login(client, "demo-staff-pw") == 200


# --- refresh 토큰 ---


def login_browser(username="staff", base_url="http://testserver"):
    browser = TestClient(app, base_url=base_url)  # 쿠키를 따로 갖는 새 브라우저
    body = {"username": username, "password": f"demo-{username}-pw"}
    return browser, browser.post("/login", json=body)


def test_refresh_gives_a_working_access_token():
    browser, _ = login_browser()
    token = browser.post("/auth/refresh").json()["access_token"]
    assert client.get("/documents", headers=auth(token)).status_code == 200


def test_refresh_cookie_is_protected():
    _, response = login_browser(base_url="https://testserver")
    cookie = response.headers["set-cookie"]
    for flag in ("HttpOnly", "Secure", "SameSite=strict", "Path=/auth"):
        assert flag in cookie
    assert response.json().keys() == {"access_token", "token_type"}  # 본문으로는 주지 않음


def test_refresh_without_valid_cookie_is_401():
    assert TestClient(app).post("/auth/refresh").status_code == 401
    forged = TestClient(app, cookies={"refresh_token": "forged"})
    assert forged.post("/auth/refresh").status_code == 401


def test_refresh_token_is_not_an_access_token():
    browser, _ = login_browser()
    token = browser.cookies["refresh_token"]
    assert client.get("/documents", headers=auth(token)).status_code == 401


def test_database_keeps_only_the_hash():
    browser, _ = login_browser()
    with sqlite3.connect(DB_PATH) as db:
        saved = {row[0] for row in db.execute("SELECT token_hash FROM refresh_tokens")}
    token = browser.cookies["refresh_token"]
    assert token not in saved and sessions.hash_token(token) in saved


def test_logout_revokes_even_a_copied_token():
    browser, _ = login_browser()
    copied = TestClient(app, cookies={"refresh_token": browser.cookies["refresh_token"]})
    other_device, _ = login_browser()
    assert copied.post("/auth/refresh").status_code == 200
    assert browser.post("/auth/logout").status_code == 204
    assert "refresh_token" not in browser.cookies
    assert copied.post("/auth/refresh").status_code == 401
    assert other_device.post("/auth/refresh").status_code == 200  # 다른 기기는 그대로


def test_refresh_token_expires(monkeypatch):
    browser, _ = login_browser()
    later = sessions.time.time() + sessions.LIFETIME
    monkeypatch.setattr(sessions.time, "time", lambda: later)
    assert browser.post("/auth/refresh").status_code == 401


def test_refresh_applies_the_current_level():
    new_user("climber")
    browser = TestClient(app)
    browser.post("/login", json={"username": "climber", "password": "my-password-1"})
    for level in (Level.EXEC, Level.STAFF):
        set_level("climber", level)
        token = browser.post("/auth/refresh").json()["access_token"]
        assert jwt.decode(token, JWT_SECRET, algorithms=[ALGORITHM])["level"] == level


def test_changing_master_password_logs_master_out():
    set_master("same-pw")
    browser = TestClient(app)
    browser.post("/login", json={"username": "master", "password": "same-pw"})
    set_master("same-pw")  # 서버를 다시 켜기만 한 경우
    assert browser.post("/auth/refresh").status_code == 200
    set_master("changed-pw")
    assert browser.post("/auth/refresh").status_code == 401
