"""HTTP API. 실행 방법은 README를 참고하세요."""

from contextlib import asynccontextmanager
from pathlib import Path

import anthropic
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app import harness, llm, models
from app.auth import create_token, current_user, unauthorized
from app.documents import CHUNKS, TITLES, Chunk
from app.history import recent_messages, save_message
from app.keys import delete_key, load_key, save_key
from app.search import chunk_vector, visible_chunks
from app.users import User, check_password, create_user

HISTORY_SHOWN = 50  # 화면에 보여줄 지난 대화 수
HISTORY_FOR_REWRITE = 5  # 질문을 다시 쓸 때 참고할 지난 대화 수


@asynccontextmanager
async def lifespan(_: FastAPI):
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


def to_json(chunk: Chunk) -> dict:
    return {"chunk_id": chunk.id, "doc_id": chunk.doc_id, "text": chunk.text}


def not_found() -> HTTPException:
    # '없음'과 '권한 없음'이 모두 이 응답을 씁니다. 이유를 구분해 적으면 존재가 드러납니다.
    return HTTPException(404, "Not Found")


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(Path(__file__).parent / "index.html")


@app.post("/signup", status_code=201)
def signup(body: SignupRequest):
    if not create_user(body.username, body.password):
        raise HTTPException(409, "Username already taken")
    return {"username": body.username}


@app.post("/login")
def login(body: LoginRequest):
    user = check_password(body.username, body.password)
    if user is None:
        raise unauthorized("Invalid username or password")
    return {"access_token": create_token(user), "token_type": "bearer"}


@app.post("/query")
def query(body: QueryRequest, user: User = Depends(current_user)):
    history = recent_messages(user, HISTORY_FOR_REWRITE)
    result = harness.run(
        body.question, user.level, history, load_key(user.username)
    )
    save_message(user, body.question, result.answer, [c.id for c in result.chunks])
    return {
        "answer": result.answer,
        "answered_by": result.answered_by,
        "searched": result.searched,
        "sources": [to_json(c) for c in result.chunks],
    }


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
