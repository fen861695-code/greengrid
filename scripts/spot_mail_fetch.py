"""从邮箱自动抓取现货日报附件，落到现货收件箱（零新依赖，标准库 imaplib）。

适用：交易中心/行业媒体支持邮件订阅日报，或企业把市场主体账户收到的日报
自动转发到一个专用邮箱。本脚本登录该邮箱，把最近 N 天里带 .csv/.xlsx 附件、
且主题/发件人命中关键词的邮件附件保存到 public_data/prices/spot_inbox/，
之后平台“扫描收件箱 → 载入”，或配合 spot_autofetch.py --apply 全自动。

用法（参数也可用环境变量 MAIL_HOST/MAIL_USER/MAIL_PASS）：
  python scripts/spot_mail_fetch.py --host imap.qq.com --user a@qq.com \
      --pass "授权码" --days 2 --keyword 现货 --keyword 日报

安全：邮箱密码/授权码只从参数或环境变量读，不写进代码、不打日志；
IMAP 走 SSL。抓的是本邮箱本就收到的邮件，不涉及任何反爬绕过。
"""

from __future__ import annotations

import argparse
import email
import imaplib
import os
from email.header import decode_header
from pathlib import Path

sys_path = Path(__file__).resolve().parents[1] / "backend" / "src"
import sys

sys.path.insert(0, str(sys_path))
from greenflex import spot_report  # noqa: E402

_EXTS = (".csv", ".xlsx")


def _decode(raw: str | None) -> str:
    if not raw:
        return ""
    parts: list[str] = []
    for text, enc in decode_header(raw):
        if isinstance(text, bytes):
            parts.append(text.decode(enc or "utf-8", errors="replace"))
        else:
            parts.append(text)
    return "".join(parts)


def fetch_mail_attachments(
    host: str,
    user: str,
    password: str,
    days: int = 2,
    keywords: list[str] | None = None,
    sender_contains: str | None = None,
    port: int = 993,
) -> list[str]:
    keywords = [k for k in (keywords or []) if k]
    saved: list[str] = []
    inbox_dir = spot_report.ensure_inbox()
    conn = imaplib.IMAP4_SSL(host, port)
    try:
        conn.login(user, password)
        conn.select("INBOX", readonly=True)
        typ, data = conn.search(None, f"(SINCE {_imap_since(days)})")
        if typ != "OK":
            return saved
        for num in data[0].split():
            typ, msg_data = conn.fetch(num, "(RFC822)")
            if typ != "OK":
                continue
            msg = email.message_from_bytes(msg_data[0][1])
            subject = _decode(msg.get("Subject"))
            sender = _decode(msg.get("From"))
            haystack = subject + " " + sender
            if keywords and not all(k in haystack for k in keywords):
                continue
            if sender_contains and sender_contains not in sender:
                continue
            for part in msg.walk():
                fname = _decode(part.get_filename())
                if not fname or not fname.lower().endswith(_EXTS):
                    continue
                payload = part.get_payload(decode=True)
                if not payload:
                    continue
                target = inbox_dir / fname
                target.write_bytes(payload)
                saved.append(str(target))
    finally:
        try:
            conn.close()
        except Exception:
            pass
        conn.logout()
    return saved


def _imap_since(days: int) -> str:
    from datetime import datetime, timedelta

    return (datetime.now() - timedelta(days=days)).strftime("%d-%b-%Y")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=os.getenv("MAIL_HOST"))
    ap.add_argument("--user", default=os.getenv("MAIL_USER"))
    ap.add_argument("--pass", dest="password", default=os.getenv("MAIL_PASS"))
    ap.add_argument("--days", type=int, default=2)
    ap.add_argument("--keyword", action="append", default=[])
    ap.add_argument("--from", dest="sender", default=None)
    args = ap.parse_args()
    if not (args.host and args.user and args.password):
        print("缺少 --host/--user/--pass（或环境变量 MAIL_HOST/MAIL_USER/MAIL_PASS）")
        return 2
    files = fetch_mail_attachments(
        args.host, args.user, args.password, args.days, args.keyword, args.sender
    )
    print(f"[邮件抓取] 保存 {len(files)} 个日报附件到收件箱：")
    for f in files:
        print("  -", f)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
