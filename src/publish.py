#!/usr/bin/env python3
"""一键：抓取今日AI热点 -> 累积归档 -> 渲染响应式页面 -> 发布到 Vela 站点"""
import json, os, subprocess, sys, time, hashlib, zipfile, urllib.request, ssl
from config import DATA_DIR, SITE_DIR as SITE_OUT

BASE = os.path.dirname(os.path.abspath(__file__))
SITE_ID = "ws-e7f53a82d7af748a"
OUT_DIR = str(DATA_DIR)

def sh(cmd, **kw):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True, **kw)

def get_key():
    key = os.environ.get("VELA_WEBSITE_KEY", "")
    base = os.environ.get("VELA_API_BASE", "")
    if not key:
        env = "/etc/vela/website-credential.env"
        if os.path.exists(env):
            for line in open(env):
                line = line.strip()
                if line.startswith("export "):
                    line = line[7:]
                if "=" in line:
                    k, v = line.split("=", 1)
                    v = v.strip().strip('"').strip("'")
                    if k == "VELA_WEBSITE_KEY": key = v
                    if k == "VELA_API_BASE" and not base: base = v
    return key, (base or "https://api.lightvela.com")

def api(method, path, payload=None, key="", base=""):
    url = base + path
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Authorization", f"Vela-Instance-Key {key}")
    req.add_header("Content-Type", "application/json")
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=30, context=ctx) as r:
        return json.loads(r.read())

def main():
    # 1. 抓取（若 latest.json 当天已存在且含中文，则跳过；--fetch 强制抓取）
    latest_json = os.path.join(OUT_DIR, "ai_daily_latest.json")
    need_fetch = "--fetch" in sys.argv or not os.path.exists(latest_json)
    if need_fetch:
        r = sh(f"python3 {BASE}/daily_report.py")
        if r.returncode != 0:
            print("FETCH FAILED:", r.stderr[-500:]); sys.exit(1)
    # 2. 渲染（自动累积归档）
    r = sh(f"python3 {BASE}/render_page.py")
    print(r.stdout.strip() or r.stderr.strip())
    # 3. 打包
    site_dir = str(SITE_OUT)
    zp = os.path.join(site_dir, "site.zip")
    import glob as _glob
    files = ["index.html", "rss.xml"] + [os.path.basename(p) for p in _glob.glob(os.path.join(site_dir, "d-*.json"))]
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(os.path.join(site_dir, "index.html"), "index.html")
        if os.path.exists(os.path.join(site_dir, "rss.xml")):
            z.write(os.path.join(site_dir, "rss.xml"), "rss.xml")
        for fn in files[2:]:
            z.write(os.path.join(site_dir, fn), fn)
    raw = open(zp, "rb").read()
    h = hashlib.sha256(raw).hexdigest()
    # 4. 发布
    key, base = get_key()
    if not key:
        print("NO CREDENTIAL"); sys.exit(1)
    rel = api("POST", f"/v1/websites/{SITE_ID}/releases",
              {"artifact_hash": h, "artifact_size": len(raw), "file_count": len(files)}, key, base)
    if rel.get("code") != "OK":
        print("RELEASE FAILED:", rel); sys.exit(1)
    d = rel["data"]
    # 5. 上传
    up = urllib.request.Request(d["upload_url"], data=raw, method=d["upload_method"])
    for k, v in d["upload_headers"].items():
        up.add_header(k, v)
    up.add_header("Content-Type", "application/zip")
    with urllib.request.urlopen(up, timeout=60, context=ssl.create_default_context()) as resp:
        assert resp.status == 200, f"upload {resp.status}"
    # 6. 轮询
    for _ in range(40):
        op = api("GET", f"/v1/websites/{SITE_ID}/operations/{d['operation_id']}", None, key, base)
        st = op["data"]["status"]
        if st == "success":
            print("DEPLOY OK"); return
        if st in ("failed", "dead"):
            print("DEPLOY FAILED:", op); sys.exit(1)
        time.sleep(3)
    print("DEPLOY TIMEOUT (still processing)")

if __name__ == "__main__":
    main()
