/* AI 评估：四种模式 + 历史 + 市场知识库 */
import { api } from '../api.js';
import { store } from '../store.js';
import { esc, toast } from '../utils.js';
import { confirmDialog, openRichEditor } from '../ui.js';
import { go } from '../nav.js';

export const title = 'AI 评估';
export const subtitle = '接入 DeepSeek，按岗位要求给你打分（60 分 = 胜任线）';

const MODES = [
  { key: 'tech', name: '技术栈', desc: '看一整套技术到什么水平' },
  { key: 'project', name: '项目评估', desc: '项目含金量够不够' },
  { key: 'resume', name: '简历评估', desc: '简历与岗位匹配度' },
  { key: 'calibrate', name: '参数评定', desc: '给自定义项定难度' },
];

let mode = 'tech';
let result = null;
let history = [];
let kbFiles = [];
let projectCache = [];
let presetProjectId = 0;

function scoreColor(score) {
  if (score === null || score === undefined) return 'var(--text-2)';
  if (score < 60) return '#B23A55';
  if (score < 75) return '#A96724';
  return '#166F4F';
}

function scoreWord(score) {
  if (score === null || score === undefined) return '未评分';
  if (score < 40) return '明显不达标';
  if (score < 60) return '还差一截';
  if (score < 75) return '达到胜任线';
  if (score < 90) return '胜任有亮点';
  return '稀缺水平';
}

function techOptionsHtml(techs) {
  return techs.map((t) => `<option value="${t.id}">${esc(t.name)}（${['未开始', '学习中', '已掌握'][t.status] || '未开始'}）</option>`).join('');
}

function formFields() {
  const domains = store.dashboard?.domains || [];
  const techs = store.dashboard?.techs || [];
  if (mode === 'tech') {
    const grouped = domains.map((d) => {
      const items = techs.filter((t) => t.domain === d.key);
      if (!items.length) return '';
      return `<optgroup label="${esc(d.label)}">${techOptionsHtml(items)}</optgroup>`;
    }).join('');
    return `
      <div class="field">
        <label>选择技术栈</label>
        <select class="select" id="ai-tech">${grouped}</select>
      </div>
      <div class="field">
        <label>补充说明（可选）</label>
        <textarea class="textarea" id="ai-note" rows="4"
          placeholder="例：RAG 做过一个 demo，LangGraph 只跟教程走过，Milvus 没碰过。"></textarea>
      </div>`;
  }
  if (mode === 'resume') {
    return `
      <div class="field">
        <label>补充说明（可选）</label>
        <textarea class="textarea" id="ai-note" rows="5"
          placeholder="例：目标岗位是 AI 应用开发，投西安的中小厂，简历想投 3 个月内。"></textarea>
      </div>
      <p class="tiny muted">会读取你填写的简历 + 系统里的真实学习记录，交叉验证后给改写建议。</p>`;
  }
  if (mode === 'project') {
    if (!projectCache.length) {
      return '<p class="tiny muted">还没有项目，先去「个人项目」建一个再来评估。</p>';
    }
    return `
      <div class="field">
        <label>选择项目</label>
        <select class="select" id="ai-project">
          ${projectCache.map((p) => `<option value="${p.id}" ${String(presetProjectId) === String(p.id) ? 'selected' : ''}>${esc(p.name)}（${esc(p.status_label)}）</option>`).join('')}
        </select>
      </div>
      <div id="ai-file-hint" class="tiny muted" style="margin:-6px 0 14px;line-height:1.7"></div>
      <div class="field">
        <label>补充说明（可选）</label>
        <textarea class="textarea" id="ai-note" rows="4"
          placeholder="例：这个项目已经上线，日请求 2000+，卡在召回率上，重排加了之后从 70% 到 85%。"></textarea>
      </div>
      <p class="tiny muted">会读取这个项目文件夹里的文本资料 + 上面这段说明，判断项目能不能撑过面试深挖。</p>`;
  }
  // 参数评定：只评技术栈
  return `
    <div class="field">
      <label>所属领域</label>
      <select class="select" id="ai-kdomain">
        <option value="">全部领域</option>
        ${domains.map((d) => `<option value="${esc(d.key)}">${esc(d.label)}</option>`).join('')}
      </select>
    </div>
    <div id="ai-scope"></div>
    <div class="field">
      <label>补充说明（可选）</label>
      <textarea class="textarea" id="ai-note" rows="3"
        placeholder="例：我在做 AI 应用开发，想判断这个技术栈该学到什么程度。"></textarea>
    </div>`;
}

function scopeHtml() {
  const domain = document.querySelector('#ai-kdomain')?.value || '';
  const techs = (store.dashboard?.techs || []).filter((t) => !domain || t.domain === domain);
  if (!techs.length) return '<p class="tiny muted">这个领域下还没有技术栈</p>';
  return `<div class="field">
    <label>技术栈</label>
    <select class="select" id="ai-tech">${techOptionsHtml(techs)}</select>
  </div>`;
}

function bindCalibrate(root) {
  const form = root.querySelector('#ai-form');
  const scope = form.querySelector('#ai-scope');
  if (!scope) return;
  const refresh = () => { scope.innerHTML = scopeHtml(); };
  refresh();
  form.querySelector('#ai-kdomain')?.addEventListener('change', refresh);
}

function renderResult(data) {
  if (!data) {
    return `<div class="card ai-empty"><div class="ico" style="margin-bottom:10px">✦</div>
      选好模式，写完你的掌握情况，点「开始评估」</div>`;
  }
  if (data.mode === 'calibrate') return renderCalibrate(data);

  const r = data.result || {};
  const score = data.score;
  const dims = (r.dimensions || []).slice(0, 8);
  const gaps = (r.gaps || []).slice(0, 8);
  const strengths = (r.strengths || []).slice(0, 6);
  const evidence = r.learning_evidence || [];
  const link = (e) => `<button class="btn sm" data-evidence="${esc(e.code)}">${esc(e.tech)}（${esc(e.status)}）</button>`;
  const suggestions = (r.suggestions || []).slice(0, 8);
  const questions = (r.interview_questions || []).slice(0, 6);

  return `
  <div class="card ai-result">
    <div class="ai-score-head">
      <div class="ai-score-num" style="color:${scoreColor(score)}">${score === null ? '—' : score}</div>
      <div class="ai-score-meta">
        <div class="verdict">${esc(r.verdict || data.title || '')}</div>
        ${(data.degraded || r.degraded)
          ? `<div class="tiny" style="color:#A96724;margin:-2px 0 6px">
               ${esc(r.degraded_reason || '模型暂时不可用')}，下面是按你当前进度算的规则分，不是 AI 点评</div>`
          : ''}
        <div class="tags">
          <span class="badge ${score >= 60 ? 'green' : 'amber'}">${scoreWord(score)}</span>
          ${(data.degraded || r.degraded) ? '<span class="badge amber">降级</span>' : ''}
          <span class="badge gray">${esc(data.mode_label || '')}</span>
          <span class="badge gray">${esc(data.title || '')}</span>
        </div>
        <div class="stamp">${esc(data.model || '')} · ${esc(data.created_at || '')}</div>
      </div>
    </div>

    ${dims.length ? `<div class="ai-dims">${dims.map((d) => `
      <div class="ai-dim">
        <div class="k"><span>${esc(d.name)}</span><b>${d.score ?? '—'}</b></div>
        <div class="bar"><i style="width:${Number(d.score) || 0}%;background:${scoreColor(Number(d.score))}"></i></div>
        <div class="c">${esc(d.comment || '')}</div>
      </div>`).join('')}</div>` : ''}

    ${strengths.length ? `<div class="ai-sec"><h4>已经具备</h4>
      <ul>${strengths.map((s) => `<li>${esc(s)}</li>`).join('')}</ul></div>` : ''}

    ${gaps.length ? `<div class="ai-sec"><h4>差距在哪</h4>
      ${gaps.map((g) => `
        <div class="ai-gap">
          <span class="pri ${g.priority === '高' ? 'high' : g.priority === '中' ? 'mid' : 'low'}">${esc(g.priority || '中')}</span>
          <div><span class="item">${esc(g.item)}</span>
            <div class="why">${esc(g.why || '')}</div>
            ${evidence.filter((e) => e.code === g.point_code).map(link).join('')}</div>
        </div>`).join('')}</div>` : ''}

    ${data.mode === 'resume' && r.learning_evidence ? `<details class="ai-sec">
      <summary>本次匹配的学习记录（${evidence.length}）</summary>
      <div class="stack-sm">${evidence.map(link).join('') || '缺少记录'}</div></details>` : ''}
    ${suggestions.length ? `<div class="ai-sec"><h4>怎么补</h4>
      <ul>${suggestions.map((s) => `<li>${esc(s)}</li>`).join('')}</ul></div>` : ''}

    ${questions.length ? `<div class="ai-sec"><h4>面试大概率会问</h4>
      <ul>${questions.map((q) => `<li>${esc(q)}</li>`).join('')}</ul></div>` : ''}
  </div>`;
}

function renderCalibrate(data) {
  const r = data.result || {};
  const impLabel = { 1: '了解', 2: '常用', 3: '核心' }[r.importance] || '—';
  return `
  <div class="card ai-result">
    <div class="ai-score-head" style="align-items:flex-start">
      <div style="min-width:200px;max-width:52%">
        <div style="font-size:30px;font-weight:680;letter-spacing:-.8px;line-height:1.25;word-break:break-word">${esc(data.name || '')}</div>
        <div class="stamp" style="margin-top:6px">${esc(data.model || '')} · ${esc(data.created_at || '')}</div>
      </div>
      <div class="ai-score-meta">
        <div class="verdict">建议：${esc(r.level || '')}${r.must_master ? ' · 岗位必需' : ' · 加分项'}</div>
        <div class="tags">
          <span class="badge blue">重要度 ${esc(String(r.importance))} · ${esc(impLabel)}</span>
          <span class="badge amber">难度 ${esc(String(r.difficulty))} / 5</span>
          <span class="badge ${r.must_master ? 'green' : 'gray'}">${r.must_master ? '必须掌握' : '锦上添花'}</span>
        </div>
      </div>
    </div>
    <div class="ai-sec"><h4>判断依据</h4>
      <p class="detail-text" style="font-size:14.5px;line-height:1.8;color:var(--text-2)">${esc(r.reason || '')}</p></div>
    ${(r.sub_points || []).length ? `<div class="ai-sec"><h4>值得进一步学习的细项</h4>
      <ul>${r.sub_points.map((s) => `<li>${esc(s)}</li>`).join('')}</ul></div>` : ''}
    ${(r.interview_focus || []).length ? `<div class="ai-sec"><h4>面试会怎么考</h4>
      <ul>${r.interview_focus.map((s) => `<li>${esc(s)}</li>`).join('')}</ul></div>` : ''}
  </div>`;
}

function renderHistory() {
  if (!history.length) return '<div class="tiny muted">还没有评估记录</div>';
  return history.map((h) => `
    <div class="ai-history-item" data-his="${h.id}">
      <span class="badge ${h.score === null ? 'gray' : h.score >= 60 ? 'green' : 'amber'}">
        ${h.score === null ? '—' : h.score}
      </span>
      <span class="title truncate">${esc(h.title || h.mode_label)}</span>
      <span class="badge gray">${esc(h.mode_label)}</span>
      <span class="when">${esc(String(h.created_at).slice(5, 16))}</span>
    </div>`).join('');
}

const KB_LEVELS = [
  { no: '01', title: '岗位能力基准', hint: '岗位要什么能力' },
  { no: '02', title: '评分锚点与维度', hint: '分数怎么定' },
  { no: '03', title: '技术栈定位分级', hint: '每项在岗位里的分量' },
  { no: '04', title: '高频扣分点', hint: '面试常见的坑' },
  { no: '05', title: '面试考察要点', hint: '会被深挖的点' },
];

function renderKb() {
  if (!kbFiles.length) return '<div class="tiny muted">知识库为空</div>';
  const byNo = new Map();
  kbFiles.forEach((f) => {
    const no = (f.name.match(/^(\d{2})/) || [])[1] || '其他';
    if (!byNo.has(no)) byNo.set(no, []);
    byNo.get(no).push(f);
  });
  const ordered = [...KB_LEVELS.map((l) => l.no), ...byNo.keys()].filter((v, i, a) => a.indexOf(v) === i && byNo.has(v));
  return `<div class="kb-tree">${ordered.map((no) => {
    const meta = KB_LEVELS.find((l) => l.no === no) || { title: '其他', hint: '' };
    const files = byNo.get(no) || [];
    return `<div class="kb-group">
      <div class="kb-group-head">
        <span class="kb-no">${esc(no)}</span>
        <span class="kb-title">${esc(meta.title)}</span>
        <span class="kb-hint">${esc(meta.hint)}</span>
      </div>
      ${files.map((f) => `
      <div class="data-row kb-row">
        <div class="kb-file-main">
          <div class="label">${esc(f.name.replace(/^\d{2}-/, '').replace(/\.md$/, ''))}</div>
          <div class="desc">${(f.size / 1024).toFixed(1)} KB · ${esc(f.mtime)}</div>
        </div>
        <button class="btn sm" data-kb="${esc(f.name)}">编辑</button>
      </div>`).join('')}
    </div>`;
  }).join('')}</div>`;
}

async function loadHistory() {
  const res = await api.get('/api/ai/history', { limit: 20 });
  if (res.ok) history = res.data.items;
}

async function loadKb() {
  const res = await api.get('/api/ai/kb');
  if (res.ok) kbFiles = res.data.items;
}

async function editKb(name) {
  const res = await api.get(`/api/ai/kb/${encodeURIComponent(name)}`);
  if (!res.ok) return toast(res.error.message, 'err');
  const content = await openRichEditor({
    title: `编辑：${name}`,
    hint: '所见即所得，需要时也能切到 Markdown；保存后下次评估生效',
    value: res.data.content,
  });
  if (content === null) return;
  const save = await api.put('/api/ai/kb', { name, content });
  if (!save.ok) return toast(save.error.message, 'err');
  toast('已保存，下次评估会生效', 'ok');
  await loadKb();
  const box = document.querySelector('#ai-kb');
  if (box) box.innerHTML = renderKb();
  bindKb();
}

function bindKb() {
  document.querySelectorAll('[data-kb]').forEach((btn) => {
    btn.onclick = () => editKb(btn.dataset.kb);
  });
}

async function submit(root) {
  const btn = root.querySelector('#ai-submit');
  const box = root.querySelector('#ai-result');
  const note = (root.querySelector('#ai-note')?.value || '').trim();

  const body = { mode, note };
  if (mode === 'tech') {
    body.tech_id = Number(root.querySelector('#ai-tech')?.value || 0);
    if (!body.tech_id) return toast('请选择一个技术栈', 'err');
    const tech = (store.dashboard?.techs || []).find((t) => t.id === body.tech_id);
    if (tech && tech.status === 0 && !note) {
      const ok = await confirmDialog({
        title: '这个技术栈还没开始学',
        message: `「${tech.name}」现在的状态是「未开始」，也没写补充说明。`
          + '这样评估大概率只会得到很低的分。建议先去技术栈页标记状态，或在说明里写你实际做过什么。',
        confirmText: '仍然评估',
      });
      if (!ok) return;
    }
  }
  if (mode === 'project') {
    body.project_id = Number(root.querySelector('#ai-project')?.value || 0);
    if (!body.project_id) return toast('请选择一个项目', 'err');
  }
  if (mode === 'calibrate') {
    body.kind = 'tech';
    body.tech_id = Number(root.querySelector('#ai-tech')?.value || 0);
    if (!body.tech_id) return toast('这个领域下还没有技术栈', 'err');
  }

  btn.disabled = true;
  btn.textContent = 'AI 正在评估…';
  box.innerHTML = `<div class="card"><div class="ai-loading">
    <span class="spinner"></span><span>正在对照岗位要求分析，通常 5-15 秒…</span></div></div>`;

  const res = await api.post(mode === 'calibrate' ? '/api/ai/calibrate' : '/api/ai/review', body);
  btn.disabled = false;
  btn.textContent = '开始评估';

  if (!res.ok) {
    box.innerHTML = `<div class="card ai-empty" style="color:#B23A55">${esc(res.error.message)}</div>`;
    return toast(res.error.message, 'err');
  }

  result = mode === 'calibrate'
    ? { mode: 'calibrate', mode_label: '参数评定', name: res.data.name,
        target_id: res.data.target_id || null, kind: res.data.kind,
        result: res.data.result, model: (await currentModel()), created_at: nowText() }
    : res.data;
  box.innerHTML = renderResult(result);

  if (mode === 'calibrate') {
    attachCalibrateActions(box, result);
  }
  await loadHistory();
  const his = document.querySelector('#ai-history');
  if (his) his.innerHTML = renderHistory();
  bindHistory();
}

const TEXT_EXT = ['md', 'txt', 'json', 'csv', 'log', 'py', 'js', 'ts',
                  'java', 'sql', 'yml', 'yaml', 'html', 'css'];

function updateFileHint() {
  const el = document.querySelector('#ai-file-hint');
  if (!el) return;
  const sel = document.querySelector('#ai-project');
  const proj = projectCache.find((x) => String(x.id) === String(sel && sel.value));
  const files = ((proj && proj.files) || []).filter((f) => {
    const ext = (f.name.split('.').pop() || '').toLowerCase();
    return !f.dir && TEXT_EXT.includes(ext);
  });
  const kb = files.reduce((n, f) => n + (f.size || 0), 0) / 1024;
  el.innerHTML = files.length
    ? `将读取 ${files.length} 个文件（约 ${kb.toFixed(1)} KB）：${files.map((f) => esc(f.name)).join('、')}`
    : '这个项目文件夹里还没有可读的文本文件（支持 md / txt / py / js / json / sql 等）。先去项目「资料」里写一份说明或上传文件，评估会更准。';
}

function renderStability(s) {
  const chips = s.scores.map((x) => `<span class="stab-chip">${x}</span>`).join('');
  const label = s.stable == null ? '有效评估不足' : s.stable ? '波动小' : '波动较大';
  return `<div class="card" style="margin-bottom:14px">
    <div class="card-head"><h3>稳定性测试</h3><strong>${label}</strong></div>
    <div class="card-body">
      <p>尝试 ${s.times} 次 · 有效模型评分 ${s.valid} 次 · 降级 ${s.degraded} 次</p>
      ${chips ? `<div class="stab-row">${chips}<span class="stab-avg">均值 ${s.mean}</span></div>` : ''}
      <p class="tiny">${s.stable == null ? '至少需要两次有效模型评分才能判断波动。'
        : `标准差 ${s.std} · 极差 ${s.spread}`}</p>
    </div></div>`;
}

async function runStability(root) {
  if (mode === 'calibrate') return toast('参数评定不支持稳定性测试', 'err');
  const box = root.querySelector('#ai-stability-box');
  const note = (root.querySelector('#ai-note')?.value || '').trim();
  const body = { mode, note, times: 3 };
  if (mode === 'tech') {
    body.tech_id = Number(root.querySelector('#ai-tech')?.value || 0);
    if (!body.tech_id) return toast('请先选择一个技术栈', 'err');
  }
  if (mode === 'project') {
    body.project_id = Number(root.querySelector('#ai-project')?.value || 0);
    if (!body.project_id) return toast('请先选择一个项目', 'err');
  }

  const btn = root.querySelector('#ai-stability');
  btn.disabled = true;
  btn.textContent = '测试中…';
  box.innerHTML = `<div class="card"><div class="ai-loading">
    <span class="spinner"></span><span>同一输入连跑 3 次，大约 30-60 秒…</span></div></div>`;
  const res = await api.post('/api/ai/stability', body);
  btn.disabled = false;
  btn.textContent = '稳定性测试';
  if (!res.ok) {
    box.innerHTML = '';
    return toast(res.error.message, 'err');
  }
  box.innerHTML = renderStability(res.data);
}

async function currentModel() {
  const res = await api.get('/api/ai/status');
  return res.ok ? res.data.model : '';
}

function nowText() {
  const d = new Date();
  const p = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}

/** 校准结果支持一键把重要度/难度写回技术栈 */
function attachCalibrateActions(box, data) {
  const techs = store.dashboard?.techs || [];
  const tech = (data.target_id && techs.find((t) => t.id === data.target_id))
    || techs.find((t) => t.name === data.name);
  if (!tech) return;

  const bar = document.createElement('div');
  bar.className = 'row';
  bar.style.cssText = 'margin-top:18px;gap:10px';
  bar.innerHTML = `<button class="btn primary" id="apply-calib">把重要度 ${esc(String(data.result.importance))} / 难度 ${esc(String(data.result.difficulty))} 写回技术栈</button>`;
  box.querySelector('.ai-result').appendChild(bar);

  bar.querySelector('#apply-calib').onclick = async () => {
    const res2 = await api.put(`/api/techs/${tech.id}`, {
      importance: data.result.importance,
      difficulty: data.result.difficulty,
    });
    if (!res2.ok) return toast(res2.error.message, 'err');
    toast('已写回技术栈', 'ok');
    await store.loadDashboard();
  };
}

function bindHistory() {
  document.querySelectorAll('[data-his]').forEach((el) => {
    el.onclick = async () => {
      const res = await api.get(`/api/ai/history/${el.dataset.his}`);
      if (!res.ok) return toast(res.error.message, 'err');
      const box = document.querySelector('#ai-result');
      const row = res.data;
      if (row.mode === 'calibrate') {
        result = { mode: 'calibrate', mode_label: row.mode_label, name: row.title,
                   result: row.payload, model: row.model, created_at: row.created_at };
        box.innerHTML = renderResult(result);
        attachCalibrateActions(box, result);
      } else {
        result = { mode: row.mode, mode_label: row.mode_label, title: row.title,
                   score: row.score, result: row.payload, model: row.model,
                   created_at: row.created_at };
        box.innerHTML = renderResult(result);
      }
      box.scrollIntoView({ behavior: 'smooth', block: 'start' });
    };
  });
}

export async function render(root, params = {}) {
  if (!store.dashboard) await store.loadDashboard();
  const pj = await api.get('/api/projects');
  projectCache = pj.ok ? pj.data.items : [];
  if (params.mode && MODES.some((m) => m.key === params.mode)) mode = params.mode;
  if (params.projectId) presetProjectId = Number(params.projectId);
  result = null;
  const status = await api.get('/api/ai/status');
  const ready = status.ok && status.data.ready;

  await Promise.all([loadHistory(), loadKb()]);

  root.innerHTML = `
    <div class="page stack">
      ${ready ? '' : `<div class="card pad" style="border-color:#F0CBD5;background:#FFF8F9">
        <div class="row"><span class="badge" style="background:#FCEBEF;color:#B23A55">未就绪</span>
        <span class="tiny">没有检测到环境变量 DEEPSEEK_API_KEY，AI 功能不可用。设置后重启本程序。</span></div></div>`}

      <div class="card">
        <div class="ai-modes" style="margin:20px 24px 0">
          ${MODES.map((m) => `
            <button class="ai-mode ${mode === m.key ? 'on' : ''}" data-mode="${m.key}">
              <strong>${esc(m.name)}</strong><span>${esc(m.desc)}</span>
            </button>`).join('')}
        </div>
        <div class="card-body ai-form" id="ai-form">${formFields()}</div>
        <div class="row" style="justify-content:flex-end;gap:10px;padding:0 26px 22px">
          <button class="btn lg" id="ai-stability" title="同一输入连跑 3 次，看分数波动大不大">稳定性测试</button>
          <button class="btn primary lg" id="ai-submit">开始评估</button>
        </div>
      </div>

      <div id="ai-stability-box"></div>
      <div id="ai-result">${renderResult(result)}</div>

      <div class="grid-2">
        <div class="card">
          <div class="card-head"><h3>历史评估</h3><span class="sub">最近 20 次</span></div>
          <div class="card-body" style="padding-top:8px" id="ai-history">${renderHistory()}</div>
        </div>
        <div class="card">
          <div class="card-head"><h3>市场要求知识库</h3><span class="sub">AI 评估时会参考</span></div>
          <div class="card-body" style="padding-top:6px" id="ai-kb">${renderKb()}</div>
        </div>
      </div>
    </div>`;

  root.querySelector('#ai-result').onclick = (event) => {
    const button = event.target.closest('[data-evidence]');
    if (!button) return;
    const code = button.dataset.evidence || '';
    const id = Number(code.replace(/^T/, ''));
    const tech = (store.dashboard?.techs || []).find((t) => t.id === id);
    if (tech) go('library', { techId: tech.id });
    else toast('这条学习记录已删除或归档', 'err');
  };
  root.querySelector('.ai-modes').onclick = (e) => {
    const btn = e.target.closest('[data-mode]');
    if (!btn) return;
    mode = btn.dataset.mode;
    root.querySelectorAll('.ai-mode').forEach((b) => b.classList.toggle('on', b === btn));
    root.querySelector('#ai-form').innerHTML = formFields();
    bindCalibrate(root);
    const sel1 = root.querySelector('#ai-project');
    if (sel1) sel1.onchange = updateFileHint;
    updateFileHint();
  };

  bindCalibrate(root);
  const sel2 = root.querySelector('#ai-project');
  if (sel2) sel2.onchange = updateFileHint;
  updateFileHint();
  root.querySelector('#ai-submit').onclick = () => submit(root);
  root.querySelector('#ai-stability').onclick = () => runStability(root);
  bindHistory();
  bindKb();
}
