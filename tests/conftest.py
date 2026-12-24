import os
import secrets

# app을 import하기 전에 테스트용 비밀키를 실행할 때마다 새로 만듭니다.
os.environ["JWT_SECRET"] = secrets.token_hex(32)
