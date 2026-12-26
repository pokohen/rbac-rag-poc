"""글의 뜻을 비교하는 AI 모델. API가 아니라 내 컴퓨터에서 돌아갑니다.

처음 실행할 때 .models 폴더에 내려받고, 그다음부터는 저장된 것을 씁니다.
작은 모델이라 "햇빛을 막아 주는 것"처럼 돌려 말하면 잘 못 알아듣습니다. 그래서 상품 종류나 고민은
Claude가 읽고, 이 점수는 조건에 맞는 상품들의 순서를 정할 때만 보탭니다.
"""

import math
from functools import lru_cache
from pathlib import Path

from fastembed import TextEmbedding

EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
CACHE_DIR = str(Path(__file__).parent.parent / ".models")


@lru_cache
def embedding_model() -> TextEmbedding:
    return TextEmbedding(EMBEDDING_MODEL, cache_dir=CACHE_DIR)


@lru_cache(maxsize=2000)
def embed(text: str) -> tuple[float, ...]:
    """글을 숫자 목록(벡터)으로 바꿉니다. 뜻이 비슷하면 벡터의 방향도 비슷합니다."""
    return tuple(next(iter(embedding_model().embed([text]))).tolist())


def similarity(one: str, other: str) -> float:
    """두 글의 뜻이 비슷한 정도(코사인 유사도)."""
    a, b = embed(one), embed(other)
    lengths = math.hypot(*a) * math.hypot(*b)
    return math.sumprod(a, b) / lengths if lengths else 0.0
