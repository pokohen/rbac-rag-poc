"""검색에 쓰는 AI 모델 두 개. API가 아니라 내 컴퓨터에서 돌아갑니다.

처음 실행할 때 .models 폴더에 약 800MB를 내려받고, 그다음부터는 저장된 것을 씁니다.
"""

import math
from functools import lru_cache
from pathlib import Path

from fastembed import TextEmbedding
from fastembed.rerank.cross_encoder import TextCrossEncoder

EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
RERANK_MODEL = "BAAI/bge-reranker-v2-m3-int8"
CACHE_DIR = str(Path(__file__).parent.parent / ".models")


@lru_cache
def embedding_model() -> TextEmbedding:
    return TextEmbedding(EMBEDDING_MODEL, cache_dir=CACHE_DIR)


@lru_cache
def rerank_model() -> TextCrossEncoder:
    return TextCrossEncoder(RERANK_MODEL, cache_dir=CACHE_DIR)


def embed(text: str) -> list[float]:
    """글을 숫자 목록(벡터)으로 바꿉니다. 뜻이 비슷하면 벡터의 방향도 비슷합니다."""
    return next(iter(embedding_model().embed([text]))).tolist()


def relevance(question: str, texts: list[str]) -> list[float]:
    """크로스 인코더: 질문과 글을 '함께' 읽고 관련도를 0~1로 매깁니다. 정확하지만 느립니다."""
    return [1 / (1 + math.exp(-score)) for score in rerank_model().rerank(question, texts)]
