/* 技术栈：按领域分组，领域与技术栈都可自增自删 */
import { api } from '../api.js';
import { store } from '../store.js';
import { esc, fmtScore, fmtPct, toast, debounce } from '../utils.js';
import { formDialog, confirmDanger } from '../ui.js';
import { syncSidebar } from '../shell.js';
import { go } from '../nav.js';

export const title = '技术栈';
export const subtitle = '按领域分组，领域和技术栈都能自己加';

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

function techCard(tech) {
  return `
  <div class="tech-card" data-tech="${tech.id}">
    <div class="name">
      <span style="width:9px;height:9px;border-radius:99px;background:${esc(tech.color)};flex-shrink:0"></span>
      ${esc(tech.name)}
      ${tech.source === 'custom' ? `<button class="x" data-del="${tech.id}" title="删除">×</button>` : ''}
    </div>
    <div class="nums"><b>${fmtScore(tech.score)}</b><span>分 · ${tech.done}/${tech.total} 已掌握</span></div>
    <div class="bar"><i style="width:${(tech.progress * 100).toFixed(1)}%;background:${esc(tech.color)}"></i></div>
    <div class="foot">
      <span>完成率 ${fmtPct(tech.progress)}</span>
      <span>${tech.doing} 个在学</span>
    </div>
    <div class="act">
      <button class="btn sm" data-open="${tech.id}">看知识点</button>
      <button class="btn sm" data-all="${tech.id}">全掌握</button>
      <button class="btn sm" data-edit-tech="${tech.id}">编辑</button>
    </div>
  </div>`;
}

function domainBlock(group) {
  const body = group.items.length
    ? `<div class="tech-grid">${group.items.map(techCard).join('')}</div>`
    : `<div class="empty" style="padding:26px 0"><div class="ico">◫</div>
         这个领域还没有技术栈，点右上角「新增技术栈」挂进来</div>`;
  return `
  <div class="dim-block" data-domain="${esc(group.key)}">
    <div class="dim-head">
      <span class="dot" style="background:${esc(group.color)}"></span>
      <h3>${esc(group.label)}</h3>
      <span class="badge gray">${group.tech_count} 个技术栈 · ${group.done}/${group.total}</span>
      <div class="bar"><i style="width:${fmtPct(group.progress)};background:${esc(group.color)}"></i></div>
      <span class="pct">${fmtPct(group.progress)}</span>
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
    ? groups.map(domainBlock).join('')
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
        value: domains[0]?.key,
        options: domains.map((d) => ({ value: d.key, label: d.label })),
      },
      { key: 'name', label: '技术栈名称 *', placeholder: '例如：AutoGen、Kubernetes、Dify' },
    ],
  });
  if (!result) return;
  if (!result.name) return toast('技术栈名称不能为空', 'err');
  const res = await api.post('/api/techs', { name: result.name, domain: result.domain });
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
      { key: 'intro', label: '简介（一句话说明它解决什么问题）', type: 'textarea',
        value: tech.intro || '', placeholder: '例：主流 Agent 编排框架，用状态图描述多步流程' },
    ],
  });
  if (!out) return;
  const res = await api.put(`/api/techs/${techId}`, out);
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

function bind(root) {
  root.querySelector('#tech-body').onclick = async (e) => {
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
        message: '它下面的知识点会一起删除，资料文件会移到「未分类/已删除技术栈」保留。',
        confirmText: '删除技术栈',
      });
      if (!ok) return;
      const res = await api.del(`/api/techs/${delTech.dataset.del}`);
      if (!res.ok) return toast(res.error.message, 'err');
      toast('已删除', 'ok');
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
        message: '只删分类，不影响其他领域。若该领域下还有技术栈，需要先把它们移走。',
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

    const allBtn = e.target.closest('[data-all]');
    if (allBtn) {
      e.stopPropagation();
      const res = await api.post(`/api/techs/${allBtn.dataset.all}/status`, { status: 2 });
      if (!res.ok) return toast(res.error.message, 'err');
      toast(`已标记 ${res.data.changed} 个知识点`, 'ok');
      await store.loadDashboard();
      syncSidebar();
      await load(root);
      return;
    }

    const openBtn = e.target.closest('[data-open]');
    if (openBtn) {
      e.stopPropagation();
      go('points', { tech: Number(openBtn.dataset.open) });
    }
  };
}

export async function render(root) {
  if (!store.dashboard) await store.loadDashboard();
  root.innerHTML = `
    <div class="page">
      <div class="filter-bar">
        <span class="badge blue lg" id="domain-count">—</span>
        <span class="tiny muted">技术栈得分由其中知识点的完成情况加权得出</span>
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
