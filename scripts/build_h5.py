"""把库里的整理结果打成一个单文件 H5（离线可看，手机直接打开）。

不依赖 Flask、不依赖网络：数据内联进 <script>，样式和图标也全部内联。
"""
import json
import sqlite3
from datetime import date, timedelta
from pathlib import Path

from mailmind import digest

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "mailmind.db"
OUT = ROOT / "MailMind-H5.html"

ICON_FILES = ["bell", "card", "book", "brief", "mail", "trash", "user"]
CAT_ICON = {"通知": "bell", "账单": "card", "课程": "book", "工作": "brief",
            "订阅": "mail", "垃圾": "trash", "私人": "user"}


def _json(v, default):
    if v in (None, "", "None"):
        return default
    if isinstance(v, str):
        try:
            return json.loads(v)
        except Exception:
            return default
    return v


def load_rows() -> list[dict]:
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in conn.execute(
            "SELECT * FROM messages WHERE status='ok' ORDER BY date DESC").fetchall()]
    finally:
        conn.close()
    if any(r.get("account") != "demo" for r in rows):
        rows = [r for r in rows if r.get("account") != "demo"]
    for r in rows:
        r["todos"] = _json(r.get("todos"), [])
        r["tags"] = _json(r.get("tags"), [])
        r["importance"] = int(r.get("importance") or 0)
        for k in ("deadline", "amount", "summary", "note"):
            if r.get(k) in ("None", ""):
                r[k] = None
    return rows


class Shim:
    def __init__(self, rows):
        self.rows = rows

    def digest_rows(self, days):
        cut = (date.today() - timedelta(days=days)).isoformat()
        return [r for r in self.rows if (r.get("date") or "")[:10] >= cut]


def group_for_list(rows):
    seen = {}
    for r in rows:
        k = (r.get("category"), r.get("summary") or r.get("subject"))
        if k in seen:
            seen[k]["count"] += 1
        else:
            d = {kk: r.get(kk) for kk in
                 ("category", "summary", "subject", "from_name", "from_addr", "date",
                  "deadline", "amount", "todos", "tags", "importance", "action")}
            d["from"] = (r.get("from_name") or "").split("<")[0].strip() or r.get("from_addr")
            d["count"] = 1
            seen[k] = d
    return sorted(seen.values(), key=lambda r: (
        {"reply": 0, "pay": 0, "do": 0, "read": 1, "skip": 2}.get(r.get("action"), 1),
        r.get("deadline") or "9999-99-99",
        -(r.get("importance") or 0), r.get("date") or ""))


def main():
    rows = load_rows()
    d7 = digest.build(Shim(rows), 7)

    stats = {
        "total": len(rows),
        "todo": sum(1 for r in rows if r.get("action") in ("reply", "do", "pay")),
        "urgent": sum(1 for r in rows if (r.get("importance") or 0) >= 80),
    }
    cats = sorted({r.get("category") or "通知" for r in rows},
                  key=lambda c: -sum(1 for r in rows if (r.get("category") or "通知") == c))

    payload = {
        "built_at": date.today().isoformat(),
        "stats": stats,
        "digest": d7,
        "messages": group_for_list(rows),
        "categories": cats,
        "icons": {c: (ROOT / "web" / "icons" / f"{f}.svg").read_text().strip()
                  for c, f in CAT_ICON.items()},
    }

    css = (ROOT / "web" / "style.css").read_text()
    html = TEMPLATE.replace("/*__CSS__*/", css)
    html = html.replace("__DATA__", json.dumps(payload, ensure_ascii=False))
    OUT.write_text(html)
    print(f"{OUT}  {OUT.stat().st_size/1024:.0f} KB  rows={len(rows)} groups={len(payload['messages'])}")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN" data-theme="mist">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>MailMind · 邮件整理</title>
<style>
/*__CSS__*/

/* —— 快照页补充样式 —— */
.sheet{position:fixed;left:0;right:0;bottom:0;z-index:20;max-height:78vh;overflow:auto;
  transform:translateY(101%);transition:transform .28s cubic-bezier(.32,.72,.28,1);
  border-radius:24px 24px 0 0;padding:10px 20px calc(26px + env(safe-area-inset-bottom));
  background:linear-gradient(180deg,var(--card-a),var(--bg));border-top:1px solid var(--glass-line);
  backdrop-filter:blur(24px) saturate(140%);box-shadow:0 -18px 50px rgba(0,0,0,.45)}
.sheet.on{transform:translateY(0)}
.sheet .grip{width:38px;height:4px;border-radius:2px;background:rgba(255,255,255,.26);margin:4px auto 14px}
.mask{position:fixed;inset:0;z-index:19;background:rgba(4,6,12,.55);opacity:0;pointer-events:none;
  transition:opacity .28s}
.mask.on{opacity:1;pointer-events:auto}
.themes{display:flex;align-items:center;gap:10px;margin:0 2px 12px;font-size:11px;color:var(--ink-3)}
.dots{display:flex;gap:8px;margin-left:auto}
.dot{width:22px;height:22px;border-radius:50%;border:1px solid rgba(255,255,255,.25);cursor:pointer;
  box-shadow:inset 0 1px 0 rgba(255,255,255,.5)}
.dot[data-on]{outline:2px solid rgba(255,255,255,.65);outline-offset:2px}
.dot-mist{background:linear-gradient(145deg,#7dd3fc,#7c3aed)}
.dot-celadon{background:linear-gradient(145deg,#b8cfb3,#3f5d4a)}
.dot-orchid{background:linear-gradient(145deg,#c78bff,#f472b6)}
.dot-amber{background:linear-gradient(145deg,#f4ae52,#d4621a)}
.sheet h2{margin:0 0 8px;font-size:17px;line-height:1.45;font-weight:700;color:var(--ink)}
.sheet p{margin:7px 0;font-size:12.5px;line-height:1.7;color:var(--ink-2)}
.sheet p.sub{color:var(--ink-3);font-size:11.5px}
.sheet p.sum{color:var(--ink);font-size:13.5px}
.sheet .kicker{margin-top:14px;color:var(--ink-3);font-size:11px;letter-spacing:.6px}
.sheet .meta{display:flex;flex-wrap:wrap;gap:6px;margin-top:12px}
.note{font-size:10.5px;color:var(--ink-3);text-align:center;line-height:1.6;margin:22px 0 8px}
.empty{font-size:12.5px;color:var(--ink-3);padding:16px 2px}
</style>
</head>
<body>
<div class="bg"><div class="blob b1"></div><div class="blob b2"></div><div class="blob b3"></div></div>

<div class="top">
  <div class="brand">
    <div class="logo">M</div>
    <div><h1>MailMind</h1><p class="sub" id="sub">GLM-4.5-FLASH · 只读整理</p></div>
  </div>
  <div class="stats" id="stats"></div>
</div>

<div class="themes">
  <span>主题</span>
  <div class="dots" id="dots"></div>
</div>

<div class="capsule tabs">
  <button class="tab active" data-tab="digest">摘要</button>
  <button class="tab" data-tab="mail">邮件</button>
</div>

<div id="view"></div>

<div class="note" id="note"></div>

<div class="mask" id="mask"></div>
<div class="sheet" id="sheet"><div class="grip"></div><div id="sheetBody"></div></div>

<script>
const DATA = __DATA__;
const THEMES = ['mist','celadon','orchid','amber'];
const S = { tab:'digest', cat:'全部', q:'' };

/* ---------- 换肤 ---------- */
const saved = localStorage.getItem('mm-theme');
const theme = THEMES.includes(saved) ? saved : 'mist';
document.documentElement.dataset.theme = theme;
const dots = document.getElementById('dots');
THEMES.forEach(t=>{
  const d = document.createElement('div');
  d.className = 'dot dot-'+t; d.dataset.t = t;
  if (t === theme) d.dataset.on = '1';
  d.onclick = () => {
    document.documentElement.dataset.theme = t;
    localStorage.setItem('mm-theme', t);
    [...dots.children].forEach(x => delete x.dataset.on);
    d.dataset.on = '1';
  };
  dots.append(d);
});

const el = (tag, cls, txt) => { const n = document.createElement(tag); if (cls) n.className = cls; if (txt != null) n.textContent = txt; return n; };
const icon = cat => DATA.icons[cat] || DATA.icons['通知'];
const catColor = name => getComputedStyle(document.documentElement).getPropertyValue('--c-'+name).trim();

/* ---------- 顶栏 ---------- */
const st = DATA.stats;
[['待办', st.todo], ['重要', st.urgent], ['已整理', st.total]].forEach(([k,v])=>{
  const box = el('div','stat'); box.append(el('b','',v), el('span','',k));
  document.getElementById('stats').append(box);
});
document.getElementById('sub').textContent = 'GLM-4.5-FLASH · 快照 ' + DATA.built_at.slice(5);
document.getElementById('note').textContent = '这是离线快照，' + st.total + ' 封已整理 · 扫描与新增邮件请在电脑上跑 mailmind';

/* ---------- 卡片 ---------- */
function mailCard(m){
  const card = el('div','card cat-' + (m.category || '通知'));
  card.dataset.cat = m.category || '通知';
  const row = el('div','mail');
  const ico = el('div','ico'); ico.innerHTML = icon(m.category);
  const body = el('div','body');
  body.append(el('p','sum', (m.summary || m.subject || '(无主题)') + (m.count > 1 ? '　×' + m.count : '')));
  const meta = el('div','meta');
  meta.append(el('span','', m.category || '通知'));
  if (m.from) meta.append(el('span','', m.from));
  if (m.date) meta.append(el('span','', m.date.slice(0,10)));
  if (m.deadline){ const s = el('span','','截止 '); s.append(el('em','dl', m.deadline)); meta.append(s); }
  if (m.amount){ const s = el('span','','¥'); s.append(el('em','amt', m.amount)); meta.append(s); }
  body.append(meta);
  if (m.todos && m.todos.length){
    const td = el('div','todo');
    m.todos.forEach(t => td.append(el('div','',t)));
    body.append(td);
  }
  row.append(ico, body); card.append(row);
  card.onclick = () => openSheet(m);
  if (m.action === 'skip') card.style.opacity = '.72';
  return card;
}

/* ---------- 详情 ---------- */
function openSheet(m){
  const b = document.getElementById('sheetBody');
  b.innerHTML = '';
  b.append(el('h2','sum', m.subject || m.summary || '(无主题)'));
  const line = [m.from, m.date, m.category].filter(Boolean).join('  ·  ');
  b.append(el('p','sub', line));
  b.append(el('p','sum', m.summary || '—'));
  if (m.deadline) b.append(el('p','sub','截止时间：' + m.deadline));
  if (m.amount) b.append(el('p','sub','金额：¥' + m.amount));
  if (m.todos && m.todos.length){
    b.append(el('p','kicker','待办'));
    const td = el('div','todo'); m.todos.forEach(t => td.append(el('div','',t))); b.append(td);
  }
  if (m.tags && m.tags.length){
    const wrap = el('div','meta');
    m.tags.forEach(t => wrap.append(el('span','tag','#' + t)));
    b.append(wrap);
  }
  document.getElementById('sheet').classList.add('on');
  document.getElementById('mask').classList.add('on');
}
function closeSheet(){
  document.getElementById('sheet').classList.remove('on');
  document.getElementById('mask').classList.remove('on');
}
document.getElementById('mask').onclick = closeSheet;

/* ---------- 摘要 ---------- */
function renderDigest(){
  const d = DATA.digest, c = d.counts;
  const v = document.getElementById('view');
  v.innerHTML = '';
  const hero = el('div','card card-hero');
  const top = el('div','hero-top');
  top.append(el('span','kicker','近 7 天 · ' + d.date), el('span','pill','可忽略 ' + c.noise + ' 封'));
  hero.append(top, el('h2','headline', d.headline));
  const bar = el('div','bar');
  const parts = [['urgent',c.urgent],['todo',c.todo],['notice',c.notice],['noise',c.noise]];
  const cols = {'urgent':'var(--hot)','todo':'var(--warn)','notice':'var(--accent)','noise':'var(--ink-3)'};
  parts.forEach(([k,n])=>{ const i = el('i'); i.style.background = cols[k];
    i.style.width = (c.total ? (n/c.total*100) : 0) + '%'; bar.append(i); });
  hero.append(bar);
  v.append(hero);

  const titles = {urgent:'必须处理', todo:'抽空处理', notice:'只需知道', noise:'可忽略'};
  ['urgent','todo','notice','noise'].forEach(key=>{
    const arr = d.sections[key] || [];
    if (!arr.length) return;
    const sec = el('div','sec');
    const h = el('div','sec-title');
    h.append(el('span','',titles[key]), el('b','', String(arr.reduce((a,x)=>a+(x.count||1),0)) + ' 封'));
    sec.append(h);
    if (key === 'noise'){
      const p = el('p','meta'); p.textContent = arr.map(x => x.summary).join('　');
      sec.append(p);
    } else {
      arr.forEach(m => sec.append(mailCard(m)));
    }
    v.append(sec);
  });
}

/* ---------- 全部邮件 ---------- */
function renderMail(){
  const v = document.getElementById('view');
  v.innerHTML = '';
  const sw = el('div','capsule searchWrap');
  const input = el('input'); input.placeholder = '搜摘要、发件人、主题…';
  input.value = S.q; input.oninput = e => { S.q = e.target.value; renderList(); };
  sw.append(input); v.append(sw);

  const chips = el('div','chips');
  ['全部'].concat(DATA.categories).forEach(cat=>{
    const c = el('div','chip' + (cat === S.cat ? ' on' : ''), cat);
    c.onclick = () => { S.cat = cat; renderMail(); };
    chips.append(c);
  });
  v.append(chips);

  const list = el('div'); list.id = 'listBox'; v.append(list);
  renderList();
}

function renderList(){
  const box = document.getElementById('listBox');
  if (!box) return;
  box.innerHTML = '';
  const q = S.q.trim().toLowerCase();
  let rows = DATA.messages.filter(m => S.cat === '全部' || m.category === S.cat);
  if (q) rows = rows.filter(m => [m.summary, m.subject, m.from, (m.todos||[]).join('')]
    .filter(Boolean).some(x => String(x).toLowerCase().includes(q)));
  if (!rows.length){ box.append(el('div','empty','没有匹配的邮件')); return; }
  rows.forEach(m => box.append(mailCard(m)));
}

/* ---------- 切页 ---------- */
document.querySelectorAll('.tab').forEach(b=>{
  b.onclick = () => {
    S.tab = b.dataset.tab;
    document.querySelectorAll('.tab').forEach(x => x.classList.toggle('active', x === b));
    S.tab === 'digest' ? renderDigest() : renderMail();
  };
});
renderDigest();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
