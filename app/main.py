"""HTTP API. 실행 방법은 README를 참고하세요."""

import json
import os
import time
from collections.abc import Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi import Path as PathParam
from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel, Field

from app import evaluate, levels, llm, models, robots, sessions, traces
from app.auth import create_token, current_user, unauthorized
from app.db import upgrade
from app.finder import Finder, Options, Result
from app.history import create_chat, delete_chat, find_chat, list_chats, recent_messages, save_message
from app.limits import limit_attempts
from app.matching import product_text
from app.products import load_products
from app.users import User, check_password, create_user, is_admin, list_users, set_master

HISTORY_SHOWN = 50  # 화면에 보여줄 지난 대화 수
PREVIOUS_SEARCHES = 3  # 상품을 찾을 때 참고할 앞 질문 수
RUNS_SHOWN = 50  # 관리자에게 보여줄 실행 기록 수


@asynccontextmanager
async def lifespan(_: FastAPI):
    upgrade()
    # .env에 적은 비밀번호로 관리자 계정을 준비합니다. 비워 두면 아무것도 하지 않습니다.
    if master_password := os.environ.get("MASTER_PASSWORD"):
        set_master(master_password)
    # 첫 질문이 느리지 않도록, 서버를 켤 때 모델을 불러오고 상품 설명의 벡터를 미리 만듭니다.
    for product in load_products():
        models.embed(product_text(product))
    yield


app = FastAPI(title="남자 스킨케어 찾기 (교육용)", lifespan=lifespan)


@app.middleware("http")
async def keep_robots_out(request: Request, call_next):
    """검색 로봇과 AI 수집기를 돌려보내고, 모든 응답에 '검색에 싣지 말 것'을 표시합니다."""
    bot = robots.is_bot(request.headers.get("user-agent", ""))
    if bot and request.url.path != "/robots.txt":  # 안내문은 로봇이 읽어야 합니다.
        response = PlainTextResponse("Forbidden", 403)
    else:
        response = await call_next(request)
    response.headers["X-Robots-Tag"] = robots.HEADER
    return response


@app.get("/robots.txt", include_in_schema=False)
def robots_txt():
    return PlainTextResponse(robots.ROBOTS_TXT)


class LoginRequest(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=128)


class SignupRequest(BaseModel):
    # 관리자 여부 칸은 없습니다. 요청에 넣어 보내도 무시됩니다.
    username: str = Field(pattern=r"^[a-z0-9_]{3,32}$")
    password: str = Field(min_length=8, max_length=128)
    # 등급마다의 차이를 바로 확인하는 교육용이라 골드도 직접 고릅니다. 실제 서비스라면 결제나 승인이 있어야 합니다.
    level: Literal["일반", "골드"] = "일반"


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    chat_id: int | None = Field(None, ge=1, lt=2**63)  # 비우면 새 대화를 만듭니다.


class LevelRequest(BaseModel):
    level: Literal["일반", "골드"]  # 관리자 지정은 터미널에서만 합니다(app/manage.py).


def not_found() -> HTTPException:
    # '없음'과 '권한 없음'이 모두 이 응답을 씁니다. 이유를 구분해 적으면 존재가 드러납니다.
    return HTTPException(404, "Not Found")


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(Path(__file__).parent / "index.html")


@app.post("/signup", status_code=201, dependencies=[Depends(limit_attempts)])
def signup(body: SignupRequest):
    if not create_user(body.username, body.password):
        raise HTTPException(409, "Username already taken")
    if body.level == "골드":
        levels.set_gold(body.username, True)
    return {"username": body.username, "level": body.level}


@app.post("/login", dependencies=[Depends(limit_attempts)])
def login(body: LoginRequest, request: Request, response: Response):
    user = check_password(body.username, body.password)
    if user is None:
        raise unauthorized("Invalid username or password")
    response.set_cookie(
        "refresh_token",
        sessions.create_session(user),
        max_age=sessions.LIFETIME,
        path="/auth",  # 아래 두 주소에만 보냅니다. 다른 API는 access 토큰만 봅니다.
        httponly=True,  # 자바스크립트가 읽지 못합니다. 화면에 악성 코드가 끼어들어도 훔쳐 갈 수 없습니다.
        samesite="strict",  # 다른 사이트에서 시작한 요청에는 붙지 않습니다(CSRF 방지).
        secure=request.url.scheme == "https",  # 로컬 http에서도 되도록, https일 때만 켭니다.
    )
    return {"access_token": create_token(user), "token_type": "bearer"}


@app.post("/auth/refresh")
def refresh(refresh_token: str = Cookie("")):
    """refresh 토큰으로 새 access 토큰을 받습니다."""
    user = sessions.session_user(refresh_token)
    if user is None:
        raise unauthorized("Not authenticated")
    return {"access_token": create_token(user), "token_type": "bearer"}


@app.post("/auth/logout", status_code=204)
def logout(response: Response, refresh_token: str = Cookie("")):
    """쿠키만 지우지 않고 서버에서도 지웁니다. 복사해 둔 토큰이 있어도 쓸 수 없습니다."""
    sessions.delete_session(refresh_token)
    response.delete_cookie("refresh_token", path="/auth")


@app.get("/me")
def get_me(user: User = Depends(current_user)):
    """내 등급과 오늘 남은 질문 수. 화면에 보여주는 용도이고, 제한은 질문을 받을 때 서버가 합니다."""
    level = levels.level_of(user.username)
    limit = level.daily_questions
    left = None if limit is None else max(0, limit - levels.asked_today(user.username))
    return {"username": user.username, "level": level.name, "daily_questions": limit, "questions_left": left}


# --- 상품 찾기 ---


def my_chat(chat_id: int = PathParam(ge=1, lt=2**63), user: User = Depends(current_user)) -> dict:
    """남의 대화와 없는 대화는 똑같은 404입니다. 번호를 바꿔 가며 찔러 봐도 알 수 있는 것이 없습니다."""
    chat = find_chat(user.username, chat_id)
    if chat is None:
        raise not_found()
    return chat


@app.post("/products/query")
def query_products(body: QueryRequest, user: User = Depends(current_user)):
    """오래 걸리므로, 단계가 끝날 때마다 한 줄씩 보냅니다(NDJSON). 첫 줄은 대화, 마지막 줄은 결과입니다."""
    if not llm.has_key():
        raise HTTPException(503, "Claude API key is not configured")
    if llm.spent_today() >= llm.DAILY_BUDGET:
        raise HTTPException(429, "Daily budget exceeded")
    chat = None if body.chat_id is None else my_chat(body.chat_id, user)
    level = levels.level_of(user.username)
    if not levels.take_question(user.username, level.daily_questions):
        raise HTTPException(429, "Daily question limit exceeded")
    chat = chat or create_chat(user.username, body.question)
    lines = find_products(user, level, chat, body.question)
    return StreamingResponse(lines, media_type="application/x-ndjson")


def find_products(user: User, level: levels.Level, chat: dict, question: str) -> Iterator[str]:
    previous = [
        {
            "question": m["question"],
            "shown": [
                {"name": c["name"], "price": c["facts"].get("price", {}).get("value")}
                for c in m["result"]["cards"]
            ],
        }
        for m in recent_messages(chat["id"], PREVIOUS_SEARCHES)
    ]
    started, status, finder = time.monotonic(), "stopped", None
    try:
        yield json.dumps({"chat": chat}, ensure_ascii=False) + "\n"
        with llm.new_client() as client:
            finder = Finder(client, Options(refresh=level.fresh_prices, shown=level.shown))
            for event in finder.run(question, previous):
                if isinstance(event, Result):
                    status = event.status
                    if status not in ("unavailable", "empty"):
                        save_message(chat["id"], question, vars(event))
                    yield json.dumps({"result": levels.for_level(vars(event), level)}, ensure_ascii=False) + "\n"
                else:
                    line = {"done": event.name, "attempt": event.attempt, "kind": event.result.get("kind")}
                    yield json.dumps(line, ensure_ascii=False) + "\n"
    finally:  # 중간에 창을 닫거나 오류가 나도 거기까지의 기록과 쓴 돈은 남깁니다.
        if status in ("unavailable", "empty"):
            levels.give_back_question(user.username)
        if finder:
            llm.add_spending(finder.researcher.spent)
        ms = round((time.monotonic() - started) * 1000)
        traces.save_run(chat["id"], question, status, ms, finder.steps if finder else [])


@app.get("/chats")
def get_chats(user: User = Depends(current_user)):
    return list_chats(user.username)


@app.get("/chats/{chat_id}")
def get_chat(chat: dict = Depends(my_chat), user: User = Depends(current_user)):
    level = levels.level_of(user.username)
    messages = recent_messages(chat["id"], HISTORY_SHOWN)
    return [{**m, "result": levels.for_level(m["result"], level)} for m in messages]


@app.delete("/chats/{chat_id}", status_code=204)
def remove_chat(chat: dict = Depends(my_chat), user: User = Depends(current_user)):
    delete_chat(user.username, chat["id"])


# --- 관리자만 보는 실행 기록과 회원 관리 ---


def current_admin(user: User = Depends(current_user)) -> User:
    """관리자가 아니면 403이 아니라, 없는 주소와 똑같은 404입니다.

    아이디가 'master'인지로 판단하지 않습니다. 그러면 그 이름으로 먼저 가입한 사람이 관리자가 됩니다.
    강한 권한이라 토큰에 담지 않고 매번 DB에서 확인합니다. 그래서 해제하면 바로 막힙니다.
    """
    if not is_admin(user.username):
        raise not_found()
    return user


@app.get("/admin/runs", include_in_schema=False)
def admin_list_runs(_: User = Depends(current_admin)):
    """상품 찾기의 실행 기록. 누가 물었는지는 넣지 않습니다."""
    return traces.recent_runs(RUNS_SHOWN)


@app.get("/admin/evaluation", include_in_schema=False)
def admin_evaluation(_: User = Depends(current_admin)):
    """버전마다의 평가 점수표. 평가는 터미널에서 실행합니다(python -m app.evaluate)."""
    return evaluate.score_tables()


@app.get("/admin/members", include_in_schema=False)
def admin_list_members(_: User = Depends(current_admin)):
    return [{"username": u.username, "level": levels.level_of(u.username).name} for u in list_users()]


@app.put("/admin/members/{username}", status_code=204, include_in_schema=False)
def admin_set_level(username: str, body: LevelRequest, _: User = Depends(current_admin)):
    """일반과 골드만 오갑니다. 관리자의 등급은 여기서 바꿀 수 없습니다."""
    if not levels.set_gold(username, body.level == "골드"):
        raise not_found()
