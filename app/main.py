"""HTTP API. 실행 방법은 README를 참고하세요."""

import json
import os
import time
from collections.abc import Iterator
from contextlib import asynccontextmanager
from pathlib import Path

import anthropic
from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from app import evaluate, harness, llm, models, sessions, traces
from app.auth import create_token, current_user, unauthorized
from app.documents import CHUNKS, TITLES, Chunk
from app.finder import Finder, Result
from app.history import (
    delete_messages,
    delete_product_messages,
    recent_messages,
    recent_product_messages,
    save_message,
    save_product_message,
)
from app.keys import delete_key, load_key, save_key
from app.limits import limit_attempts
from app.search import chunk_vector, visible_chunks
from app.users import (
    Level,
    User,
    check_password,
    create_user,
    is_admin,
    list_users,
    set_level,
    set_master,
)

HISTORY_SHOWN = 50  # 화면에 보여줄 지난 대화 수
HISTORY_FOR_REWRITE = 5  # 질문을 다시 쓸 때 참고할 지난 대화 수
PREVIOUS_SEARCHES = 3  # 상품을 찾을 때 참고할 앞 질문 수
RUNS_SHOWN = 50  # 관리자에게 보여줄 실행 기록 수


@asynccontextmanager
async def lifespan(_: FastAPI):
    # .env에 적은 비밀번호로 관리자 계정을 준비합니다. 비워 두면 아무것도 하지 않습니다.
    if master_password := os.environ.get("MASTER_PASSWORD"):
        set_master(master_password)
    # 첫 질문이 느리지 않도록, 서버를 켤 때 모델을 불러오고 문서 벡터를 미리 만듭니다.
    models.rerank_model()
    for chunk in CHUNKS:
        chunk_vector(chunk.text)
    yield


app = FastAPI(title="RBAC RAG PoC (교육용)", lifespan=lifespan)


class LoginRequest(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=128)


class SignupRequest(BaseModel):
    # level 칸이 없습니다. 요청에 넣어 보내도 무시되고, 가입하면 항상 일반 등급입니다.
    username: str = Field(pattern=r"^[a-z0-9_]{3,32}$")
    password: str = Field(min_length=8, max_length=128)


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)


class ApiKeyRequest(BaseModel):
    api_key: str = Field(min_length=1, max_length=300)


class LevelRequest(BaseModel):
    level: Level


def to_json(chunk: Chunk) -> dict:
    return {"chunk_id": chunk.id, "doc_id": chunk.doc_id, "text": chunk.text}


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
    return {"username": body.username}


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


@app.post("/query")
def query(body: QueryRequest, user: User = Depends(current_user)):
    api_key = load_key(user.username)
    if api_key is None:
        # 여기서는 404가 아니라 403으로 이유를 알려줍니다. 숨길 것이 없고, 무엇을 해야 하는지 알아야 합니다.
        raise HTTPException(403, "Claude API key required")
    history = recent_messages(user, HISTORY_FOR_REWRITE)
    result = harness.run(body.question, user.level, history, api_key)
    save_message(user, body.question, result.answer, [c.id for c in result.chunks])
    return {
        "answer": result.answer,
        "answered_by": result.answered_by,
        "searched": result.searched,
        "sources": [to_json(c) for c in result.chunks],
    }


# --- 상품 찾기: 등급과 상관없이 로그인한 사람은 모두 쓸 수 있습니다 ---


@app.post("/products/query")
def query_products(body: QueryRequest, user: User = Depends(current_user)):
    """오래 걸리므로, 단계가 끝날 때마다 한 줄씩 보냅니다(NDJSON). 마지막 줄이 결과입니다."""
    api_key = load_key(user.username)
    if api_key is None:
        raise HTTPException(403, "Claude API key required")
    lines = find_products(user.username, body.question, api_key)
    return StreamingResponse(lines, media_type="application/x-ndjson")


def find_products(username: str, question: str, api_key: str) -> Iterator[str]:
    previous = [
        {
            "question": m["question"],
            "shown": [
                {"name": c["name"], "price": c["facts"].get("price", {}).get("value")}
                for c in m["result"]["cards"]
            ],
        }
        for m in recent_product_messages(username, PREVIOUS_SEARCHES)
    ]
    started, status, finder = time.monotonic(), "stopped", None
    try:
        with llm.new_client(api_key) as client:
            finder = Finder(client)
            for event in finder.run(question, previous):
                if isinstance(event, Result):
                    status = event.status
                    if status not in ("unavailable", "empty"):
                        save_product_message(username, question, vars(event))
                    yield json.dumps({"result": vars(event)}, ensure_ascii=False) + "\n"
                else:
                    yield json.dumps({"done": event.name, "attempt": event.attempt}, ensure_ascii=False) + "\n"
    finally:  # 중간에 창을 닫거나 오류가 나도 거기까지의 기록은 남깁니다.
        ms = round((time.monotonic() - started) * 1000)
        traces.save_run(username, question, status, ms, finder.steps if finder else [])


@app.get("/products/history")
def get_product_history(user: User = Depends(current_user)):
    return recent_product_messages(user.username, HISTORY_SHOWN)


@app.delete("/products/history", status_code=204)
def delete_product_history(user: User = Depends(current_user)):
    """대화와 함께, 질문이 남아 있는 실행 기록도 지웁니다."""
    delete_product_messages(user.username)
    traces.delete_runs(user.username)


def key_status(api_key: str | None) -> dict:
    """키 전체는 본인에게도 다시 보여주지 않고, 알아볼 수 있게 끝 네 글자만 알려줍니다."""
    return {"registered": api_key is not None, "hint": api_key[-4:] if api_key else None}


@app.get("/api-key")
def get_api_key(user: User = Depends(current_user)):
    return key_status(load_key(user.username))


@app.put("/api-key")
def put_api_key(body: ApiKeyRequest, user: User = Depends(current_user)):
    api_key = body.api_key.strip()
    try:
        if not (api_key.isascii() and llm.key_works(api_key)):
            raise HTTPException(400, "API key was rejected")
    except anthropic.APIError:
        raise HTTPException(503, "Could not check the API key")
    save_key(user.username, api_key)
    return key_status(api_key)


@app.delete("/api-key")
def remove_api_key(user: User = Depends(current_user)):
    delete_key(user.username)
    return key_status(None)


@app.get("/history")
def get_history(user: User = Depends(current_user)):
    """내 지난 대화. 다른 사람의 기록이나 지금보다 높은 등급일 때의 기록은 나오지 않습니다."""
    visible = {c.id: c for c in visible_chunks(user.level)}
    return [
        {
            "question": m.question,
            "answer": m.answer,
            "created_at": m.created_at,
            "sources": [to_json(visible[i]) for i in m.chunk_ids if i in visible],
        }
        for m in recent_messages(user, HISTORY_SHOWN)
    ]


@app.delete("/history", status_code=204)
def delete_history(user: User = Depends(current_user)):
    """내 기록만 지웁니다. 누구 것을 지울지는 요청이 아니라 토큰에서만 정해집니다."""
    delete_messages(user)


@app.get("/documents")
def list_documents(user: User = Depends(current_user)):
    """내가 볼 수 있는 문서 목록. 숨긴 문서가 몇 개인지도 알려주지 않습니다."""
    doc_ids = dict.fromkeys(c.doc_id for c in visible_chunks(user.level))  # 순서대로, 중복 없이
    return [{"doc_id": doc_id, "title": TITLES[doc_id]} for doc_id in doc_ids]


@app.get("/documents/{doc_id}")
def get_document(doc_id: str, user: User = Depends(current_user)):
    """문서에서 내가 볼 수 있는 청크만 돌려줍니다. 하나도 없으면 없는 문서와 같습니다."""
    chunks = [c for c in visible_chunks(user.level) if c.doc_id == doc_id]
    if not chunks:
        raise not_found()
    return {"doc_id": doc_id, "title": TITLES[doc_id], "chunks": [to_json(c) for c in chunks]}


@app.get("/chunks/{chunk_id}")
def get_chunk(chunk_id: str, user: User = Depends(current_user)):
    for c in visible_chunks(user.level):
        if c.id == chunk_id:
            return to_json(c)
    raise not_found()


# --- 비밀 방: 관리자만 쓰는 등급 변경 ---


def current_admin(user: User = Depends(current_user)) -> User:
    """관리자가 아니면 403이 아니라, 없는 주소와 똑같은 404입니다.

    아이디가 'master'인지로 판단하지 않습니다. 그러면 그 이름으로 먼저 가입한 사람이 관리자가 됩니다.
    강한 권한이라 토큰에 담지 않고 매번 DB에서 확인합니다. 그래서 해제하면 바로 막힙니다.
    """
    if not is_admin(user.username):
        raise not_found()
    return user


@app.get("/admin/users", include_in_schema=False)
def admin_list_users(_: User = Depends(current_admin)):
    return [{"username": u.username, "level": u.level} for u in list_users()]


@app.put("/admin/users/{username}/level", include_in_schema=False)
def admin_set_level(username: str, body: LevelRequest, _: User = Depends(current_admin)):
    """새 등급은 그 사람이 새 access 토큰을 받을 때(새로고침, 로그인, 길어도 15분 뒤) 적용됩니다."""
    if not set_level(username, body.level):
        raise not_found()
    return {"username": username, "level": body.level}


@app.get("/admin/runs", include_in_schema=False)
def admin_list_runs(_: User = Depends(current_admin)):
    """상품 찾기의 실행 기록. 누가 물었는지는 넣지 않습니다."""
    return traces.recent_runs(RUNS_SHOWN)


@app.get("/admin/evaluation", include_in_schema=False)
def admin_evaluation(_: User = Depends(current_admin)):
    """버전마다의 평가 점수표. 평가는 터미널에서 실행합니다(python -m app.evaluate)."""
    return evaluate.score_tables()
