"""每日摘要：把散落的邮件收敛成"今天要干嘛"。"""
from collections import Counter
from datetime import date

ACTION_LABEL = {"reply": "要回复", "do": "要办", "pay": "要付", "read": "看看就行", "skip": "可忽略"}
CAT_ICON = {"通知": "📌", "账单": "💳", "课程": "📚", "工作": "💼",
            "订阅": "📮", "垃圾": "🗑", "私人": "👤"}


def _group(rows: list[dict]) -> list[dict]:
    """同类同摘要合并，重复的只留一条并记数。"""
    seen = {}
    for r in rows:
        k = (r.get("category"), r.get("summary") or r.get("subject"))
        if k in seen:
            seen[k]["_count"] += 1
        else:
            d = dict(r)
            d["_count"] = 1
            seen[k] = d
    return list(seen.values())


def build(store, days: int = 1) -> dict:
    rows = store.digest_rows(days)
    today = date.today().isoformat()

    urgent, todo, notice, noise = [], [], [], []
    for r in rows:
        a, imp = r.get("action"), r.get("importance") or 0
        if a in ("reply", "do", "pay"):
            (urgent if imp >= 80 else todo).append(r)
        elif a == "skip":
            noise.append(r)
        else:
            notice.append(r)

    urgent, todo, notice, noise = (_group(urgent), _group(todo), _group(notice), _group(noise))
    cats = Counter((r.get("category") or "通知") for r in rows)
    head = f"近 {days} 天共 {len(rows)} 封，其中 {len(urgent) + len(todo)} 封要你动手，{len(noise)} 封可以直接忽略。"

    md = [f"# 邮件摘要 · {today}", "", head, ""]
    if urgent:
        md += ["## 必须处理", ""]
        for r in urgent:
            md.append(_line(r))
        md.append("")
    if todo:
        md += ["## 抽空处理", ""]
        for r in todo:
            md.append(_line(r))
        md.append("")
    if notice:
        md += ["## 只需知道", ""]
        for r in notice:
            md.append(_line(r))
        md.append("")
    if noise:
        md += [f"## 可忽略（{len(noise)} 封）", "",
               "　".join((r.get("summary") or r.get("subject") or "")[:14] for r in noise), ""]
    md += ["---", "分类分布：" + "、".join(f"{k} {v}" for k, v in cats.most_common())]

    return {
        "date": today,
        "headline": head,
        "counts": {"total": len(rows), "urgent": len(urgent), "todo": len(todo),
                   "notice": len(notice), "noise": len(noise)},
        "sections": {
            "urgent": [_card(r) for r in urgent],
            "todo": [_card(r) for r in todo],
            "notice": [_card(r) for r in notice],
            "noise": [_card(r) for r in noise],
        },
        "categories": [{"category": k, "n": v} for k, v in cats.most_common()],
        "markdown": "\n".join(md),
    }


def _line(r: dict) -> str:
    bits = [f"- **{r.get('summary') or r.get('subject') or '(无主题)'}**"]
    tail = []
    if r.get("deadline"):
        tail.append(f"截止 {r['deadline']}")
    if r.get("amount"):
        tail.append(f"¥{r['amount']}")
    if r.get("from_name"):
        tail.append(r["from_name"][:18])
    if tail:
        bits.append(" · " + " · ".join(tail))
    if r.get("todos"):
        bits.append("  \n  - " + "；".join(r["todos"]))
    return "".join(bits)


def _card(r: dict) -> dict:
    return {
        "id": f"{r.get('account')}/{r.get('folder')}/{r.get('uid')}",
        "category": r.get("category"),
        "icon": CAT_ICON.get(r.get("category"), "📩"),
        "summary": r.get("summary") or r.get("subject"),
        "subject": r.get("subject"),
        "from": r.get("from_name") or r.get("from_addr"),
        "date": r.get("date"),
        "deadline": r.get("deadline"),
        "amount": r.get("amount"),
        "importance": r.get("importance"),
        "action": r.get("action"),
        "action_label": ACTION_LABEL.get(r.get("action"), ""),
        "count": r.get("_count", 1),
        "todos": r.get("todos") or [],
        "tags": r.get("tags") or [],
    }
