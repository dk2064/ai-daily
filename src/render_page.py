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
        out.append({
            "source": it.get("source", ""),
            "title": it.get("title_zh") or it.get("title", ""),
            "title_en": it.get("title", "") if it.get("title_zh") else "",
            "url": it.get("url", ""),
            "meta": it.get("meta", ""),
            "summary": it.get("summary_zh") or it.get("summary") or "",
            "category": it.get("category", "industry"),
            "cat_zh": it.get("cat_zh", "行业动态"),
            "score": it.get("score", 0.5),
        })
    return out

def slim(items, limit=110):
    out = []
    for it in items:
        s = (it.get("summary") or "")
        s = s[:limit] + ("…" if len(s) > limit else "")
        out.append({"source": it.get("source",""), "title": it.get("title",""),
                    "title_en": it.get("title_en",""), "url": it.get("url",""),
                    "meta": it.get("meta",""), "preview": s,
                    "category": it.get("category","industry"), "cat_zh": it.get("cat_zh",""),
                    "score": it.get("score",0.5)})
    return out

def write_detail_files(reports, site_dir):
    for dt, items in reports.items():
        data = json.dumps(items, ensure_ascii=False).replace("</", "<\\/")
        with open(os.path.join(site_dir, f"d-{dt}.json"), "w", encoding="utf-8") as f:
            f.write(data)

def render(archive, today):
    dates = sorted(archive["reports"].keys(), reverse=True)
    # 首页只内嵌最近 7 天精简列表；更早日期仅存骨架，按需 fetch
    from datetime import timedelta
    recent = (datetime.date.fromisoformat(dates[0]) - timedelta(days=6)).isoformat() if dates else today
    slim_reports = {dt: slim(items) for dt, items in archive["reports"].items() if dt >= recent}
    skeleton = {dt: len(items) for dt, items in archive["reports"].items() if dt < recent}
    data_js = json.dumps({"recent": slim_reports, "older": skeleton}, ensure_ascii=False).replace("</", "<\\/")
    first = dates[0] if dates else today
    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover">
<meta name="theme-color" content="#faf8f4">
<meta http-equiv="Cache-Control" content="no-cache, no-store, must-revalidate">
<meta http-equiv="Pragma" content="no-cache">
<meta http-equiv="Expires" content="0">
<title>AI 每日简报</title>
<style>
:root {{
  --bg:#faf8f4; --card:#fffdf9; --ink:#26241f; --sub:#7a756a; --line:#e8e3d9;
  --accent:#8a6d3b; --red:#9c3b2e;
}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:var(--bg);color:var(--ink);font-family:Georgia,"Songti SC","Noto Serif SC",serif;line-height:1.75;-webkit-text-size-adjust:100%}}
header{{background:var(--bg);border-bottom:3px double var(--ink);padding:1.6rem 1rem .9rem}}
.hwrap{{max-width:680px;margin:0 auto;text-align:center}}
.kicker{{font-size:.7rem;letter-spacing:.35em;color:var(--sub);text-transform:uppercase}}
h1.brand{{font-size:1.7rem;font-weight:700;letter-spacing:.12em;margin:.2rem 0 .1rem}}
.datebar{{display:flex;align-items:center;justify-content:center;gap:.8rem;margin-top:.5rem;font-size:.8rem;color:var(--sub)}}
.datebar .rule{{flex:1;max-width:90px;border-top:1px solid var(--line)}}
nav.dates{{display:flex;gap:.3rem;overflow-x:auto;padding:.55rem .6rem .1rem;scrollbar-width:none;-webkit-overflow-scrolling:touch;position:relative;
  -webkit-mask-image:linear-gradient(90deg,transparent,#000 3%,#000 97%,transparent);mask-image:linear-gradient(90deg,transparent,#000 3%,#000 97%,transparent)}}
nav.dates::-webkit-scrollbar{{display:none}}
nav.dates a{{flex:0 0 auto;color:var(--sub);text-decoration:none;font-size:.82rem;padding:.22rem .7rem;border:1px solid transparent}}
nav.dates a.active{{color:var(--ink);border:1px solid var(--ink);font-weight:600}}
.tools{{max-width:680px;margin:.9rem auto 0;padding:0 1rem}}
.search{{position:relative}}
.search input{{width:100%;padding:.42rem .7rem .42rem 1.9rem;border:1px solid var(--line);border-radius:2px;background:var(--card);color:var(--ink);font-size:.85rem;font-family:inherit;outline:none}}
.search input:focus{{border-color:var(--accent)}}
.search .icon{{position:absolute;left:.65rem;top:50%;transform:translateY(-50%);color:var(--sub);font-size:.8rem}}
.cats{{max-width:680px;margin:.5rem auto 0;padding:0 1rem;display:flex;overflow-x:auto;scrollbar-width:none}}
.cats::-webkit-scrollbar{{display:none}}
.cats button{{flex:0 0 auto;border:none;background:none;color:var(--sub);font-size:.82rem;font-family:inherit;padding:.2rem .1rem;margin-right:1.1rem;cursor:pointer;border-bottom:2px solid transparent;white-space:nowrap}}
.cats button.on{{color:var(--ink);border-bottom-color:var(--red);font-weight:600}}
main{{max-width:680px;margin:0 auto;padding:1.2rem 1rem 3rem}}
.tldr{{border-left:3px solid var(--red);background:var(--card);padding:.85rem 1rem;margin-bottom:1.3rem;font-size:.9rem}}
.tldr b{{font-size:.72rem;letter-spacing:.2em;color:var(--red);display:block;margin-bottom:.35rem;font-weight:600}}
.tldr p{{color:#4d4a42;margin:.2rem 0}}
.empty{{text-align:center;color:var(--sub);padding:3rem 0;font-size:.9rem}}
article.item{{padding:1.15rem 0;border-bottom:1px solid var(--line)}}
article.item:last-child{{border-bottom:none}}
.head{{display:flex;align-items:baseline;gap:.5rem;flex-wrap:wrap;margin-bottom:.35rem;font-size:.74rem;color:var(--sub);font-family:-apple-system,"PingFang SC",sans-serif}}
.head .sec{{color:var(--red);font-weight:600;letter-spacing:.06em}}
.head .src::before{{content:"·";margin-right:.5rem;color:var(--line)}}
.head .readmark::before{{content:"·";margin-right:.5rem;color:var(--line)}}
.item a.tlink{{text-decoration:none;color:var(--ink);display:block}}
.item h2{{font-size:1.1rem;font-weight:700;line-height:1.55;transition:color .12s}}
.item a.tlink:hover h2{{color:var(--accent)}}
.item .en{{font-size:.78rem;color:var(--sub);font-style:italic;margin-top:.15rem;font-family:Georgia,serif}}
.item .desc{{font-size:.88rem;color:#4d4a42;margin-top:.45rem;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-family:-apple-system,"PingFang SC",sans-serif}}
.item .more{{font-size:.78rem;color:var(--accent);margin-top:.3rem;display:inline-block;font-family:-apple-system,sans-serif}}
.detail{{padding:.6rem 0}}
.detail .head{{font-size:.78rem}}
.detail h2{{font-size:1.4rem;line-height:1.6;margin:.55rem 0 .25rem}}
.detail .en{{font-size:.84rem;color:var(--sub);font-style:italic}}
.detail .body{{font-size:.98rem;margin:1.2rem 0 1.5rem;white-space:pre-wrap;font-family:-apple-system,"PingFang SC",sans-serif}}
.detail .acts{{border-top:1px solid var(--line);padding-top:1rem;display:flex;gap:1.2rem;flex-wrap:wrap}}
.detail .acts a{{font-size:.88rem;color:var(--accent);text-decoration:none;font-family:-apple-system,sans-serif}}
.detail .acts a:hover{{text-decoration:underline}}
footer{{max-width:680px;margin:0 auto;padding:1.2rem 1rem 2.5rem;border-top:3px double var(--ink);text-align:center;color:var(--sub);font-size:.74rem;line-height:2}}
footer a{{color:var(--accent)}}
@media (min-width:640px){{
  h1.brand{{font-size:2rem}}
  .item h2{{font-size:1.2rem}}
  .detail h2{{font-size:1.65rem}}
}}
</style>
</head>
<body>
<header>
  <div class="hwrap">
    <div class="kicker">Daily AI Briefing</div>
    <h1 class="brand">AI 每日简报</h1>
    <div class="datebar"><span class="rule"></span><span id="dateLabel">{first}</span><span class="rule"></span></div>
    <nav class="dates" id="dateNav"></nav>
  </div>
</header>
<div class="tools">
  <div class="search"><span class="icon">⌕</span><input id="q" type="search" placeholder="检索标题、来源、解读…"></div>
</div>
<div class="cats" id="cats"></div>
<main id="content"></main>
<footer>
  每日自动聚合 · HackerNews · TechCrunch · ArsTechnica · Wired · MIT Technology Review<br>
  Google AI · NVIDIA · OpenAI · DeepMind · arXiv · 量子位 · GitHub<br>
  <a href="rss.xml" target="_blank">RSS 订阅</a> · <span id="arcCount"></span>
</footer>
<script>
const RAW = {data_js};
const REPORTS = RAW.recent;
const OLDER = RAW.older;
const DATES = {json.dumps(dates)};
function hasDate(d) {{ return !!REPORTS[d]; }}
function ensureDate(d, cb) {{
  if (REPORTS[d]) return cb();
  fetch(`d-${{d}}.json`).then(r=>r.json()).then(items => {{
    REPORTS[d] = items.map(it => (Object.assign({{}}, it, {{preview: (it.summary||"").slice(0,110)}})));
    cb();
  }}).catch(() => cb());
}}
const CATS = [["all","全部"],["model","模型"],["funding","商业"],["research","研究"],["safety","伦理"],["tools","工具"],["industry","行业"]];
let curCat = "all", curQ = "";

function parseHash() {{
  const h = location.hash.replace(/^#\\/?/, "");
  const p = h.split("/");
  if (p[0] && /^\\d{{4}}-\\d{{2}}-\\d{{2}}$/.test(p[0]) && (REPORTS[p[0]] || OLDER[p[0]])) {{
    return {{ date: p[0], idx: p[1] !== undefined && p[1] !== "" ? parseInt(p[1], 10) : null }};
  }}
  return {{ date: DATES[0] || "{first}", idx: null }};
}}
function esc(s){{ return String(s==null?"":s).replace(/[&<>"]/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}}[c])); }}

function readSet() {{ try {{ return new Set(JSON.parse(localStorage.getItem("aidaily_read") || "[]")); }} catch(e) {{ return new Set(); }} }}
function markRead(key) {{ const s = readSet(); s.add(key); try {{ localStorage.setItem("aidaily_read", JSON.stringify([...s].slice(-600))); }} catch(e) {{}} }}
window.markRead = markRead;

function renderCats(items) {{
  const counts = {{}};
  items.forEach(it => counts[it.category] = (counts[it.category]||0)+1);
  document.getElementById("cats").innerHTML = CATS.map(([k,label]) => {{
    const n = k==="all" ? items.length : (counts[k]||0);
    return `<button class="${{curCat===k?"on":""}}" data-cat="${{k}}">${{label}} ${{n}}</button>`;
  }}).join("");
  document.querySelectorAll("#cats button").forEach(c => c.onclick = () => {{ curCat = c.dataset.cat; render(); }});
}}

function renderList(d) {{
  try {{
  const all = REPORTS[d] || [];
  let items = all.map((it,i) => Object.assign({{}},it,{{_i:i}}))
    .filter(it => curCat==="all" || it.category===curCat)
    .filter(it => !curQ || ((it.title+" "+(it.title_en||"")+" "+it.source+" "+(it.summary||"")).toLowerCase()).includes(curQ));
  const el = document.getElementById("content");
  if (!items.length) {{ el.innerHTML = '<div class="empty">没有匹配的条目</div>'; renderCats(all); return; }}
  const read = readSet();
  let html = "";
  if (!curQ && curCat==="all") {{
    const tops = [...all].sort((a,b)=>(b.score||0)-(a.score||0)).slice(0,3);
    if (tops.length) {{
      html += `<div class="tldr"><b>今日要点</b>${{tops.map(t=>`<p>◆ ${{esc(t.title.slice(0,46))}}</p>`).join("")}}</div>`;
    }}
  }}
  html += items.map(it => `
    <article class="item">
      <a class="tlink" href="#/${{d}}/${{it._i}}" onclick="markRead('${{d}}/${{it._i}}')">
        <div class="head">
          <span class="sec">${{esc(it.cat_zh||"")}}</span>
          <span class="src">${{esc(it.source)}}</span>
          ${{it.meta?`<span>${{esc(it.meta)}}</span>`:""}}
          ${{read.has(d+"/"+it._i)?`<span class="readmark">已读</span>`:""}}
        </div>
        <h2>${{esc(it.title)}}</h2>
        ${{it.title_en?`<div class="en">${{esc(it.title_en)}}</div>`:""}}
        ${{it.preview?`<div class="desc">${{esc(it.preview)}}</div>`:""}}
        <span class="more">阅读解读 →</span>
      </a>
    </article>`).join("");
  el.innerHTML = html;
  renderCats(all);
  }} catch (err) {{
    document.getElementById("content").innerHTML = '<div class="empty">渲染出错：' + String(err && err.message || err) + '</div>';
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
  const shell = (bodyHtml) => `
    <div class="detail">
      <div class="head"><span class="sec">${{esc(it.cat_zh||"")}}</span><span class="src">${{esc(it.source)}}</span>${{it.meta?`<span>${{esc(it.meta)}}</span>`:""}}<span>第 ${{Number(idx)+1}} / ${{items.length}} 条</span></div>
      <h2>${{esc(it.title)}}</h2>
      ${{it.title_en?`<div class="en">原文：${{esc(it.title_en)}}</div>`:""}}
      ${{bodyHtml}}
      <div class="acts">
        ${{it.url?`<a href="${{esc(it.url)}}" target="_blank" rel="noopener">阅读原文 ↗</a>`:""}}
        <a href="#/${{d}}">← 返回目录</a>
      </div>
    </div>`;
  // 先用 preview 立即渲染，再异步取完整解读
  el.innerHTML = shell(`<div class="body">${{esc(it.preview||"加载中…")}}</div>`);
  const done = (full) => {{
    // 防止用户已切走
    if (!location.hash.includes("/"+idx) && !location.hash.endsWith("/"+d)) return;
    el.innerHTML = shell(`<div class="body">${{esc(full||it.preview||"暂无解读")}}</div>`);
  }};
  if (DETAIL_CACHE[d]) return done((DETAIL_CACHE[d][idx]||{{}}).summary);
  fetch(`d-${{d}}.json`).then(r=>r.json()).then(full=>{{
    DETAIL_CACHE[d] = full;
    done((full[idx]||{{}}).summary);
  }}).catch(()=>{{ /* 保持 preview */ }});
}}

function render() {{
  const h = parseHash();
  ensureDate(h.date, () => renderNow(h));
}}
function renderNow(h) {{
  document.title = "AI 每日简报 · " + h.date;
  document.getElementById("dateLabel").textContent = h.date;
  const nav = document.getElementById("dateNav");
  nav.innerHTML = DATES.map(x =>
    `<a href="#/${{x}}" class="${{x===h.date?"active":""}}">${{x.slice(5).replace("-"," / ")}}</a>`).join("");
  try {{
    const act = nav.querySelector("a.active");
    if (act && act.scrollIntoView) act.scrollIntoView({{inline:"center", block:"nearest"}});
  }} catch (e) {{}}
  if (h.idx === null) renderList(h.date); else renderDetail(h.date, h.idx);
  window.scrollTo(0, 0);
}}
document.getElementById("q").addEventListener("input", e => {{ curQ = e.target.value.trim().toLowerCase(); render(); }});
window.addEventListener("hashchange", render);
render();
document.getElementById("arcCount").textContent = "已归档 " + DATES.length + " 天 · v26";
</script>
</body></html>'''

def main():
    archive = load_archive()
    today = datetime.date.today().isoformat()
    latest = str(LATEST_JSON)
    if os.path.exists(latest):
        with open(latest, encoding="utf-8") as f:
            data = json.load(f)
        d = data.get("date", today)
        new_items = normalize(data.get("items", []))
        if d not in archive["reports"]:
            archive["reports"][d] = new_items
        else:
            # 同一天二次抓取时不能简单“条数多者胜”：本次抓取已经按 archive 做过
            # 跨日去重，剩下的往往是“增量条目”。正确做法是按 URL 合并：
            # 已有条目用新数据补全中文标题/解读，新条目追加，最后按分数重排。
            existing = archive["reports"][d]

            def item_key(it):
                return (it.get("url") or "").strip() or (it.get("title") or "").strip().lower()

            index = {item_key(it): it for it in existing if item_key(it)}
            for it in new_items:
                k = item_key(it)
                if k and k in index:
                    old = index[k]
                    for field in ("title", "title_en", "url", "meta", "summary", "category", "cat_zh", "score"):
                        val = it.get(field)
                        if val not in (None, "", 0):
                            old[field] = val
                else:
                    existing.append(it)
                    if k:
                        index[k] = it
            archive["reports"][d] = sorted(existing, key=lambda x: x.get("score", 0), reverse=True)
    with open(ARCHIVE, "w", encoding="utf-8") as f:
        json.dump(archive, f, ensure_ascii=False, indent=1)
    out_path = os.path.join(SITE_DIR, "index.html")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(render(archive, today))
    from daily_report import gen_rss
    gen_rss(archive["reports"], os.path.join(SITE_DIR, "rss.xml"))
    write_detail_files(archive["reports"], SITE_DIR)
    print("written", out_path, "| dates:", sorted(archive["reports"].keys(), reverse=True))

if __name__ == "__main__":
    main()
