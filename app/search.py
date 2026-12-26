"""권한을 지키는 검색. 핵심은 '먼저 거르고, 그다음 찾는다'입니다.

권한 필터 -> BM25 검색 + 벡터 검색 -> RRF로 순위 합치기 -> 크로스 인코더로 다시 채점
"""

import math
import re
from collections import Counter
from functools import lru_cache

from app import models
from app.documents import CHUNKS, Chunk
from app.users import Level

CANDIDATES = 10  # 검색 방법마다 뽑는 후보 수
TOP_K = 5  # 답변에 쓰는 최대 근거 수


def visible_chunks(level: Level) -> list[Chunk]:
    """이 등급이 볼 수 있는 청크. 모든 API는 반드시 이 함수를 거쳐 문서를 읽습니다."""
    return [chunk for chunk in CHUNKS if chunk.required_level <= level]


def bigrams(text: str) -> list[str]:
    """'성과급은' -> ['성과', '과급', '급은']. 조사가 붙어도 겹치는 부분이 남습니다."""
    words = re.findall(r"\w+", text.lower())
    return [word[i : i + 2] for word in words for i in range(len(word) - 1)]


def bm25_search(question: str, chunks: list[Chunk]) -> list[Chunk]:
    """단어로 찾기. 질문의 단어가 자주 나올수록, 그 단어가 드물수록 점수가 높습니다.

    '드문 정도'도 볼 수 있는 청크만으로 셉니다. 전체로 세면 숨은 문서가 점수에 영향을 줍니다.
    """
    k1, b = 1.5, 0.75  # 널리 쓰는 기본값
    counts = [Counter(bigrams(chunk.text)) for chunk in chunks]
    average_length = sum(c.total() for c in counts) / max(len(counts), 1)

    def score(count: Counter) -> float:
        total = 0.0
        for word in set(bigrams(question)):
            containing = sum(word in c for c in counts)
            rarity = math.log(1 + (len(counts) - containing + 0.5) / (containing + 0.5))
            length = 1 - b + b * count.total() / average_length
            total += rarity * count[word] * (k1 + 1) / (count[word] + k1 * length)
        return total

    scored = [(score(count), chunk) for count, chunk in zip(counts, chunks)]
    return top([pair for pair in scored if pair[0] > 0], CANDIDATES)


@lru_cache(maxsize=2000)  # 사내 문서와 상품 설명이 모두 들어갈 만큼
def chunk_vector(text: str) -> list[float]:
    return models.embed(text)


def vector_search(question: str, chunks: list[Chunk]) -> list[Chunk]:
    """의미로 찾기. 단어가 달라도 뜻이 비슷하면 찾습니다. (두 벡터의 코사인 유사도)"""
    wanted = models.embed(question)

    def similarity(vector: list[float]) -> float:
        lengths = math.hypot(*wanted) * math.hypot(*vector)
        return math.sumprod(wanted, vector) / lengths if lengths else 0.0

    return top([(similarity(chunk_vector(c.text)), c) for c in chunks], CANDIDATES)


def rrf(rankings: list[list[Chunk]]) -> list[Chunk]:
    """순위 합치기. 점수 단위가 다른 두 검색을, 점수 대신 '몇 등인지'로 합칩니다."""
    scores: dict[Chunk, float] = {}
    for ranking in rankings:
        for rank, chunk in enumerate(ranking, start=1):
            scores[chunk] = scores.get(chunk, 0) + 1 / (60 + rank)
    return top([(score, chunk) for chunk, score in scores.items()], CANDIDATES)


def top(scored: list[tuple[float, Chunk]], count: int) -> list[Chunk]:
    ordered = sorted(scored, key=lambda pair: pair[0], reverse=True)
    return [chunk for _, chunk in ordered[:count]]


def search(question: str, level: Level) -> list[tuple[float, Chunk]]:
    """(관련도, 청크)를 관련도 높은 순서로 돌려줍니다. 권한 없는 청크는 후보조차 되지 못합니다."""
    allowed = visible_chunks(level)
    candidates = rrf([bm25_search(question, allowed), vector_search(question, allowed)])
    if not candidates:
        return []
    scores = models.relevance(question, [chunk.text for chunk in candidates])
    ranked = sorted(zip(scores, candidates), key=lambda pair: pair[0], reverse=True)
    return ranked[:TOP_K]
