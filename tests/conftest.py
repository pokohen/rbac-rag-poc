import os
import secrets
import tempfile

import pytest

# app을 import하기 전에 테스트용 비밀키를 실행할 때마다 새로 만듭니다.
os.environ["JWT_SECRET"] = secrets.token_hex(32)

# 실제 app.db를 건드리지 않도록 임시 폴더의 DB를 씁니다.
_temp_dir = tempfile.TemporaryDirectory()
os.environ["DB_PATH"] = os.path.join(_temp_dir.name, "test.db")


@pytest.fixture(scope="session", autouse=True)
def demo_accounts():
    from app.manage import seed_demo

    seed_demo()


@pytest.fixture(autouse=True)
def no_real_claude(monkeypatch):
    """테스트가 실제 API를 불러 요금이 나오는 일이 없도록 막습니다."""
    from app import llm

    monkeypatch.setattr(llm, "new_client", lambda _: pytest.fail("실제 API를 부르려고 했습니다"))


@pytest.fixture(autouse=True)
def fake_models(request, monkeypatch):
    """큰 모델을 내려받지 않도록, 글자가 겹치는 정도로 흉내 냅니다. (models 표시 테스트는 진짜 사용)"""
    if "models" in request.keywords:
        return
    from app import models, search

    def embed(text):
        vector = [0.0] * 64
        for pair in search.bigrams(text):
            vector[(ord(pair[0]) * 31 + ord(pair[1])) % 64] += 1
        return vector

    def relevance(question, texts):
        wanted = set(search.bigrams(question))
        overlaps = [len(wanted & set(search.bigrams(t))) / max(len(wanted), 1) for t in texts]
        return [overlap if overlap >= 0.6 else 0.0 for overlap in overlaps]

    search.chunk_vector.cache_clear()
    monkeypatch.setattr(models, "embed", embed)
    monkeypatch.setattr(models, "relevance", relevance)
