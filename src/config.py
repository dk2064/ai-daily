"""项目内路径配置。

原来 daily_report.py / render_page.py 把数据目录写死在
~/.hermes/cron/output，而且 render_page.py 会把成品写到 src/site/，
在 GitHub Actions 里会找不到历史归档。这里统一到项目根目录：
  data/  ← ai_daily_latest.json / ai_daily_archive.json
  site/  ← index.html / rss.xml / d-YYYY-MM-DD.json
可用环境变量覆盖（本地测试/CI 隔离时用）：
  AI_DAILY_DATA_DIR
  AI_DAILY_SITE_DIR
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("AI_DAILY_DATA_DIR") or (ROOT / "data")).resolve()
SITE_DIR = Path(os.environ.get("AI_DAILY_SITE_DIR") or (ROOT / "site")).resolve()

DATA_DIR.mkdir(parents=True, exist_ok=True)
SITE_DIR.mkdir(parents=True, exist_ok=True)

LATEST_JSON = DATA_DIR / "ai_daily_latest.json"
ARCHIVE_JSON = DATA_DIR / "ai_daily_archive.json"
