"""H5 服务：手机在同一 Wi-Fi 下打开就能看。"""
import threading
from datetime import datetime

from flask import Flask, jsonify, request, send_from_directory

from . import digest as digest_mod
from .pipeline import scan
from .store import Store

JOB = {"running": False, "report": None, "log": [], "started": None}


def create_app(cfg) -> Flask:
    store = Store(cfg.db_path).init()
    app = Flask(__name__, static_folder=str(cfg.web_dir), static_url_path="/assets")

    def cards(rows):
        # 同类同摘要合并成一条，显示 ×N，别让重复告警铺满屏幕
        return [digest_mod._card(r) for r in digest_mod._group(rows)]

    @app.get("/")
    def index():
        return send_from_directory(str(cfg.web_dir), "index.html")

    @app.get("/api/meta")
    def meta():
        return jsonify({
            "title": cfg.app.get("title", "MailMind"),
            "model": cfg.llm.get("model"),
            "theme": (cfg.app or {}).get("theme", "mist"),
            "archive_enabled": bool(cfg.archive.get("enabled")),
            "accounts": [{"name": a.name, "display": a.display, "enabled": a.enabled}
                         for a in cfg.accounts],
            "has_key": bool(cfg.glm_key),
            "categories": ["全部"] + cfg.categories,
            "stats": store.stats(),
            "job": {"running": JOB["running"], "started": JOB["started"]},
        })

    @app.get("/api/messages")
    def messages():
        days = request.args.get("days", type=int)
        cat = request.args.get("cat")
        action = request.args.get("action")
        q = request.args.get("q") or None
        limit = min(request.args.get("limit", 200, type=int), 500)
        rows = store.query(days=days, category=cat, action=action, q=q, limit=limit)
        return jsonify({"items": cards(rows), "count": len(rows)})

    @app.get("/api/digest")
    def digest_api():
        days = request.args.get("days", 7, type=int)
        return jsonify(digest_mod.build(store, days))

    @app.post("/api/scan")
    def scan_api():
        if JOB["running"]:
            return jsonify({"ok": False, "msg": "上一轮还没跑完"}), 409
        if not cfg.glm_key:
            return jsonify({"ok": False, "msg": "缺 GLM_API_KEY，先写进 .env"}), 400
        enabled = [a for a in cfg.accounts if a.enabled]
        if not enabled:
            return jsonify({"ok": False, "msg": "没有启用的账号，先填 config.yaml 的 user 和授权码"}), 400

        body = request.get_json(silent=True) or {}
        days = body.get("days") or cfg.scan.get("since_days", 30)
        limit = body.get("limit")

        def worker():
            JOB.update(running=True, log=[], started=datetime.now().strftime("%H:%M:%S"))
            JOB["log"].append(f"{JOB['started']} 开始扫描")

            def say(msg):
                JOB["log"].append(str(msg))
                if len(JOB["log"]) > 200:
                    del JOB["log"][:50]

            try:
                rep = scan(cfg, store, limit=limit, days=days, log=say)
                JOB["report"] = rep
                say(f"结束：入库 {rep['ok']} 封，跳过 {rep['skipped']}，失败 {rep['failed']}"
                    + ("（被限流中断，可再点一次接着跑）" if rep.get("interrupted") else ""))
            except SystemExit as e:
                JOB["log"].append(f"中止：{e}")
            except Exception as e:
                JOB["log"].append(f"出错：{e}")
            finally:
                JOB["running"] = False

        threading.Thread(target=worker, daemon=True).start()
        return jsonify({"ok": True, "msg": "已开始"})

    @app.get("/api/scan")
    def scan_status():
        return jsonify({"running": JOB["running"], "log": JOB["log"][-60:],
                        "report": JOB["report"], "started": JOB["started"]})

    return app
