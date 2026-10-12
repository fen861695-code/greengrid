"""现货日报无人值守拉取脚本（配合 Windows 任务计划/服务器 cron）。

用法：
  # 1) 只下载并解析到收件箱（最常用，市场主体账户/内网给一个文件直链）
  python scripts/spot_autofetch.py "https://example.com/日报.csv"

  # 2) 下载后直接载入为当前日前电价（全自动闭环）
  python scripts/spot_autofetch.py "https://example.com/日报.csv" --apply

  # 3) 不带参数：只扫描收件箱（适合“邮件/共享盘投递文件 + 定时扫描”的场景）
  python scripts/spot_autofetch.py

Windows 任务计划：每天 09:00 执行，程序填 backend 虚拟环境 python.exe，
参数填本脚本绝对路径和日报直链；起始于 D:\\GreenGrid。
官方交易中心网页若有反爬（WAF），直链会失败，此时让市场主体账户把日报
导出到共享盘/收件箱目录，用“不带参数只扫描 + 平台内一键载入”即可。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend" / "src"))

from datetime import datetime  # noqa: E402

from greenflex import spot_report  # noqa: E402
from greenflex.data_sources import registry  # noqa: E402


def main(argv: list[str]) -> int:
    apply = "--apply" in argv
    args = [a for a in argv[1:] if not a.startswith("--")]
    if args:
        try:
            info = spot_report.fetch_report(args[0])
            print("[下载] " + json.dumps(info, ensure_ascii=False))
        except spot_report.SpotReportError as exc:
            print(f"[失败] {exc}")
            return 2
    files = spot_report.scan_inbox()
    print(f"[扫描] 收件箱 {len(files)} 份文件：")
    for f in files:
        print("  - " + json.dumps(f, ensure_ascii=False))
    if apply:
        newest = spot_report.newest_usable()
        if newest is None:
            print("[失败] 收件箱没有可解析日报，未载入")
            return 3
        registry.mark_imported(
            "price_curve",
            newest.to_registry_records(),
            source_file=f"{newest.province or '国内'}现货日报·{newest.date or newest.filename}",
            updated_at=datetime.now().isoformat(timespec="seconds"),
            source="public",
            note=f"定时自动载入（{newest.filename}），非企业结算价",
        )
        print(f"[载入] 已把最新一份 {newest.filename} 设为当前日前电价")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
