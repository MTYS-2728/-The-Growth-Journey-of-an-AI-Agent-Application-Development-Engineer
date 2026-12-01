/* 个人简历：分区填写 + 照片 + 打印导出 */
import { api } from '../api.js';
import { esc, toast, debounce } from '../utils.js';
import { confirmDialog } from '../ui.js';
import { go } from '../nav.js';

export const title = '个人简历';
export const subtitle = '填一次，导出就是能直接打印的 A4 排版';

const EMPTY = {
  basic: { name: '', title: '', phone: '', email: '', city: '', github: '', website: '' },
  summary: '',
  educations: [],
  works: [],
  projects: [],
  skills: [],
  others: [],
};

let state = null;
let rootEl = null;
let dirty = false;

function field(label, path, value, placeholder = '', cls = '') {
  return `<label class="rv-field ${cls}">
    <span>${esc(label)}</span>
    <input class="input" data-path="${path}" value="${esc(value || '')}" placeholder="${esc(placeholder)}" />
  </label>`;
}

function area(label, path, value, placeholder = '', rows = 3) {
  return `<label class="rv-field rv-wide">
    <span>${esc(label)}</span>
    <textarea class="textarea" data-path="${path}" rows="${rows}" placeholder="${esc(placeholder)}">${esc(value || '')}</textarea>
  </label>`;
}

function sectionHead(titleText, addKey) {
  return `<div class="rv-sec-head">
    <h3>${esc(titleText)}</h3>
    ${addKey ? `<button class="btn sm" data-add="${addKey}">＋ 添加</button>` : ''}
  </div>`;
}

function itemBlock(kind, item, index, fields) {
  const cells = fields.map((f) => f.multiline
    ? area(f.label, `${kind}.${index}.${f.key}`, item[f.key], f.placeholder, 3)
    : field(f.label, `${kind}.${index}.${f.key}`, item[f.key], f.placeholder, f.cls || ''))
    .join('');
  return `<div class="rv-item" data-kind="${kind}" data-idx="${index}">
    <div class="rv-item-head">
      <span class="rv-item-idx">${kind === 'educations' ? '教育' : kind === 'works' ? '工作' : kind === 'projects' ? '项目' : '其他'} ${index + 1}</span>
      <button class="icon-del" data-del-item="${kind}:${index}" title="删掉这一段">×</button>
    </div>
    <div class="rv-grid">${cells}</div>
  </div>`;
}

const EDU_FIELDS = [
  { key: 'school', label: '学校', cls: 'rv-2' },
  { key: 'major', label: '专业' },
  { key: 'degree', label: '学历' },
  { key: 'start', label: '开始', placeholder: '2021.09' },
  { key: 'end', label: '结束', placeholder: '2025.06' },
  { key: 'detail', label: '在校经历（可选）', multiline: true },
];
const WORK_FIELDS = [
  { key: 'company', label: '公司', cls: 'rv-2' },
  { key: 'role', label: '职位' },
  { key: 'start', label: '开始', placeholder: '2024.07' },
  { key: 'end', label: '结束', placeholder: '至今' },
  { key: 'detail', label: '做了什么（一行一条，导出会变成列表）', multiline: true },
];
const PROJ_FIELDS = [
  { key: 'name', label: '项目名称', cls: 'rv-2' },
  { key: 'role', label: '我的角色' },
  { key: 'tech', label: '技术栈' },
  { key: 'start', label: '开始', placeholder: '2025.03' },
  { key: 'end', label: '结束', placeholder: '2025.08' },
  { key: 'detail', label: '亮点与结果（一行一条）', multiline: true },
];
const OTHER_FIELDS = [
  { key: 'title', label: '标题', cls: 'rv-2' },
  { key: 'detail', label: '内容', multiline: true },
];

function paint() {
  if (!rootEl || !state) return;
  const b = state.basic || {};
  const photoSrc = `/api/resume/photo?t=${Date.now()}`;
  rootEl.innerHTML = `
  <div class="page rv-page">
    <div class="filter-bar">
      <span class="badge blue lg" id="rv-state">${dirty ? '有未保存修改' : '已保存'}</span>
      <span class="tiny muted">导出会生成 A4 打印版，可直接 Ctrl+P 存 PDF</span>
      <button class="btn" id="rv-ai" style="margin-left:auto">AI 简历评估</button>
      <button class="btn" id="rv-export">导出打印版</button>
      <button class="btn primary" id="rv-save">保存</button>
    </div>

    <section class="rv-sec">
      <div class="rv-sec-head"><h3>基本信息</h3></div>
      <div class="rv-basic">
        <div class="rv-grid rv-flex">
          ${field('姓名', 'basic.name', b.name, '张三')}
          ${field('求职意向', 'basic.title', b.title, 'AI 应用开发工程师')}
          ${field('电话', 'basic.phone', b.phone, '138…')}
          ${field('邮箱', 'basic.email', b.email, 'you@example.com')}
          ${field('城市', 'basic.city', b.city, '西安')}
          ${field('GitHub', 'basic.github', b.github, 'github.com/xxx')}
          ${field('个人主页', 'basic.website', b.website, '可选')}
        </div>
        <div class="rv-photo">
          <img id="rv-photo-img" src="${photoSrc}" alt="照片" onerror="this.style.visibility='hidden'" />
          <button class="btn sm" id="rv-photo-btn">上传照片</button>
          <input type="file" id="rv-photo-input" accept="image/png,image/jpeg,image/webp" style="display:none" />
        </div>
      </div>
      ${area('自我评价（2-3 句，突出岗位相关的能力）', 'summary', state.summary, '例如：3 年 Python 后端，做过 2 个企业级 RAG 项目…', 3)}
    </section>

    <section class="rv-sec">
      ${sectionHead('教育经历', 'educations')}
      ${(state.educations || []).map((x, i) => itemBlock('educations', x, i, EDU_FIELDS)).join('') || '<p class="tiny muted rv-empty">还没有，点「添加」填一段</p>'}
    </section>

    <section class="rv-sec">
      ${sectionHead('工作经历', 'works')}
      ${(state.works || []).map((x, i) => itemBlock('works', x, i, WORK_FIELDS)).join('') || '<p class="tiny muted rv-empty">应届可留空</p>'}
    </section>

    <section class="rv-sec">
      ${sectionHead('项目经历', 'projects')}
      ${(state.projects || []).map((x, i) => itemBlock('projects', x, i, PROJ_FIELDS)).join('') || '<p class="tiny muted rv-empty">建议 2-3 个，优先放与岗位相关的</p>'}
    </section>

    <section class="rv-sec">
      ${sectionHead('专业技能', null)}
      <label class="rv-field rv-wide">
        <span>技能标签（用逗号或换行分隔）</span>
        <textarea class="textarea" data-path="skillsText" rows="2" placeholder="Python, FastAPI, LangGraph, RAG, Docker">${esc((state.skills || []).join(', '))}</textarea>
      </label>
    </section>

    <section class="rv-sec">
      ${sectionHead('其他（证书 / 开源 / 荣誉）', 'others')}
      ${(state.others || []).map((x, i) => itemBlock('others', x, i, OTHER_FIELDS)).join('') || '<p class="tiny muted rv-empty">可留空</p>'}
    </section>
  </div>`;
  bind();
}

function markDirty() {
  dirty = true;
  const tag = rootEl?.querySelector('#rv-state');
  if (tag) tag.textContent = '有未保存修改';
}

// 输入停止 1.2 秒自动落库，切页也不会丢
const autoSave = debounce(() => { if (dirty) save(true); }, 1200);

function collectSkills(text) {
  return String(text || '').split(/[,，\n]/).map((x) => x.trim()).filter(Boolean);
}

function bind() {
  rootEl.querySelectorAll('[data-path]').forEach((el) => {
    el.oninput = () => {
      const path = el.dataset.path;
      if (path === 'skillsText') return; // 保存时统一转
      const parts = path.split('.');
      if (parts.length === 2) {
        // basic.name 这类：对象下的字段
        state[parts[0]] = state[parts[0]] || {};
        state[parts[0]][parts[1]] = el.value;
      } else if (parts.length === 3) {
        // educations.0.school 这类：数组里的某一段
        const [kind, idx, key] = parts;
        const i = Number(idx);
        state[kind] = state[kind] || [];
        state[kind][i] = state[kind][i] || {};
        state[kind][i][key] = el.value;
      } else {
        state[path] = el.value;
      }
      markDirty();
      autoSave();
    };
  });

  rootEl.querySelectorAll('[data-add]').forEach((btn) => {
    btn.onclick = () => {
      const kind = btn.dataset.add;
      const blank = kind === 'educations'
        ? { school: '', major: '', degree: '', start: '', end: '', detail: '' }
        : kind === 'works'
          ? { company: '', role: '', start: '', end: '', detail: '' }
          : kind === 'projects'
            ? { name: '', role: '', tech: '', start: '', end: '', detail: '' }
            : { title: '', detail: '' };
      state[kind] = state[kind] || [];
      state[kind].push(blank);
      dirty = true;
      paint();
    };
  });

  rootEl.querySelectorAll('[data-del-item]').forEach((btn) => {
    btn.onclick = async () => {
      const [kind, idx] = btn.dataset.delItem.split(':');
      const ok = await confirmDialog({ title: '删掉这一段？', message: '这一段内容会一起删除。', confirmText: '删除' });
      if (!ok) return;
      state[kind].splice(Number(idx), 1);
      dirty = true;
      paint();
    };
  });

  rootEl.querySelector('#rv-photo-btn').onclick = () => rootEl.querySelector('#rv-photo-input').click();
  rootEl.querySelector('#rv-photo-input').onchange = async (e) => {
    const file = (e.target.files || [])[0];
    if (!file) return;
    const b64 = await new Promise((resolve) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result).split(',')[1] || '');
      reader.readAsDataURL(file);
    });
    const ext = (file.name.split('.').pop() || 'png').toLowerCase();
    const res = await api.post('/api/resume/photo', { content: b64, ext });
    if (!res.ok) return toast(res.error.message, 'err');
    toast('照片已上传', 'ok');
    const img = rootEl.querySelector('#rv-photo-img');
    img.style.visibility = 'visible';
    img.src = `/api/resume/photo?t=${Date.now()}`;
  };

  rootEl.querySelector('#rv-save').onclick = () => save(false);
  rootEl.querySelector('#rv-export').onclick = () => exportPrint();
  rootEl.querySelector('#rv-ai').onclick = () => go('ai', { mode: 'resume' });
}

async function save(silent = false) {
  const skillsEl = rootEl.querySelector('[data-path="skillsText"]');
  if (skillsEl) state.skills = collectSkills(skillsEl.value);
  const res = await api.put('/api/resume', { data: state });
  if (!res.ok) {
    if (!silent) toast(res.error.message, 'err');
    return false;
  }
  dirty = false;
  const tag = rootEl.querySelector('#rv-state');
  if (tag) tag.textContent = silent ? '已自动保存' : '已保存';
  if (!silent) toast('简历已保存', 'ok');
  return true;
}

function openPrintPreview(html, name) {
  const host = document.createElement('div');
  host.className = 'print-veil';
  host.innerHTML = `
    <div class="print-bar">
      <strong style="font-size:15px">打印预览 · A4</strong>
      <span class="tiny muted">点「打印」后可选择打印机或「另存为 PDF」</span>
      <span class="grow"></span>
      <button class="btn" data-act="download">下载 HTML</button>
      <button class="btn primary" data-act="print">打印 / 另存为 PDF</button>
      <button class="btn" data-act="close">关闭</button>
    </div>
    <div class="print-stage"><iframe id="print-frame" title="简历预览"></iframe></div>`;
  document.body.appendChild(host);

  const frame = host.querySelector('#print-frame');
  frame.srcdoc = html;
  frame.onload = () => {
    try {
      const h = frame.contentDocument.body.scrollHeight;
      frame.style.height = `${Math.max(1123, h + 32)}px`;
    } catch (err) { /* 拿不到就保持默认 A4 高度 */ }
  };

  const close = () => host.remove();
  host.querySelector('[data-act="close"]').onclick = close;
  host.onclick = (e) => { if (e.target === host) close(); };

  host.querySelector('[data-act="print"]').onclick = () => {
    try {
      frame.contentWindow.focus();
      frame.contentWindow.print();
    } catch (err) {
      toast('当前环境不能直接调打印，请点「下载 HTML」后用浏览器打开', 'err');
    }
  };

  host.querySelector('[data-act="download"]').onclick = () => {
    const blob = new Blob([html], { type: 'text/html;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `${name || '简历'}-简历.html`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  };
}

async function exportPrint() {
  if (dirty) await save(true);
  const res = await api.get('/api/resume/export');
  if (!res.ok) return toast(res.error.message, 'err');
  openPrintPreview(res.data.html, (state.basic || {}).name);
}

export async function render(root) {
  rootEl = root;
  const res = await api.get('/api/resume');
  if (!res.ok) return toast(res.error.message, 'err');
  const data = res.data.data || {};
  state = {
    ...EMPTY,
    ...data,
    basic: { ...EMPTY.basic, ...(data.basic || {}) },
    educations: data.educations || [],
    works: data.works || [],
    projects: data.projects || [],
    skills: data.skills || [],
    others: data.others || [],
  };
  dirty = false;
  paint();
}
