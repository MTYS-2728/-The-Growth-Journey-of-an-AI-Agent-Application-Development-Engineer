/* 知识点清单：按技术栈分组，一行一个知识点，三态点选 */
import { api } from '../api.js';
import { store } from '../store.js';
import {
  esc, fmtPct, debounce, toast, triControl, STATUS_LABELS,
} from '../utils.js';
import { formDialog, pickDialog, confirmDanger } from '../ui.js';
import { go } from '../nav.js';
import { syncSidebar } from '../shell.js';

export const title = '知识点';
export const subtitle = '按技术栈归类，点一下就能标记完成情况';

const filters = { domain: '', tech: '', status: '', q: '' };
const collapsed = new Set();
let items = [];
let listRoot = null;

const IMPORTANCE = { 1: '了解', 2: '常用', 3: '核心' };

function domainOptions() {
  const domains = store.dashboard?.domains || [];
  return ['<option value="">全部领域</option>'].concat(
    domains.map((d) => `<option value="${d.key}" ${filters.domain === d.key ? 'selected' : ''}>${esc(d.label)}</option>`),
  ).join('');
}

function techOptions() {
  const techs = (store.dashboard?.techs || []).filter(
    (t) => !filters.domain || t.domain === filters.domain,
  );
  const opts = techs.map((t) =>
    `<option value="${t.id}" ${String(filters.tech) === String(t.id) ? 'selected' : ''}>${esc(t.name)}</option>`).join('');
  return `<option value="">全部技术栈</option>${opts}`;
}

function statusOptions() {
  return ['<option value="">全部状态</option>'].concat(
    STATUS_LABELS.map((label, value) =>
      `<option value="${value}" ${String(filters.status) === String(value) ? 'selected' : ''}>${label}</option>`),
  ).join('');
}

function groupByTech() {
  const map = new Map();
  items.forEach((item) => {
    if (!map.has(item.tech_id)) {
      map.set(item.tech_id, {
        id: item.tech_id,
        name: item.tech_name,
        color: item.color,
        points: [],
      });
    }
    map.get(item.tech_id).points.push(item);
  });
  return [...map.values()];
}

function pointRow(point) {
  return `
  <div class="point-row ${point.status === 2 ? 'done' : ''}" data-id="${point.id}">
    <div class="info">
      <div class="title">
        <span>${esc(point.title)}</span>
        <span class="tag-imp ${point.source === 'extra' ? 'extra' : ''}">${esc(IMPORTANCE[point.importance] || '')}</span>
        <button class="diff-chip d${point.difficulty}" data-diff="${point.id}" title="点击调整学习难度">
          难度 ${point.difficulty}
        </button>
        <button class="diff-chip" data-edit="${point.id}" title="编辑描述、所属技术栈、重要度">编辑</button>
      </div>
      ${point.detail ? `<div class="detail">${esc(point.detail)}</div>` : ''}
    </div>
    ${point.source === 'custom' ? '<button class="del" data-del="' + point.id + '" title="删除">×</button>' : ''}
    ${triControl(point.id, point.status)}
  </div>`;
}

function techGroup(group) {
  const total = group.points.length;
  const done = group.points.filter((p) => p.status === 2).length;
  const pct = total ? done / total : 0;
  const isCollapsed = collapsed.has(group.id);
  return `
  <div class="tech-group ${isCollapsed ? 'collapsed' : ''}" data-tech="${group.id}">
    <div class="tech-head">
      <span class="caret">▼</span>
      <span class="dot" style="background:${esc(group.color)}"></span>
      <h3>${esc(group.name)}</h3>
      <span class="cnt">${done}/${total}</span>
      <div class="bar"><i style="width:${(pct * 100).toFixed(1)}%;background:${esc(group.color)}"></i></div>
      <span class="pct">${fmtPct(pct)}</span>
      <button class="btn sm" data-tech-doc="${group.id}" title="打开这个技术栈的资料">◧ 资料</button>
      <button class="btn sm" data-tech-edit="${group.id}" title="重命名 / 编辑简介">编辑</button>
      <button class="btn sm" data-all="${group.id}" title="把该技术栈全部标记为已掌握">全部掌握</button>
    </div>
    <div class="tech-body">
      ${group.points.map(pointRow).join('')}
    </div>
  </div>`;
}

const seenGroups = new Set();

function paint(container) {
  const groups = groupByTech();
  if (!groups.length) {
    container.innerHTML = '<div class="empty"><div class="ico">☑</div>没有符合条件的知识点</div>';
    return;
  }
  // 每个技术栈第一次出现时默认收起（含按领域/关键字筛选后新出现的），
  // 用户手动展开过的保持展开。
  groups.forEach((g) => {
    if (!seenGroups.has(g.id)) {
      collapsed.add(g.id);
      seenGroups.add(g.id);
    }
  });
  container.innerHTML = groups.map(techGroup).join('');
}

function bindList(container) {
  container.onclick = async (e) => {
    const techDocBtn = e.target.closest('[data-tech-doc]');
    if (techDocBtn) {
      e.stopPropagation();
      go('library', { techId: Number(techDocBtn.dataset.techDoc) });
      return;
    }

    const techEditBtn = e.target.closest('[data-tech-edit]');
    if (techEditBtn) {
      e.stopPropagation();
      await editTechGroup(container, Number(techEditBtn.dataset.techEdit));
      return;
    }

    const triBtn = e.target.closest('.tri button');
    if (triBtn) {
      e.stopPropagation();
      const pointId = Number(triBtn.closest('.tri').dataset.point);
      const status = Number(triBtn.dataset.status);
      const res = await api.post(`/api/points/${pointId}/status`, { status });
      if (!res.ok) return toast(res.error.message, 'err');
      const item = items.find((i) => i.id === pointId);
      if (item) item.status = status;
      paint(container);
      store.loadDashboard().then(syncSidebar);
      return;
    }

    const diffBtn = e.target.closest('[data-diff]');
    if (diffBtn) {
      e.stopPropagation();
      const id = Number(diffBtn.dataset.diff);
      const item = items.find((i) => i.id === id);
      const picked = await pickDialog({
        title: '调整学习难度',
        hint: '难度会影响该知识点在评分中的权重',
        options: [1, 2, 3, 4, 5].map((n) => ({
          value: n,
          label: `${n} 级`,
          desc: ['极易上手', '比较简单', '需要练习', '需要长期实践', '业内公认难'][n - 1],
          active: item && item.difficulty === n,
        })),
      });
      if (picked === null) return;
      const res = await api.patch(`/api/points/${id}`, { difficulty: Number(picked) });
      if (!res.ok) return toast(res.error.message, 'err');
      if (item) item.difficulty = Number(picked);
      paint(container);
      store.loadDashboard().then(syncSidebar);
      return;
    }

    const editBtn = e.target.closest('[data-edit]');
    if (editBtn) {
      e.stopPropagation();
      await editPoint(container, Number(editBtn.dataset.edit));
      return;
    }

    const delBtn = e.target.closest('[data-del]');
    if (delBtn) {
      e.stopPropagation();
      const ok = await confirmDanger({
        title: '删除这个知识点？',
        message: '只会删除你自己新增的知识点，内置清单不受影响；资料与笔记挂在技术栈上，不会受影响。',
        confirmText: '删除',
      });
      if (!ok) return;
      const res = await api.del(`/api/points/${delBtn.dataset.del}`);
      if (!res.ok) return toast(res.error.message, 'err');
      toast('已删除', 'ok');
      await reload(container);
      return;
    }

    const allBtn = e.target.closest('[data-all]');
    if (allBtn) {
      e.stopPropagation();
      const techId = Number(allBtn.dataset.all);
      const res = await api.post(`/api/techs/${techId}/status`, { status: 2 });
      if (!res.ok) return toast(res.error.message, 'err');
      toast(`已标记 ${res.data.changed} 个知识点`, 'ok');
      await reload(container);
      return;
    }

    const head = e.target.closest('.tech-head');
    if (head) {
      const group = head.parentElement;
      const techId = Number(group.dataset.tech);
      if (collapsed.has(techId)) collapsed.delete(techId);
      else collapsed.add(techId);
      paint(container);
    }
  };
}

async function reload(container) {
  const query = { domain: filters.domain, tech: filters.tech, status: filters.status, q: filters.q };
  const res = await api.get('/api/points', query);
  if (!res.ok) return toast(res.error.message, 'err');
  items = res.data.items;
  paint(container);
  const counter = document.querySelector('#filter-count');
  if (counter) counter.textContent = `共 ${items.length} 个知识点`;
  await store.loadDashboard();
  syncSidebar();
}

async function editTechGroup(container, techId) {
  const tech = (store.dashboard?.techs || []).find((t) => t.id === techId);
  if (!tech) return;
  const out = await formDialog({
    title: `编辑技术栈：${tech.name}`,
    submitText: '保存',
    fields: [
      { key: 'name', label: '名称', value: tech.name },
      { key: 'intro', label: '简介（一句话说明它解决什么问题，可留空）', type: 'textarea',
        value: tech.intro || '', placeholder: '例：主流 Agent 编排框架，用状态图描述多步流程' },
    ],
  });
  if (!out) return;
  const res = await api.put(`/api/techs/${techId}`, out);
  if (!res.ok) return toast(res.error.message, 'err');
  toast(out.name && out.name !== tech.name ? '已重命名，资料目录也一起改了' : '已保存', 'ok');
  await reload(container);
}

async function editPoint(container, pointId) {
  const item = items.find((i) => i.id === pointId);
  if (!item) return;
  const techs = store.dashboard?.techs || [];
  const domains = store.dashboard?.domains || [];
  const grouped = domains.map((d) => {
    const list = techs.filter((t) => t.domain === d.key);
    if (!list.length) return '';
    return `<optgroup label="${esc(d.label)}">
      ${list.map((t) => `<option value="${t.id}" ${t.id === item.tech_id ? 'selected' : ''}>${esc(t.name)}</option>`).join('')}
    </optgroup>`;
  }).join('');

  const out = await formDialog({
    title: '编辑知识点',
    submitText: '保存修改',
    fields: [
      { key: 'title', label: '知识点名称', value: item.title },
      { key: 'detail', label: '一句话描述', type: 'textarea', value: item.detail || '',
        placeholder: '它解决什么问题、坑在哪' },
      { key: 'tech_id', label: '所属技术栈（决定所属领域）', type: 'select', value: item.tech_id,
        options: techs.map((t) => ({ value: t.id, label: `${t.domain_label} / ${t.name}` })) },
      { key: 'importance', label: '重要度', type: 'select', value: item.importance,
        options: [{ value: 1, label: '了解' }, { value: 2, label: '常用' }, { value: 3, label: '核心' }] },
      { key: 'difficulty', label: '难度', type: 'select', value: item.difficulty,
        options: [1, 2, 3, 4, 5].map((n) => ({ value: n, label: `${n} 级` })) },
    ],
  });
  if (!out) return;
  if (!out.title) return toast('名称不能为空', 'err');

  const res = await api.patch(`/api/points/${pointId}`, {
    title: out.title,
    detail: out.detail,
    tech_id: Number(out.tech_id),
    importance: Number(out.importance),
    difficulty: Number(out.difficulty),
  });
  if (!res.ok) return toast(res.error.message, 'err');
  toast('已保存', 'ok');
  await reload(container);
}

async function addPoint(container) {
  const techs = store.dashboard?.techs || [];
  const result = await formDialog({
    title: '新增知识点',
    submitText: '添加',
    fields: [
      {
        key: 'tech_id', label: '所属技术栈 *', type: 'select',
        value: filters.tech || techs[0]?.id,
        options: techs.map((t) => ({ value: t.id, label: `${t.domain_label} / ${t.name}` })),
      },
      { key: 'title', label: '知识点名称 *', placeholder: '例如：RAG 的召回率怎么评估' },
      { key: 'detail', label: '一句话说明', type: 'textarea', placeholder: '可选：它解决什么问题、坑在哪' },
      {
        key: 'importance', label: '重要度', type: 'select', value: '2',
        options: [{ value: 1, label: '了解' }, { value: 2, label: '常用' }, { value: 3, label: '核心' }],
      },
      {
        key: 'difficulty', label: '难度', type: 'select', value: '3',
        options: [1, 2, 3, 4, 5].map((n) => ({ value: n, label: `${n} 级` })),
      },
    ],
  });
  if (!result) return;
  if (!result.title) return toast('知识点名称不能为空', 'err');
  const res = await api.post('/api/points', {
    tech_id: Number(result.tech_id),
    title: result.title,
    detail: result.detail,
    importance: Number(result.importance),
    difficulty: Number(result.difficulty),
  });
  if (!res.ok) return toast(res.error.message, 'err');
  toast('已添加', 'ok');
  await store.loadMeta();
  await reload(container);
}

export async function render(root, params = {}) {
  if (!store.dashboard) await store.loadDashboard();
  if (params.tech) {
    filters.tech = String(params.tech);
    if (params.pointCode) Object.assign(filters, { q: '', status: '' });
    filters.domain = '';
  }
  listRoot = root;

  root.innerHTML = `
    <div class="page">
      <div class="filter-bar">
        <div class="search"><input class="input" id="f-q" placeholder="搜索知识点 / 技术栈" value="${esc(filters.q)}" /></div>
        <select class="select" id="f-domain">${domainOptions()}</select>
        <select class="select" id="f-tech">${techOptions()}</select>
        <select class="select" id="f-status">${statusOptions()}</select>
        <span class="badge gray lg" id="filter-count" style="margin-left:auto">—</span>
        <button class="btn primary" id="btn-add">＋ 新增知识点</button>
      </div>
      <div class="stack-sm" id="point-list"></div>
    </div>`;

  const list = root.querySelector('#point-list');
  bindList(list);

  root.querySelector('#f-q').addEventListener('input', debounce((e) => {
    filters.q = e.target.value.trim();
    reload(list);
  }, 260));

  root.querySelector('#f-domain').addEventListener('change', (e) => {
    filters.domain = e.target.value;
    filters.tech = '';
    root.querySelector('#f-tech').innerHTML = techOptions();
    reload(list);
  });

  root.querySelector('#f-tech').addEventListener('change', (e) => {
    filters.tech = e.target.value;
    reload(list);
  });

  root.querySelector('#f-status').addEventListener('change', (e) => {
    filters.status = e.target.value;
    reload(list);
  });

  root.querySelector('#btn-add').addEventListener('click', () => addPoint(list));

  await reload(list);
  if (params.pointCode) {
    const point = items.find((p) => p.code === params.pointCode);
    if (!point) return toast('这条学习记录已删除或归档', 'err');
    collapsed.delete(point.tech_id);
    paint(list);
    const row = list.querySelector(`[data-id="${point.id}"]`);
    row.tabIndex = -1;
    row.focus({ preventScroll: true });
    row.scrollIntoView({ block: 'center' });
  }
}
