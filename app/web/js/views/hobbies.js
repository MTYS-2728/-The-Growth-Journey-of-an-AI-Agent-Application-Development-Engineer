/* 其他技能 / 爱好：记录 AI Agent 之外的积累，并让 AI 评估它与岗位的联系 */
import { api } from '../api.js';
import { esc, toast } from '../utils.js';
import { formDialog, confirmDanger } from '../ui.js';

export const title = '其他技能';
export const subtitle = '摄影、写作、打球也算能力——让 AI 判断它和目标岗位的联系';

let items = [];
let opened = new Set();

const LEVELS = { 1: '入门', 2: '熟练', 3: '比较熟练', 4: '很熟练', 5: '精通' };

function scoreColor(score) {
  if (score === null || score === undefined) return 'var(--text-4)';
  if (score < 40) return '#8B96AB';
  if (score < 70) return '#A96724';
  return '#166F4F';
}

function card(item) {
  const payload = item.ai_payload || {};
  const hasAi = typeof item.ai_score === 'number';
  const open = opened.has(item.id);
  return `
  <div class="hobby-card ${open ? 'open' : ''}" data-id="${item.id}">
    <div class="hobby-head">
      <div class="hobby-title">
        <strong>${esc(item.name)}</strong>
        <span class="badge ${item.category === '爱好' ? 'amber' : 'blue'}">${esc(item.category)}</span>
        <span class="badge gray">${esc(LEVELS[item.level] || '')}</span>
        ${item.years ? `<span class="badge gray">${item.years} 年</span>` : ''}
      </div>
      <div class="hobby-score" style="color:${scoreColor(item.ai_score)}">
        ${hasAi ? item.ai_score : '—'}<small>${hasAi ? ' 分' : ''}</small>
      </div>
      <div class="hobby-acts">
        <button class="btn sm ${hasAi ? '' : 'primary'}" data-review="${item.id}">${hasAi ? '重新评价' : 'AI 评价'}</button>
        <button class="btn sm" data-edit="${item.id}">编辑</button>
        <button class="btn sm danger" data-del="${item.id}">删除</button>
      </div>
    </div>
    ${item.note ? `<p class="hobby-note">${esc(item.note)}</p>` : ''}
    ${open && hasAi ? renderAi(payload, item) : ''}
    ${open && !hasAi ? '<p class="tiny muted" style="margin-top:10px">还没有 AI 评价，点右上角「AI 评价」</p>' : ''}
  </div>`;
}

function renderAi(payload, item) {
  const lines = (arr) => (arr || []).map((x) => `<li>${esc(x)}</li>`).join('');
  return `
  <div class="hobby-ai">
    <div class="row" style="gap:10px;margin-bottom:10px">
      <span class="badge ${item.ai_score >= 70 ? 'green' : item.ai_score >= 40 ? 'amber' : 'gray'}">
        ${esc(payload.level || '')}
      </span>
      <strong style="font-size:15px">${esc(payload.verdict || '')}</strong>
    </div>
    ${(payload.transferable || []).length ? `<div class="ai-sec"><h4>能迁移过来的能力</h4><ul>${lines(payload.transferable)}</ul></div>` : ''}
    ${(payload.gaps || []).length ? `<div class="ai-sec"><h4>还缺什么</h4><ul>${lines(payload.gaps)}</ul></div>` : ''}
    ${payload.resume_tip ? `<div class="ai-sec"><h4>简历可以这么写</h4>
      <p class="resume-tip">「${esc(payload.resume_tip)}」</p></div>` : ''}
    ${(payload.suggestions || []).length ? `<div class="ai-sec"><h4>怎么和工作结合</h4><ul>${lines(payload.suggestions)}</ul></div>` : ''}
  </div>`;
}

function paint(root) {
  const box = root.querySelector('#hobby-list');
  if (!items.length) {
    box.innerHTML = `<div class="empty"><div class="ico">✧</div>
      还没有记录。点右上角「＋ 新增」，写上你会的其他东西。</div>`;
    return;
  }
  box.innerHTML = items.map(card).join('');
}

async function load(root) {
  const res = await api.get('/api/hobbies');
  if (!res.ok) return toast(res.error.message, 'err');
  items = res.data.items;
  paint(root);
}

async function createItem(root) {
  const out = await formDialog({
    title: '新增技能 / 爱好',
    submitText: '添加',
    fields: [
      { key: 'name', label: '名称 *', placeholder: '例：摄影 / 写作 / 打篮球 / 英语口语' },
      { key: 'category', label: '类别', type: 'select', value: '爱好',
        options: [{ value: '技能', label: '技能' }, { value: '爱好', label: '爱好' }] },
      { key: 'level', label: '自评熟练度', type: 'select', value: 3,
        options: [1, 2, 3, 4, 5].map((n) => ({ value: n, label: `${n} · ${LEVELS[n]}` })) },
      { key: 'years', label: '持续了几年', placeholder: '例：3' },
      { key: 'note', label: '补充说明', type: 'textarea', placeholder: '做到什么程度、有没有作品、拿过什么结果' },
    ],
  });
  if (!out) return;
  if (!out.name) return toast('名称不能为空', 'err');
  const res = await api.post('/api/hobbies', {
    name: out.name, category: out.category, level: Number(out.level),
    years: Number(out.years || 0), note: out.note,
  });
  if (!res.ok) return toast(res.error.message, 'err');
  toast('已添加', 'ok');
  await load(root);
}

async function editItem(root, id) {
  const item = items.find((i) => i.id === id);
  if (!item) return;
  const out = await formDialog({
    title: '编辑',
    submitText: '保存',
    fields: [
      { key: 'name', label: '名称', value: item.name },
      { key: 'category', label: '类别', type: 'select', value: item.category,
        options: [{ value: '技能', label: '技能' }, { value: '爱好', label: '爱好' }] },
      { key: 'level', label: '自评熟练度', type: 'select', value: item.level,
        options: [1, 2, 3, 4, 5].map((n) => ({ value: n, label: `${n} · ${LEVELS[n]}` })) },
      { key: 'years', label: '持续了几年', value: item.years ?? 0 },
      { key: 'note', label: '补充说明', type: 'textarea', value: item.note || '' },
    ],
  });
  if (!out) return;
  const res = await api.patch(`/api/hobbies/${id}`, {
    name: out.name, category: out.category, level: Number(out.level),
    years: Number(out.years || 0), note: out.note,
  });
  if (!res.ok) return toast(res.error.message, 'err');
  toast('已保存', 'ok');
  await load(root);
}

async function review(root, id, btn) {
  btn.disabled = true;
  btn.textContent = 'AI 分析中…';
  const res = await api.post(`/api/hobbies/${id}/review`, {});
  btn.disabled = false;
  btn.textContent = '重新评价';
  if (!res.ok) {
    btn.textContent = 'AI 评价';
    return toast(res.error.message, 'err');
  }
  opened.add(id);
  toast(`关联度 ${res.data.score} 分`, 'ok');
  await load(root);
}

export async function render(root) {
  root.innerHTML = `
    <div class="page stack">
      <div class="card pad" style="background:linear-gradient(135deg,#F7F9FF,#FBF7FE);border-color:#E7EBF8">
        <div class="row between wrap">
          <div>
            <h3 style="font-size:16px;font-weight:650">AI Agent 之外的你</h3>
            <p class="tiny muted" style="margin-top:4px;max-width:640px;line-height:1.7">
              面试官常问「除了写代码你还有什么」。把这些写进来，让 AI 判断哪些能力能迁移到岗位上、
              简历里该怎么表述——而不是只会说「我爱好广泛」。
            </p>
          </div>
          <button class="btn primary" id="hobby-add">＋ 新增</button>
        </div>
      </div>
      <div class="stack-sm" id="hobby-list"></div>
    </div>`;

  root.querySelector('#hobby-add').addEventListener('click', () => createItem(root));

  root.querySelector('#hobby-list').addEventListener('click', async (e) => {
    const rev = e.target.closest('[data-review]');
    if (rev) return review(root, Number(rev.dataset.review), rev);

    const edit = e.target.closest('[data-edit]');
    if (edit) return editItem(root, Number(edit.dataset.edit));

    const del = e.target.closest('[data-del]');
    if (del) {
      const id = Number(del.dataset.del);
      const item = items.find((i) => i.id === id);
      const ok = await confirmDanger({
        title: `删除「${item ? item.name : ''}」？`,
        message: '记录和 AI 评价会一起删掉。',
        confirmText: '删除',
      });
      if (!ok) return;
      const res = await api.del(`/api/hobbies/${id}`);
      if (!res.ok) return toast(res.error.message, 'err');
      opened.delete(id);
      toast('已删除', 'ok');
      await load(root);
      return;
    }

    const cardEl = e.target.closest('.hobby-card');
    if (cardEl) {
      const id = Number(cardEl.dataset.id);
      if (opened.has(id)) opened.delete(id); else opened.add(id);
      paint(root);
    }
  });

  await load(root);
}
