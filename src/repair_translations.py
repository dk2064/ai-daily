#!/usr/bin/env python3
"""补翻译二轮兜底（日报流水线）。

enrich.py 每条只重试 3 次，失败后该条就永远留英文标题/摘要（needs_zh 为真）。
本脚本在 enrich 之后跑一轮：扫描归档最近 N 天里所有缺中文的条目，
用同一套 enrich_one（3 次重试 + 退避）再补一轮，然后写回归档。
挂在 daily.yml 的 Enrich 与 Render 之间，失败条目最坏有 6 次机会。

用法：python src/repair_translations.py [--days 7]
"""
import argparse
import datetime
import json
import sys

from config import ARCHIVE_JSON
from enrich import needs_zh, process_targets, save_json


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=7, help="回扫最近多少天")
    parser.add_argument("--limit", type=int, default=12, help="单轮最多补几条（防串行 enrich 吃满超时）")
    args = parser.parse_args()

    if not ARCHIVE_JSON.exists():
        print("[info] 无归档，跳过补翻译")
        return 0

    with open(ARCHIVE_JSON, encoding="utf-8") as f:
        archive = json.load(f)

    reports = archive.get("reports") or {}
    cutoff = (datetime.date.today() - datetime.timedelta(days=args.days - 1)).isoformat()

    targets = []
    for dt in sorted(reports.keys(), reverse=True):
        if dt < cutoff:
            continue
        for it in reports[dt] or []:
            if needs_zh(it):
                targets.append(it)

    if not targets:
        print("[done] 补翻译：0 条缺中文")
        return 0
    if len(targets) > args.limit:
        print(f"[info] 缺中文 {len(targets)} 条，本轮只补前 {args.limit} 条（其余下一轮/次日继续）")
        targets = targets[: args.limit]

    def checkpoint():
        # 断点续跑：每成功一条就存盘，中途崩溃不丢已补成果（与 enrich 归档轮同模式）
        save_json(str(ARCHIVE_JSON), archive)

    done = process_targets(targets, "补翻译二轮", checkpoint)
    checkpoint()
    print(f"[done] 补翻译二轮：{done}/{len(targets)} 条补齐")
    return 0


if __name__ == "__main__":
    sys.exit(main())