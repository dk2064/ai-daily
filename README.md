# AI 热点日报 — 源码与部署文档

一个全自动的 AI 新闻聚合系统：每天定时抓取多个权威 AI 资讯源 → 跨源去重 + 跨日去重 → 自动分类评分 → 生成响应式静态网站（浅色报纸编辑风）→ 部署发布。数据截止 2026-12-03 已累计 **55 天、1688 条**新闻（每条含 200-500 字中文深度解读）。

---

## 一、目录结构

```
ai_daily_package/
├── README.md                ← 本文档
├── src/
│   ├── daily_report.py      ← 抓取/去重/分类/评分/RSS（核心，258 行）
│   ├── render_page.py       ← 静态网站渲染器（308 行）
│   └── publish.py           ← Vela 平台部署脚本（91 行）
├── data/
│   ├── ai_daily_archive.json  ← 全部历史归档 {"reports": {日期: [条目]}}
│   └── ai_daily_latest.json   ← 最近一天的数据
└── site/                    ← 已构建好的静态网站（57 个文件，可直接部署）
    ├── index.html           ← 主页面（单页应用，~83KB）
    ├── rss.xml              ← RSS 订阅源
    └── d-YYYY-MM-DD.json    ← 每日详情数据（按需懒加载）
```

## 二、运作方式（数据流）

```
[12 个权威数据源]                      ← 官方 API / RSS，无爬虫解析 HTML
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
  2. 首页只内嵌最近 7 天精简数据（~83KB，秒开）
  3. 更早日期存骨架（日期+条数），点开时 fetch d-{日期}.json 懒加载
  4. 生成 index.html + rss.xml + 55 个 d-*.json
        │
        ▼
publish.py
  1. 读取 site/ 目录，zipfile 打包
  2. 计算SHA256 → POST /v1/websites/{id}/releases → 上传 → 轮询部署
  3. 打印 DEPLOY OK
```

### 页面功能
- 日期导航（55 天，横向滑动，当前日期自动居中）
- 分类筛选（全部/模型/商业/研究/伦理/工具/行业，带条数）
- 全文搜索（标题/来源/解读）
- 今日要点 Top3、TLDR、已读标记（localStorage）
- 单条详情页（hash 路由 `#/日期/N`）、RSS 订阅
- 浅色报纸编辑风（米白纸感底色、衬线标题、无深色模式）
- no-cache 头防止手机缓存旧版

## 三、本地运行

### 环境要求
- Python 3.8+，仅标准库（urllib/json/hashlib/zipfile），**零第三方依赖**
- 可选：ffmpeg 不需要，node 不需要

### 手动运行一次完整流程

```bash
# 1. 抓取今日热点（输出到 ~/.hermes/cron/output/）
python3 src/daily_report.py

# 2.（可选）编辑 data/ai_daily_latest.json，为每条补充中文解读：
#    "title": "中文标题", "summary": "200-500字解读", "title_en": "英文原题"

# 3. 渲染网站（读 archive + latest，输出到 site/）
python3 src/render_page.py

# 4. 本地预览
python3 -m http.server 8080 -d site
# 浏览器打开 http://localhost:8080
```

> 中文解读（summary 字段）如果是空的，页面会只显示标题+摘要链接。深度解读文本
> 由 AI（或人工）在抓取和渲染之间写入。你自己运行时可以用任何 LLM API 批量生成：
> 把 latest.json 的 items 逐条传入 prompt「为这条 AI 新闻写 200-500 字中文深度解读，
> 包含背景/经过/各方观点/为什么重要，不得编造数据」→ 写回 summary 字段。

## 四、定时自动化

### 方式 A：crontab（Linux/macOS）

```bash
crontab -e
# 每天 08:00 抓取+渲染（publish 见第五节）
0 8 * * * cd /path/to/ai_daily && python3 src/daily_report.py >> log.txt 2>&1 && python3 src/render_page.py >> log.txt 2>&1
```

### 方式 B：Windows 任务计划程序
任务计划程序 → 创建基本任务 → 每日 08:00 → 启动程序 `python.exe`，
参数 `src/daily_report.py`，起始位置设为项目目录；再建第二个任务跑 render_page.py。

### 数据输出位置
脚本默认写 `~/.hermes/cron/output/`（见各文件顶部 `OUT_DIR` 常量，可改）。
自己部署时建议改成项目目录下的 `./output/`。

## 五、部署上线

### 方案 1：任意静态托管（推荐，最简单）
`site/` 目录就是完整网站（纯静态，无需服务器端）：

- **GitHub Pages**：把 site/ 推到仓库 gh-pages 分支，Settings→Pages 开启
- **Cloudflare Pages**：上传 site/ 目录即可
- **Netlify / Vercel**：拖拽 site/ 文件夹到部署页面
- **Nginx**：`root /path/to/site;` 即可
- **宝塔面板**：新建站点 → 把 site/ 内容传上去

### 方案 2：Vela 平台（当前使用）
publish.py 会调用 Vela API。需要：
1. 环境变量或 `/etc/vela/website-credential.env` 提供 `VELA_WEBSITE_KEY`
2. `publish.py` 第 7 行 `SITE_ID` 改成你的站点 ID
3. 运行 `python3 src/publish.py`

⚠️ 当前已知问题：Vela 平台的站点通行证（Pass）需要处于激活状态，否则返回
`WEBSITE_PASS_INACTIVE` 403（写权限被拒，读不受影响）。需在 Vela 平台网页端激活。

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
  "summary":   "200-500 字中文深度解读"
}
```

### 归档结构
```json
{"reports": {"2026-12-03": [条目...], "2026-12-02": [...]}}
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
| 发布 403 | Vela Pass 未激活，去平台网页端激活 |
| 想改推送时间 | 改 crontab 时间字段 |

## 九、当前站点信息
- 线上地址：https://ws-e7f53a82d7af748a.lightvela.tech/（分享码模式，永久有效）
- Vela SITE_ID：`ws-e7f53a82d7af748a`
- 数据累计：55 天 / 1688 条（2026-10-10 ~ 2026-12-03）
