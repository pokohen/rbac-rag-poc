import os
import secrets

# app을 import하기 전에 테스트용 비밀키를 실행할 때마다 새로 만듭니다.
os.environ["JWT_SECRET"] = secrets.token_hex(32)

# 테스트가 실제 API를 불러 요금이 나오는 일이 없도록 키를 지웁니다.
os.environ.pop("ANTHROPIC_API_KEY", None)
