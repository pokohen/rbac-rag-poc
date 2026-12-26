import os
import secrets
import tempfile

import anthropic
import httpx2
import pytest

# app을 import하기 전에 테스트용 비밀키를 실행할 때마다 새로 만듭니다.
os.environ["JWT_SECRET"] = secrets.token_hex(32)

# 실제 app.db를 건드리지 않도록 임시 폴더의 DB를 씁니다.
_temp_dir = tempfile.TemporaryDirectory()
os.environ["DB_PATH"] = os.path.join(_temp_dir.name, "test.db")
os.environ["PRODUCTS_DB_PATH"] = os.path.join(_temp_dir.name, "products.db")


@pytest.fixture(scope="session", autouse=True)
def member():
    from app.users import create_user

    create_user("member", "member-password")


@pytest.fixture(autouse=True)
def fresh_limits():
    """앞 테스트의 로그인 횟수와 쓴 돈이 다음 테스트를 막지 않게 합니다."""
    from app import limits
    from app.db import connect

    limits.attempts.clear()
    with connect() as db:
        db.execute("DELETE FROM spending")
        db.execute("DELETE FROM question_counts")


@pytest.fixture(autouse=True)
def no_real_claude(monkeypatch):
    """키는 있지만 Claude에는 연결되지 않는 상태로 만듭니다. 테스트에서 요금이 나오는 일이 없습니다."""
    from app import llm

    def offline():
        request = httpx2.Request("POST", "https://example.invalid")
        raise anthropic.APIConnectionError(request=request)

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-fake")
    monkeypatch.setattr(llm, "new_client", offline)


@pytest.fixture(autouse=True)
def fake_models(request, monkeypatch):
    """큰 모델을 내려받지 않도록, 글자가 겹치는 정도로 흉내 냅니다. (models 표시 테스트는 진짜 사용)"""
    if "models" in request.keywords:
        return
    from app import models

    def embed(text):
        vector = [0.0] * 64
        for a, b in zip(text, text[1:]):
            vector[(ord(a) * 31 + ord(b)) % 64] += 1
        return vector

    monkeypatch.setattr(models, "embed", embed)
