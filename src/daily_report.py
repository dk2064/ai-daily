#!/usr/bin/env python3
"""AI 热点日报 v2：多源聚合（全官方/权威接口）+ 自动分类 + 去重 + 评分排序
数据源（全部实测可用）：
  HN Algolia / TechCrunch AI / ArsTechnica AI / Wired AI / MIT Tech Review AI /
  Google AI Blog / NVIDIA Blog / Simon Willison / OpenAI Blog / DeepMind Blog /
  量子位(中文) / arXiv cs.AI / GitHub Trending(Search API)
输出：ai_daily_latest.json（items 含 category/score 字段）+ ai_daily_latest.md + rss.xml
"""
import json, urllib.request, re, html, os, datetime, ssl, hashlib
from email.utils import format_datetime
from zoneinfo import ZoneInfo
from concurrent.futures import ThreadPoolExecutor, as_completed
from config import DATA_DIR

OUT_DIR = str(DATA_DIR)
CTX = ssl.create_default_context()
UA = {"User-Agent": "Mozilla/5.0 (compatible; AI-Daily-Bot/2.0)"}

def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers=UA)
    return urllib.request.urlopen(req, timeout=timeout, context=CTX).read()

def strip_html(s, n=250):
    s = re.sub(r"<[^>]+>", " ", s or "")
    return html.unescape(re.sub(r"\s+", " ", s)).strip()[:n]

CATEGORIES = {
    "model": ["release", "launch", "model", "gpt", "claude", "gemini", "llama", "qwen",
              "deepseek", "benchmark", "weights", "checkpoint", "open-source model"],
    "funding": ["raise", "funding", "series", "valuation", "billion", "million", "ipo", "acquir"],
    "research": ["paper", "arxiv", "research", "study", "prover", "theorem", "dataset", "training"],
    "safety": ["safety", "ethic", "regulat", "law", "lawsuit", "court", "privacy", "ban",
               "misuse", "policy", "cruel", "surveillance", "slaves", "conscious"],
    "tools": ["tool", "framework", "library", "sdk", "agent", "mcp", "ide", "editor", "plugin",
              "open source", "github", "api", "cli"],
}

def categorize(title, src):
    t = title.lower()
    for cat, kws in CATEGORIES.items():
        if any(k in t for k in kws):
            return cat
    return "industry"

CAT_ZH = {"model": "模型发布", "funding": "融资商业", "research": "研究论文",
          "safety": "安全伦理", "tools": "工具生态", "industry": "行业动态"}

AUTH_WEIGHT = {"HackerNews": 0.75, "TechCrunch": 0.85, "ArsTechnica": 0.8, "Wired": 0.8,
               "MIT Tech Review": 0.95, "Google AI": 0.9, "NVIDIA": 0.85, "Simon Willison": 0.75,
               "OpenAI": 0.95, "DeepMind": 0.95, "量子位": 0.7, "arXiv": 0.85, "GitHub": 0.75}

def hn_ai(n=10):
    url = "https://hn.algolia.com/api/v1/search_by_date?query=AI&tags=story&hitsPerPage=80&numericFilters=points%3E15"
    hits = json.loads(fetch(url))["hits"]
    seen, out = set(), []
    for h in hits:
        t = (h.get("title") or "").strip()
        if not t or len(out) >= n: continue
        if not re.search(r"\b(AI|LLM|GPT|OpenAI|Anthropic|Claude|Gemini|DeepSeek|machine learning|neural)\b", t, re.I): continue
        key = t.lower()[:50]
        if key in seen: continue
        seen.add(key)
        pts = h.get("points", 0)
        out.append({"source": "HackerNews", "title": t,
                    "url": h.get("url") or f"https://news.ycombinator.com/item?id={h['objectID']}",
                    "hn_id": h["objectID"],
                    "meta": f"{pts}分/{h.get('num_comments',0)}评论",
                    "summary": "", "score_raw": pts, "comments": h.get("num_comments", 0)})
    return out

def rss(url, source, n=5, kw=None, use_kw=True):
    try:
        raw = fetch(url).decode("utf-8", "ignore")
    except Exception as e:
        print(f"  [warn] {source}: {e}")
        return []
    items = re.findall(r"<item>(.*?)</item>", raw, re.S) or re.findall(r"<entry>(.*?)</entry>", raw, re.S)
    out = []
    for it in items:
        title = re.search(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", it, re.S)
        link = re.search(r"<link[^>]*href=[\"']([^\"']+)", it) or re.search(r"<link>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</link>", it, re.S)
        desc = re.search(r"<description>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</description>", it, re.S) or \
               re.search(r"<summary[^>]*>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</summary>", it, re.S)
        content = re.search(r"<content:encoded>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</content:encoded>", it, re.S) or \
                  re.search(r"<content[^>]*>(.*?)</content>", it, re.S)
        date = re.search(r"<pubDate>(.*?)</pubDate>", it, re.S) or re.search(r"<updated>(.*?)</updated>", it, re.S)
        t = strip_html(title.group(1) if title else "", 150)
        if not t: continue
        if use_kw and kw and not re.search(kw, t, re.I): continue
        out.append({"source": source, "title": t,
                    "url": strip_html(link.group(1) if link else "", 300),
                    "meta": (date.group(1).strip()[:16] if date else ""),
                    "summary": strip_html(desc.group(1) if desc else "", 220),
                    "content": strip_html(content.group(1) if content else "", 6000)})
        if len(out) >= n: break
    return out

def arxiv(n=5):
    url = "http://export.arxiv.org/api/query?search_query=cat:cs.AI+OR+cat:cs.CL+OR+cat:cs.LG&sortBy=submittedDate&sortOrder=descending&max_results=30"
    raw = fetch(url).decode("utf-8", "ignore")
    entries = re.findall(r"<entry>(.*?)</entry>", raw, re.S)
    out = []
    for e in entries:
        title = strip_html(re.search(r"<title>(.*?)</title>", e, re.S).group(1), 140)
        link = re.search(r"<id>(.*?)</id>", e).group(1)
        summary = strip_html(re.search(r"<summary>(.*?)</summary>", e, re.S).group(1), 220)
        # 粗筛：标题里带 AI 相关词
        if not re.search(r"LLM|language model|transformer|agent|reinforcement|diffusion|multimodal|reasoning|vision", title + summary, re.I):
            continue
        out.append({"source": "arXiv", "title": title, "url": link,
                    "meta": "最新论文", "summary": summary,
                    "content": strip_html(re.search(r"<summary>(.*?)</summary>", e, re.S).group(1), 3000)})
        if len(out) >= n: break
    return out

def github_trending(n=4):
    # GitHub Search API：近 7 天创建且 star 增长高的 AI 相关仓库
    since = (datetime.date.today() - datetime.timedelta(days=7)).isoformat()
    url = f"https://api.github.com/search/repositories?q=created:%3E{since}+topic:ai&sort=stars&order=desc&per_page={n}"
    try:
        data = json.loads(fetch(url))
    except Exception as e:
        print(f"  [warn] github: {e}")
        return []
    out = []
    for r in data.get("items", [])[:n]:
        out.append({"source": "GitHub", "title": f"{r['full_name']}：{(r['description'] or '')[:80]}",
                    "url": r["html_url"], "meta": f"⭐{r['stargazers_count']}",
                    "summary": ""})
    return out

def dedupe(items):
    """跨源去重：标题相似 + URL 相同"""
    seen_urls, seen_titles, out = set(), set(), []
    for it in items:
        u = it.get("url", "").split("?")[0].rstrip("/")
        if u and u in seen_urls: continue
        norm = re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", it["title"].lower())[:40]
        if norm and norm in seen_titles: continue
        if u: seen_urls.add(u)
        if norm: seen_titles.add(norm)
        out.append(it)
    return out

def cross_day_dedupe(items, out_dir=None, lookback_days=3):
    """跨日去重：与最近 N 天归档中的 URL 和归一化标题比对，重复的剔除"""
    import unicodedata
    def norm_zh(t):
        t = unicodedata.normalize("NFKC", t or "")
        return re.sub(r"[^a-z0-9\u4e00-\u9fff]", "", t.lower())[:40]
    seen = set()
    out_dir = out_dir or OUT_DIR
    arch = os.path.join(out_dir, "ai_daily_archive.json")
    if os.path.exists(arch):
        try:
            with open(arch, encoding="utf-8") as f:
                reports = json.load(f).get("reports", {})
            today = datetime.date.today()
            for ds, items_hist in reports.items():
                try:
                    d = datetime.date.fromisoformat(ds)
                except ValueError:
                    continue
                if (today - d).days < 0 or (today - d).days > lookback_days:
                    continue
                for it in items_hist:
                    u = (it.get("url") or "").split("?")[0].rstrip("/")
                    if u: seen.add(u)
                    seen.add(norm_zh(it.get("title_zh") or it.get("title", "")))
                    seen.add(norm_zh(it.get("title_en") or it.get("title", "")))
        except Exception as e:
            print(f"  [warn] cross-day dedupe: {e}")
    kept = []
    for it in items:
        u = (it.get("url") or "").split("?")[0].rstrip("/")
        k = norm_zh(it.get("title_zh") or it["title"])
        if u and u in seen: continue
        if k and k in seen: continue
        if u: seen.add(u)
        if k: seen.add(k)
        kept.append(it)
    dropped = len(items) - len(kept)
    if dropped: print(f"  跨日去重：剔除 {dropped} 条与近 {lookback_days} 天重复的内容")
    return kept

def score_items(items):
    for it in items:
        src = it["source"]
        w = next((v for k, v in AUTH_WEIGHT.items() if src.startswith(k)), 0.6)
        s_raw = it.pop("score_raw", 0) or 0
        comments = it.pop("comments", 0) or 0
        heat = min(s_raw / 300.0, 1.0) * 0.5 + min(comments / 250.0, 1.0) * 0.2 if src == "HackerNews" else 0.35
        it["score"] = round(w * 0.5 + heat * 0.5, 3)
        it["category"] = categorize(it["title"], src)
        it["cat_zh"] = CAT_ZH[it["category"]]
    items.sort(key=lambda x: -x["score"])
    return items

def gen_rss(all_by_date, path):
    """生成 RSS 订阅输出（最近 3 天的条目）"""
    tz = ZoneInfo("Asia/Shanghai")
    now = datetime.datetime.now(tz)
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>',
             '<title>AI 每日简报</title>',
             '<link>https://ai.wearyblog.top/</link>',
             '<description>每日 AI 热点聚合与中文深度解读</description>',
             f'<lastBuildDate>{format_datetime(now)}</lastBuildDate>',
             '<atom:link href="https://ai.wearyblog.top/rss.xml" rel="self" type="application/rss+xml"/>']
    for date in sorted(all_by_date.keys(), reverse=True)[:3]:
        try:
            pub_dt = datetime.datetime.combine(
                datetime.date.fromisoformat(date), datetime.time(8, 0), tzinfo=tz
            )
            pub_date = format_datetime(pub_dt)
        except ValueError:
            pub_date = format_datetime(now)
        for it in all_by_date[date]:
            url = (it.get("url") or "").strip()
            if not url.startswith(("http://", "https://")):
                continue
            title = it.get("title_zh") or it.get("title") or ""
            desc = (it.get("summary_zh") or it.get("summary") or title)[:300]
            link = html.escape(url, quote=True)
            lines.append(f"<item><title>{html.escape(title)}</title>"
                         f"<link>{link}</link>"
                         f"<guid isPermaLink=\"true\">{link}</guid>"
                         f"<description>{html.escape(desc)}</description>"
                         f"<pubDate>{pub_date}</pubDate></item>")
    lines.append("</channel></rss>")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

def main():
    sources = [
        lambda: hn_ai(),
        lambda: rss("https://techcrunch.com/category/artificial-intelligence/feed/", "TechCrunch"),
        lambda: rss("https://arstechnica.com/ai/feed/", "ArsTechnica"),
        lambda: rss("https://www.wired.com/feed/tag/ai/latest/rss", "Wired"),
        lambda: rss("https://www.technologyreview.com/topic/artificial-intelligence/feed", "MIT Tech Review"),
        lambda: rss("https://blog.google/technology/ai/rss/", "Google AI", kw=r"AI|model|Gemini"),
        lambda: rss("https://blogs.nvidia.com/feed/", "NVIDIA", kw=r"AI|model|GPU|training"),
        lambda: rss("https://simonwillison.net/atom/everything/", "Simon Willison", kw=r"AI|LLM|model|GPT|Claude|Gemini"),
        lambda: rss("https://openai.com/blog/rss.xml", "OpenAI"),
        lambda: rss("https://deepmind.google/blog/rss.xml", "DeepMind"),
        lambda: rss("https://www.qbitai.com/feed", "量子位", use_kw=False),
        lambda: arxiv(),
        lambda: github_trending(),
    ]
    items, errors = [], []
    with ThreadPoolExecutor(10) as ex:
        futs = {ex.submit(fn): i for i, fn in enumerate(sources)}
        for fut in as_completed(futs):
            try:
                items.extend(fut.result())
            except Exception as e:
                errors.append(f"source#{futs[fut]}: {e}")
    # 给 enrich 用的原文缓存：RSS 的 content:encoded / arXiv 摘要
    cache = {}
    for it in items:
        u = (it.get("url") or "").strip()
        c = (it.get("content") or "").strip()
        if u and c:
            cache[u] = c
    with open(os.path.join(OUT_DIR, "content_cache.json"), "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False)

    items = dedupe(items)
    items = cross_day_dedupe(items)
    items = score_items(items)
    today = datetime.date.today().isoformat()

    report = [f"🤖 AI 热点日报 — {today}", f"共 {len(items)} 条 · 来源 {len(set(i['source'] for i in items))} 个", ""]
    for i, it in enumerate(items, 1):
        report.append(f"{i}. [{it['cat_zh']}|{it['source']}] {it['title']}")
        if it["summary"]: report.append(f"   {it['summary'][:160]}")
        if it["url"]: report.append(f"   🔗 {it['url']}")
        report.append("")
    if errors: report.append("抓取警告: " + "; ".join(errors))
    txt = "\n".join(report)

    with open(os.path.join(OUT_DIR, f"ai_daily_{today}.md"), "w", encoding="utf-8") as f: f.write(txt)
    with open(os.path.join(OUT_DIR, "ai_daily_latest.md"), "w", encoding="utf-8") as f: f.write(txt)
    with open(os.path.join(OUT_DIR, "ai_daily_latest.json"), "w", encoding="utf-8") as f:
        json.dump({"date": today, "items": items}, f, ensure_ascii=False, indent=1)
    print(txt[:3000])
    print(f"\n== {len(items)} items, errors: {errors or 'none'} ==")

if __name__ == "__main__":
    main()
