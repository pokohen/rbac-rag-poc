"""데모 계정. 실제 서비스라면 DB에 있을 내용입니다.

!!! 데모 전용 !!! 비밀번호가 README에 공개되어 있으니 실제 서비스에 쓰지 마세요.
비밀번호 원문이 아니라 argon2 해시만 저장합니다.
"""

from dataclasses import dataclass
from enum import IntEnum


class Level(IntEnum):
    """권한 등급. 숫자가 클수록 더 많이 볼 수 있습니다."""

    STAFF = 1  # 일반
    LEAD = 2  # 팀장
    EXEC = 3  # 임원


@dataclass(frozen=True)
class User:
    username: str
    password_hash: str
    level: Level


USERS = {
    user.username: user
    for user in [
        User(
            "staff",
            "$argon2id$v=19$m=65536,t=3,p=4$FT8x0jv1LK8bFLrUacdALg$4FE0f9rPRipQYSwsObfyAPPWedPnD+rukgvSeR6JhA8",
            Level.STAFF,
        ),
        User(
            "lead",
            "$argon2id$v=19$m=65536,t=3,p=4$UtBHUEs9+MccgNctCdvyrw$BkZg9oqUbRNIo1Ord1yVTkrgHECB+mYx1NfY6ivKYuk",
            Level.LEAD,
        ),
        User(
            "exec",
            "$argon2id$v=19$m=65536,t=3,p=4$JohvRN5bBuqDbkMjtDyJmg$RKj0QqV1t+AUefkTKPfmVTWDHQdp87Kll3Zgw7RZhOw",
            Level.EXEC,
        ),
    ]
}
