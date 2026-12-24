"""서버를 관리하는 사람이 터미널에서 쓰는 명령.

    python -m app.manage list
    python -m app.manage set-level <아이디> <staff|lead|exec>
    python -m app.manage add-admin <아이디>
    python -m app.manage remove-admin <아이디>
    python -m app.manage seed-demo

관리자는 화면의 '비밀 방'에서 다른 사람의 등급을 바꿀 수 있습니다.
관리자 지정은 웹으로 열지 않아, 첫 관리자는 서버를 직접 다루는 사람만 정할 수 있습니다.
"""

import argparse

from app.users import (
    Level,
    add_admin,
    create_user,
    is_admin,
    list_users,
    remove_admin,
    set_level,
)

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
    commands.add_parser("add-admin", help="관리자 지정").add_argument("username")
    commands.add_parser("remove-admin", help="관리자 해제").add_argument("username")
    args = parser.parse_args()

    if args.command == "list":
        for user in list_users():
            print(user.username, user.level.name.lower(), "관리자" if is_admin(user.username) else "")
    elif args.command == "seed-demo":
        seed_demo()
    elif args.command == "add-admin":
        if not add_admin(args.username):
            parser.exit(1, "그런 아이디가 없습니다.\n")
        print("관리자로 지정했습니다. 화면을 새로고침해 다시 로그인하면 비밀 방이 보입니다.")
    elif args.command == "remove-admin":
        if not remove_admin(args.username):
            parser.exit(1, "관리자가 아닙니다.\n")
        print("관리자에서 해제했습니다. 바로 적용됩니다.")
    elif set_level(args.username, LEVELS[args.level]):
        print("바꿨습니다. 다시 로그인하면 적용됩니다.")
    else:
        parser.exit(1, "그런 아이디가 없습니다.\n")


if __name__ == "__main__":
    main()
