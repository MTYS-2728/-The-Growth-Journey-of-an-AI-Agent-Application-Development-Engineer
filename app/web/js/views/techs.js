/* 技术栈：按领域分组；学习状态 / 重要度 / 难度都在技术栈上；领域与技术栈都能调顺序 */
import { api } from '../api.js';
import { store } from '../store.js';
import { esc, fmtScore, fmtPct, toast, debounce } from '../utils.js';
import { formDialog, confirmDanger } from '../ui.js';
import { syncSidebar } from '../shell.js';
import { go } from '../nav.js';

export const title = '技术栈';
export const subtitle = '按领域分组；三态标记学习进度，箭头可以调顺序';

let allGroups = [];
let allTechs = [];
const view = { domain: '', q: '' };

const COLORS = [
  { value: '#5B7CFF', label: '靛蓝' },
  { value: '#23A998', label: '青绿' },
  { value: '#3E9BD6', label: '天蓝' },
  { value: '#DE5F86', label: '玫红' },
  { value: '#8367E8', label: '紫罗兰' },
  { value: '#6FA36B', label: '草绿' },
  { value: '#E08A4B', label: '橙色' },
  { value: '#4FB6A5', label: '薄荷' },
];
const STATUS = [
  { value: 0, label: '未开始', cls: 'wait' },
  { value: 1, label: '学习中', cls: 'doing' },
  { value: 2, label: '已掌握', cls: 'done' },
];
const IMP_LABEL = { 1: '了解', 2: '常用', 3: '核心' };

function statusSwitch(tech) {
  const cur = STATUS[tech.status] ? tech.status : 0;
  return `<div class="tech-status" role="group" aria-label="学习状态">${STATUS.map((s) => `
    <button class="ts-btn ${s.cls} ${cur === s.value ? 'on' : ''}" data-status="${s.value}"
            data-tech="${tech.id}" title="标记为「${s.label}」">${s.label}</button>`).join('')}</div>`;
}

function techCard(tech, idx, count) {
  const st = STATUS[tech.status] || STATUS[0];
  return `
  <div class="tech-card is-${st.cls}" data-tech="${tech.id}">
    <div class="name">
      <span style="width:9px;height:9px;border-radius:99px;background:${esc(tech.color)};flex-shrink:0"></span>
      <span class="truncate" title="${esc(tech.name)}">${esc(tech.name)}</span>
      <span class="grow"></span>
      <button class="icon-btn xs" data-move-tech="-1" data-tech="${tech.id}" title="在领域内前移"
              ${idx === 0 ? 'disabled' : ''}>↑</button>
      <button class="icon-btn xs" data-move-tech="1" data-tech="${tech.id}" title="在领域内后移"
              ${idx === count - 1 ? 'disabled' : ''}>↓</button>
      <button class="icon-btn xs danger" data-del="${tech.id}" title="删除这个技术栈">×</button>
    </div>
    <div class="nums"><b>${fmtScore(tech.score)}</b><span>分 · ${esc(IMP_LABEL[tech.importance] || '常用')} · 难度 ${tech.difficulty}/5</span></div>
    ${statusSwitch(tech)}
    <div class="act">
      <button class="btn sm" data-open="${tech.id}">资料</button>
      <button class="btn sm" data-edit-tech="${tech.id}">编辑</button>
    </div>
  </div>`;
}

function domainBlock(group, idx, total) {
  const body = group.items.length
    ? `<div class="tech-grid">${group.items.map((t, i) => techCard(t, i, group.items.length)).join('')}
        ${''}</div>`
    : `<div class="empty" style="padding:26px 0"><div class="ico">◫</div>
         这个领域还没有技术栈，点右上角「新增技术栈」挂进来</div>`;
  return `
  <div class="dim-block" data-domain="${esc(group.key)}">
    <div class="dim-head">
      <span class="dot" style="background:${esc(group.color)}"></span>
      <h3>${esc(group.label)}</h3>
      <span class="badge gray">${group.tech_count} 个技术栈 · ${group.done}/${group.total} 已掌握</span>
      <div class="bar"><i style="width:${fmtPct(group.progress)};background:${esc(group.color)}"></i></div>
      <span class="pct">${fmtPct(group.progress)}</span>
      <button class="icon-btn xs" data-move-domain="-1" data-domain="${esc(group.key)}"
              title="领域上移" ${idx === 0 ? 'disabled' : ''}>↑</button>
      <button class="icon-btn xs" data-move-domain="1" data-domain="${esc(group.key)}"
              title="领域下移" ${idx === total - 1 ? 'disabled' : ''}>↓</button>
      <button class="btn sm" data-edit-domain="${esc(group.key)}" title="重命名 / 编辑简介">编辑</button>
      ${group.source === 'custom'
        ? `<button class="icon-del" data-del-domain="${esc(group.key)}" title="删除这个领域">×</button>`
        : ''}
    </div>
    ${body}
  </div>`;
}

async function load(root) {
  const res = await api.get('/api/techs');
  if (!res.ok) return toast(res.error.message, 'err');
  store.techs = res.data.techs;
  allGroups = res.data.groups;
  allTechs = res.data.techs;
  renderBody(root);
}

function renderBody(root) {
  const body = root.querySelector('#tech-body');
  if (!body) return;
  const q = view.q.trim().toLowerCase();
  const groups = allGroups
    .filter((g) => !view.domain || g.key === view.domain)
    .map((g) => ({ ...g, items: q ? g.items.filter((t) => t.name.toLowerCase().includes(q)) : g.items }))
    .filter((g) => !q || g.items.length);
  body.innerHTML = groups.length
    ? groups.map((g, i) => domainBlock(g, i, groups.length)).join('')
    : '<div class="empty" style="padding:40px 0"><div class="ico">⌕</div>没有匹配的技术栈</div>';
  const counter = root.querySelector('#domain-count');
  if (counter) counter.textContent = `${allGroups.length} 个领域 · ${allTechs.length} 个技术栈`;
}

async function addDomain(root) {
  const result = await formDialog({
    title: '新增领域',
    submitText: '创建领域',
    fields: [
      { key: 'name', label: '领域名称 *', placeholder: '例如：云原生、数据工程、前端开发' },
      { key: 'color', label: '主题色', type: 'select', value: COLORS[0].value, options: COLORS },
    ],
  });
  if (!result) return;
  if (!result.name) return toast('领域名称不能为空', 'err');
  const res = await api.post('/api/domains', { name: result.name, color: result.color });
  if (!res.ok) return toast(res.error.message, 'err');
  toast(`已创建领域「${result.name}」`, 'ok');
  await store.loadMeta();
  await store.loadDashboard();
  syncSidebar();
  await load(root);
}

async function addTech(root) {
  const domains = store.dashboard?.domains || [];
  const result = await formDialog({
    title: '新增技术栈',
    submitText: '添加',
    fields: [
      {
        key: 'domain', label: '所属领域 *', type: 'select',
        value: view.domain || domains[0]?.key,
        options: domains.map((d) => ({ value: d.key, label: d.label })),
      },
      { key: 'name', label: '技术栈名称 *', placeholder: '例如：AutoGen、Kubernetes、Dify' },
      { key: 'importance', label: '岗位重要度', type: 'select', value: 2,
        options: [1, 2, 3].map((v) => ({ value: v, label: `${IMP_LABEL[v]}（${v}）` })) },
      { key: 'difficulty', label: '学习难度', type: 'select', value: 3,
        options: [1, 2, 3, 4, 5].map((v) => ({ value: v, label: `${v} / 5` })) },
      { key: 'intro', label: '简介（一句话说明它解决什么问题）', type: 'textarea',
        placeholder: '例：主流 Agent 编排框架，用状态图描述多步流程' },
    ],
  });
  if (!result) return;
  if (!result.name) return toast('技术栈名称不能为空', 'err');
  const res = await api.post('/api/techs', {
    name: result.name, domain: result.domain,
    importance: Number(result.importance || 2), difficulty: Number(result.difficulty || 3),
    intro: result.intro || '',
  });
  if (!res.ok) return toast(res.error.message, 'err');
  toast(`已添加「${result.name}」`, 'ok');
  await store.loadMeta();
  await store.loadDashboard();
  syncSidebar();
  await load(root);
}

async function editTechDialog(root, techId) {
  const tech = allTechs.find((t) => t.id === techId);
  if (!tech) return;
  const out = await formDialog({
    title: `编辑技术栈：${tech.name}`,
    submitText: '保存',
    fields: [
      { key: 'name', label: '名称', value: tech.name },
      { key: 'importance', label: '岗位重要度', type: 'select', value: tech.importance || 2,
        options: [1, 2, 3].map((v) => ({ value: v, label: `${IMP_LABEL[v]}（${v}）` })) },
      { key: 'difficulty', label: '学习难度', type: 'select', value: tech.difficulty || 3,
        options: [1, 2, 3, 4, 5].map((v) => ({ value: v, label: `${v} / 5` })) },
      { key: 'intro', label: '简介（一句话说明它解决什么问题）', type: 'textarea',
        value: tech.intro || '', placeholder: '例：主流 Agent 编排框架，用状态图描述多步流程' },
    ],
  });
  if (!out) return;
  const res = await api.put(`/api/techs/${techId}`, {
    name: out.name,
    importance: Number(out.importance || 2),
    difficulty: Number(out.difficulty || 3),
    intro: out.intro || '',
  });
  if (!res.ok) return toast(res.error.message, 'err');
  toast(out.name && out.name !== tech.name ? '已重命名，资料目录一起改了' : '已保存', 'ok');
  await store.loadDashboard();
  syncSidebar();
  await load(root);
}

async function editDomainDialog(root, code) {
  const meta = await api.get('/api/domains');
  const dom = meta.ok ? meta.data.items.find((d) => d.code === code) : null;
  if (!dom) return toast('领域不存在', 'err');
  const out = await formDialog({
    title: `编辑领域：${dom.name}`,
    submitText: '保存',
    fields: [
      { key: 'name', label: '名称', value: dom.name },
      { key: 'color', label: '主题色', type: 'select', value: dom.color, options: COLORS },
      { key: 'intro', label: '简介（这个领域主要解决什么）', type: 'textarea',
        value: dom.intro || '', placeholder: '例：把大模型能力封装成可上线的产品' },
    ],
  });
  if (!out) return;
  const res = await api.put(`/api/domains/${encodeURIComponent(code)}`, out);
  if (!res.ok) return toast(res.error.message, 'err');
  toast('已保存', 'ok');
  await store.loadMeta();
  await store.loadDashboard();
  syncSidebar();
  await load(root);
}

async function setStatus(root, techId, status) {
  const res = await api.post(`/api/techs/${techId}/status`, { status });
  if (!res.ok) return toast(res.error.message, 'err');
  await store.loadDashboard();
  syncSidebar();
  await load(root);
}

async function moveTech(root, techId, dir) {
  const group = allGroups.find((g) => g.items.some((t) => t.id === techId));
  if (!group) return;
  const items = group.items.map((t) => t.id);
  const i = items.indexOf(techId);
  const j = i + dir;
  if (i < 0 || j < 0 || j >= items.length) return;
  [items[i], items[j]] = [items[j], items[i]];
  const ordered = [];
  allGroups.forEach((g) => {
    if (g.key === group.key) ordered.push(...items);
    else ordered.push(...g.items.map((t) => t.id));
  });
  const res = await api.post('/api/techs/reorder', { ids: ordered });
  if (!res.ok) return toast(res.error.message, 'err');
  await store.loadDashboard();
  syncSidebar();
  await load(root);
}

async function moveDomain(root, code, dir) {
  const codes = allGroups.map((g) => g.key);
  const i = codes.indexOf(code);
  const j = i + dir;
  if (i < 0 || j < 0 || j >= codes.length) return;
  [codes[i], codes[j]] = [codes[j], codes[i]];
  const res = await api.post('/api/domains/reorder', { codes });
  if (!res.ok) return toast(res.error.message, 'err');
  await store.loadMeta();
  await store.loadDashboard();
  syncSidebar();
  await load(root);
}

function bind(root) {
  root.querySelector('#tech-body').onclick = async (e) => {
    const statusBtn = e.target.closest('[data-status][data-tech]');
    if (statusBtn) {
      e.stopPropagation();
      await setStatus(root, Number(statusBtn.dataset.tech), Number(statusBtn.dataset.status));
      return;
    }

    const moveTechBtn = e.target.closest('[data-move-tech]');
    if (moveTechBtn) {
      e.stopPropagation();
      if (moveTechBtn.disabled) return;
      await moveTech(root, Number(moveTechBtn.dataset.tech), Number(moveTechBtn.dataset.moveTech));
      return;
    }

    const moveDomainBtn = e.target.closest('[data-move-domain]');
    if (moveDomainBtn) {
      e.stopPropagation();
      if (moveDomainBtn.disabled) return;
      await moveDomain(root, moveDomainBtn.dataset.domain, Number(moveDomainBtn.dataset.moveDomain));
      return;
    }

    const editTech = e.target.closest('[data-edit-tech]');
    if (editTech) {
      e.stopPropagation();
      await editTechDialog(root, Number(editTech.dataset.editTech));
      return;
    }

    const editDomain = e.target.closest('[data-edit-domain]');
    if (editDomain) {
      e.stopPropagation();
      await editDomainDialog(root, editDomain.dataset.editDomain);
      return;
    }

    const delTech = e.target.closest('[data-del]');
    if (delTech) {
      e.stopPropagation();
      const ok = await confirmDanger({
        title: '删除这个技术栈？',
        message: '技术栈会从清单移除，资料文件会移到「未分类/已删除技术栈」保留，需要时可以重新建回来。',
        confirmText: '删除技术栈',
      });
      if (!ok) return;
      const res = await api.del(`/api/techs/${delTech.dataset.del}`);
      if (!res.ok) return toast(res.error.message, 'err');
      toast('已删除', 'ok');
      await store.loadMeta();
      await store.loadDashboard();
      syncSidebar();
      await load(root);
      return;
    }

    const delDomain = e.target.closest('[data-del-domain]');
    if (delDomain) {
      e.stopPropagation();
      const code = delDomain.dataset.delDomain;
      const group = (store.dashboard?.domains || []).find((d) => d.key === code);
      const ok = await confirmDanger({
        title: `删除领域「${group?.label || code}」？`,
        message: '只删分类，不影响其他领域。若该领域下还有技术栈，需要先把它们删掉或移走。',
        confirmText: '删除领域',
      });
      if (!ok) return;
      const res = await api.del(`/api/domains/${encodeURIComponent(code)}`);
      if (!res.ok) return toast(res.error.message, 'err');
      toast('已删除领域', 'ok');
      await store.loadMeta();
      await store.loadDashboard();
      syncSidebar();
      await load(root);
      return;
    }

    const openBtn = e.target.closest('[data-open]');
    if (openBtn) {
      e.stopPropagation();
      go('library', { techId: Number(openBtn.dataset.open) });
    }
  };
}

export async function render(root) {
  if (!store.dashboard) await store.loadDashboard();
  root.innerHTML = `
    <div class="page">
      <div class="filter-bar">
        <span class="badge blue lg" id="domain-count">—</span>
        <span class="tiny muted">点三态按钮切换学习状态；↑↓ 调整领域与技术栈顺序</span>
        <select class="select" id="tech-domain-filter" style="width:150px;height:38px;margin-left:auto">
          <option value="">全部领域</option>
          ${(store.dashboard?.domains || []).map((d) => `<option value="${d.key}">${esc(d.label)}</option>`).join('')}
        </select>
        <input class="input" id="tech-search" placeholder="搜索技术栈" style="width:170px;height:38px" />
        <button class="btn" id="btn-add-domain">＋ 新增领域</button>
        <button class="btn primary" id="btn-add-tech">＋ 新增技术栈</button>
      </div>
      <div id="tech-body"></div>
    </div>`;
  root.querySelector('#tech-domain-filter').addEventListener('change', (e) => {
    view.domain = e.target.value;
    renderBody(root);
  });
  root.querySelector('#tech-search').addEventListener('input', debounce((e) => {
    view.q = e.target.value;
    renderBody(root);
  }, 200));
  root.querySelector('#btn-add-domain').addEventListener('click', () => addDomain(root));
  root.querySelector('#btn-add-tech').addEventListener('click', () => addTech(root));
  bind(root);
  await load(root);
}
