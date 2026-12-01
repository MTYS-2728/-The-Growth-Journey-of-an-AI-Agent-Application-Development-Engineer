/* 总览 */
import { api } from '../api.js';
import { store } from '../store.js';
import { esc, fmtScore, fmtPct, relTime, toast } from '../utils.js';
import { syncSidebar } from '../shell.js';
import { go } from '../nav.js';

export const title = '总览';
export const subtitle = '按领域看进度 · 完成情况一目了然';

let trend = null;
let todos = [];

async function loadTrend() {
  const res = await api.get('/api/dashboard/trend', { days: 30 });
  if (res.ok) trend = res.data;
}

async function loadTodos() {
  const res = await api.get('/api/todos');
  todos = res.ok ? res.data.items : [];
}

function hero(d) {
  const c = d.counts;
  return `
  <div class="hero">
    <div class="hero-score">
      <div class="num">${fmtScore(d.overall)}<small>/100</small></div>
      <div class="lvl">${esc(d.level.code)} · ${esc(d.level.title)}</div>
    </div>
    <div class="hero-main">
      <h2>${c.done === 0 ? '从第一个知识点开始点亮' : '已完成 ' + c.done + ' 个知识点'}</h2>
      <p>${d.next_point
        ? `${d.next_point.status === 1 ? '继续学习' : '下一步可以学'}「${esc(d.next_point.title)}」。`
        : (c.total ? '清单里的知识点已全部掌握。' : '添加第一个知识点，开始记录学习进度。')}</p>
      <div class="hero-stats">
        <div><b>${c.done}</b><span>已掌握</span></div>
        <div><b>${c.doing}</b><span>学习中</span></div>
        <div><b>${c.todo}</b><span>未开始</span></div>
        <div><b>${fmtPct(c.progress)}</b><span>完成率</span></div>
      </div>
    </div>
  </div>`;
}

function domains(d) {
  return `<div class="grid-3">${d.domains.map((dom) => `
    <div class="dom-card">
      <div class="top">
        <span class="dot" style="background:${esc(dom.color)}"></span>
        <span class="name">${esc(dom.label)}</span>
        <span class="pct">${fmtScore(dom.score)}</span>
      </div>
      <div class="bar"><i style="width:${fmtScore(dom.score)}%;background:${esc(dom.color)}"></i></div>
      <div class="foot">
        <span>${dom.done} / ${dom.total} 已掌握</span>
        <b>${fmtPct(dom.progress)}</b>
      </div>
    </div>`).join('')}</div>`;
}

function focusCard(d) {
  const p = d.next_point;
  return `<div class="card">
    <div class="card-head"><h3>下一步学什么</h3></div>
    <div class="card-body stack-sm">
      ${p ? `<strong>${esc(p.title)}</strong>
        <div class="sub">${esc(p.tech_name)} · ${p.status === 1 ? '学习中' : '未开始'} · ${['', '了解', '常用', '核心'][p.importance] || '自定义'}知识点</div>
        <div class="row">
          <button class="btn primary" data-open="point">查看知识点</button>
          <button class="btn" data-open="doc">打开资料</button>
          <button class="btn" data-open="note">打开笔记</button>
        </div>` : `<div class="empty">${d.counts.total ? '所有知识点已掌握' : '清单里还没有知识点'}</div>`}
    </div></div>`;
}

// ---------------- 个人待办：几十字一条，随手记，不参与算分 ----------------
const TODO_MAX = 60;

function todoListHtml() {
  if (!todos.length) {
    return '<div class="todo-empty">还没有待办。写一件今天就能做完的小事，'
      + '比如「把线程池的四种拒绝策略跑一遍」。</div>';
  }
  return todos.map((t) => `
    <div class="todo-item ${t.done ? 'done' : ''}">
      <input type="checkbox" class="todo-check" data-toggle="${t.id}"
        ${t.done ? 'checked' : ''} aria-label="标记完成" />
      <span class="todo-text" data-edit-todo="${t.id}" title="点击修改">${esc(t.text)}</span>
      <button class="todo-del" data-del-todo="${t.id}" title="删除">×</button>
    </div>`).join('');
}

function todoCard() {
  const total = todos.length;
  const done = todos.filter((t) => t.done).length;
  return `<div class="card todo-card">
    <div class="card-head">
      <h3>个人待办</h3>
      <span class="sub">${total ? `${done} / ${total} 已完成` : '随手记，不参与算分'}</span>
    </div>
    <div class="card-body stack-sm">
      <div class="todo-add">
        <input class="todo-input" maxlength="${TODO_MAX}"
          placeholder="加一条待办，回车保存（${TODO_MAX} 字内）" />
        <button class="btn primary sm" data-todo-add>添加</button>
      </div>
      <div class="todo-list">${todoListHtml()}</div>
    </div>
  </div>`;
}

async function refreshTodos(root) {
  await loadTodos();
  const card = root.querySelector('.todo-card');
  if (!card) return;
  const total = todos.length;
  const done = todos.filter((t) => t.done).length;
  const sub = card.querySelector('.card-head .sub');
  if (sub) sub.textContent = total ? `${done} / ${total} 已完成` : '随手记，不参与算分';
  const list = card.querySelector('.todo-list');
  if (list) list.innerHTML = todoListHtml();
}

async function addTodo(root) {
  const input = root.querySelector('.todo-add .todo-input');
  if (!input) return;
  const text = (input.value || '').trim();
  if (!text) { input.focus(); return; }
  const res = await api.post('/api/todos', { text });
  if (!res.ok) return toast(res.error.message, 'err');
  input.value = '';
  await refreshTodos(root);
  root.querySelector('.todo-add .todo-input')?.focus();
}

function editTodo(root, id) {
  const span = root.querySelector(`[data-edit-todo="${id}"]`);
  const item = todos.find((t) => t.id === id);
  if (!span || !item) return;
  const input = document.createElement('input');
  input.className = 'todo-input inline';
  input.maxLength = TODO_MAX;
  input.value = item.text;
  span.replaceWith(input);
  input.focus();
  input.select();
  let closed = false;
  const finish = async (save) => {
    if (closed) return;
    closed = true;
    const text = input.value.trim();
    if (save && text && text !== item.text) {
      const res = await api.patch(`/api/todos/${id}`, { text });
      if (!res.ok) toast(res.error.message, 'err');
    }
    await refreshTodos(root);
  };
  input.onblur = () => finish(true);
  input.onkeydown = (ev) => {
    if (ev.key === 'Enter') { ev.preventDefault(); ev.stopPropagation(); finish(true); }
    else if (ev.key === 'Escape') { ev.preventDefault(); ev.stopPropagation(); finish(false); }
  };
}

function bindTodo(root) {
  const card = root.querySelector('.todo-card');
  if (!card) return;
  card.addEventListener('click', async (e) => {
    if (e.target.closest('[data-todo-add]')) { await addTodo(root); return; }
    const toggle = e.target.closest('[data-toggle]');
    if (toggle) {
      const res = await api.patch(`/api/todos/${toggle.dataset.toggle}`, { done: toggle.checked });
      if (!res.ok) return toast(res.error.message, 'err');
      await refreshTodos(root);
      return;
    }
    const del = e.target.closest('[data-del-todo]');
    if (del) {
      const res = await api.del(`/api/todos/${del.dataset.delTodo}`);
      if (!res.ok) return toast(res.error.message, 'err');
      await refreshTodos(root);
      return;
    }
    const edit = e.target.closest('[data-edit-todo]');
    if (edit) editTodo(root, Number(edit.dataset.editTodo));
  });
  // 只有顶部的「添加」输入框走这条；行内编辑有 stopPropagation，不会重复提交
  card.addEventListener('keydown', (e) => {
    if (e.target.classList.contains('todo-input') && !e.target.classList.contains('inline')
        && e.key === 'Enter') {
      e.preventDefault();
      addTodo(root);
    }
  });
}

function recentCard(d) {
  const items = d.recent.map((r) => `
    <div class="recent-item">
      <span class="dot" style="background:${esc(r.color)}"></span>
      <span class="truncate grow">${esc(r.title)}</span>
      <span class="badge ${r.status === 2 ? 'green' : 'amber'}">${r.status === 2 ? '已掌握' : '学习中'}</span>
      <span class="when">${relTime(r.updated_at)}</span>
    </div>`).join('');

  return `
  <div class="card">
    <div class="card-head"><h3>最近标记</h3><span class="sub">最近 6 条</span></div>
    <div class="card-body" style="padding-top:8px">
      ${items || '<div class="empty" style="padding:30px 0"><div class="ico">☑</div>还没有标记过知识点</div>'}
    </div>
  </div>`;
}

/** 整体得分折线图：Y 轴自适应，低分段也能看清变化。 */
function progressSvg(items) {
  const W = 680, H = 190, L = 44, R = 18, T = 14, B = 30;
  const pw = W - L - R, ph = H - T - B;
  const scores = items.map((x) => Number(x.overall) || 0);
  let lo = Math.max(0, Math.min(...scores) - 4);
  let hi = Math.min(100, Math.max(...scores) + 4);
  if (hi - lo < 20) hi = Math.min(100, lo + 20);
  if (hi - lo < 20) lo = Math.max(0, hi - 20);
  const n = items.length;
  const xOf = (i) => (n === 1 ? L + pw / 2 : L + (i / (n - 1)) * pw);
  const yOf = (s) => T + ((hi - s) / (hi - lo)) * ph;
  const pts = items.map((it, i) => [xOf(i), yOf(Number(it.overall) || 0)]);
  const line = pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(' ');
  const base = (T + ph).toFixed(1);
  const area = `${L},${base} ${line} ${(L + pw).toFixed(1)},${base}`;
  const grid = Array.from({ length: 5 }, (_, i) => {
    const v = lo + ((hi - lo) * i) / 4;
    return `<line x1="${L}" y1="${yOf(v).toFixed(1)}" x2="${L + pw}" y2="${yOf(v).toFixed(1)}"
          stroke="#E7EBF3" stroke-width="1"/>
    <text x="${L - 8}" y="${(yOf(v) + 3.5).toFixed(1)}" text-anchor="end"
          font-size="10" fill="#8B96AB">${Math.round(v)}</text>`;
  }).join('');
  const pass = (lo <= 60 && 60 <= hi) ? `
    <line x1="${L}" y1="${yOf(60).toFixed(1)}" x2="${L + pw}" y2="${yOf(60).toFixed(1)}"
          stroke="#DF8B26" stroke-width="1.2" stroke-dasharray="5 4" opacity=".85"/>
    <text x="${L + pw}" y="${(yOf(60) - 5).toFixed(1)}" text-anchor="end"
          font-size="10" fill="#DF8B26">胜任线 60</text>` : '';
  const dots = pts.map(([x, y], i) => {
    const it = items[i];
    const label = `${it.day}：${it.overall} 分 · 已掌握 ${it.done}/${it.total} · `
      + `${it.source === 'backup' ? '由自动备份还原' : '实时记录'}`;
    return `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3.8" fill="#FFFFFF"
      stroke="#4C6FFF" stroke-width="2.2"><title>${esc(label)}</title></circle>`;
  }).join('');
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="整体得分学习进步折线图">
    <defs><linearGradient id="progressFill" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#4C6FFF" stop-opacity=".20"/>
      <stop offset="100%" stop-color="#4C6FFF" stop-opacity="0"/>
    </linearGradient></defs>
    ${grid}${pass}
    <polygon points="${area}" fill="url(#progressFill)"/>
    <polyline points="${line}" fill="none" stroke="#4C6FFF" stroke-width="2.5"
      stroke-linejoin="round" stroke-linecap="round"/>
    ${dots}
    <text x="${L}" y="${H - 8}" font-size="10" fill="#8B96AB">${esc(String(items[0].day).slice(5))}</text>
    <text x="${L + pw}" y="${H - 8}" text-anchor="end" font-size="10" fill="#8B96AB">${esc(String(items[n - 1].day).slice(5))}</text>
  </svg>`;
}

function progressCard() {
  const d = trend;
  const items = (d && d.items) || [];
  const head = `<div class="card-head">
      <h3>学习进步</h3>
      <span class="sub">整体得分 · 最近 ${d ? d.count : 0} 天</span>
    </div>`;
  if (!items.length) {
    return `<div class="card">${head}<div class="trend-note">
      从今天开始记录整体得分。每标记一个知识点、每过一天都会留下一个点，
      用来看自己是真在进步，还是原地踏步。
    </div></div>`;
  }
  const delta = d.delta;
  const dColor = delta === null || delta === 0 ? 'var(--text-2)'
    : delta > 0 ? 'var(--green)' : '#B23A55';
  const summary = items.length >= 2
    ? `从 ${esc(String(items[0].day).slice(5))} 到 ${esc(String(items[items.length - 1].day).slice(5))}：
       已掌握 <b>${d.done_first} → ${d.done_last}</b> 个知识点（${d.done_delta >= 0 ? '+' : ''}${d.done_delta}），
       整体得分 <b>${d.first} → ${d.last}</b>。
       ${items[0].source === 'backup' ? '起点由当时的自动备份还原，不是估算值。' : ''}`
    : '刚记下第一个点，明天再标记几个知识点就能看到曲线了。';
  return `<div class="card">
    ${head}
    <div class="trend-chart">${progressSvg(items)}</div>
    <div class="trend-stats">
      <div><span class="k">起点</span><b>${d.first}</b></div>
      <div><span class="k">现在</span><b style="color:var(--primary-deep)">${d.last}</b></div>
      <div><span class="k">提升</span><b style="color:${dColor}">${delta === null ? '—' : (delta > 0 ? '+' : '') + delta}</b></div>
      <div><span class="k">已掌握</span><b>${d.done_last}<small> 个</small></b></div>
      <div><span class="k">记录</span><b>${d.count}<small> 天</small></b></div>
    </div>
    <div class="trend-note">${summary}</div>
  </div>`;
}

export async function render(root) {
  await Promise.all([store.loadDashboard(), loadTrend(), loadTodos()]);
  const d = store.dashboard;
  syncSidebar();

  root.innerHTML = `
    <div class="page stack">
      ${hero(d)}
      ${progressCard()}
      ${domains(d)}
      <div class="grid-2">
        <div class="stack">
          ${focusCard(d)}
          ${todoCard()}
        </div>
        ${recentCard(d)}
      </div>
    </div>`;

  root.querySelectorAll('[data-open]').forEach((el) => {
    el.onclick = () => {
      const p = d.next_point;
      if (el.dataset.open === 'point') go('points', { tech: p.tech_id, pointCode: p.code });
      else go('library', { techId: p.tech_id, tab: el.dataset.open });
    };
  });

  bindTodo(root);
}
