/* 弹窗：表单 / 确认框 */
import { $, esc } from './utils.js';

/** Toast UI 工具栏按钮的中文名（按钮本身只有图标，看不懂） */
const TOOLBAR_ZH = {
  heading: '标题',
  bold: '加粗',
  italic: '斜体',
  strike: '删除线',
  'bullet-list': '无序列表',
  'ordered-list': '有序列表',
  'task-list': '待办',
  table: '插入表格',
  link: '插入链接',
  image: '插入图片',
  quote: '引用',
  code: '行内代码',
  codeblock: '代码块',
  more: '更多',
};

/** 给编辑器工具栏挂上中文提示：悬停显示中文名，读屏器也念中文 */
export function localizeToolbar(scope) {
  const bar = scope && scope.querySelector ? scope.querySelector('.toastui-editor-toolbar') : null;
  if (!bar) return;
  bar.querySelectorAll('button').forEach((btn) => {
    const key = Object.keys(TOOLBAR_ZH).find((name) => btn.classList.contains(name));
    if (!key) return;
    const zh = TOOLBAR_ZH[key];
    // 不设 title：否则浏览器原生提示会和我们的中文气泡叠在一起。
    // 只用 aria-label 保无障碍，视觉提示统一走 CSS 的 ::after 气泡。
    btn.removeAttribute('title');
    btn.setAttribute('aria-label', zh);
    btn.dataset.zh = zh;
  });
}

function mount(html, onMount) {
  const host = $('#modal-host');
  host.hidden = false;
  host.innerHTML = html;
  host.onclick = (e) => { if (e.target === host) close(); };
  if (onMount) onMount(host);
  return host;
}

export function close() {
  const host = $('#modal-host');
  if (!host) return;
  host.hidden = true;
  host.innerHTML = '';
}

export function confirmDialog({ title, message, confirmText = '确定', danger = false }) {
  return new Promise((resolve) => {
    const host = mount(`
      <div class="modal">
        <h3 style="font-size:19px;font-weight:650;margin-bottom:10px">${esc(title)}</h3>
        <p style="font-size:15px;color:var(--text-2);line-height:1.75">${esc(message)}</p>
        <div class="row" style="justify-content:flex-end;margin-top:24px;gap:10px">
          <button class="btn" data-act="cancel">取消</button>
          <button class="btn ${danger ? 'danger' : 'primary'}" data-act="ok">${esc(confirmText)}</button>
        </div>
      </div>`);
    const done = (value) => { close(); resolve(value); };
    host.querySelector('[data-act="cancel"]').onclick = () => done(false);
    host.querySelector('[data-act="ok"]').onclick = () => done(true);
  });
}

export function formDialog({ title, fields, submitText = '确定' }) {
  const controls = fields.map((field) => {
    if (field.type === 'select') {
      const options = field.options.map((opt) =>
        `<option value="${esc(opt.value)}" ${String(opt.value) === String(field.value) ? 'selected' : ''}>${esc(opt.label)}</option>`).join('');
      return `<div class="field" style="margin-bottom:16px">
        <label>${esc(field.label)}</label>
        <select class="select" data-key="${field.key}">${options}</select>
      </div>`;
    }
    if (field.type === 'multi') {
      const picked = (field.value || []).map(String);
      // 按「领域」分组，组内只显示技术栈名，长的换行撑高整行的问题就没了
      const groups = new Map();
      (field.options || []).forEach((opt) => {
        const parts = String(opt.label).split(' / ');
        const domain = parts.length > 1 ? parts[0] : '其他';
        const name = parts.length > 1 ? parts.slice(1).join(' / ') : parts[0];
        if (!groups.has(domain)) groups.set(domain, []);
        groups.get(domain).push({ ...opt, name });
      });
      const body = Array.from(groups.entries()).map(([domain, opts]) => `
        <div class="chk-group">
          <div class="chk-group-title">${esc(domain)}<span class="tiny muted">${opts.length}</span></div>
          <div class="chk-group-body">
            ${opts.map((opt) => `
              <label class="chk" title="${esc(domain)} / ${esc(opt.name)}">
                <input type="checkbox" value="${esc(opt.value)}"
                       data-label="${esc(opt.name)}" ${picked.includes(String(opt.value)) ? 'checked' : ''} />
                <span>${esc(opt.name)}</span>
              </label>`).join('')}
          </div>
        </div>`).join('');
      return `<div class="field multi-field" style="margin-bottom:16px">
        <label>${esc(field.label)} <span class="tiny muted" data-count>已选 0 个</span></label>
        <div class="chk-picked" data-picked></div>
        <input class="input chk-search" data-search placeholder="搜索技术栈…" />
        <div class="chk-list" data-key="${field.key}" data-multi="1">
          ${body || '<span class="tiny muted">暂无可选项</span>'}
        </div>
      </div>`;
    }
    if (field.type === 'textarea') {
      const rows = Math.max(1, Number(field.rows) || 3);
      return `<div class="field" style="margin-bottom:16px">
        <label>${esc(field.label)}</label>
        <textarea class="textarea" data-key="${field.key}" rows="${rows}"
                  placeholder="${esc(field.placeholder || '')}">${esc(field.value || '')}</textarea>
      </div>`;
    }
    return `<div class="field" style="margin-bottom:16px">
      <label>${esc(field.label)}</label>
      <input class="input" data-key="${field.key}" value="${esc(field.value || '')}"
             placeholder="${esc(field.placeholder || '')}" />
    </div>`;
  }).join('');

  return new Promise((resolve) => {
    const host = mount(`
      <div class="modal">
        <h3 style="font-size:19px;font-weight:650;margin-bottom:18px">${esc(title)}</h3>
        ${controls}
        <div class="row" style="justify-content:flex-end;margin-top:8px;gap:10px">
          <button class="btn" data-act="cancel">取消</button>
          <button class="btn primary" data-act="ok">${esc(submitText)}</button>
        </div>
      </div>`, (root) => {
      root.querySelectorAll('.chk-list[data-multi]').forEach((list) => {
        const box = list.closest('.multi-field');
        const pickedBox = box.querySelector('[data-picked]');
        const countEl = box.querySelector('[data-count]');
        const search = box.querySelector('[data-search]');
        const sync = () => {
          const on = Array.from(list.querySelectorAll('input:checked'));
          pickedBox.innerHTML = on.length
            ? on.map((i) => `<button type="button" class="chip" data-unpick="${esc(i.value)}">${
                esc(i.dataset.label || i.value)}<span aria-hidden="true">×</span></button>`).join('')
            : '<span class="tiny muted">还没选</span>';
          if (countEl) countEl.textContent = `已选 ${on.length} 个`;
        };
        pickedBox.onclick = (e) => {
          const chip = e.target.closest('[data-unpick]');
          if (!chip) return;
          const cb = list.querySelector(`input[value="${CSS.escape(chip.dataset.unpick)}"]`);
          if (cb) { cb.checked = false; sync(); }
        };
        list.addEventListener('change', sync);
        if (search) {
          search.oninput = () => {
            const q = search.value.trim().toLowerCase();
            list.querySelectorAll('.chk-group').forEach((group) => {
              let shown = 0;
              group.querySelectorAll('.chk').forEach((row) => {
                const hit = !q || row.textContent.toLowerCase().includes(q);
                row.hidden = !hit;
                if (hit) shown += 1;
              });
              group.hidden = shown === 0;
            });
          };
        }
        sync();
      });
      const first = root.querySelector('[data-key]');
      if (first) { first.focus(); first.select?.(); }
    });
    const collect = () => {
      const result = {};
      host.querySelectorAll('[data-key]').forEach((el) => {
        if (el.dataset.multi) {
          result[el.dataset.key] = Array.from(el.querySelectorAll('input:checked')).map((i) => i.value);
        } else {
          result[el.dataset.key] = el.value.trim();
        }
      });
      return result;
    };
    const done = (value) => { close(); resolve(value); };
    host.querySelector('[data-act="cancel"]').onclick = () => done(null);
    host.querySelector('[data-act="ok"]').onclick = () => done(collect());
    host.onkeydown = (e) => { if (e.key === 'Enter' && e.target.tagName === 'INPUT') done(collect()); };
  });
}


/** 单选面板：点一下就选中返回，用于难度这类轻量修改 */
export function pickDialog({ title, hint = '', options }) {
  return new Promise((resolve) => {
    const body = options.map((opt) => `
      <button class="pick-item ${opt.active ? 'active' : ''}" data-value="${esc(opt.value)}">
        <span class="pick-label">${esc(opt.label)}</span>
        ${opt.desc ? `<span class="pick-desc">${esc(opt.desc)}</span>` : ''}
      </button>`).join('');
    const host = mount(`
      <div class="modal" style="width:420px">
        <h3 style="font-size:18px;font-weight:650;margin-bottom:6px">${esc(title)}</h3>
        ${hint ? `<p class="tiny muted" style="margin-bottom:14px">${esc(hint)}</p>` : ''}
        <div class="pick-list">${body}</div>
        <div class="row" style="justify-content:flex-end;margin-top:16px">
          <button class="btn" data-act="cancel">取消</button>
        </div>
      </div>`);
    const done = (value) => { close(); resolve(value); };
    host.querySelectorAll('.pick-item').forEach((btn) => {
      btn.onclick = () => done(btn.dataset.value);
    });
    host.querySelector('[data-act="cancel"]').onclick = () => done(null);
  });
}


/** 富文本弹窗：知识库这种长文本用所见即所得，别再给一个光秃秃的 textarea */
export function openRichEditor({ title, value = '', hint = '', submitText = '保存' }) {
  return new Promise((resolve) => {
    if (!window.toastui) { resolve(null); return; }
    let editor = null;

    const host = mount(`
      <div class="modal modal-editor">
        <div class="modal-editor-head">
          <h3>${esc(title)}</h3>
          <span class="tiny muted">${esc(hint)}</span>
        </div>
        <div class="modal-editor-body" id="rich-editor"></div>
        <div class="row modal-editor-foot">
          <span class="tiny muted">Ctrl + S 保存 · 点遮罩取消</span>
          <span class="grow"></span>
          <button class="btn" data-act="cancel">取消</button>
          <button class="btn primary" data-act="ok">${esc(submitText)}</button>
        </div>
      </div>`);

    editor = new window.toastui.Editor({
      el: host.querySelector('#rich-editor'),
      height: '100%',
      initialEditType: 'wysiwyg',
      previewStyle: 'tab',
      language: 'zh-CN',
      initialValue: value,
      usageStatistics: false,
      autofocus: true,
      toolbarItems: [
        ['heading', 'bold', 'italic', 'strike'],
        ['ul', 'ol', 'task'],
        ['table', 'link', 'image'],
        ['quote', 'code', 'codeblock'],
      ],
    });

    localizeToolbar(host);

    const done = (ok) => {
      let text = null;
      if (ok) {
        try { text = editor.getMarkdown(); } catch (err) { text = null; }
      }
      try { editor.destroy(); } catch (err) { /* 已销毁时忽略 */ }
      close();
      resolve(text);
    };

    host.onclick = (e) => { if (e.target === host) done(false); };
    host.querySelector('[data-act="cancel"]').onclick = () => done(false);
    host.querySelector('[data-act="ok"]').onclick = () => done(true);
    host.onkeydown = (e) => {
      if (e.ctrlKey && e.key.toLowerCase() === 's') { e.preventDefault(); done(true); }
    };
  });
}


/** 重要操作：必须连点两次才生效 */
export async function confirmDanger({ title, message, confirmText = '删除', detail = '' }) {
  const first = await confirmDialog({ title, message, confirmText, danger: true });
  if (!first) return false;
  return new Promise((resolve) => {
    const host = mount(`
      <div class="modal" style="border:1px solid #F0CBD5">
        <div class="row" style="gap:8px;margin-bottom:8px">
          <span class="badge" style="background:#FCEBEF;color:#B23A55">二次确认</span>
        </div>
        <h3 style="font-size:18px;font-weight:650;margin-bottom:8px">确定要「${esc(confirmText)}」吗？</h3>
        <p style="font-size:14.5px;color:var(--text-2);line-height:1.75">
          这个操作不可撤销。${detail ? esc(detail) : ''}
        </p>
        <div class="row" style="justify-content:flex-end;margin-top:20px;gap:10px">
          <button class="btn" data-act="cancel">我再想想</button>
          <button class="btn danger" data-act="ok">确认，${esc(confirmText)}</button>
        </div>
      </div>`);
    const done = (v) => { close(); resolve(v); };
    host.querySelector('[data-act="cancel"]').onclick = () => done(false);
    host.querySelector('[data-act="ok"]').onclick = () => done(true);
  });
}
