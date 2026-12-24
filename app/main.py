"""HTTP API. 실행 방법은 README를 참고하세요."""

from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.answer import write_answer
from app.auth import check_password, create_token, current_level, unauthorized
from app.search import search, visible_chunks
from app.users import Level

app = FastAPI(title="RBAC RAG PoC (교육용)")


class LoginRequest(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=128)


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)


def not_found() -> HTTPException:
    # '없음'과 '권한 없음'이 모두 이 응답을 씁니다. 이유를 구분해 적으면 존재가 드러납니다.
    return HTTPException(404, "Not Found")


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(Path(__file__).parent / "index.html")


@app.post("/login")
def login(body: LoginRequest):
    user = check_password(body.username, body.password)
    if user is None:
        raise unauthorized("Invalid username or password")
    return {"access_token": create_token(user), "token_type": "bearer"}


@app.post("/query")
def query(body: QueryRequest, level: Level = Depends(current_level)):
    chunks = search(body.question, level)
    answer, answered_by = write_answer(body.question, chunks)
    return {
        "answer": answer,
        "answered_by": answered_by,
        "sources": [{"chunk_id": c.id, "doc_id": c.doc_id, "text": c.text} for c in chunks],
    }


@app.get("/documents/{doc_id}")
def get_document(doc_id: str, level: Level = Depends(current_level)):
    """문서에서 내가 볼 수 있는 청크만 돌려줍니다. 하나도 없으면 없는 문서와 같습니다."""
    chunks = [c for c in visible_chunks(level) if c.doc_id == doc_id]
    if not chunks:
        raise not_found()
    return {"doc_id": doc_id, "chunks": [{"chunk_id": c.id, "text": c.text} for c in chunks]}


@app.get("/chunks/{chunk_id}")
def get_chunk(chunk_id: str, level: Level = Depends(current_level)):
    for c in visible_chunks(level):
        if c.id == chunk_id:
            return {"chunk_id": c.id, "doc_id": c.doc_id, "text": c.text}
    raise not_found()
