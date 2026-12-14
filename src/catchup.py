#!/usr/bin/env python3
"""检查最近 N 天 archive 是否有缺口，并调用 backfill.py 自动补齐。

日常 workflow 在抓取今天之后运行本脚本：
  - 最近 N 天里 archive 没有日期的，逐天回补；
  - 如果今天的 latest 为空，直接失败，避免把空站点部署出去。
"""
import argparse
import datetime
import json
import subprocess
import sys
from pathlib import Path

from config import ARCHIVE_JSON, LATEST_JSON

ROOT = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=7, help="检查最近多少天")
    parser.add_argument("--per-day", type=int, default=15, help="回补每天最多保留条数")
    parser.add_argument("--no-check-latest", action="store_true", help="不检查今天的 latest 是否为空")
    args = parser.parse_args()

    if not args.no_check_latest:
        try:
            with open(LATEST_JSON, encoding="utf-8") as f:
                latest = json.load(f)
            if not (latest.get("items") or []):
                print("[error] 今日 latest 为空，停止部署以便发现问题")
                return 1
        except Exception as e:  # noqa: BLE001
            print(f"[error] 今日 latest 读取失败：{e}")
            return 1

    archive = {"reports": {}}
    if ARCHIVE_JSON.exists():
        with open(ARCHIVE_JSON, encoding="utf-8") as f:
            archive = json.load(f)
    reports = archive.get("reports") or {}

    today = datetime.date.today()
    missing = []
    for i in range(1, args.days + 1):
        ds = (today - datetime.timedelta(days=i)).isoformat()
        if not reports.get(ds):
            missing.append(ds)

    if not missing:
        print(f"[done] 最近 {args.days} 天无缺口")
        return 0

    print("[info] 缺口日期：" + ", ".join(missing))
    ok = 0
    for ds in missing:
        cmd = [sys.executable, "src/backfill.py", "--from", ds, "--to", ds, "--per-day", str(args.per_day)]
        print("[run] " + " ".join(cmd))
        proc = subprocess.run(cmd, cwd=str(ROOT))
        if proc.returncode == 0:
            ok += 1
        else:
            print(f"[warn] {ds} 回补失败，继续处理其他日期")
    print(f"[done] 回补完成 {ok}/{len(missing)} 天")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
