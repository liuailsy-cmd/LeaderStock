"""本机或生产服务器终端账号管理。仅操作当前环境的认证库。"""
import argparse
import os
import sys
import warnings
from getpass import getpass, GetPassWarning

from database.paths import DATA, ENV
from database.repositories.auth import Accounts


def password_prompt():
    if not sys.stdin.isatty():
        raise ValueError("密码只能在交互终端中输入，SSH 请使用 -t。")
    with warnings.catch_warnings():
        warnings.simplefilter("error",GetPassWarning)
        password = getpass("新密码（10–256 个字符）：")
        if password != getpass("再次输入密码："):
            raise ValueError("两次密码不一致。")
        return password


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action",required=True)
    commands.add_parser("list",help="查看账号和状态")
    for action,label in (("create","创建账号"),("passwd","重设密码并注销旧会话"),
                         ("disable","禁用账号并注销旧会话"),("enable","启用账号")):
        commands.add_parser(action,help=label).add_argument("name",help="账号名")
    args = parser.parse_args()
    print(f"当前环境 {ENV}  认证库 {DATA/'auth.sqlite'}")
    if not (DATA/"auth.sqlite").is_file():
        parser.error("未找到现有认证库，请先启动项目并核对数据目录。")
    accounts = Accounts(DATA,())
    try:
        if args.action=="list":
            for row in accounts.list_users():
                status = "已禁用" if row["disabled"] else "已启用" if row["activated"] else "待激活"
                print(row["name"],status,sep="\t")
            return
        name = args.name.strip()
        accounts.validate_name(name)
        if args.action in ("create","passwd"):
            accounts.set_password(name,password_prompt(),create=args.action=="create")
            print("已创建账号" if args.action=="create" else "已重设密码，旧会话已注销，启用状态不变。",name)
        else:
            accounts.set_disabled(name,args.action=="disable")
            print("已禁用并注销旧会话" if args.action=="disable" else "已启用",name)
    except ValueError as exc:
        parser.error(str(exc))
    except (GetPassWarning,KeyboardInterrupt,EOFError):
        raise SystemExit("操作已取消。")


if __name__=="__main__":
    os.umask(0o077)
    main()
