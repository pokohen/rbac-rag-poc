import os
import secrets
import tempfile

import pytest

# app을 import하기 전에 테스트용 비밀키를 실행할 때마다 새로 만듭니다.
os.environ["JWT_SECRET"] = secrets.token_hex(32)

# 테스트가 실제 API를 불러 요금이 나오는 일이 없도록 키를 지웁니다.
os.environ.pop("ANTHROPIC_API_KEY", None)

# 실제 app.db를 건드리지 않도록 임시 폴더의 DB를 씁니다.
_temp_dir = tempfile.TemporaryDirectory()
os.environ["DB_PATH"] = os.path.join(_temp_dir.name, "test.db")


@pytest.fixture(scope="session", autouse=True)
def demo_accounts():
    from app.manage import seed_demo

    seed_demo()
