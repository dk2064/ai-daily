#!/usr/bin/env python3
"""生成 AI 日报站点 v4：浅色编辑风简约设计（报纸质感，去 AI 味）
保留：日期切换 / 分类筛选 / 搜索 / 今日要点 / 已读标记 / 详情页 / RSS
路由： #/2026-10-10（目录）  #/2026-10-10/3（详情）
"""
import json, os, datetime
from config import DATA_DIR, SITE_DIR as SITE_OUT, LATEST_JSON, ARCHIVE_JSON

OUT_DIR = str(DATA_DIR)
ARCHIVE = str(ARCHIVE_JSON)
SITE_DIR = str(SITE_OUT)

def load_archive():
    if os.path.exists(ARCHIVE):
        with open(ARCHIVE, encoding="utf-8") as f:
            return json.load(f)
    return {"reports": {}}

def normalize(items):
    out = []
    for it in items:
        # 双语字段：title_zh/summary_zh 是中文，title_en/summary_en 是原文。
        # 旧归档只有 title（中文）+ title_en（英文），没有 summary_en，英文视图会回退中文。
        title_zh = it.get("title_zh") or it.get("title", "")
        title_en = it.get("title_en") or (it.get("title", "") if it.get("title_zh") else "")
        summary_zh = it.get("summary_zh") or it.get("summary", "")
        summary_en = it.get("summary_en") or (it.get("summary", "") if it.get("summary_zh") else "")
        out.append({
            "source": it.get("source", ""),
            "title": title_zh,
            "title_zh": title_zh,
            "title_en": title_en,
            "url": it.get("url", ""),
            "meta": it.get("meta", ""),
            "summary": summary_zh,
            "summary_zh": summary_zh,
            "summary_en": summary_en,
            "category": it.get("category", "industry"),
            "cat_zh": it.get("cat_zh", "行业动态"),
            "score": it.get("score", 0.5),
        })
    return out

def site_item(it):
    """站点只发送展示所需字段，去掉重复的中英文字段。"""
    return {
        "source": it.get("source", ""),
        "title": it.get("title_zh") or it.get("title", ""),
        "url": it.get("url", ""),
        "meta": it.get("meta", ""),
        "summary": it.get("summary_zh") or it.get("summary", ""),
        "category": it.get("category", "industry"),
        "cat_zh": it.get("cat_zh", "行业动态"),
        "score": it.get("score", 0.5),
    }

def slim_headlines(items):
    """首页内联载荷只保留头条级字段（PRD V1.47）：解读正文/预览按需 fetch d-*.json 补齐，
    内联体积从 ~88KB 降到 ~20KB，首屏 HTML 传输显著减小。"""
    return [{"source": it.get("source", ""),
             "title": it.get("title_zh") or it.get("title", ""),
             "url": it.get("url", ""),
             "category": it.get("category", "industry"),
             "cat_zh": it.get("cat_zh", "行业动态"),
             "score": it.get("score", 0.5)} for it in items]

def slim(items, limit=110):
    out = []
    for it in items:
        s = (it.get("summary_zh") or it.get("summary") or "")
        s = s[:limit] + ("…" if len(s) > limit else "")
        out.append({"source": it.get("source",""), "title": it.get("title_zh") or it.get("title",""),
                    "url": it.get("url",""), "meta": it.get("meta",""),
                    "preview": s,
                    "category": it.get("category","industry"), "cat_zh": it.get("cat_zh",""),
                    "score": it.get("score",0.5)})
    return out

def write_detail_files(reports, site_dir):
    for dt, items in reports.items():
        data = json.dumps([site_item(it) for it in items], ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        with open(os.path.join(site_dir, f"d-{dt}.json"), "w", encoding="utf-8") as f:
            f.write(data)


def write_sitemap(site_dir, today):
    xml = f'''<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>https://ai.wearyblog.top/</loc><lastmod>{today}</lastmod><changefreq>daily</changefreq><priority>1.0</priority></url>
</urlset>
'''
    with open(os.path.join(site_dir, "sitemap.xml"), "w", encoding="utf-8") as f:
        f.write(xml)

def render(archive, today):
    dates = sorted(archive["reports"].keys(), reverse=True)
    # 首页只内嵌最近 7 天精简列表；更早日期仅存骨架，按需 fetch
    from datetime import timedelta
    recent = (datetime.date.fromisoformat(dates[0]) - timedelta(days=6)).isoformat() if dates else today
    slim_reports = {dt: slim_headlines(items) for dt, items in archive["reports"].items() if dt >= recent}
    skeleton = {dt: len(items) for dt, items in archive["reports"].items() if dt < recent}
    data_js = json.dumps({"recent": slim_reports, "older": skeleton}, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    first = dates[0] if dates else today
    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#faf8f4">
<meta name="description" content="AI 每日简报：每天聚合 AI 热点，提供中文深度解读与原文链接。">
<meta name="robots" content="index,follow">
<link rel="canonical" href="https://ai.wearyblog.top/">
<meta property="og:type" content="website">
<meta property="og:title" content="AI 每日简报">
<meta property="og:description" content="每天聚合 AI 热点，提供中文深度解读与原文链接。">
<meta property="og:url" content="https://ai.wearyblog.top/">
<meta property="og:site_name" content="AI 每日简报">
<meta name="twitter:card" content="summary">
<title>AI 每日简报</title>
<style>
:root {{
  --bg:#faf8f4; --card:#fffdf9; --ink:#26241f; --sub:#6b665b; --line:#e8e3d9;
  --accent:#8a6d3b; --red:#9c3b2e;
  --accent-soft:rgba(138,109,59,.10); --red-soft:rgba(156,59,46,.08);
  --ease:cubic-bezier(.22,.61,.36,1);
}}
*{{box-sizing:border-box;margin:0;padding:0}}
html{{color-scheme:light;scrollbar-color:var(--line) var(--bg)}}
body{{background-color:var(--bg);background-image:radial-gradient(rgba(38,36,31,.032) .5px,transparent .5px);background-size:5px 5px;color:var(--ink);font-family:Georgia,"Songti SC","Noto Serif SC",serif;line-height:1.75;-webkit-text-size-adjust:100%;accent-color:var(--accent)}}
::selection{{background:rgba(138,109,59,.18);color:var(--ink)}}
:focus-visible{{outline:2px solid var(--accent);outline-offset:3px}}
a,button,select,input{{-webkit-tap-highlight-color:transparent}}
header{{background:var(--bg);border-bottom:3px double var(--ink);padding:1.6rem 1rem .9rem}}
.hwrap{{max-width:680px;margin:0 auto;text-align:center}}
.kicker{{font-size:.7rem;letter-spacing:.35em;color:var(--sub);text-transform:uppercase}}
h1.brand{{font-size:1.7rem;font-weight:700;letter-spacing:.12em;margin:.2rem 0 .1rem;line-height:1.2}}
.datebar{{display:flex;align-items:center;justify-content:center;gap:.8rem;margin-top:.5rem;font-size:.8rem;color:var(--sub)}}
.datebar .rule{{flex:1;max-width:90px;border-top:1px solid var(--line)}}
.byline{{display:flex;align-items:center;justify-content:center;flex-wrap:wrap;gap:.3rem;margin-top:.28rem;font-size:.72rem;color:var(--sub);font-family:-apple-system,"PingFang SC",sans-serif}}
.byline .role{{letter-spacing:.08em}}
.byline .who{{color:var(--ink);font-family:var(--serif);font-weight:700;letter-spacing:.02em}}
.byline .sep{{color:#c9c2b5}}
.byline a{{color:var(--accent);text-decoration:none;border-bottom:1px solid transparent;transition:color .18s var(--ease),border-color .18s var(--ease)}}
.byline a:hover{{color:var(--ink);border-bottom-color:var(--accent)}}
.tools{{max-width:680px;margin:.9rem auto 0;padding:0 1rem}}
.search{{position:relative}}
.search input{{width:100%;padding:.42rem .7rem .42rem 1.9rem;border:1px solid var(--line);border-radius:2px;background:var(--card);color:var(--ink);font-size:.85rem;font-family:inherit;outline:none;transition:border-color .18s var(--ease),box-shadow .18s var(--ease),background-color .18s var(--ease)}}
.search input:focus{{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft);background:#fffefb}}
.search input::placeholder{{color:#a39b8d}}
.search .icon{{position:absolute;left:.65rem;top:50%;transform:translateY(-50%);color:var(--sub);font-size:.8rem;pointer-events:none}}
.cats{{max-width:680px;margin:.5rem auto 0;padding:0 1rem;display:flex;overflow-x:auto;scrollbar-width:none}}
.cats::-webkit-scrollbar{{display:none}}
.cats button{{flex:0 0 auto;border:none;background:none;color:var(--sub);font-size:.82rem;font-family:inherit;padding:.2rem .1rem;margin-right:1.1rem;cursor:pointer;border-bottom:2px solid transparent;white-space:nowrap;transition:color .18s var(--ease),border-color .18s var(--ease)}}
.cats button:hover{{color:var(--ink)}}
.cats button.on{{color:var(--ink);border-bottom-color:var(--red);font-weight:600}}
main{{max-width:680px;margin:0 auto;padding:1.2rem 1rem 3rem}}
.tldr{{border-top:3px solid var(--red);background:var(--card);padding:.85rem 1rem;margin-bottom:1.3rem;font-size:.9rem;box-shadow:0 1px 0 var(--line);animation:fadeIn .3s var(--ease) both}}
.tldr b{{font-size:.72rem;letter-spacing:.2em;color:var(--red);display:block;margin-bottom:.35rem;font-weight:600}}
.tldr p{{color:#4d4a42;margin:.2rem 0}}
.empty{{text-align:center;color:var(--sub);padding:3rem 0;font-size:.9rem}}
article.item{{position:relative;padding:1.15rem 0;border-bottom:1px solid var(--line);transition:background-color .18s var(--ease)}}
article.item:last-child{{border-bottom:none}}
article.item::before{{content:"";position:absolute;left:-.6rem;top:1.15rem;width:2px;height:1.35rem;background:var(--red);transform:scaleY(0);transform-origin:top;transition:transform .2s var(--ease)}}
.head{{display:flex;align-items:baseline;gap:.5rem;flex-wrap:wrap;margin-bottom:.35rem;font-size:.74rem;color:var(--sub);font-family:-apple-system,"PingFang SC",sans-serif}}
.head .sec{{color:var(--red);font-weight:600;letter-spacing:.06em}}
.head .src::before{{content:"·";margin-right:.5rem;color:var(--line)}}
.head .readmark::before{{content:"·";margin-right:.5rem;color:var(--line)}}
.item a.tlink{{text-decoration:none;color:var(--ink);display:block;border-radius:2px}}
.item h2{{font-size:1.1rem;font-weight:700;line-height:1.55;transition:color .18s var(--ease),transform .18s var(--ease)}}
.item .desc{{font-size:.88rem;color:#4d4a42;margin-top:.45rem;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-family:-apple-system,"PingFang SC",sans-serif}}
.item .more{{font-size:.78rem;color:var(--accent);margin-top:.3rem;display:inline-block;font-family:-apple-system,sans-serif;transition:transform .18s var(--ease),color .18s var(--ease)}}
@media (hover:hover){{
  article.item:hover{{background-color:rgba(138,109,59,.028)}}
  article.item:hover::before{{transform:scaleY(1)}}
  .item:hover h2{{color:var(--accent);transform:translateX(2px)}}
  .item:hover .more{{transform:translateX(3px);color:#6f5529}}
}}
.detail{{padding:.6rem 0;animation:detailIn .26s var(--ease) both}}
.detail .head{{font-size:.78rem}}
.detail h2{{font-size:1.4rem;line-height:1.6;margin:.55rem 0 .25rem}}
.detail .body{{font-size:.98rem;margin:1.2rem 0 1.5rem;white-space:pre-wrap;font-family:-apple-system,"PingFang SC",sans-serif;text-wrap:pretty}}
.detail .acts{{border-top:1px solid var(--line);padding-top:1rem;display:flex;gap:1.2rem;flex-wrap:wrap}}
.detail .acts a{{font-size:.88rem;color:var(--accent);text-decoration:none;font-family:-apple-system,sans-serif;transition:color .18s var(--ease),transform .18s var(--ease)}}
.detail .acts a:hover{{color:#6f5529;text-decoration:underline;text-underline-offset:3px}}
footer{{max-width:680px;margin:0 auto;padding:1.2rem 1rem 2.5rem;border-top:3px double var(--ink);text-align:center;color:var(--sub);font-size:.74rem;line-height:2}}
footer a{{color:var(--accent);transition:color .18s var(--ease)}}
footer a:hover{{color:#6f5529}}
@media (min-width:640px){{
  h1.brand{{font-size:2rem}}
  .item h2{{font-size:1.36rem}}
  .detail h2{{font-size:1.65rem}}
}}
/* ===== v27: 字体、桌面双栏、月份日历 ===== */
:root{{
  --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans SC", sans-serif;
  --serif: Georgia, "Times New Roman", "Songti SC", "STSong", "SimSun", "Noto Serif SC", serif;
}}
html,body{{max-width:100%;overflow-x:hidden}}
body{{font-family:var(--sans);font-size:16px;line-height:1.8;text-rendering:optimizeLegibility;-webkit-font-smoothing:antialiased;-moz-osx-font-smoothing:grayscale}}
h1.brand,.item h2,.detail h2{{font-family:var(--serif)}}
main,.toolbar,.item,.head,.cats{{max-width:100%;min-width:0}}
.item h2,.item .desc,.detail .body{{overflow-wrap:anywhere}}
.cats{{flex-wrap:wrap;overflow:visible}}
.cats button{{margin-right:.9rem;margin-bottom:.15rem}}
.monthbar{{display:flex;align-items:center;justify-content:center;gap:.5rem;margin:.55rem 0 .15rem;font-size:.8rem;color:var(--sub)}}
.monthbar select{{font:inherit;color:var(--ink);background:var(--card);border:1px solid var(--line);border-radius:3px;padding:.22rem .55rem;outline:none;cursor:pointer;transition:border-color .18s var(--ease),box-shadow .18s var(--ease)}}
.monthbar select:hover{{border-color:var(--accent)}}
.monthbar select:focus{{border-color:var(--accent);box-shadow:0 0 0 3px var(--accent-soft)}}
.daychips{{display:flex;flex-wrap:wrap;justify-content:center;gap:.35rem;max-width:680px;margin:.55rem auto 0;padding:0 .2rem}}
.daychips a{{font-size:.78rem;line-height:1;color:var(--sub);text-decoration:none;padding:.4rem .55rem;border:1px solid var(--line);border-radius:999px;background:var(--card);white-space:nowrap;transition:color .18s var(--ease),border-color .18s var(--ease),background-color .18s var(--ease),transform .18s var(--ease),box-shadow .18s var(--ease)}}
.daychips a:hover{{color:var(--ink);border-color:var(--accent);transform:translateY(-1px);box-shadow:0 2px 6px rgba(38,36,31,.06)}}
.daychips a:active{{transform:translateY(0)}}
.daychips a.active{{color:#fff;background:var(--ink);border-color:var(--ink);font-weight:600;box-shadow:0 2px 8px rgba(38,36,31,.14)}}
.calnote{{max-width:680px;margin:.3rem auto 0;min-height:1em;font-size:.7rem;color:var(--sub);text-align:center}}
.toolbar{{max-width:680px;margin:.9rem auto 0;padding:0 1rem}}
.toolbar .tools,.toolbar .cats{{max-width:none;margin:0;padding:0}}
.toolbar .cats{{margin-top:.5rem}}
.head{{font-size:.78rem}}
.item .desc{{font-size:.95rem;line-height:1.75}}
.item h2{{font-size:1.3rem}}
.detail .body{{font-size:1.02rem;line-height:1.9}}
article.item{{content-visibility:auto;contain-intrinsic-size:auto 170px}}
@media (min-width:900px){{
  .hwrap,.toolbar,main,footer{{max-width:1080px}}
  .hwrap{{padding-left:1.5rem;padding-right:1.5rem}}
  .toolbar{{display:flex;align-items:center;gap:1.5rem;padding:0 1.5rem;margin-top:1.1rem}}
  .toolbar .tools{{flex:0 1 420px}}
  .toolbar .cats{{flex:1;margin:0;flex-wrap:wrap;overflow:visible}}
  main{{max-width:1080px;padding:1.6rem 1.5rem 3.5rem}}
  .items{{column-count:2;column-gap:2.6rem}}
  .items article.item{{break-inside:avoid;padding:1.25rem 0}}
  .detail{{max-width:760px;margin:0 auto}}
  .item h2{{font-size:1.42rem}}
  .detail .body{{font-size:1.05rem}}
}}
@media (min-width:1400px){{
  .hwrap,.toolbar,main,footer{{max-width:1240px}}
  .items{{column-gap:3rem}}
}}
.items.anim .item{{animation:itemIn .32s var(--ease) both;animation-delay:calc(var(--i,0) * 16ms)}}
.hwrap{{animation:fadeIn .4s var(--ease) both}}
@keyframes itemIn{{from{{opacity:0;transform:translateY(5px)}}to{{opacity:1;transform:none}}}}
@keyframes fadeIn{{from{{opacity:0}}to{{opacity:1}}}}
@keyframes detailIn{{from{{opacity:0;transform:translateY(6px)}}to{{opacity:1;transform:none}}}}
@supports (text-wrap:balance){{
  h1.brand,.item h2,.detail h2{{text-wrap:balance}}
}}
@supports (text-wrap:pretty){{
  .item .desc,.detail .body,.tldr p{{text-wrap:pretty}}
}}
@media (prefers-reduced-motion:reduce){{
  *,*::before,*::after{{animation-duration:.001ms!important;animation-iteration-count:1!important;transition-duration:.001ms!important;scroll-behavior:auto!important}}
}}
/* 粗指针设备：日期 chips / 分类按钮 / 报头链接补 44px 触控热区（PRD V1.47） */
@media (pointer:coarse){{
  .daychips a{{min-height:44px;display:inline-flex;align-items:center;padding:.4rem .8rem}}
  .cats button{{min-height:44px;display:inline-flex;align-items:center}}
  .byline a{{min-height:44px;display:inline-flex;align-items:center}}
}}
.topback{{display:inline-block;margin:.1rem 0 .5rem;font-size:.8rem;color:var(--accent);text-decoration:none;font-family:-apple-system,sans-serif}}
.topback:hover{{text-decoration:underline;text-underline-offset:3px}}
</style>
</head>
<body>
<header>
  <div class="hwrap">
    <div class="kicker">Daily AI Briefing</div>
    <h1 class="brand">AI 每日简报</h1>
    <div class="datebar"><span class="rule"></span><span id="dateLabel">{first}</span><span class="rule"></span></div>
    <div class="byline" aria-label="作者与站点链接">
      <span class="role">编辑</span>
      <span class="who">weary</span>
      <span class="sep">·</span>
      <a href="https://www.wearyblog.top/" target="_blank" rel="noopener noreferrer">博客</a>
      <span class="sep">·</span>
      <a href="https://blog.csdn.net/2301_82332839?type=blog" target="_blank" rel="noopener noreferrer">CSDN</a>
      <span class="sep">·</span>
      <a href="https://github.com/dk2064/ai-daily" target="_blank" rel="noopener noreferrer" title="源码仓库">源码</a>
    </div>
    <div class="monthbar"><label for="monthSel">月份</label><select id="monthSel" aria-label="选择月份"></select></div>
    <div class="daychips" id="dateNav" aria-label="选择日期"></div>
    <div class="calnote" id="calNote"></div>
  </div>
</header>
<div class="toolbar">
  <div class="tools">
    <div class="search"><span class="icon" aria-hidden="true">⌕</span><input id="q" type="search" placeholder="检索标题、来源、解读…" aria-label="搜索日报" autocomplete="off" spellcheck="false"></div>
  </div>
  <div class="cats" id="cats"></div>
</div>
<main id="content"></main>
<footer>
  每日自动聚合 · HackerNews · TechCrunch · ArsTechnica · Wired · MIT Technology Review<br>
  Google AI · NVIDIA · OpenAI · DeepMind · arXiv · 量子位 · GitHub<br>
  <a href="rss.xml" target="_blank" rel="noopener">RSS 订阅</a> · <span id="arcCount"></span>
</footer>
<script>
const RAW = {data_js};
const REPORTS = RAW.recent;
const OLDER = RAW.older;
const DATES = {json.dumps(dates, separators=(",", ":"))};
const FULL = new Set();
function fetchJSON(url) {{
  // 不再强制 no-cache：d-*.json 由 _headers 下发长缓存（PRD V1.47）
  return fetch(url).then(r => {{
    if (!r.ok) throw new Error("HTTP " + r.status);
    const ct = (r.headers.get("content-type") || "").toLowerCase();
    if (ct && ct.indexOf("application/json") === -1) throw new Error("not json");
    return r.json();
  }});
}}
function ensureDate(d, cb) {{
  // 首页内联的最近 7 天只有头条字段：未补全前也要允许首绘，补全后 cb 再渲染一次
  if (REPORTS[d] && FULL.has(d)) return cb();
  fetchJSON(`d-${{d}}.json`).then(items => {{
    REPORTS[d] = items.map(it => Object.assign({{}}, it, {{
      preview: (it.summary || "").slice(0,110)
    }}));
    FULL.add(d);
    cb();
  }}).catch(() => cb());
}}
const CATS = [["all","全部"],["model","模型"],["funding","商业"],["research","研究"],["safety","伦理"],["tools","工具"],["industry","行业"]];
let curCat = "all", curQ = "";
function titleOf(it) {{
  return it.title || "";
}}
function previewOf(it) {{
  return it.preview || "";
}}
function summaryOf(it) {{
  return it.summary || "";
}}
function catLabel(it) {{
  const m = CATS.find(x => x[0] === it.category);
  return it.cat_zh || (m ? m[1] : "");
}}

function parseHash() {{
  const h = location.hash.replace(/^#\\/?/, "");
  const p = h.split("/");
  if (p[0] && /^\\d{{4}}-\\d{{2}}-\\d{{2}}$/.test(p[0]) && (REPORTS[p[0]] || OLDER[p[0]])) {{
    return {{ date: p[0], idx: p[1] !== undefined && p[1] !== "" ? parseInt(p[1], 10) : null }};
  }}
  return {{ date: DATES[0] || "{first}", idx: null }};
}}
function esc(s){{ return String(s==null?"":s).replace(/[&<>"]/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}}[c])); }}
function safeUrl(u) {{
  try {{
    const x = new URL(String(u||""), location.href);
    return (x.protocol === "http:" || x.protocol === "https:") ? x.href : "";
  }} catch(e) {{ return ""; }}
}}

function readSet() {{ try {{ return new Set(JSON.parse(localStorage.getItem("aidaily_read") || "[]")); }} catch(e) {{ return new Set(); }} }}
function markRead(key) {{ const s = readSet(); s.add(key); try {{ localStorage.setItem("aidaily_read", JSON.stringify([...s].slice(-600))); }} catch(e) {{}} }}
window.markRead = markRead;

function renderCats(items) {{
  const counts = {{}};
  items.forEach(it => counts[it.category] = (counts[it.category]||0)+1);
  document.getElementById("cats").innerHTML = CATS.map(([k,label]) => {{
    const n = k==="all" ? items.length : (counts[k]||0);
    return `<button class="${{curCat===k?"on":""}}" data-cat="${{k}}" aria-pressed="${{curCat===k}}">${{label}} ${{n}}</button>`;
  }}).join("");
  document.querySelectorAll("#cats button").forEach(c => c.onclick = () => {{ curCat = c.dataset.cat; render(); }});
}}

function renderList(d) {{
  try {{
  const all = REPORTS[d] || [];
  let items = all.map((it,i) => Object.assign({{}},it,{{_i:i}}))
    .filter(it => curCat==="all" || it.category===curCat)
    .filter(it => !curQ || ([it.title||"",it.preview||"",it.source||""].join(" ").toLowerCase()).includes(curQ));
  const el = document.getElementById("content");
  if (!items.length) {{ el.innerHTML = '<div class="empty">' + (all.length ? "没有匹配的条目" : "该日期暂无日报数据") + '</div>'; renderCats(all); return; }}
  const read = readSet();
  let html = "";
  if (!curQ && curCat==="all") {{
    const tops = [...all].sort((a,b)=>(b.score||0)-(a.score||0)).slice(0,3);
    if (tops.length) {{
      html += `<div class="tldr"><b>今日要点</b>${{tops.map(t=>`<p>◆ ${{esc(titleOf(t).slice(0,46))}}</p>`).join("")}}</div>`;
    }}
  }}
  // 入场动画只在首次进入该日期挂载时播放；筛选/搜索重渲染不再重播（PRD V1.47）
  const animate = lastAnimDate !== d;
  lastAnimDate = d;
  html += '<div class="items' + (animate ? ' anim' : '') + '">' + items.map((it, idx) => `
    <article class="item" style="--i:${{Math.min(idx,8)}}">
      <a class="tlink" href="#/${{d}}/${{it._i}}" onclick="markRead('${{d}}/${{it._i}}')">
        <div class="head">
          <span class="sec">${{esc(catLabel(it))}}</span>
          <span class="src">${{esc(it.source)}}</span>
          ${{it.meta?`<span>${{esc(it.meta)}}</span>`:""}}
          ${{read.has(d+"/"+it._i)?`<span class="readmark">已读</span>`:""}}
        </div>
        <h2>${{esc(titleOf(it))}}</h2>
        ${{previewOf(it)?`<div class="desc">${{esc(previewOf(it))}}</div>`:""}}
        <span class="more">阅读解读 →</span>
      </a>
    </article>`).join("") + '</div>';
  el.innerHTML = html;
  renderCats(all);
  }} catch (err) {{
    document.getElementById("content").innerHTML = '<div class="empty">渲染出错：' + esc(String(err && err.message || err)) + '</div>';
  }}
}}

const DETAIL_CACHE = {{}};
function renderDetail(d, idx) {{
  const items = REPORTS[d] || [];
  const it = items[idx];
  const el = document.getElementById("content");
  if (!it) {{ el.innerHTML = '<div class="empty">没有找到这条内容</div>'; return; }}
  markRead(d+"/"+idx);
  document.getElementById("cats").innerHTML = "";
  const srcUrl = safeUrl(it.url);
  const shell = (bodyHtml) => `
    <div class="detail">
      <a class="topback" href="#/${{d}}">← 返回目录</a>
      <div class="head"><span class="sec">${{esc(catLabel(it))}}</span><span class="src">${{esc(it.source)}}</span>${{it.meta?`<span>${{esc(it.meta)}}</span>`:""}}<span>第 ${{Number(idx)+1}} / ${{items.length}} 条</span></div>
      <h2>${{esc(titleOf(it))}}</h2>
      ${{bodyHtml}}
      <div class="acts">
        ${{srcUrl?`<a href="${{esc(srcUrl)}}" target="_blank" rel="noopener noreferrer">阅读原文 ↗</a>`:""}}
        <a href="#/${{d}}">← 返回目录</a>
      </div>
    </div>`;
  // 先用 preview 立即渲染，再异步取完整解读
  el.innerHTML = shell(`<div class="body">${{esc(previewOf(it)||"加载中…")}}</div>`);
  const done = (full) => {{
    // 防止用户已切走
    if (!location.hash.includes("/"+idx) && !location.hash.endsWith("/"+d)) return;
    const bodyText = summaryOf(full || {{}}) || previewOf(it) || "暂无解读";
    el.innerHTML = shell(`<div class="body">${{esc(bodyText)}}</div>`);
  }};
  if (DETAIL_CACHE[d]) return done(DETAIL_CACHE[d][idx] || {{}});
  if (FULL.has(d)) return done(REPORTS[d][idx] || {{}});
  fetchJSON(`d-${{d}}.json`).then(full=>{{
    DETAIL_CACHE[d] = full;
    done(full[idx] || {{}});
  }}).catch(()=>{{
    el.innerHTML = shell('<div class="body">完整解读暂时无法加载，已保留预览，请稍后重试。</div>');
  }});
}}

const MONTHS = [...new Set(DATES.map(d => d.slice(0,7)))];
function monthLabel(m) {{
  const p = m.split("-");
  return p[0] + " 年 " + parseInt(p[1],10) + " 月";
}}
function initMonths() {{
  const sel = document.getElementById("monthSel");
  sel.innerHTML = MONTHS.map(m => `<option value="${{m}}">${{monthLabel(m)}}</option>`).join("");
}}
function renderDayChips(active) {{
  const m = active.slice(0,7);
  const sel = document.getElementById("monthSel");
  if (sel.value !== m) sel.value = m;
  const ds = DATES.filter(d => d.startsWith(m)).sort();
  document.getElementById("dateNav").innerHTML = ds.map(d =>
    `<a class="${{d===active?"active":""}}" href="#/${{d}}" title="${{d}}" aria-current="${{d===active ? "page" : "false"}}">${{d.slice(8)}}</a>`).join("");
  const p = m.split("-");
  const mo = parseInt(p[1],10);
  const nums = ds.map(d => parseInt(d.slice(8),10)).sort((a,b)=>a-b);
  let ranges = [];
  for (let d=nums[0]; d<=nums[nums.length-1]; d++) {{
    if (!nums.includes(d)) {{
      if (!ranges.length || ranges[ranges.length-1][1] !== d-1) ranges.push([d,d]);
      else ranges[ranges.length-1][1] = d;
    }}
  }}
  const fmt = n => String(n).padStart(2,"0");
  const label = ranges.map(r => r[0]===r[1] ? fmt(r[0])+" 日" : fmt(r[0])+"–"+fmt(r[1])+" 日").join("、");
  document.getElementById("calNote").textContent = ranges.length ? (mo+" 月 "+label+"暂无日报") : "";
}}
initMonths();
document.getElementById("monthSel").addEventListener("change", e => {{
  const ds = DATES.filter(d => d.startsWith(e.target.value));
  if (!ds.length) return;
  const cur = parseHash().date;
  location.hash = "#/" + (ds.includes(cur) ? cur : ds[0]);
}});
let lastAnimDate = null;
let lastScrollKey = null;
function render() {{
  const h = parseHash();
  // 内联头条先首绘，解读与预览由 ensureDate 补全后再渲染（PRD V1.47）
  if (REPORTS[h.date] && !FULL.has(h.date)) renderNow(h);
  ensureDate(h.date, () => {{
    const cur = parseHash();
    if (cur.date === h.date) renderNow(cur);
  }});
}}
function renderNow(h) {{
  document.title = "AI 每日简报 · " + h.date;
  const wd = ["周日","周一","周二","周三","周四","周五","周六"][new Date(h.date + "T00:00:00").getDay()];
  document.getElementById("dateLabel").textContent = h.date + " · " + wd;
  renderDayChips(h.date);
  if (h.idx === null) renderList(h.date); else renderDetail(h.date, h.idx);
  // 只在日期/条目切换时回顶；同键重渲染（筛选、搜索、头条→全文补全）保持阅读位置
  const key = h.date + '/' + (h.idx === null ? '' : h.idx);
  if (key !== lastScrollKey) {{ window.scrollTo(0, 0); lastScrollKey = key; }}
}}
let qTimer;
document.getElementById("q").addEventListener("input", e => {{
  curQ = e.target.value.trim().toLowerCase();
  clearTimeout(qTimer);
  qTimer = setTimeout(render, 120);
}});
window.addEventListener("hashchange", render);
render();
document.getElementById("arcCount").textContent = "已归档 " + DATES.length + " 天 · v29";
</script>
</body></html>'''

def merge_items(archive, d, new_items):
    """把某天的新条目合并进归档：按 URL 去重，用新数据补全双语字段。"""
    if d not in archive["reports"]:
        archive["reports"][d] = new_items
        return
    existing = archive["reports"][d]

    def item_key(it):
        return (it.get("url") or "").strip() or (it.get("title") or "").strip().lower()

    index = {item_key(it): it for it in existing if item_key(it)}
    for it in new_items:
        k = item_key(it)
        if k and k in index:
            old = index[k]
            for field in ("title", "title_zh", "title_en", "url", "meta",
                          "summary", "summary_zh", "summary_en", "category", "cat_zh", "score"):
                val = it.get(field)
                if val not in (None, "", 0):
                    old[field] = val
        else:
            existing.append(it)
            if k:
                index[k] = it
    archive["reports"][d] = sorted(existing, key=lambda x: x.get("score", 0), reverse=True)


def main():
    archive = load_archive()
    today = datetime.date.today().isoformat()
    latest = str(LATEST_JSON)
    if os.path.exists(latest):
        with open(latest, encoding="utf-8") as f:
            data = json.load(f)
        d = data.get("date", today)
        new_items = normalize(data.get("items", []))
        merge_items(archive, d, new_items)
    with open(ARCHIVE, "w", encoding="utf-8") as f:
        json.dump(archive, f, ensure_ascii=False, indent=1)
    out_path = os.path.join(SITE_DIR, "index.html")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(render(archive, today))
    from daily_report import gen_rss
    gen_rss(archive["reports"], os.path.join(SITE_DIR, "rss.xml"))
    write_detail_files(archive["reports"], SITE_DIR)
    write_sitemap(SITE_DIR, today)
    print("written", out_path, "| dates:", sorted(archive["reports"].keys(), reverse=True))

if __name__ == "__main__":
    main()
