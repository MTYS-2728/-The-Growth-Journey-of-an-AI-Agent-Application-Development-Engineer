/* 个人项目：项目档案 + 资料文件夹 + 项目评估入口 */
import { api } from '../api.js';
import { store } from '../store.js';
import { esc, toast } from '../utils.js';
import { formDialog, confirmDanger, openRichEditor } from '../ui.js';
import { go } from '../nav.js';

export const title = '个人项目';
export const subtitle = '做过的东西都记在这里，写简历和面试都从这里取材';

const STATUS = [
  { value: 0, label: '构思中' },
  { value: 1, label: '开发中' },
  { value: 2, label: '已完成' },
];
const STATUS_CLS = ['wait', 'doing', 'done'];

let projects = [];
let viewRoot = null;
let selectedPid = null;

function statusOf(p) {
  return STATUS_CLS[p.status] || 'wait';
}

/* 左栏：一行一个项目，只放能快速扫的信息 */
function projectRow(p) {
  return `
  <button class="proj-row ${p.id === selectedPid ? 'on' : ''}" data-pid="${p.id}">
    <span class="proj-dot ${statusOf(p)}"></span>
    <span class="proj-row-main">
      <span class="proj-row-name">${esc(p.name)}</span>
      <span class="proj-row-sub">${esc(p.status_label)} · ${esc(p.updated_at)}</span>
    </span>
  </button>`;
}

/* 右栏：选中项目的全部信息，亮点全文直接摊开 */
function projectDetail(p) {
  const techs = (p.techs || []).map((t) => `<span class="pt-tech">${esc(t.name)}</span>`).join('');
  const files = (p.files || []).filter((f) => !f.dir);
  const missing = p.doc && p.doc.filled < p.doc.total;
  return `
  <div class="pd-head">
    <span class="proj-status ${statusOf(p)}">${esc(p.status_label)}</span>
    <h2>${esc(p.name)}</h2>
    <span class="grow"></span>
    <button class="icon-btn" data-act="up" title="上移">↑</button>
    <button class="icon-btn" data-act="down" title="下移">↓</button>
    <button class="btn sm" data-act="edit">编辑</button>
    <button class="icon-del" data-act="del" title="删除项目">×</button>
  </div>
  <div class="pd-body">
    ${p.intro ? `<p class="pd-intro">${esc(p.intro)}</p>` : '<p class="pd-intro muted">还没写一句话介绍</p>'}
    ${techs ? `<div class="proj-techs">${techs}</div>` : ''}
    <div class="proj-meta">
      ${p.role ? `<span><b>角色</b>${esc(p.role)}</span>` : ''}
      <span><b>资料</b>${files.length} 个文件</span>
      ${p.doc ? `<span class="${missing ? 'warn-text' : ''}"><b>说明</b>${p.doc.filled}/${p.doc.total} 栏</span>` : ''}
      <span><b>更新</b>${esc(p.updated_at)}</span>
      ${p.link ? `<a href="${esc(p.link)}" target="_blank" rel="noopener">仓库 / 演示链接 ↗</a>` : ''}
    </div>
    <div class="pd-section">
      <h4>项目亮点与难点 <span class="tiny muted">· 在这直接编辑，点到别处自动保存 · AI 评估会读这段</span></h4>
      <textarea class="textarea pd-editor" id="pd-highlights" data-pid="${p.id}" rows="12"
        placeholder="写架构、评分体系、踩过的坑、你做的取舍……面试时直接照着讲">${esc(p.highlights || '')}</textarea>
      <div class="pd-save-hint" id="pd-save-hint"></div>
    </div>
    ${missing ? `<div class="proj-hint">项目说明还缺：${esc((p.doc.empty || []).join('、'))}，补齐后 AI 评估会准很多</div>` : ''}
  </div>
  <div class="pd-acts">
    <button class="btn" data-act="docs">◧ 资料文件</button>
    <button class="btn primary" data-act="ai">AI 评估</button>
  </div>`;
}

function paint() {
  if (!viewRoot) return;
  const side = viewRoot.querySelector('#proj-side');
  const detail = viewRoot.querySelector('#proj-detail');
  if (!side || !detail) return;

  if (!projects.length) {
    side.innerHTML = '';
    detail.innerHTML = `<div class="empty" style="padding:56px 0">
      <div class="ico">◫</div>还没有项目，点右上角「新建项目」把做过的东西记下来</div>`;
    return;
  }
  if (!projects.some((p) => p.id === selectedPid)) selectedPid = projects[0].id;

  side.innerHTML = projects.map(projectRow).join('');
  const current = projects.find((p) => p.id === selectedPid);
  detail.innerHTML = current ? projectDetail(current) : '';

  const done = projects.filter((p) => p.status === 2).length;
  const counter = viewRoot.querySelector('#proj-count');
  if (counter) counter.textContent = `${projects.length} 个项目 · ${done} 个已完成`;
}

async function load() {
  const res = await api.get('/api/projects');
  if (!res.ok) return toast(res.error.message, 'err');
  projects = res.data.items;
  paint();
}

function techOptions() {
  const techs = store.dashboard?.techs || [];
  return techs.map((t) => ({ value: t.id, label: `${t.domain_label} / ${t.name}` }));
}

async function createProject() {
  const out = await formDialog({
    title: '新建项目',
    submitText: '创建项目',
    fields: [
      { key: 'name', label: '项目名称 *', type: 'textarea', rows: 1, placeholder: '例如：企业知识库问答机器人' },
      { key: 'intro', label: '一句话介绍', type: 'textarea', rows: 2, placeholder: '它解决了什么问题' },
      { key: 'role', label: '我的角色', type: 'textarea', rows: 2, placeholder: '例如：独立开发 / 后端负责人' },
      { key: 'status', label: '当前状态', type: 'select', value: 1,
        options: STATUS.map((s) => ({ value: s.value, label: s.label })) },
      { key: 'tech_ids', label: '关联技术栈', type: 'multi', options: techOptions(), value: [] },
      { key: 'link', label: '仓库 / 演示链接', placeholder: 'https://…' },
    ],
  });
  if (!out) return;
  if (!out.name) return toast('项目名称不能为空', 'err');
  const res = await api.post('/api/projects', out);
  if (!res.ok) return toast(res.error.message, 'err');
  toast('项目已创建，资料文件夹也建好了', 'ok');
  if (res.data?.id) selectedPid = res.data.id;
  await load();
}

async function editProject(p) {
  const out = await formDialog({
    title: `编辑项目：${p.name}`,
    submitText: '保存',
    fields: [
      { key: 'name', label: '项目名称', type: 'textarea', rows: 1, value: p.name },
      { key: 'intro', label: '一句话介绍', type: 'textarea', rows: 2, value: p.intro },
      { key: 'role', label: '我的角色', type: 'textarea', rows: 2, value: p.role },
      { key: 'status', label: '当前状态', type: 'select', value: p.status,
        options: STATUS.map((s) => ({ value: s.value, label: s.label })) },
      { key: 'tech_ids', label: '关联技术栈', type: 'multi', options: techOptions(), value: p.tech_ids },
      { key: 'link', label: '仓库 / 演示链接', value: p.link },
    ],
  });
  if (!out) return;
  const res = await api.put(`/api/projects/${p.id}`, out);
  if (!res.ok) return toast(res.error.message, 'err');
  toast('已保存（亮点与难点在右侧直接改）', 'ok');
  await load();
}

async function openDocs(p) {
  const list = await api.get(`/api/projects/${p.id}/files`);
  if (!list.ok) return toast(list.error.message, 'err');
  const files = (list.data.items || []).filter((f) => !f.dir);
  const rows = files.map((f) => `
    <div class="pf-row" data-name="${esc(f.name)}">
      <span class="pf-name" title="${esc(f.name)}">${esc(f.name)}</span>
      <span class="pf-size">${(f.size / 1024).toFixed(1)} KB</span>
      <button class="pf-open" data-open-file="${esc(f.name)}">打开</button>
      <button class="pf-del" data-del-file="${esc(f.name)}">删除</button>
    </div>`).join('') || '<p class="tiny muted">还没有附件</p>';

  const host = document.createElement('div');
  host.className = 'modal-host';
  host.innerHTML = `
    <div class="modal" style="width:520px">
      <div class="pf-top">
        <div>
          <h3>${esc(p.name)} · 资料</h3>
          <p class="tiny muted">资料会存进这个项目的文件夹，AI 评估时会自动读取</p>
        </div>
        <button class="btn sm" data-act="reveal" title="在文件管理器里打开这个项目的资料文件夹">打开文件夹 ↗</button>
      </div>
      <div class="pf-list">${rows}</div>
      <div class="pf-acts">
        <button class="btn primary" data-act="edit-doc">编辑项目说明</button>
        <button class="btn" data-act="upload">上传附件</button>
        <button class="btn" data-act="close" style="margin-left:auto">关闭</button>
      </div>
      <input type="file" id="pf-input" multiple style="display:none" />
    </div>`;
  document.body.appendChild(host);
  const close = () => host.remove();
  host.onclick = (e) => { if (e.target === host) close(); };
  host.querySelector('[data-act="close"]').onclick = close;

  host.querySelector('[data-act="reveal"]').onclick = async () => {
    const res = await api.post(`/api/projects/${p.id}/reveal`, {});
    if (!res.ok) return toast(res.error.message, 'err');
    toast('已在文件管理器中打开项目资料文件夹', 'ok');
  };

  host.querySelectorAll('[data-open-file]').forEach((btn) => {
    btn.onclick = async () => {
      const name = btn.dataset.openFile;
      const res = await api.post(`/api/projects/${p.id}/open`, { name });
      if (!res.ok) return toast(res.error.message, 'err');
      toast(`已用系统程序打开「${name}」`, 'ok');
    };
  });

  host.querySelector('[data-act="edit-doc"]').onclick = async () => {
    const res = await api.get(`/api/projects/${p.id}/file`, { name: '项目说明.md' });
    // 资料弹窗必须先彻底关掉：富文本编辑器挂在全局遮罩上，否则会一直压在上面
    close();
    const content = await openRichEditor({
      title: `${p.name} · 项目说明`,
      hint: '写清做了什么、难点在哪、结果如何，AI 评估会读这份',
      value: res.ok ? res.data.content : '',
    });
    if (content === null) return;
    const save = await api.put(`/api/projects/${p.id}/file`, { name: '项目说明.md', content });
    if (!save.ok) return toast(save.error.message, 'err');
    toast('项目说明已保存', 'ok');
    await load();
  };

  host.querySelector('[data-act="upload"]').onclick = () => host.querySelector('#pf-input').click();
  host.querySelector('#pf-input').onchange = async (e) => {
    const files2 = Array.from(e.target.files || []);
    for (const file of files2) {
      const b64 = await new Promise((resolve) => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result).split(',')[1] || '');
        reader.readAsDataURL(file);
      });
      const res = await api.post(`/api/projects/${p.id}/upload`, { name: file.name, content: b64 });
      if (!res.ok) toast(`${file.name}：${res.error.message}`, 'err');
    }
    toast('上传完成', 'ok');
    close();
    await load();
  };

  host.querySelectorAll('[data-del-file]').forEach((btn) => {
    btn.onclick = async () => {
      const name = btn.dataset.delFile;
      const res = await api.post(`/api/projects/${p.id}/remove`, { name });
      if (!res.ok) return toast(res.error.message, 'err');
      toast(`已删除「${name}」`, 'ok');
      host.remove();
      await load();
      openDocs(p);
    };
  });
}

async function move(p, dir) {
  const ids = projects.map((x) => x.id);
  const i = ids.indexOf(p.id);
  const j = i + dir;
  if (i < 0 || j < 0 || j >= ids.length) return;
  [ids[i], ids[j]] = [ids[j], ids[i]];
  const res = await api.post('/api/projects/reorder', { ids });
  if (!res.ok) return toast(res.error.message, 'err');
  await load();
}

function bind(root) {
  root.querySelector('#btn-new-project').onclick = () => createProject();

  const detailBox = root.querySelector('#proj-detail');
  detailBox.addEventListener('input', (e) => {
    const ta = e.target.closest('#pd-highlights');
    if (!ta) return;
    const hint = detailBox.querySelector('#pd-save-hint');
    if (hint) hint.textContent = '未保存…';
  });
  detailBox.addEventListener('focusout', async (e) => {
    const ta = e.target.closest('#pd-highlights');
    if (!ta) return;
    const pid = Number(ta.dataset.pid);
    const project = projects.find((x) => x.id === pid);
    if (!project) return;
    const value = ta.value;
    if (value === (project.highlights || '')) {
      const hint = detailBox.querySelector('#pd-save-hint');
      if (hint) hint.textContent = '';
      return;
    }
    const res = await api.put(`/api/projects/${pid}`, { highlights: value });
    const hint = detailBox.querySelector('#pd-save-hint');
    if (!res.ok) {
      if (hint) hint.textContent = `保存失败：${res.error.message}`;
      return toast(res.error.message, 'err');
    }
    project.highlights = value;
    if (hint) hint.textContent = '已保存 ✓';
    toast('亮点与难点已保存', 'ok');
  });

  root.querySelector('#proj-side').onclick = (e) => {
    const row = e.target.closest('.proj-row');
    if (!row) return;
    const pid = Number(row.dataset.pid);
    if (pid === selectedPid) return;
    selectedPid = pid;
    paint();
  };

  root.querySelector('#proj-detail').onclick = async (e) => {
    const p = projects.find((x) => x.id === selectedPid);
    if (!p) return;
    const btn = e.target.closest('[data-act]');
    if (!btn) return;
    e.stopPropagation();
    const act = btn.dataset.act;
    if (act === 'edit') return editProject(p);
    if (act === 'docs') return openDocs(p);
    if (act === 'up') return move(p, -1);
    if (act === 'down') return move(p, 1);
    if (act === 'ai') return go('ai', { mode: 'project', projectId: p.id });
    if (act === 'del') {
      const ok = await confirmDanger({
        title: `删除项目「${p.name}」？`,
        message: '项目记录会删除，资料文件夹会保留在 data/projects 下（不自动删）。',
        confirmText: '删除项目',
      });
      if (!ok) return;
      const res = await api.del(`/api/projects/${p.id}`);
      if (!res.ok) return toast(res.error.message, 'err');
      toast('已删除', 'ok');
      await load();
    }
  };
}

export async function render(root) {
  viewRoot = root;
  if (!store.dashboard) await store.loadDashboard();
  root.innerHTML = `
    <div class="page">
      <div class="filter-bar">
        <span class="badge blue lg" id="proj-count">—</span>
        <span class="tiny muted">左边选项目，右边看全部信息；每个项目都有独立资料文件夹</span>
        <button class="btn primary" id="btn-new-project" style="margin-left:auto">＋ 新建项目</button>
      </div>
      <div class="proj-split">
        <aside class="proj-side" id="proj-side"></aside>
        <section class="proj-detail" id="proj-detail"></section>
      </div>
    </div>`;
  bind(root);
  await load();
}
