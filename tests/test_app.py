import base64
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from functools import cache

import jwt
import pytest
from fastapi.testclient import TestClient

from app import limits, robots, sessions
from app.auth import ALGORITHM, JWT_SECRET, TOKEN_LIFETIME
from app.db import DB_PATH
from app.main import app
from app.users import add_admin, remove_admin, set_master

client = TestClient(app)


def login(username, password):
    return client.post("/login", json={"username": username, "password": password})


@cache  # 비밀번호 해시 계산은 일부러 느리므로 한 번만 로그인합니다.
def member_token():
    return login("member", "member-password").json()["access_token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def signup(username, password="my-password-1", **extra):
    return client.post("/signup", json={"username": username, "password": password, **extra})


def new_member(username):
    assert signup(username).status_code == 201
    return auth(login(username, "my-password-1").json()["access_token"])


def claims(**changes):
    now = datetime.now(timezone.utc)
    return {"sub": "member", "iat": now, "exp": now + timedelta(minutes=5), **changes}


def b64(data):
    return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()


# --- 로그인 ---


def test_passwords_are_stored_as_hashes():
    with sqlite3.connect(DB_PATH) as db:
        hashes = [row[0] for row in db.execute("SELECT password_hash FROM users")]
    assert hashes and all(h.startswith("$argon2id$") for h in hashes)


def test_signup_never_makes_an_admin():
    assert signup("newbie", is_admin=True, admin=True).status_code == 201
    headers = auth(login("newbie", "my-password-1").json()["access_token"])
    assert client.get("/admin/runs", headers=headers).status_code == 404


def test_duplicate_signup_changes_nothing():
    assert signup("taken").status_code == 201
    assert signup("taken", "another-password").status_code == 409
    assert login("taken", "my-password-1").status_code == 200
    assert login("taken", "another-password").status_code == 401


@pytest.mark.parametrize(
    "username, password",
    [("ab", "my-password-1"), ("Has Space", "my-password-1"), ("shortpw", "1234567")],
)
def test_invalid_signup_is_rejected(username, password):
    assert signup(username, password).status_code == 422


def test_sql_injection_does_not_log_in():
    for username in ("member' --", "' OR '1'='1"):
        assert login(username, "x").status_code == 401


def test_wrong_password_and_unknown_user_look_the_same():
    wrong, unknown = login("member", "nope"), login("nobody", "nope")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.content == unknown.content


def test_token_is_short_lived():
    payload = jwt.decode(member_token(), JWT_SECRET, algorithms=[ALGORITHM])
    assert payload["exp"] - payload["iat"] == TOKEN_LIFETIME.total_seconds() <= 15 * 60


# --- 401: 누구인지 확인되지 않음 ---


def bad_tokens():
    header, payload, signature = jwt.encode(claims(), JWT_SECRET, algorithm=ALGORITHM).split(".")
    past = datetime.now(timezone.utc) - timedelta(seconds=1)
    no_exp = claims()
    del no_exp["exp"]
    changed = {**jwt.decode(f"{header}.{payload}.{signature}", JWT_SECRET, [ALGORITHM]), "sub": "master"}
    return {
        "문자열 쓰레기": "not-a-jwt",
        "다른 키로 서명": jwt.encode(claims(), "x" * 32, algorithm=ALGORITHM),
        "payload만 master로 변조": f"{header}.{b64(changed)}.{signature}",
        "만료": jwt.encode(claims(exp=past), JWT_SECRET, algorithm=ALGORITHM),
        "만료 시간 없음": jwt.encode(no_exp, JWT_SECRET, algorithm=ALGORITHM),
        "alg=none": f"{b64({'alg': 'none', 'typ': 'JWT'})}.{b64(changed)}.",
        "허용하지 않은 알고리즘": jwt.encode(claims(), JWT_SECRET, algorithm="HS384"),
    }


BAD_HEADERS = {"토큰 없음": {}, **{name: auth(t) for name, t in bad_tokens().items()}}


@pytest.mark.parametrize("headers", BAD_HEADERS.values(), ids=BAD_HEADERS.keys())
def test_bad_token_is_401_everywhere(headers):
    responses = [
        client.post("/products/query", json={"question": "크림"}, headers=headers),
        client.get("/chats", headers=headers),
        client.get("/chats/1", headers=headers),
        client.delete("/chats/1", headers=headers),
        client.get("/admin/runs", headers=headers),
        client.get("/admin/evaluation", headers=headers),
        client.get("/me", headers=headers),
        client.get("/admin/members", headers=headers),
        client.put("/admin/members/member", json={"level": "골드"}, headers=headers),
    ]
    for response in responses:
        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"
        assert response.json() == {"detail": "Not authenticated"}


# --- 관리자 ---


@pytest.mark.parametrize("path", ["/admin/runs", "/admin/evaluation", "/admin/members"])
def test_admin_pages_look_missing_to_members(path):
    headers = auth(member_token())
    denied, missing = client.get(path, headers=headers), client.get("/no-such-page", headers=headers)
    assert denied.status_code == missing.status_code == 404
    assert denied.content == missing.content and denied.headers == missing.headers


def test_removed_admin_is_blocked_immediately():
    headers = new_member("former")
    add_admin("former")
    assert client.get("/admin/runs", headers=headers).status_code == 200
    remove_admin("former")
    assert client.get("/admin/runs", headers=headers).status_code == 404


def test_master_password_comes_from_env(monkeypatch):
    def start_server_and_login(env_password, password):
        monkeypatch.setenv("MASTER_PASSWORD", env_password)
        with TestClient(app) as server:
            return server.post("/login", json={"username": "master", "password": password})

    assert start_server_and_login("", "").status_code == 401  # 비워 두면 만들지 않음
    token = start_server_and_login("first-pw", "first-pw").json()["access_token"]
    assert client.get("/admin/runs", headers=auth(token)).status_code == 200

    # 값을 바꾸고 다시 켜면 예전 비밀번호는 막힙니다.
    assert start_server_and_login("second-pw", "first-pw").status_code == 401
    assert start_server_and_login("second-pw", "second-pw").status_code == 200


# --- 검색 로봇과 AI 수집기 ---

ROBOTS = [
    "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
    "Mozilla/5.0 (compatible; Yeti/1.1; +https://naver.me/spd)",
    "Mozilla/5.0 (compatible; bingbot/2.0; +http://www.bing.com/bingbot.htm)",
    "Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; GPTBot/1.2; +https://openai.com/gptbot)",
    "Mozilla/5.0 (compatible; ClaudeBot/1.0; +claudebot@anthropic.com)",
    "Mozilla/5.0 (compatible; PerplexityBot/1.0)",
    "CCBot/2.0 (https://commoncrawl.org/faq/)",
    "meta-externalagent/1.1",
]
PEOPLE = [
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Version/18.0 Mobile Safari/604.1",
    "Mozilla/5.0 (Linux; Android 13; CUBOT X70) AppleWebKit/537.36 Chrome/130.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/140.0 Safari/537.36",
]


@pytest.mark.parametrize("agent", ROBOTS)
def test_robots_can_read_only_robots_txt(agent):
    headers = {"User-Agent": agent}
    for path in ("/", "/docs", "/chats"):
        response = client.get(path, headers=headers)
        assert (response.status_code, response.text) == (403, "Forbidden")
    assert client.get("/robots.txt", headers=headers).status_code == 200


@pytest.mark.parametrize("agent", PEOPLE)
def test_people_are_let_in(agent):
    assert client.get("/", headers={"User-Agent": agent}).status_code == 200


def test_every_response_says_do_not_index():
    for path in ("/", "/robots.txt", "/chats", "/no-such-page"):
        assert client.get(path).headers["x-robots-tag"] == robots.HEADER
    assert 'name="robots" content="noindex' in client.get("/").text


def test_robots_txt_blocks_everyone():
    lines = client.get("/robots.txt").text.splitlines()
    assert lines[0] == "User-agent: *" and lines[-1] == "Disallow: /"
    assert "User-agent: GPTBot" in lines and "User-agent: Google-Extended" in lines


# --- 로그인 횟수 제한 ---


def test_too_many_logins_are_blocked_per_ip(monkeypatch):
    def try_login(browser, password="wrong"):
        body = {"username": "member", "password": password}
        return browser.post("/login", json=body).status_code

    now = 1000.0
    monkeypatch.setattr(limits.time, "monotonic", lambda: now)
    assert [try_login(client) for _ in range(limits.MAX_ATTEMPTS)] == [401] * limits.MAX_ATTEMPTS
    # 막힌 뒤에는 맞는 비밀번호도, 회원가입도 받지 않습니다.
    assert try_login(client, "member-password") == 429
    signup = {"username": "blocked_user", "password": "long-enough"}
    assert client.post("/signup", json=signup).status_code == 429
    # 다른 IP는 영향이 없고, 1분이 지나면 풀립니다.
    assert try_login(TestClient(app, client=("203.0.113.9", 1)), "member-password") == 200
    now += limits.WINDOW
    assert try_login(client, "member-password") == 200


# --- refresh 토큰 ---


def login_browser(base_url="http://testserver"):
    browser = TestClient(app, base_url=base_url)  # 쿠키를 따로 갖는 새 브라우저
    body = {"username": "member", "password": "member-password"}
    return browser, browser.post("/login", json=body)


def test_refresh_gives_a_working_access_token():
    browser, _ = login_browser()
    token = browser.post("/auth/refresh").json()["access_token"]
    assert client.get("/chats", headers=auth(token)).status_code == 200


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
    assert client.get("/chats", headers=auth(token)).status_code == 401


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


def test_changing_master_password_logs_master_out():
    set_master("same-pw")
    browser = TestClient(app)
    browser.post("/login", json={"username": "master", "password": "same-pw"})
    set_master("same-pw")  # 서버를 다시 켜기만 한 경우
    assert browser.post("/auth/refresh").status_code == 200
    set_master("changed-pw")
    assert browser.post("/auth/refresh").status_code == 401
