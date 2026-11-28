const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

const THEMES = ['mist', 'celadon', 'orchid', 'amber'];
let HAS_THEME_CHOICE = false;

/* 换肤：URL 带 ?theme= 优先，其次是上次选的，都没有就等 /api/meta 的默认值 */
(function applyTheme() {
  const q = new URLSearchParams(location.search).get('theme');
  if (THEMES.includes(q)) {
    document.documentElement.dataset.theme = q;
    localStorage.setItem('mm-theme', q);
    HAS_THEME_CHOICE = true;
    return;
  }
  const saved = localStorage.getItem('mm-theme');
  if (THEMES.includes(saved)) {
    document.documentElement.dataset.theme = saved;
    HAS_THEME_CHOICE = true;
    return;
  }
  document.documentElement.dataset.theme = 'mist';
})();


const catColor = (name) =>
  getComputedStyle(document.documentElement).getPropertyValue('--c-' + name).trim() || '#7dd3fc';

const S = { meta: null, tab: 'digest', cat: '全部', action: '', q: '', days: null, timer: null };

function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined && text !== null) n.textContent = text;
  return n;
}

async function api(path, opt) {
  const r = await fetch(path, opt);
  if (!r.ok) throw new Error((await r.text()).slice(0, 120) || r.status);
  return r.json();
}

/* 分类图标：本地手绘 SVG，走 currentColor，跟着主题和分类变色 */
const ICONS = {
  通知: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M6.2 17.2h11.6l-1.2-2.5V10a4.6 4.6 0 0 0-9.2 0v4.7L6.2 17.2Z"/><path d="M9.6 17.2a2.5 2.5 0 0 0 4.8 0"/><path d="M12 2.8v1.3"/></svg>',
  账单: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="2.6" y="5.6" width="18.8" height="13" rx="3"/><path d="M2.6 10.2h18.8"/><path d="M6 15h3.6"/></svg>',
  课程: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6.6c2.6-1.7 5.2-1.7 9 0 3.8-1.7 6.4-1.7 9 0v11c-2.6-1.7-5.2-1.7-9 0-3.8-1.7-6.4-1.7-9 0Z"/><path d="M12 6.6v11"/></svg>',
  工作: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="8" width="18" height="11" rx="2.6"/><path d="M8.8 8V6.4A1.6 1.6 0 0 1 10.4 4.8h3.2A1.6 1.6 0 0 1 15.2 6.4V8"/><path d="M3 13h18"/></svg>',
  订阅: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><rect x="2.8" y="5.4" width="18.4" height="13.2" rx="2.8"/><path d="M3.6 7.2l7.2 5.3a2.2 2.2 0 0 0 2.4 0L20.4 7.2"/></svg>',
  垃圾: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M4.6 7.2h14.8"/><path d="M9 7.2V5.2A1.2 1.2 0 0 1 10.2 4h3.6A1.2 1.2 0 0 1 15 5.2V7.2"/><path d="M6.4 7.2l.8 11.2A2 2 0 0 0 9.2 20h5.6a2 2 0 0 0 2-1.6L17.6 7.2"/><path d="M10 10.8v5.8M14 10.8v5.8"/></svg>',
  私人: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8.4" r="3.5"/><path d="M5.2 19.6a7 7 0 0 1 13.6 0"/></svg>',
};

/* ---------------- 顶栏 + 元信息 ---------------- */
function renderMeta(m) {
  S.meta = m;
  if (!HAS_THEME_CHOICE && THEMES.includes(m.theme)) {
    document.documentElement.dataset.theme = m.theme;
  }
  $('#appTitle').textContent = m.title || 'MailMind';
  $('#modelName').textContent = (m.model || 'GLM').toUpperCase() + ' · 只读整理';

  const st = m.stats || {};
  const box = $('#stats');
  box.innerHTML = '';
  [['todo', '待办', st.todo], ['urgent', '重要', st.urgent], ['total', '已整理', st.total]]
    .forEach(([k, label, v]) => {
      const d = el('div', 'stat');
      d.append(el('b', '', String(v ?? 0)), el('span', '', label));
      box.append(d);
    });

  const chips = $('#catChips');
  chips.innerHTML = '';
  (m.categories || ['全部']).forEach(c => {
    const b = el('button', 'chip' + (c === S.cat ? ' on' : ''), c);
    b.onclick = () => { S.cat = c; $$('.chip', chips).forEach(x => x.classList.remove('on')); b.classList.add('on'); loadList(); };
    chips.append(b);
  });

  const acts = $('#actChips');
  acts.innerHTML = '';
  [['', '全部动作'], ['do', '要办'], ['reply', '要回'], ['pay', '要付'], ['read', '只读'], ['skip', '可忽略']]
    .forEach(([v, label]) => {
      const b = el('button', 'chip' + (v === S.action ? ' on' : ''), label);
      b.onclick = () => { S.action = v; $$('.chip', acts).forEach(x => x.classList.remove('on')); b.classList.add('on'); loadList(); };
      acts.append(b);
    });

  const off = (m.accounts || []).filter(a => a.enabled).length;
  const hint = $('#cfgHint');
  const tips = [];
  if (!m.has_key) tips.push('缺 GLM_API_KEY：写进 .env 才能跑真实扫描');
  if (!off) tips.push('还没有启用的邮箱：config.yaml 里填 user 和授权码，把 enabled 改成 true');
  if (m.archive_enabled) tips.push('归档已开启：扫描时会按分类移动邮件到对应文件夹');
  else tips.push('当前是只读模式：只提取信息，不去动邮箱里的邮件');
  hint.textContent = tips.join(' · ');

  $('#fab').hidden = !(m.has_key && off);
}

/* ---------------- 摘要 ---------------- */
async function loadDigest() {
  const days = S.days || 7;
  const d = await api('/api/digest?days=' + days);
  $('#digestDate').textContent = `近 ${days} 天 · ${d.date}`;
  $('#headline').textContent = d.headline;

  const noise = $('#noisePill');
  if (d.counts.noise) { noise.hidden = false; noise.textContent = `可忽略 ${d.counts.noise} 封`; }
  else noise.hidden = true;

  const bar = $('#catBar');
  bar.innerHTML = '';
  const total = Math.max(d.counts.total, 1);
  (d.categories || []).forEach(c => {
    const i = document.createElement('i');
    i.style.width = (c.n / total * 100) + '%';
    i.style.background = catColor(c.category);
    i.title = `${c.category} ${c.n}`;
    bar.append(i);
  });

  const wrap = $('#digestSections');
  wrap.innerHTML = '';
  [
    ['urgent', '必须处理'],
    ['todo', '抽空处理'],
    ['notice', '只需知道'],
    ['noise', '可以直接忽略'],
  ].forEach(([key, title]) => {
    const items = d.sections[key] || [];
    if (!items.length) return;
    const sec = el('section', 'sec');
    const t = el('div', 'sec-title');
    const total = items.reduce((a, i) => a + (i.count || 1), 0);
    t.append(el('b', '', title), el('span', '', total > items.length ? `${items.length} 条 / ${total} 封` : `${total} 封`));
    sec.append(t);
    items.forEach(it => sec.append(mailCard(it, key === 'noise')));
    wrap.append(sec);
  });
  if (!wrap.children.length) {
    const empty = el('div', 'card');
    empty.append(el('p', 'sum', '库里还没有分析过的邮件。点下面的按钮开始第一次扫描，或者先跑 python3 -m mailmind demo 灌演示数据。'));
    wrap.append(empty);
  }
}

/* ---------------- 邮件卡 ---------------- */
function mailCard(m, compact = false) {
  const card = el('div', 'card');
  card.dataset.cat = m.category || '通知';
  card.classList.add('cat-' + (m.category || '通知'));
  const row = el('div', 'mail');
  const ico = el('div', 'ico');
  ico.innerHTML = ICONS[m.category] || ICONS['订阅'];

  const body = el('div', 'body');
  const sumTxt = (m.summary || m.subject || '(无主题)') + ((m.count || 1) > 1 ? `　×${m.count}` : '');
  body.append(el('p', 'sum', sumTxt));

  const meta = el('div', 'meta');
  meta.append(el('span', '', m.category || ''));
  if (m.from) meta.append(el('span', 'from', m.from));
  if (m.date) meta.append(el('span', '', m.date.slice(0, 10)));
  if (m.deadline) { const s = el('span', '', '截止 '); s.append(el('em', 'dl', m.deadline)); meta.append(s); }
  if (m.amount) { const s = el('span', '', '¥'); s.append(el('em', 'amt', m.amount)); meta.append(s); }
  body.append(meta);

  if (!compact) {
    const tags = el('div', 'meta');
    (m.tags || []).forEach(t => tags.append(el('span', 'tag', t)));
    if (tags.children.length) body.append(tags);
    if ((m.todos || []).length) {
      const td = el('div', 'todo');
      m.todos.forEach(x => td.append(el('div', '', x)));
      body.append(td);
    }
  } else {
    card.style.opacity = '.72';
  }

  row.append(ico, body);
  card.append(row);
  return card;
}

/* ---------------- 列表 ---------------- */
async function loadList() {
  const p = new URLSearchParams();
  if (S.cat && S.cat !== '全部') p.set('cat', S.cat);
  if (S.action) p.set('action', S.action);
  if (S.q) p.set('q', S.q);
  if (S.days) p.set('days', S.days);
  p.set('limit', '300');
  const r = await api('/api/messages?' + p.toString());
  const box = $('#mailList');
  box.innerHTML = '';
  if (!r.items.length) {
    const e = el('div', 'card');
    e.append(el('p', 'sum', '没有匹配的邮件。换个分类或者清掉搜索词试试。'));
    box.append(e);
    return;
  }
  r.items.forEach(m => box.append(mailCard(m)));
}

/* ---------------- 扫描 + 日志 ---------------- */
function appendLog(lines) {
  const box = $('#logBox');
  box.textContent = (lines || []).join('\n') || '还没有扫描记录。点右上角开始。';
  box.scrollTop = box.scrollHeight;
}

async function pollScan() {
  const s = await api('/api/scan');
  appendLog(s.log);
  if (s.running) {
    S.timer = setTimeout(pollScan, 1500);
    $('#scanBtn').disabled = true;
  } else {
    $('#scanBtn').disabled = false;
    clearTimeout(S.timer);
    S.timer = null;
    if (s.report) { renderMeta(await api('/api/meta')); loadDigest(); loadList(); }
  }
}

async function startScan() {
  const btn = $('#scanBtn');
  btn.disabled = true;
  appendLog(['正在启动…']);
  switchTab('log');
  try {
    const r = await api('/api/scan', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({}),
    });
    if (!r.ok) { appendLog(['没能开始：' + r.msg]); btn.disabled = false; return; }
    pollScan();
  } catch (e) {
    appendLog(['没能开始：' + e.message]);
    btn.disabled = false;
  }
}

/* ---------------- 标签页 ---------------- */
function switchTab(tab) {
  S.tab = tab;
  $$('#tabs .tab').forEach(b => b.classList.toggle('active', b.dataset.tab === tab));
  $('#viewDigest').hidden = tab !== 'digest';
  $('#viewList').hidden = tab !== 'list';
  $('#viewLog').hidden = tab !== 'log';
  $('#fab').hidden = tab === 'log' || $('#fab').dataset.allow === '0';
  if (tab === 'digest') loadDigest();
  if (tab === 'list') loadList();
}

/* ---------------- 启动 ---------------- */
(function boot() {
  $$('#tabs .tab').forEach(b => b.onclick = () => switchTab(b.dataset.tab));

  let t;
  $('#q').addEventListener('input', e => {
    clearTimeout(t);
    t = setTimeout(() => { S.q = e.target.value.trim(); loadList(); }, 260);
  });
  $('#scanBtn').onclick = startScan;
  $('#fab').onclick = startScan;

  api('/api/meta').then(m => {
    renderMeta(m);
    const allow = !!(m.has_key && (m.accounts || []).some(a => a.enabled));
    $('#fab').dataset.allow = allow ? '1' : '0';
    $('#fab').hidden = !(allow && S.tab !== 'log');
    loadDigest();
    loadList();
    if (m.job && m.job.running) { switchTab('log'); pollScan(); }
  }).catch(e => {
    $('#headline').textContent = '连不上后端：' + e.message;
  });
})();
