#!/usr/bin/env python3
"""用 OpenAI 兼容接口为每日条目生成中文标题 + 中文深度解读。

默认对接书生·端砚（Intern Discovery）的 OpenAI 协议端点：
  https://discovery-api.intern-ai.org.cn/v1

环境变量：
  LLM_API_KEY   必填；未设置时直接跳过，不影响页面构建
  LLM_BASE_URL  可选；默认上面的书生地址
  LLM_MODEL     可选；默认 deepseek-v4.1-flash-1017，填 auto 则从 /models 自动挑选
  AI_DAILY_DATA_DIR 可选；默认项目 data/

用法：
  python src/enrich.py                 # 处理 data/ai_daily_latest.json 里所有条目
  python src/enrich.py --limit 2       # 只处理前 2 条（调试/省额度）
  python src/enrich.py --force         # 已有 summary_zh 也重写
  python src/enrich.py --dry-run       # 只打印第一条 prompt，不发请求
  python src/enrich.py --list-models   # 列出账号可用模型
"""
import argparse
import datetime
import json
import os
import re
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

from config import LATEST_JSON, ARCHIVE_JSON

DEFAULT_BASE = "https://discovery-api.intern-ai.org.cn/v1"
DEFAULT_MODEL = "deepseek-v4.1-flash-1017"
API_KEY = (os.environ.get("LLM_API_KEY") or "").strip()
BASE_URL = (os.environ.get("LLM_BASE_URL") or DEFAULT_BASE).rstrip("/")
MODEL = (os.environ.get("LLM_MODEL") or DEFAULT_MODEL).strip()
CTX = ssl.create_default_context()
# 书生平台生成模型 RPM 50；留余量，全局限速约 40 次/分钟，
# 避免多线程 + 重试同时打满 channel 触发 HTTP 429。
_RATE_LOCK = threading.Lock()
_LAST_CALL = 0.0
MIN_INTERVAL = 1.5


def throttle():
    global _LAST_CALL
    with _RATE_LOCK:
        now = time.time()
        wait = _LAST_CALL + MIN_INTERVAL - now
        if wait > 0:
            time.sleep(wait)
        _LAST_CALL = time.time()

SYSTEM_PROMPT = """你是一名资深 AI 科技编辑，负责把英文/中文 AI 新闻整理成中文日报条目。
要求：
1. 只依据用户提供的标题、来源、附注和原始摘要写作；不得编造数字、人物、时间、引语。
2. 信息不足时用“尚不清楚/未披露”等表述，不要猜。
3. 输出严格 JSON，不要 markdown 代码块，不要额外解释：
{"title_zh": "简洁中文标题，专有名词保留英文，不超过 40 字",
 "summary_zh": "200-400 字中文深度解读：背景、发生了什么、各方观点或影响、为什么重要"}
4. summary_zh 用简体中文，语气客观，不要写成营销文案。"""


def api(path, payload=None, method="GET", timeout=120):
    url = BASE_URL + path
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", "Bearer " + API_KEY)
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    req.add_header("User-Agent", "AI-Daily-Enricher/1.0")
    with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
        return json.loads(r.read().decode("utf-8", "ignore"))


def list_models():
    data = api("/models")
    if isinstance(data, dict):
        arr = data.get("data") or data.get("models") or []
    else:
        arr = data
    out = []
    for m in arr:
        if isinstance(m, str):
            out.append(m)
        elif isinstance(m, dict) and m.get("id"):
            out.append(m["id"])
    return out


def pick_model():
    if MODEL and MODEL.lower() != "auto":
        return MODEL
    try:
        ids = list_models()
    except Exception as e:  # noqa: BLE001 - 任何网络/协议错误都按“拉不到列表”处理
        print(f"[warn] /models 不可用：{e}")
        return None
    if not ids:
        print("[warn] /models 返回空列表")
        return None
    print("[info] 可用模型：" + ", ".join(ids[:40]))
    lower = [(i, i.lower()) for i in ids]
    for pref in ("deepseek-v4.1-flash-1017", "deepseek-chat", "deepseek-v3.2", "deepseek-v3", "deepseek-r1"):
        for raw, low in lower:
            if low == pref:
                return raw
    for raw, low in lower:
        if "deepseek" in low and ("v3" in low or "chat" in low):
            return raw
    for raw, low in lower:
        if "deepseek" in low:
            return raw
    print("[warn] 模型列表里没有 deepseek；请设置 LLM_MODEL")
    return None


def build_prompt(it):
    title = (it.get("title") or "").strip()
    source = (it.get("source") or "").strip()
    url = (it.get("url") or "").strip()
    meta = (it.get("meta") or "").strip()
    raw = (it.get("summary") or "").strip()[:1200]
    return f"""请处理下面这条 AI 新闻：
新闻标题：{title}
来源：{source}
附注：{meta}
原文链接：{url}
原始摘要：{raw}

只输出 JSON，字段为 title_zh 和 summary_zh。"""


def parse_json(text):
    if not text:
        return None
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*", "", t)
    t = re.sub(r"\s*```$", "", t)
    m = re.search(r"\{.*\}", t, re.S)
    if m:
        t = m.group(0)
    try:
        return json.loads(t)
    except Exception:  # noqa: BLE001 - 模型偶尔会输出半截 JSON，尝试兜底抽取
        tm = re.search(r'"title_zh"\s*:\s*"([^"]*)"', t)
        sm = re.search(r'"summary_zh"\s*:\s*"([\s\S]*?)"', t)
        if sm:
            return {"title_zh": tm.group(1) if tm else "", "summary_zh": sm.group(1)}
    return None


def enrich_one(it):
    user = build_prompt(it)
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user},
        ],
        "temperature": 0.4,
        "max_tokens": 1600,
        "stream": False,
    }
    last_err = ""
    for attempt in range(3):
        try:
            throttle()
            resp = api("/chat/completions", payload, "POST")
            choices = resp.get("choices") or []
            content = ""
            if choices:
                msg = choices[0].get("message") or {}
                # 兼容部分兼容层：正文可能在 reasoning_content，或 completion 风格的 text
                content = msg.get("content") or msg.get("reasoning_content") or choices[0].get("text") or ""
                if isinstance(content, list):  # 少数兼容层返回分段 content
                    content = "".join(str(p.get("text", "")) for p in content if isinstance(p, dict))
            obj = parse_json(content)
            if obj:
                title_zh = str(obj.get("title_zh") or "").strip()
                summary_zh = str(obj.get("summary_zh") or obj.get("summary") or "").strip()
                if summary_zh:
                    return {"title_zh": title_zh, "summary_zh": summary_zh}
            last_err = "模型返回内容为空或不是 JSON"
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8", "ignore")[:300]
            except Exception:  # noqa: BLE001
                pass
            last_err = f"HTTP {e.code}: {body}"
        except Exception as e:  # noqa: BLE001
            last_err = str(e)
        if attempt < 2:
            # 429 是平台 channel 限流，普通退避太短，等久一点再试
            time.sleep(10 * (attempt + 1) if "429" in last_err else 2 ** attempt + 1)
    raise RuntimeError(last_err or "unknown error")


def has_zh(s):
    return bool(re.search(r"[\u4e00-\u9fff]", s or ""))


def needs_zh(it):
    # 注意：normalize 会把英文原文也写进 title_zh/summary_zh，
    # 所以不能用“字段存在”判断，必须看里面有没有中文。
    title = it.get("title_zh") or it.get("title") or ""
    summary = it.get("summary_zh") or it.get("summary") or ""
    return not (has_zh(title) and has_zh(summary))


def apply_result(it, res):
    # 保留英文原文，主展示字段切到中文
    if not has_zh(it.get("title", "")) and not it.get("title_en"):
        it["title_en"] = it.get("title", "")
    if not has_zh(it.get("summary", "")) and not it.get("summary_en"):
        it["summary_en"] = it.get("summary", "")
    it["title_zh"] = res.get("title_zh") or it.get("title_zh") or it.get("title", "")
    it["summary_zh"] = res.get("summary_zh") or it.get("summary_zh") or it.get("summary", "")
    it["title"] = it["title_zh"]
    it["summary"] = it["summary_zh"]


def process_targets(targets, label):
    if not targets:
        print(f"[done] {label}: 0 条")
        return 0
    print(f"[info] {label}: {len(targets)} 条待解读")
    done = 0
    with ThreadPoolExecutor(max_workers=3) as ex:
        futs = {ex.submit(enrich_one, it): it for it in targets}
        for fut in as_completed(futs):
            it = futs[fut]
            try:
                res = fut.result()
                apply_result(it, res)
                done += 1
                print(f"[{done}/{len(targets)}] OK {it.get('source', '')} | {it.get('title', '')[:40]}")
            except Exception as e:  # noqa: BLE001
                print(f"[warn] {it.get('source', '')} | {it.get('title', '')[:30]} 失败：{e}")
    return done


def save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def enrich_latest(args):
    path = str(LATEST_JSON)
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    items = data.get("items") or []
    targets = [it for it in items if args.force or needs_zh(it)]
    if args.limit:
        targets = targets[: args.limit]
    if args.dry_run:
        if targets:
            print(build_prompt(targets[0]))
        else:
            print("[dry-run] latest 没有需要处理的条目")
        return 0
    done = process_targets(targets, "latest")
    if targets:
        save_json(path, data)
        print(f"[done] latest enriched {done}/{len(targets)} -> {path}")
    return done


def enrich_archive(args):
    path = str(ARCHIVE_JSON)
    if not os.path.exists(path):
        print("[skip] archive 不存在")
        return 0
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    reports = data.get("reports") or {}
    since = datetime.date.today() - datetime.timedelta(days=30)
    targets = []
    for ds in sorted(reports.keys()):
        try:
            d = datetime.date.fromisoformat(ds)
        except ValueError:
            continue
        if d < since:
            continue
        for it in reports[ds]:
            if needs_zh(it):
                targets.append(it)
    if args.limit:
        targets = targets[: args.limit]
    if not targets:
        print("[done] archive: 0 条")
        return 0
    done = process_targets(targets, "archive")
    if targets:
        save_json(path, data)
        print(f"[done] archive enriched {done}/{len(targets)} -> {path}")
    return done


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="每类最多处理 N 条（调试）")
    parser.add_argument("--force", action="store_true", help="latest 中已有中文也重写")
    parser.add_argument("--dry-run", action="store_true", help="只打印 prompt，不发请求")
    parser.add_argument("--list-models", action="store_true", help="列出可用模型")
    parser.add_argument("--archive", action="store_true", help="只补归档里缺中文的条目")
    parser.add_argument("--no-archive", action="store_true", help="只处理 latest，不补归档")
    args = parser.parse_args()

    if not API_KEY:
        print("[skip] 未设置 LLM_API_KEY，保留原始摘要")
        return 0

    global MODEL
    if args.list_models:
        try:
            for m in list_models():
                print(m)
        except Exception as e:  # noqa: BLE001
            print(f"[error] {e}")
            return 1
        return 0

    MODEL = pick_model() or ""
    if not MODEL:
        print("[skip] 没有可用模型，保留原始摘要")
        return 0
    print(f"[info] base={BASE_URL} model={MODEL}")

    if args.archive:
        enrich_archive(args)
    else:
        enrich_latest(args)
        if not args.no_archive:
            enrich_archive(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
