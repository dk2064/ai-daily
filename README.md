# AI 热点日报 — 源码与部署文档

一个全自动的 AI 新闻聚合系统：每天定时抓取多个权威 AI 资讯源 → 跨源去重 + 跨日去重 → 自动分类评分 → 中文标题与深度精读 → 生成响应式静态网站（浅色报纸编辑风）→ 部署发布。数据截止 2026-12-14 已累计 **66 天、1902 条**新闻；2026-12-13 起详情改为 800–1200 字中文精读，更早日期保留短摘要。

**在线访问：[https://ai.wearyblog.top/](https://ai.wearyblog.top/)**

> 本仓库为公开仓库：只保留标题、中文摘要/精读和原文链接，不保留原文全文缓存；
> 部署密钥和 API key 只放在 GitHub Actions Secrets，不进入仓库。
> 原文版权归原作者/媒体所有，引用请遵循来源条款。

---

## 一、目录结构

```
ai_daily_package/
├── README.md                ← 本文档
├── src/
│   ├── daily_report.py      ← 抓取/去重/分类/评分/RSS
│   ├── enrich.py            ← 中文标题 + 800–1200 字精读（书生·端砚）
│   ├── render_page.py       ← 静态网站渲染器
│   ├── catchup.py           ← 自动检查最近 7 天缺口并回补
│   ├── backfill.py          ← 按日期回补 HN / TechCrunch / arXiv
│   └── publish.py           ← Vela 旧站脚本（仅作历史备份）
├── data/
│   ├── ai_daily_archive.json  ← 全部历史归档（提交到 git）
│   └── refresh_dates.json     ← 需要强制重写的日期（提交到 git）
├── site/                    ← 构建产物（提交到 git，供 Pages 直接部署）
│   ├── index.html           ← 主页面（单页应用）
│   ├── rss.xml / sitemap.xml
│   ├── 404.html / robots.txt / _headers
│   └── d-YYYY-MM-DD.json    ← 每日详情数据（按需懒加载）
├── package.json / package-lock.json ← 固定 Wrangler 版本
└── .github/workflows/daily.yml      ← 每日自动构建与部署
```

> `data/content_cache.json`、`data/ai_daily_latest.json`、`data/ai_daily_latest.md`、
> `data/backfill/` 是运行时中间产物，已加入 `.gitignore`，不再提交。

## 二、运作方式（数据流）

```
[13 个权威数据源]                      ← 官方 API / RSS，无爬虫解析 HTML
  HackerNews (Algolia API)
  TechCrunch AI / ArsTechnica / Wired / MIT Tech Review (RSS)
  Google AI / NVIDIA / OpenAI / DeepMind (官方 Blog RSS)
  arXiv (cs.AI/cs.CL 官方 API)
  量子位 (RSS)
  GitHub Trending (API)
        │
        ▼
daily_report.py
  1. 抓取各源（requests/urllib，单源超时自动跳过）
  2. dedupe()          同日跨源去重（URL + 归一化标题）
  3. cross_day_dedupe() 跨日去重（与最近 3 天归档比对，可识别中英文标题）
  4. score_items()     评分排序（权威度 × 热度）
  5. 自动分类 → model/funding/research/safety/tools/industry
  6. 输出 ai_daily_latest.json（供 AI 写中文解读）+ .md 摘要
        │
        ▼  （中文标题 + 深度解读写入 latest.json 的 title/summary 字段）
render_page.py
  1. 合并 latest.json → ai_daily_archive.json（按日期累积）
  2. 首页只内嵌最近 7 天精简数据（~100KB，秒开）
  3. 更早日期存骨架（日期+条数），点开时 fetch d-{日期}.json 懒加载
  4. 生成 index.html + rss.xml + sitemap.xml + 每日 d-*.json
        │
        ▼
wrangler pages deploy site
  1. 读取 site/ 目录
  2. 上传到 Cloudflare Pages 项目 ai-daily
  3. 由自定义域 ai.wearyblog.top 提供服务
```

### 页面功能
- 月份选择 + 当月日期 chips（不再一次性渲染所有日期）
- 分类筛选（全部/模型/商业/研究/伦理/工具/行业，带条数）
- 全文搜索（标题/来源/解读）
- 今日要点 Top3、TLDR、已读标记（localStorage）
- 单条详情页（hash 路由 `#/日期/N`）、RSS / sitemap、404 页面
- 浅色报纸编辑风（米白纸感底色、衬线标题、无深色模式）
- CSP / nosniff / Referrer-Policy 等安全响应头

## 三、本地运行

### 环境要求
- Python 3.8+，抓取/渲染仅标准库（urllib/json/hashlib），**零第三方 Python 依赖**
- 部署需要 Node.js 20+ 和 `npm ci`（Wrangler 已锁定在 `package-lock.json`）

### 手动运行一次完整流程

```bash
# 1. 抓取今日热点（输出到项目内 data/）
python3 src/daily_report.py

# 2. 自动回补最近 7 天缺口（没有缺口时只做检查）
python3 src/catchup.py --days 7

# 3. 调 LLM 写中文标题 + 800–1200 字精读（需要 LLM_API_KEY）
python3 src/enrich.py

# 4. 渲染网站（读 archive + latest，输出到 site/）
python3 src/render_page.py

# 5. 本地预览
python3 -m http.server 8080 -d site
# 浏览器打开 http://localhost:8080
```

> 中文解读由 `src/enrich.py` 自动调用 LLM 写入（默认接书生·端砚的 OpenAI 兼容端点）。
> 未配置 `LLM_API_KEY` 时会跳过，页面回退到 RSS 原始摘要，不影响构建和部署。

## 四、定时自动化

当前生产环境使用 **GitHub Actions**（见第十节），每天北京时间 08:00 自动执行。
下面两种方式只用于本地/自有服务器。

### 方式 A：crontab（Linux/macOS）

```bash
crontab -e
# 每天 08:00 抓取 + 回补 + 翻译 + 渲染
0 8 * * * cd /path/to/ai_daily && python3 src/daily_report.py >> log.txt 2>&1 && python3 src/catchup.py --days 7 >> log.txt 2>&1 && python3 src/enrich.py >> log.txt 2>&1 && python3 src/render_page.py >> log.txt 2>&1
```

### 方式 B：Windows 任务计划程序
任务计划程序 → 创建基本任务 → 每日 08:00 → 启动程序 `python.exe`，
参数依次执行 `src/daily_report.py`、`src/catchup.py --days 7`、`src/enrich.py`、`src/render_page.py`。

### 数据输出位置
脚本现在默认写项目内的 `data/`（见 `src/config.py`），可用环境变量
`AI_DAILY_DATA_DIR` / `AI_DAILY_SITE_DIR` 覆盖；不再写 `~/.hermes/cron/output/`。

## 五、部署上线

### 方案 1：任意静态托管（推荐，最简单）
`site/` 目录就是完整网站（纯静态，无需服务器端）：

- **GitHub Pages**：把 site/ 推到仓库 gh-pages 分支，Settings→Pages 开启
- **Cloudflare Pages**：上传 site/ 目录即可
- **Netlify / Vercel**：拖拽 site/ 文件夹到部署页面
- **Nginx**：`root /path/to/site;` 即可
- **宝塔面板**：新建站点 → 把 site/ 内容传上去

### 当前生产部署：Cloudflare Pages

项目 `ai-daily` 使用 **Direct Upload**，workflow 里执行：

```bash
./node_modules/.bin/wrangler pages project create ai-daily --production-branch main || true
./node_modules/.bin/wrangler pages deploy site --project-name=ai-daily --branch=main --commit-dirty=true
```

自定义域：`https://ai.wearyblog.top/`。

Vela 的 `src/publish.py` 只保留作旧站历史备份，不再使用；新部署不要配置 Vela。

## 六、数据格式

### ai_daily_latest.json / 归档条目字段
```json
{
  "title":     "中文标题",
  "title_en":  "英文原题（小字斜体显示）",
  "url":       "原文链接",
  "source":    "HackerNews / TechCrunch / arXiv / ...",
  "category":  "model|funding|research|safety|tools|industry",
  "cat_zh":    "模型发布|融资商业|研究论文|安全伦理|工具生态|行业动态",
  "score":     "排序分数（权威度×热度）",
  "meta":      "原始来源附注（如 HN 分数/评论数）",
  "summary":   "800–1200 字中文精读（2026-12-13 起；更早为短摘要）"
}
```

### 归档结构
```json
{"reports": {"2026-12-14": [条目...], "2026-12-13": [...]}}
```

## 七、自定义数据源

在 `daily_report.py` 的 `SOURCES` 列表中增删。每源一个函数，返回
`[{"title":..., "url":..., "source":..., "category":...}]`。
注意：
- 优先官方 API / RSS（权威性要求）
- 抓取失败的源自动跳过，不影响整体
- 新源记得在 `CATEGORY_RULES` 里补分类关键词

## 八、常见问题

| 问题 | 处理 |
|---|---|
| 某天列表空白 | 该日期数据在 d-{日期}.json，确认文件存在且 JSON 合法 |
| 页面显示旧内容 | 页面已带 no-cache 头；仍旧则 URL 加 `?v=任意数字` |
| 单源抓取失败 | 正常，脚本自动跳过；连续失败检查该源 API 是否变更 |
| 发布 403 | 检查 Cloudflare API Token 是否有 Pages Edit 权限 |
| 想改推送时间 | 改 `.github/workflows/daily.yml` 的 cron（UTC） |
| 某天没有日报 | workflow 的 `catchup.py` 会自动回补最近 7 天；也可手动跑 `python src/backfill.py` |
| 原文抓取失败 | 该条会标为 `source_unavailable`，显示中文提示并保留原文链接，不再无限重试 |

## 九、当前站点信息
- 线上地址：https://ai.wearyblog.top/
- Cloudflare Pages 项目：`ai-daily`（Direct Upload）
- 仓库：[https://github.com/dk2064/ai-daily](https://github.com/dk2064/ai-daily)（public）
- 数据累计：66 天 / 1902 条（2026-10-10 ~ 2026-12-14）
- 2026-12-13 起为 800–1200 字中文精读；更早日期保留短摘要
- RSS：https://ai.wearyblog.top/rss.xml

## 十、全自动部署（推荐：GitHub Actions + Cloudflare Pages）

每天北京时间 08:00 自动执行，不需要开电脑：

### 全自动流程

```
GitHub Actions
  1. python src/daily_report.py    抓 13 个源、去重、评分，写 data/ai_daily_latest.json
  2. python src/catchup.py         检查最近 7 天缺口并自动回补；latest 为空但 archive 有今日数据时继续渲染
  3. python src/enrich.py          调书生·端砚的 DeepSeek 写中文标题 + 800–1200 字精读
  4. python src/render_page.py     合并 archive，生成 site/（含 RSS/sitemap）
  5. git commit data/ site/        先提交并 push（失败重试/rebase）
  6. wrangler pages deploy site    发布到 Cloudflare Pages 项目 ai-daily
```

workflow 使用 `persist-credentials: false`，GitHub token 只在提交步骤注入；
Cloudflare token 只在部署步骤注入；actions 固定到 commit SHA；Wrangler 版本由
`package-lock.json` 锁定，并使用 `npm ci --ignore-scripts`。

### 需要的仓库 Secrets / Variables

在 GitHub 仓库 **Settings → Secrets and variables → Actions**：

| 名称 | 类型 | 说明 |
|---|---|---|
| `LLM_API_KEY` | Secret | 书生·端砚 API Key（`sk-...`） |
| `CLOUDFLARE_API_TOKEN` | Secret | Cloudflare API Token，权限：Account → Cloudflare Pages → Edit |
| `CLOUDFLARE_ACCOUNT_ID` | Secret | Cloudflare 账户 ID |
| `LLM_BASE_URL` | Variable | 可选；默认 `https://discovery-api.intern-ai.org.cn/v1` |
| `LLM_MODEL` | Variable | 可选；默认 `deepseek-v4.1-flash-1017`（书生模型 ID），填 `auto` 则从 `/models` 自动挑选 |

### 首次配置

1. 新建 GitHub 仓库（public 或 private 均可；本仓库为 public），推送本项目
2. 在 Actions 里手动运行一次 **AI Daily**（`workflow_dispatch`）
3. workflow 会尝试创建 Cloudflare Pages 项目 `ai-daily`；若你的 token 没有创建权限，
   先在 Cloudflare Dashboard 建一个 **Direct Upload** 项目 `ai-daily`
4. 首次部署成功后，Pages → `ai-daily` → 自定义域 → 添加 `ai.wearyblog.top`
5. 到 Cloudflare DNS 确认 `ai` 的 CNAME 指向 `ai-daily.pages.dev`，橙色云朵代理

### 本地测试

```bash
# 只抓取，不覆盖正式 data/
AI_DAILY_DATA_DIR=./.tmp-test/data python src/daily_report.py

# 先看 prompt，不消耗额度
LLM_API_KEY=sk-xxx python src/enrich.py --dry-run
# 只处理前 3 条
LLM_API_KEY=sk-xxx python src/enrich.py --limit 3
# 查看账号可用模型（用于填 LLM_MODEL）
LLM_API_KEY=sk-xxx python src/enrich.py --list-models

# 重新渲染
python src/render_page.py
```

### 注意

- GitHub 的 cron 是 UTC，`0 0 * * *` = 北京时间 08:00；偶尔会延迟几分钟到半小时
- 单个数据源失败会自动跳过，不会阻断整体；连续失败的源需要替换
- 原文抓取失败时会写入中文提示并标记 `source_unavailable`，保留原文链接，不会无限重试
- 最近 7 天缺口由 `src/catchup.py` 自动回补；手动补更早日期用 `src/backfill.py`
- 数据文件 `content_cache/latest/backfill` 不再提交，仓库只保留 archive 和 refresh_dates
