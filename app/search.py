"""권한을 지키는 검색. 핵심은 '먼저 거르고, 그다음 찾는다'입니다."""

import re

from app.documents import CHUNKS, Chunk
from app.users import Level


def visible_chunks(level: Level) -> list[Chunk]:
    """이 등급이 볼 수 있는 청크. 모든 API는 반드시 이 함수를 거쳐 문서를 읽습니다."""
    return [chunk for chunk in CHUNKS if chunk.required_level <= level]


def bigrams(text: str) -> set[str]:
    """'성과급은' -> {'성과', '과급', '급은'}. 조사가 붙어도 겹치는 부분이 남습니다."""
    words = re.findall(r"\w+", text.lower())
    return {word[i : i + 2] for word in words for i in range(len(word) - 1)}


def search(question: str, level: Level, top_k: int = 3) -> list[Chunk]:
    """질문과 겹치는 두 글자 조각이 많은 순서로 청크를 찾습니다.

    실제 RAG라면 임베딩 + 벡터 DB를 쓰겠지만 원칙은 같습니다.
    등급 조건을 검색 '전에' 걸어, 권한 없는 청크는 후보조차 되지 못하게 합니다.
    """
    wanted = bigrams(question)
    scored = [(len(wanted & bigrams(c.text)), c) for c in visible_chunks(level)]
    matched = [(score, c) for score, c in scored if score > 0]
    matched.sort(key=lambda pair: pair[0], reverse=True)
    return [c for _, c in matched[:top_k]]


def write_answer(chunks: list[Chunk]) -> str:
    """LLM 자리. API 키 없이 돌아가도록 찾은 근거를 그대로 이어 붙입니다.

    LLM으로 바꾸더라도 받는 것은 이미 권한이 확인된 청크뿐이므로,
    프롬프트를 어떻게 조작해도 LLM이 모르는 상위 문서는 새어 나올 수 없습니다.
    """
    if not chunks:
        return "관련 내용을 찾지 못했습니다."
    return "\n".join(chunk.text for chunk in chunks)
