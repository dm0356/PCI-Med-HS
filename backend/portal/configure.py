"""Set the local VAPID contact without starting the application."""
import os
from pathlib import Path
import re


def main():
    try:
        import pywebpush
    except ImportError:
        raise SystemExit("请先运行 scripts\\setup_backend.bat 安装推送依赖。")
    if os.getenv("PCI_PUSH_EMAIL"):
        raise SystemExit("已设置 PCI_PUSH_EMAIL 环境变量，请直接修改该变量。")
    path = Path(__file__).with_name("contact.local")
    print("请输入运维联系邮箱，推送服务商会收到该地址。请勿使用患者邮箱。")
    email = input("邮箱（直接回车取消）> ").strip()
    if not email:
        return
    if not re.fullmatch(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", email):
        raise SystemExit("邮箱格式不正确，配置未修改。")
    if path.exists() and input("覆盖已有联系邮箱？输入 YES 确认 > ") != "YES":
        return
    path.write_text(email, encoding="utf8")
    print("已保存。请重启后端，并在固定 HTTPS 地址的患者端开启网页提醒。")


if __name__ == "__main__":
    main()
