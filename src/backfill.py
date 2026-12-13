#!/usr/bin/env python3
"""按日期回补历史日报的数据抓取部分。

数据源（有历史接口的）：
  - HackerNews Algolia：按 created_at_i 精确到天
  - TechCrunch WordPress REST API：按 after/before 取分类文章
  - arXiv API：按 submittedDate 取当天论文（网络不稳定时自动跳过）

只做抓取/去重/评分/合并，不调用 LLM。合并进 archive 后，由
`python src/enrich.py --archive`（或日常 workflow 的 enrich 步骤）统一补中文标题和解读。

用法：
  python src/backfill.py --from 2026-12-04 --to 2026-12-12
  python src/backfill.py --from 2026-12-04 --to 2026-12-12 --per-day 15 --no-merge
"""
import argparse
import datetime
import html
import json
import os
import re
import ssl
import urllib.parse
import urllib.request
from pathlib import Path

from config import ARCHIVE_JSON, DATA_DIR
from daily_report import fetch, strip_html, dedupe, score_items
from render_page import normalize, merge_items

BACKFILL_DIR = DATA_DIR / "backfill"
AI_RE = re.compile(r"\b(AI|LLM|GPT|OpenAI|Anthropic|Claude|Gemini|DeepSeek|machine learning|neural|model)\b", re.I)


def norm_title(s):
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", (s or "").lower())[:40]


def fetch_hn(date):
    start = int(datetime.datetime(
        date.year, date.month, date.day,
        tzinfo=datetime.timezone(datetime.timedelta(hours=8))
    ).timestamp())
    end = start + 86400
    filt = f"created_at_i>={start},created_at_i<{end},points>15"
    url = ("https://hn.algolia.com/api/v1/search_by_date?query=AI&tags=story&hitsPerPage=100&numericFilters="
           + urllib.parse.quote(filt, safe=",>="))
    hits = json.loads(fetch(url)).get("hits", [])
    out = []
    for h in hits:
        title = (h.get("title") or "").strip()
        if not title or not AI_RE.search(title):
            continue
        out.append({
            "source": "HackerNews",
            "title": title,
            "url": h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID', '')}",
            "meta": f"{h.get('points', 0)}分/{h.get('num_comments', 0)}评论",
            "summary": "",
            "score_raw": h.get("points", 0),
            "comments": h.get("num_comments", 0),
        })
    return out


def tc_category_id():
    try:
        data = json.loads(fetch("https://techcrunch.com/wp-json/wp/v2/categories?slug=artificial-intelligence"))
        return data[0]["id"] if data else None
    except Exception as e:  # noqa: BLE001
        print(f"  [warn] TechCrunch category: {e}")
        return None


def fetch_techcrunch(date, cat_id=None):
    params = {
        "after": date.isoformat() + "T00:00:00",
        "before": date.isoformat() + "T23:59:59",
        "per_page": 30,
        "_fields": "date,link,title,excerpt",
    }
    if cat_id:
        params["categories"] = cat_id
    url = "https://techcrunch.com/wp-json/wp/v2/posts?" + urllib.parse.urlencode(params)
    posts = json.loads(fetch(url))
    out = []
    for p in posts:
        title = re.sub(r"\s+", " ", html.unescape(strip_html(p.get("title", {}).get("rendered", ""), 200))).strip()
        link = p.get("link", "")
        excerpt = re.sub(r"\s+", " ", html.unescape(strip_html(p.get("excerpt", {}).get("rendered", ""), 500))).strip()
        if not title or not link:
            continue
        if not cat_id and not AI_RE.search(title + " " + excerpt):
            continue
        out.append({
            "source": "TechCrunch",
            "title": title,
            "url": link,
            "meta": (p.get("date", "") or "")[:10],
            "summary": excerpt,
        })
    return out


def fetch_arxiv(date):
    q = f"cat:cs.AI AND submittedDate:[{date:%Y%m%d}0000 TO {date:%Y%m%d}2359]"
    url = "http://export.arxiv.org/api/query?" + urllib.parse.urlencode({
        "search_query": q,
        "start": 0,
        "max_results": 10,
        "sortBy": "submittedDate",
        "sortOrder": "ascending",
    })
    raw = fetch(url, timeout=20).decode("utf-8", "ignore")
    entries = re.findall(r"<entry>(.*?)</entry>", raw, re.S)
    out = []
    for e in entries:
        tm = re.search(r"<title>(.*?)</title>", e, re.S)
        sm = re.search(r"<summary>(.*?)</summary>", e, re.S)
        im = re.search(r"<id>(.*?)</id>", e, re.S)
        if not tm or not im:
            continue
        title = re.sub(r"\s+", " ", html.unescape(strip_html(tm.group(1), 200))).strip()
        summary = re.sub(r"\s+", " ", html.unescape(strip_html(sm.group(1), 500))).strip() if sm else ""
        if not title:
            continue
        out.append({
            "source": "arXiv",
            "title": title,
            "url": im.group(1).strip(),
            "meta": "最新论文",
            "summary": summary,
        })
    return out


def load_seen(archive):
    seen = set()
    for items in (archive.get("reports") or {}).values():
        for it in items:
            u = (it.get("url") or "").split("?")[0].rstrip("/")
            if u:
                seen.add(u)
            t = norm_title(it.get("title_zh") or it.get("title"))
            if t:
                seen.add(t)
            t = norm_title(it.get("title_en"))
            if t:
                seen.add(t)
    return seen


def is_seen(it, seen):
    u = (it.get("url") or "").split("?")[0].rstrip("/")
    if u and u in seen:
        return True
    t = norm_title(it.get("title"))
    return bool(t and t in seen)


def add_seen(it, seen):
    u = (it.get("url") or "").split("?")[0].rstrip("/")
    if u:
        seen.add(u)
    t = norm_title(it.get("title"))
    if t:
        seen.add(t)


def save_json(path, data):
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--from", dest="start", required=True, help="YYYY-MM-DD")
    parser.add_argument("--to", dest="end", required=True, help="YYYY-MM-DD")
    parser.add_argument("--per-day", type=int, default=15, help="每天最多保留条数")
    parser.add_argument("--no-merge", action="store_true", help="只写 data/backfill/，不改 archive")
    args = parser.parse_args()

    start = datetime.date.fromisoformat(args.start)
    end = datetime.date.fromisoformat(args.end)
    if end < start:
        raise SystemExit("--to 不能早于 --from")

    BACKFILL_DIR.mkdir(parents=True, exist_ok=True)
    archive = {"reports": {}}
    if ARCHIVE_JSON.exists():
        with open(ARCHIVE_JSON, encoding="utf-8") as f:
            archive = json.load(f)
    seen = load_seen(archive)
    cat_id = tc_category_id()
    print(f"[info] TechCrunch category id: {cat_id}")

    day = start
    total = 0
    while day <= end:
        ds = day.isoformat()
        items = []
        for name, fn in (
            ("HackerNews", lambda: fetch_hn(day)),
            ("TechCrunch", lambda: fetch_techcrunch(day, cat_id)),
            ("arXiv", lambda: fetch_arxiv(day)),
        ):
            try:
                got = fn()
                print(f"  {ds} {name}: {len(got)}")
                items.extend(got)
            except Exception as e:  # noqa: BLE001
                print(f"  {ds} {name} 失败/跳过: {e}")
        items = dedupe(items)
        items = score_items(items)
        kept = []
        for it in items:
            if is_seen(it, seen):
                continue
            kept.append(it)
            add_seen(it, seen)
            if len(kept) >= args.per_day:
                break
        save_json(BACKFILL_DIR / f"{ds}.json", {"date": ds, "items": kept})
        if not args.no_merge:
            merge_items(archive, ds, normalize(kept))
        total += len(kept)
        print(f"[day] {ds}: kept {len(kept)}")
        day += datetime.timedelta(days=1)

    if not args.no_merge:
        save_json(ARCHIVE_JSON, archive)
    print(f"[done] {start} ~ {end}: {total} items; archive dates {len(archive.get('reports') or {})}")


if __name__ == "__main__":
    main()
