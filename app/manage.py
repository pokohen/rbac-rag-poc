"""서버를 관리하는 사람이 터미널에서 쓰는 명령.

    python -m app.manage list
    python -m app.manage add-admin <아이디>
    python -m app.manage remove-admin <아이디>

관리자는 화면에서 상품 찾기의 '실행 기록'을 보고, 회원을 골드로 올리거나 일반으로 내릴 수 있습니다.
관리자 지정은 웹으로 열지 않아, 서버를 직접 다루는 사람만 정할 수 있습니다.
"""

import argparse

from app.levels import level_of
from app.users import add_admin, list_users, remove_admin


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.manage")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="계정과 등급 목록")
    commands.add_parser("add-admin", help="관리자 지정").add_argument("username")
    commands.add_parser("remove-admin", help="관리자 해제").add_argument("username")
    args = parser.parse_args()

    if args.command == "list":
        for user in list_users():
            print(user.username, level_of(user.username).name)
    elif args.command == "add-admin":
        if not add_admin(args.username):
            parser.exit(1, "그런 아이디가 없습니다.\n")
        print("관리자로 지정했습니다. 화면을 새로고침하면 실행 기록과 회원 관리가 보입니다.")
    else:
        if not remove_admin(args.username):
            parser.exit(1, "관리자가 아닙니다.\n")
        print("관리자에서 해제했습니다. 바로 적용됩니다.")


if __name__ == "__main__":
    main()
