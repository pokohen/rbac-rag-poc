"""로그인과 회원가입 시도 횟수 제한. 비밀번호를 마구 넣어 보는 것을 막습니다.

서버 메모리에만 기록하므로 서버를 다시 켜면 초기화됩니다.
"""

import time
from collections import deque

from fastapi import HTTPException, Request

MAX_ATTEMPTS = 10
WINDOW = 60  # 초

attempts: deque[tuple[float, str]] = deque()  # (시각, IP), 오래된 순서


async def limit_attempts(request: Request) -> None:
    """같은 IP에서 1분에 10번까지. 아이디별로 막으면 남의 계정을 일부러 잠글 수 있어 IP로 셉니다."""
    now = time.monotonic()
    while attempts and attempts[0][0] <= now - WINDOW:
        attempts.popleft()
    # 터널 뒤에 있어도 uvicorn이 X-Forwarded-For를 읽어 실제 접속자의 IP를 넣어 줍니다.
    ip = request.client.host
    if sum(seen == ip for _, seen in attempts) >= MAX_ATTEMPTS:
        raise HTTPException(429, "Too many attempts", headers={"Retry-After": str(WINDOW)})
    attempts.append((now, ip))
