/* 评分设置 + 数据管理 */
import { api } from '../api.js';
import { store } from '../store.js';
import { esc, fmtScore, toast, debounce } from '../utils.js';
import { confirmDialog, confirmDanger, formDialog } from '../ui.js';
import { syncSidebar } from '../shell.js';

export const title = '参数评定';
export const subtitle = '三个参数决定分数怎么算，改完立刻生效';

const SLIDERS = [
  {
    key: 'partial_credit', name: '「学习中」折算分数',
    desc: '还没完全掌握的知识点算多少分', min: 0, max: 90, step: 5, unit: ' 分',
  },
  {
    key: 'importance_factor', name: '重要度权重',
    desc: '调大后核心考点占更大比重', min: 0.5, max: 1.5, step: 0.1, unit: '×',
  },
  {
    key: 'difficulty_factor', name: '难度权重',
    desc: '调大后难知识点占更大比重', min: 0.5, max: 1.5, step: 0.1, unit: '×',
  },
];

function sliderRow(item, value) {
  return `
  <div class="weight-item">
    <div class="top">
      <span class="name">${esc(item.name)}</span>
      <span class="desc">${esc(item.desc)}</span>
    </div>
    <div class="slider-row">
      <input type="range" min="${item.min}" max="${item.max}" step="${item.step}"
             value="${value}" data-key="${item.key}" data-unit="${item.unit}" />
      <span class="slider-val" data-val="${item.key}">${value}${item.unit}</span>
    </div>
  </div>`;
}

function readValues(root) {
  const values = {};
  root.querySelectorAll('input[type="range"]').forEach((el) => {
    values[el.dataset.key] = Number(el.value);
  });
  return values;
}

const preview = debounce(async (root) => {
  const v = readValues(root);
  const res = await api.get('/api/score/preview', {
    p: v.partial_credit, i: v.importance_factor, d: v.difficulty_factor,
  });
  if (!res.ok) return;
  const base = store.dashboard?.overall || 0;
  const delta = res.data.overall - base;
  root.querySelector('#pv-score').textContent = fmtScore(res.data.overall);
  root.querySelector('#pv-level').textContent = `${res.data.level.code} · ${res.data.level.title}`;
  const el = root.querySelector('#pv-delta');
  el.textContent = `相对当前 ${delta >= 0 ? '+' : ''}${fmtScore(delta)}`;
  el.style.color = delta > 0.05 ? 'var(--green)' : delta < -0.05 ? '#B23A55' : 'var(--text-3)';
}, 200);

function fmtBytes(n) {
  if (n >= 1024 * 1024) return `${(n / 1024 / 1024).toFixed(1)} MB`;
  return `${(n / 1024).toFixed(0)} KB`;
}

async function loadBackupInfo(root) {
  const box = root.querySelector('#bk-info');
  if (!box) return;
  const res = await api.get('/api/data/backups');
  if (!res.ok) {
    box.textContent = '备份信息读取失败';
    return;
  }
  const d = res.data;
  const pct = Math.min(100, (d.total / d.max_bytes) * 100);
  const full = d.count >= d.max_count;
  box.innerHTML = `
    <div class="row between" style="gap:10px">
      <span>已有 <b>${d.count}</b> / ${d.max_count} 份，共 <b>${fmtBytes(d.total)}</b> / ${fmtBytes(d.max_bytes)}</span>
      <span class="tiny muted">${d.latest ? `最近 ${esc(d.latest_at)}` : '还没有备份'}</span>
    </div>
    <div class="bk-bar"><i style="width:${pct.toFixed(1)}%;background:${pct > 80 ? '#E0A03C' : 'var(--primary)'}"></i></div>
    <div class="tiny muted" style="margin-top:5px">
      ${d.total > d.max_bytes ? '备份占用已超出预算，最新快照始终保留' : full ? '已达份数上限，下次备份会自动删掉最旧的一份' : '每天启动自动备份一次，超上限时从最旧的开始删'}
    </div>`;
}

async function importJson(root) {
  const choice = await formDialog({
    title: '导入 JSON',
    submitText: '选择文件',
    fields: [
      {
        key: 'mode', label: '导入方式', type: 'select', value: 'merge',
        options: [
          { value: 'merge', label: '合并：同名技术栈/知识点更新，其余保留' },
          { value: 'replace', label: '覆盖：先清空自定义内容，再导入' },
        ],
      },
    ],
  });
  if (!choice) return;

  const input = document.createElement('input');
  input.type = 'file';
  input.accept = '.json,application/json';
  input.style.display = 'none';
  document.body.appendChild(input);
  input.onchange = async () => {
    const file = (input.files || [])[0];
    input.remove();
    if (!file) return;

    let payload;
    try {
      payload = JSON.parse(await file.text());
    } catch (err) {
      return toast('文件不是合法的 JSON', 'err');
    }
    if (!payload || !Array.isArray(payload.points)) {
      return toast('这不是本程序导出的文件（缺少 points）', 'err');
    }

    const counts = {
      domains: (payload.domains || []).length,
      techs: (payload.techs || []).length,
      points: payload.points.length,
    };
    const summary = `文件：${file.name}\n技术栈 ${counts.techs} 个 · 知识点 ${counts.points} 个 · 领域 ${counts.domains} 个`;
    const modeLabel = choice.mode === 'replace' ? '覆盖导入（先清空自定义内容）' : '合并导入';

    const ok = choice.mode === 'replace'
      ? await confirmDanger({
          title: '确认覆盖导入？',
          message: `${summary}\n方式：${modeLabel}`,
          confirmText: '覆盖导入',
          detail: '当前的自定义技术栈、知识点会被清空后重新写入。',
        })
      : await confirmDialog({
          title: '确认导入？',
          message: `${summary}\n方式：${modeLabel}`,
          confirmText: '开始导入',
        });
    if (!ok) return;

    const res = await api.post('/api/data/import_file', {
      content: JSON.stringify(payload),
      mode: choice.mode,
    });
    if (!res.ok) return toast(res.error.message, 'err');

    const st = res.data.stats || {};
    const extra = res.data.snapshot ? `（导入前已自动备份：${res.data.snapshot}）` : '';
    toast(`导入完成：技术栈 ${st.techs || 0} 个、知识点 ${st.points || 0} 个${extra}`, 'ok');
    await store.loadMeta();
    await store.loadDashboard();
    syncSidebar();
  };
  input.click();
}

export async function render(root) {
  await store.loadSettings();
  if (!store.dashboard) await store.loadDashboard();
  const values = store.settings.values;

  root.innerHTML = `
    <div class="page grid-2">
      <div class="card">
        <div class="card-head"><h3>评分参数</h3><span class="sub">拖动看右侧变化</span></div>
        <div class="card-body" style="padding-top:8px">
          ${SLIDERS.map((s) => sliderRow(s, values[s.key])).join('')}
          <div class="row" style="margin-top:20px;justify-content:space-between">
            <span class="tiny muted">知识点得分 = 完成情况折算，再按重要度 × 难度加权</span>
            <button class="btn" id="btn-reset">恢复默认</button>
          </div>
        </div>
      </div>

      <div class="stack-sm">
        <div class="card pad">
          <div class="row between" style="align-items:flex-start">
            <div>
              <div class="tiny muted" style="margin-bottom:2px">试算得分（未保存）</div>
              <div class="big" id="pv-score" style="font-size:42px;font-weight:680;color:var(--primary-deep);letter-spacing:-1.5px;line-height:1.1">
                ${fmtScore(store.dashboard.overall)}
              </div>
              <div class="lvl" id="pv-level" style="font-size:14px;color:var(--text-2);margin-top:4px">
                ${esc(store.dashboard.level.code)} · ${esc(store.dashboard.level.title)}
              </div>
            </div>
            <span id="pv-delta" style="font-size:14px;color:var(--text-3);font-family:var(--mono)">相对当前 +0.0</span>
          </div>
          <button class="btn primary lg" id="btn-save" style="width:100%;margin-top:22px">保存参数</button>
        </div>

        <div class="card">
          <div class="card-head"><h3>数据</h3><span class="sub">都在 data 目录里</span></div>
          <div class="card-body" style="padding-top:6px">
            <div id="bk-info" class="bk-info">—</div>
            <div class="data-row">
              <div>
                <div class="label">备份数据库</div>
                <div class="desc">复制一份 .db 到 data/backups</div>
              </div>
              <button class="btn sm" id="btn-backup">备份</button>
            </div>
            <div class="data-row">
              <div>
                <div class="label">导出 JSON</div>
                <div class="desc">换电脑或长期存档用</div>
              </div>
              <button class="btn sm" id="btn-export">导出</button>
            </div>
            <div class="data-row">
              <div>
                <div class="label">导入 JSON</div>
                <div class="desc">从备份文件恢复，可合并或覆盖</div>
              </div>
              <button class="btn sm" id="btn-import">导入</button>
            </div>
            <div class="data-row">
              <div>
                <div class="label">全部标记为未开始</div>
                <div class="desc">只清完成情况，不动知识点</div>
              </div>
              <button class="btn sm" id="btn-clear">清空</button>
            </div>
            <div class="data-row">
              <div>
                <div class="label">恢复出厂</div>
                <div class="desc">删掉自定义内容，重建内置清单</div>
              </div>
              <button class="btn sm danger" id="btn-factory">重置</button>
            </div>
          </div>
        </div>
      </div>
    </div>`;

  root.querySelectorAll('input[type="range"]').forEach((el) => {
    el.addEventListener('input', () => {
      root.querySelector(`[data-val="${el.dataset.key}"]`).textContent =
        `${el.value}${el.dataset.unit}`;
      preview(root);
    });
  });

  root.querySelector('#btn-save').addEventListener('click', async () => {
    const res = await api.put('/api/settings', readValues(root));
    if (!res.ok) return toast(res.error.message, 'err');
    toast(`已保存，总分 ${fmtScore(res.data.overall)}`, 'ok');
    await store.loadSettings();
    await store.loadDashboard();
    syncSidebar();
  });

  root.querySelector('#btn-reset').addEventListener('click', async () => {
    const res = await api.post('/api/settings/reset', {});
    if (!res.ok) return toast(res.error.message, 'err');
    toast('已恢复默认参数', 'ok');
    await store.loadSettings();
    await store.loadDashboard();
    syncSidebar();
    render(root);
  });

  loadBackupInfo(root);
  root.querySelector('#btn-backup').addEventListener('click', async () => {
    const res = await api.post('/api/data/backup', {});
    if (!res.ok) return toast(res.error.message, 'err');
    toast(`已备份：${res.data.name}`, 'ok');
    await loadBackupInfo(root);
  });

  root.querySelector('#btn-export').addEventListener('click', async () => {
    const res = await api.post('/api/data/export_file', {});
    if (!res.ok) return toast(res.error.message, 'err');
    toast(`已导出：data/exports/${res.data.name}`, 'ok');
  });

  root.querySelector('#btn-import').addEventListener('click', () => importJson(root));

  root.querySelector('#btn-clear').addEventListener('click', async () => {
    const ok = await confirmDanger({
      title: '全部标记为未开始？',
      message: '所有知识点的完成情况会归零，得分回到 0。知识点本身不受影响。',
      confirmText: '清空完成情况',
    });
    if (!ok) return;
    const res = await api.post('/api/data/reset', { mode: 'progress' });
    if (!res.ok) return toast(res.error.message, 'err');
    toast('已清空完成情况', 'ok');
    await store.loadDashboard();
    syncSidebar();
  });

  root.querySelector('#btn-factory').addEventListener('click', async () => {
    const ok = await confirmDanger({
      title: '恢复出厂设置？',
      message: '会删除所有自定义领域、技术栈、知识点与 AI 记录，并重建内置清单。资料库文件保留。',
      confirmText: '恢复出厂',
      detail: '建议先点「备份」留一份快照。',
    });
    if (!ok) return;
    const res = await api.post('/api/data/reset', { mode: 'factory' });
    if (!res.ok) return toast(res.error.message, 'err');
    toast('已恢复出厂', 'ok');
    await store.loadMeta();
    await store.loadDashboard();
    syncSidebar();
    render(root);
  });
}
