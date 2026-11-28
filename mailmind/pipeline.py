"""扫描流水线：读信 → 抽取 → 入库 →（可选）归档。全程可中断、可续跑。"""
import time
from datetime import datetime

from .glm import GLMClient, LLMError, RateLimited
from .imap_client import ImapAccount, ImapError


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _sender_blocked(cfg, meta: dict) -> str | None:
    """发件人黑名单，命中返回词，用于记日志。"""
    pats = [str(x).lower() for x in (cfg.scan.get("skip_senders") or []) if str(x).strip()]
    hay = f"{meta.get('from_addr') or ''} {meta.get('from_name') or ''}".lower()
    for p in pats:
        if p in hay:
            return p
    return None


def _is_thread(subject: str) -> bool:
    """回复/转发主题不折叠——同一串对话每封都可能带新信息。"""
    head = subject.strip().lower()[:12]
    return any(k in head for k in ("re:", "re：", "回复", "转发", "fwd", "fw:"))


def retry_failed(cfg, store, limit: int = 30, log=print) -> dict:
    """把 status=failed 的邮件重新喂一遍模型。免费模型偶发截断/空返回，靠这个补。"""
    if not cfg.glm_key:
        raise SystemExit("缺 GLM_API_KEY。")
    llm = GLMClient(cfg)
    rows = store.failed_rows(limit)
    rep = {"total": len(rows), "ok": 0, "failed": 0, "interrupted": False}
    if not rows:
        log("没有待重试的失败项")
        return rep

    for acc in cfg.accounts:
        targets = [r for r in rows if r["account"] == acc.name]
        if not targets or not acc.enabled:
            continue
        try:
            with ImapAccount(acc, skip_large_kb=99999) as im:
                cur = None
                for i, r in enumerate(targets, 1):
                    if r["folder"] != cur:
                        im.select(r["folder"])
                        cur = r["folder"]
                    body = im.fetch_body(r["folder"], r["uid"])
                    try:
                        res = llm.analyze({
                            "from_name": r.get("from_name"), "from_addr": r.get("from_addr"),
                            "to": r.get("to_addr"), "date": r.get("date"),
                            "subject": r.get("subject"), "body": body,
                        })
                    except RateLimited as e:
                        log(f"⏸  {e}")
                        rep["interrupted"] = True
                        return rep
                    except LLMError as e:
                        rep["failed"] += 1
                        log(f"  [{i}/{len(targets)}] 仍然失败: {str(e)[:60]}")
                        continue
                    row = dict(r)
                    row.update(res)
                    row.update(status="ok", note=None, analyzed_at=_now(), model=llm.model)
                    store.upsert(row)
                    rep["ok"] += 1
                    log(f"  [{i}/{len(targets)}] 补上: {res['summary'][:30]}")
        except ImapError as e:
            log(f"✗ {e}")
    return rep


def scan(cfg, store, limit: int | None = None, days: int | None = None,
         archive: bool | None = None, dry_run: bool = False, log=print) -> dict:
    """跑一轮扫描。返回报告；被限流打断时 interrupted=True，进度已落盘。"""
    if not cfg.glm_key and not dry_run:
        raise SystemExit("缺 GLM_API_KEY：把智谱的 key 写进 .env 再跑。")

    llm = GLMClient(cfg)
    days = int(days or cfg.scan.get("since_days", 30))
    skip_large = int(cfg.scan.get("skip_large_kb", 1500)) * 1024
    do_archive = bool(cfg.archive.get("enabled")) if archive is None else archive
    folder_map = cfg.archive.get("folder_map") or {}

    report = {"ok": 0, "skipped": 0, "failed": 0, "moved": 0,
              "interrupted": False, "accounts": [], "started": _now()}

    for acc in cfg.accounts:
        if not acc.enabled:
            log(f"跳过 {acc.name}：未启用（config.yaml 里 enabled: false）")
            continue
        acc_rep = {"name": acc.name, "folders": {}}
        report["accounts"].append(acc_rep)
        try:
            with ImapAccount(acc, skip_large_kb=int(skip_large / 1024)) as im:
                log(f"已连接 {acc.name} ({acc.display})")
                for folder in acc.folders:
                    last_uid = store.get_state(acc.name, folder)
                    try:
                        uids = im.search_uids(folder, last_uid, days, limit)
                    except ImapError as e:
                        log(f"  {folder}: {e}")
                        continue
                    if limit:
                        uids = uids[:limit]
                    log(f"  {folder}: 待处理 {len(uids)} 封（断点在 UID {last_uid}）")
                    done_here = 0

                    for i, uid in enumerate(uids, 1):
                        known = store.known_status(acc.name, folder, uid)
                        if known == "ok":
                            store.save_state(acc.name, folder, uid, _now())
                            continue

                        base = {"account": acc.name, "folder": folder, "uid": uid,
                                "model": llm.model, "fetched_at": _now()}
                        try:
                            meta = im.fetch_meta(folder, uid)
                        except Exception as e:
                            base.update(status="failed", note=f"取头部失败: {e}")
                            store.upsert(base)
                            report["failed"] += 1
                            continue
                        base.update({k: meta[k] for k in
                                     ("msg_id", "from_name", "from_addr", "to_addr",
                                      "subject", "date", "size") if k in meta})
                        base["to_addr"] = meta.get("to", "")

                        if meta.get("size", 0) > skip_large:
                            base.update(status="skipped", note=f"体积 {meta['size'] // 1024}KB 超阈值")
                            store.upsert(base)
                            store.save_state(acc.name, folder, uid, _now())
                            report["skipped"] += 1
                            continue

                        try:
                            body = im.fetch_body(folder, uid)
                        except Exception:
                            body = ""
                        base["body_len"] = len(body)

                        subject = meta.get("subject") or ""
                        blocked = _sender_blocked(cfg, meta)
                        if blocked:
                            base.update(status="skipped", note=f"发件人在跳过名单：{blocked}")
                            store.upsert(base)
                            store.save_state(acc.name, folder, uid, _now())
                            report["skipped"] += 1
                            log(f"  [{i}/{len(uids)}] 跳过发件人 {blocked}: {subject[:30]}")
                            continue

                        if cfg.scan.get("dedupe", True) and not _is_thread(subject):
                            dup = store.seen_subject(acc.name, meta.get("from_addr") or "", subject)
                            if dup:
                                base.update(status="skipped",
                                            note=f"重复主题，已分析过 {dup} 封同类")
                                store.upsert(base)
                                store.save_state(acc.name, folder, uid, _now())
                                report["skipped"] += 1
                                log(f"  [{i}/{len(uids)}] 折叠重复: {subject[:34]}")
                                continue

                        if llm.should_skip(subject, body):
                            base.update(status="skipped", note="命中跳过关键词（验证码类）")
                            store.upsert(base)
                            store.save_state(acc.name, folder, uid, _now())
                            report["skipped"] += 1
                            log(f"  [{i}/{len(uids)}] 跳过（验证码类）: {meta.get('subject','')[:30]}")
                            continue

                        if dry_run:
                            log(f"  [{i}/{len(uids)}] DRY-RUN 不调模型: {meta.get('subject','')[:40]}")
                            continue

                        try:
                            res = llm.analyze({
                                "from_name": meta.get("from_name"),
                                "from_addr": meta.get("from_addr"),
                                "to": meta.get("to"),
                                "date": meta.get("date"),
                                "subject": meta.get("subject"),
                                "body": body,
                            })
                        except RateLimited as e:
                            log(f"⏸  {e}")
                            log(f"   本轮已入库 {done_here} 封，断点已保存。稍后跑 --resume 接着来。")
                            report["interrupted"] = True
                            report["finished"] = _now()
                            report["llm_calls"] = llm.calls
                            report["llm_failures"] = llm.failures
                            return report
                        except LLMError as e:
                            base.update(status="failed", note=str(e)[:200])
                            store.upsert(base)
                            store.save_state(acc.name, folder, uid, _now())
                            report["failed"] += 1
                            log(f"  [{i}/{len(uids)}] 分析失败: {meta.get('subject','')[:30]} · {e}")
                            continue

                        base.update(res)
                        base.update(status="ok", analyzed_at=_now(), note=None)
                        store.upsert(base)
                        store.save_state(acc.name, folder, uid, _now())
                        report["ok"] += 1
                        done_here += 1

                        if do_archive and res["category"] in folder_map:
                            target = folder_map[res["category"]]
                            try:
                                im.ensure_folder(target)
                                if im.move(folder, uid, target):
                                    report["moved"] += 1
                            except Exception as e:
                                log(f"    归档到 {target} 失败: {e}")

                        log(f"  [{i}/{len(uids)}] {res['category']}/{res['action']} "
                            f"{res['importance']:>3} · {res['summary'][:30]}")

                    acc_rep["folders"][folder] = done_here
        except ImapError as e:
            log(f"✗ {e}")
            acc_rep["error"] = str(e)

    report["finished"] = _now()
    report["llm_calls"] = llm.calls
    report["llm_failures"] = llm.failures
    return report
