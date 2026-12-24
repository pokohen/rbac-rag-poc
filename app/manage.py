"""서버를 관리하는 사람이 터미널에서 쓰는 명령.

    python -m app.manage list
    python -m app.manage set-level <아이디> <staff|lead|exec>
    python -m app.manage seed-demo

등급 변경을 웹 API로 열지 않아, 가입한 사람이 스스로 등급을 올릴 수 없습니다.
"""

import argparse

from app.users import Level, create_user, list_users, set_level

LEVELS = {level.name.lower(): level for level in Level}


def seed_demo() -> None:
    """데모 전용 계정. 비밀번호가 README에 공개되어 있으니 실제 서비스에서는 만들지 마세요."""
    for name, level in LEVELS.items():
        created = create_user(name, f"demo-{name}-pw", level)
        print(f"{name}: {'만들었습니다' if created else '이미 있어서 그대로 두었습니다'}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.manage")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="계정 목록")
    commands.add_parser("seed-demo", help="데모 계정 3개 만들기")
    change = commands.add_parser("set-level", help="등급 바꾸기")
    change.add_argument("username")
    change.add_argument("level", choices=LEVELS)
    args = parser.parse_args()

    if args.command == "list":
        for user in list_users():
            print(user.username, user.level.name.lower())
    elif args.command == "seed-demo":
        seed_demo()
    elif set_level(args.username, LEVELS[args.level]):
        print("바꿨습니다. 다시 로그인하면 적용됩니다.")
    else:
        parser.exit(1, "그런 아이디가 없습니다.\n")


if __name__ == "__main__":
    main()
