/* 资料库：领域 / 技术栈 / 文件（所见即所得编辑） */
import { api } from '../api.js';
import { esc, toast } from '../utils.js';
import { confirmDialog, confirmDanger, formDialog, localizeToolbar } from '../ui.js';
import { cleanHeading } from '../md.js';

export const title = '资料库';
export const subtitle = '每个技术栈自己建资料、笔记和附件，用多少建多少';

let tree = [];
let current = { path: '', dir: '', techId: null, content: '', dirty: false, isMd: true };
let expanded = new Set();
let fileIndex = [];
let editor = null;
let uploadInput = null;

/* 打开文档的提示 / 分帧 / 竞态控制。
   实测：后端读 90 万字只要 3ms，慢的是 Toast UI 把整篇排成可编辑文档（占住主线程数秒）。
   所以必须在开工前先把提示画出来，否则点下去就是「什么都没发生」的假死。 */
let openToken = 0;
let busyTimer = null;
let busyWatchdog = null;
let outlineBootTimer = null;


/* 让浏览器真正完成一次绘制，再开始会阻塞主线程的同步工作 */
function nextPaint() {
  return new Promise((resolve) => {
    requestAnimationFrame(() => requestAnimationFrame(resolve));
  });
}

function fmtChars(n) {
  if (n >= 10000) return `${(n / 10000).toFixed(1)} 万字`;
  if (n >= 1000) return `${(n / 1000).toFixed(1)} 千字`;
  return `${n} 字`;
}

function showBusy(root, label, chars, phase) {
  const main = root.querySelector('#lib-main');
  if (!main) return;                       // 视图已切走
  let box = main.querySelector('#lib-busy');
  if (!box) {
    box = document.createElement('div');
    box.id = 'lib-busy';
    box.className = 'lib-busy';
    main.appendChild(box);
  }
  box.innerHTML = `
    <div class="lib-busy-card">
      <div class="lib-busy-spin"></div>
      <div class="lib-busy-name">${esc(label)}</div>
      <div class="lib-busy-meta">${chars ? `${fmtChars(chars)} · ` : ''}${esc(phase)}</div>
      <div class="lib-busy-hint">大资料要逐段排版成可编辑内容，稍等一下就好</div>
      <button class="btn sm" data-cancel-open>取消等待</button>
    </div>`;
  const cancel = box.querySelector('[data-cancel-open]');
  if (cancel) {
    cancel.onclick = () => {
      openToken += 1;              // 让还在进行中的打开流程作废
      hideBusy(root);
      toast('已取消打开', 'ok');
    };
  }
}

function armBusy(root, label) {
  clearTimeout(busyTimer);
  clearTimeout(busyWatchdog);
  // 小文件 120ms 内就打开完了，别闪一下提示；只有慢的才显示
  busyTimer = setTimeout(() => showBusy(root, label, 0, '正在读取文件…'), 120);
  // 兜底：任何分支/异常忘了收提示，也不能让用户一直盯着转圈
  busyWatchdog = setTimeout(() => {
    const main = root.querySelector('#lib-main');
    if (!main || !main.querySelector('#lib-busy')) return;
    hideBusy(root);
    toast('打开耗时过长，已取消等待；重新点一次这个文件试试', 'err');
  }, 30000);
}

function hideBusy(root) {
  clearTimeout(busyTimer);
  clearTimeout(busyWatchdog);
  const main = root.querySelector('#lib-main');
  if (main) {
    const box = main.querySelector('#lib-busy');
    if (box) box.remove();
  }
}

function extIcon(name) {
  const ext = (name.split('.').pop() || '').toLowerCase();
  if (ext === 'md') return '◧';
  if (['png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp'].includes(ext)) return '▣';
  if (ext === 'pdf') return '▤';
  if (['doc', 'docx'].includes(ext)) return '▥';
  if (['xls', 'xlsx'].includes(ext)) return '▦';
  if (['ppt', 'pptx'].includes(ext)) return '▧';
  if (['zip', 'rar'].includes(ext)) return '▨';
  return '▪';
}

function indexTree(nodes, techId = null) {
  nodes.forEach((node) => {
    if (node.type === 'dir') {
      indexTree(node.children || [], node.tech_id || techId);
    } else {
      fileIndex.push({ path: node.path, name: node.name, techId });
    }
  });
}

function nodeHtml(node) {
  if (node.type === 'file') {
    const on = current.path === node.path;
    const isMd = node.name.toLowerCase().endsWith('.md');
    const ext = (node.name.split('.').pop() || '').toLowerCase();
    return `<div class="lib-node ${on ? 'on' : ''} ${isMd ? '' : 'attach'}"
                 data-file="${esc(node.path)}" title="${esc(node.path)}">
      <span class="ico">${extIcon(node.name)}</span>
      <span class="truncate">${esc(node.name.replace(/\.md$/, ''))}</span>
      ${isMd ? '' : `<span class="badge-ext">${esc(ext)}</span>`}
      <span class="node-acts">
        <button data-rename="${esc(node.path)}" title="重命名">✎</button>
        <button data-del-file="${esc(node.path)}" title="删除">×</button>
      </span>
    </div>`;
  }

  if (node.tech_id) {
    const on = current.dir === node.path;
    const open = expanded.has(node.path);
    const kids = (node.children || []).map(nodeHtml).join('');
    return `
      <div class="lib-node point ${on ? 'on' : ''}" data-point="${esc(node.path)}"
           data-tech="${node.tech_id}" title="${esc(node.path)}">
        <span class="ico tri-ico" data-open="${open ? '1' : '0'}"></span>
        <span class="truncate">${esc(node.name)}</span>
        <span class="node-acts">
          <button data-new-md="${esc(node.path)}" data-tech="${node.tech_id}" title="新建 md 文件">＋</button>
          <button data-up="${esc(node.path)}" title="上传文件到该技术栈">⇪</button>
          <button data-reveal-dir="${esc(node.path)}" title="打开文件夹">⌸</button>
        </span>
      </div>
      ${open ? `<div class="lib-children">${kids}</div>` : ''}`;
  }

  const open = expanded.has(node.path);
  const kids = (node.children || []).map(nodeHtml).join('');
  return `
    <div>
      <div class="lib-node dir ${current.dir === node.path ? 'on' : ''}" data-dir="${esc(node.path)}" title="${esc(node.path)}">
        <span class="ico tri-ico" data-open="${open ? '1' : '0'}"></span>
        <span class="truncate">${esc(node.name)}</span>
        <span class="node-acts">
          <button data-reveal-dir="${esc(node.path)}" title="在资源管理器中打开">⌸</button>
        </span>
      </div>
      ${open ? `<div class="lib-children">${kids || '<div class="lib-node" style="cursor:default;color:var(--text-4)">（空）</div>'}</div>` : ''}
    </div>`;
}

function renderTree(root) {
  const box = root.querySelector('#lib-tree');
  if (!box) return;                 // 视图已切走
  box.innerHTML = tree.map((group) => {
    const open = expanded.has(group.path);
    return `
      <div class="lib-section">
        <div class="lib-node dir lib-domain" data-dir="${esc(group.path)}">
          <span class="ico tri-ico" data-open="${open ? '1' : '0'}"></span>
          <span class="truncate">${esc(group.label)}</span>
          <span class="lib-count">${(group.children || []).length}</span>
        </div>
        ${open ? `<div class="lib-children">${(group.children || []).map(nodeHtml).join('')}</div>` : ''}
      </div>`;
  }).join('');
  bindTree(root);
}

/* 只更新高亮，不重建整棵树：保留滚动位置，也省掉约 200 个节点的重绘 */
function highlightCurrent(root) {
  const box = root.querySelector('#lib-tree');
  if (!box) return;
  box.querySelectorAll('.lib-node.on').forEach((n) => n.classList.remove('on'));
  if (current.path) {
    box.querySelectorAll('[data-file]').forEach((n) => {
      if (n.dataset.file === current.path) n.classList.add('on');
    });
  }
  if (current.dir) {
    box.querySelectorAll('[data-point]').forEach((n) => {
      if (n.dataset.point === current.dir) n.classList.add('on');
    });
  }
}

function renderMain(root) {
  const main = root.querySelector('#lib-main');
  if (!main) return;                // 视图已切走
  const busy = main.querySelector('#lib-busy');  // 切换提示层要跨 DOM 重建保留下来
  destroyEditor();                 // 同样要在替换 DOM 之前销毁
  const hasFile = Boolean(current.path);
  const emptyDoc = current.emptyTechId ? `
    <div class="lib-empty-doc">
      <div class="ico">◧</div>
      <h3>这个技术栈还没有资料</h3>
      <div class="row">
        <button class="btn primary" data-custom-file>新建 md 文件</button>
        <button class="btn" data-upload-here>上传文件</button>
      </div>
    </div>` : `<div class="empty" style="flex:1"><div class="ico">◧</div>
             左边展开领域，点一个技术栈就能建资料或笔记</div>`;

  main.innerHTML = `
    <div class="lib-body">
      ${hasFile
        ? (current.isMd
          ? '<div class="lib-editor-host" id="lib-editor-host"></div>'
          : '<div class="lib-attach" id="lib-attach"></div>')
        : emptyDoc}
    </div>`;
  if (busy) main.appendChild(busy);
  bindMainActions(root, main);
  renderFoot(root);

  if (hasFile && current.isMd) {
    const host = main.querySelector('#lib-editor-host');
    // 12 万字以上就要排版好几秒；旧阈值 40 万只覆盖了最大的那一份
    const big = (current.content || '').length > 120000;
    const mount = () => {
      if (!host) return;
      host.innerHTML = '';
      try {
        mountEditor(root, host);
        // 目录与滚动监听延后一帧：先把正文交到用户手里，别压在首屏上
        clearTimeout(outlineBootTimer);
        outlineBootTimer = setTimeout(() => {
          buildOutline(root);
          bindScrollSpy(root);
        }, 0);
      } catch (err) {
        // 第一次排版失败：把 raw HTML 全部转义成源码再试一次（内容不丢，只是以源码显示）
        if (!host.dataset.retried) {
          host.dataset.retried = '1';
          const escaped = String(current.content || '').replace(/</g, '&lt;').replace(/>/g, '&gt;');
          try {
            mountEditor(root, host, escaped);
            toast('这篇文档里有特殊 HTML 写法，已按源码显示，内容没有改动', 'ok');
          } catch (err2) {
            showOpenError(host, root, err2);
          }
        } else {
          showOpenError(host, root, err);
        }
      } finally {
        hideBusy(root);
      }
    };
    if (big && !busy) {
      // 非切换路径（例如刷新附件）打开大资料时，仍留一个兜底提示
      host.innerHTML = '<div class="lib-opening">正在打开…这份资料比较大，大约需要几秒</div>';
      setTimeout(mount, 40);
    } else {
      // 切换路径：调用方已让出绘制帧，提示层此刻可见，直接同步挂载
      mount();
    }
  }
  if (hasFile && !current.isMd) {
    renderAttachment(main, current.path);
  }
}

/* 空态里的「新建 md / 上传」按钮在 #lib-main 内，树的委托收不到，这里单独绑 */
function bindMainActions(root, main) {
  bindDrop(root, main);
  main.onclick = async (e) => {
    if (e.target.closest('[data-custom-file]')) {
      e.preventDefault();
      return newMdFile(root);
    }
    if (e.target.closest('[data-upload-here]')) {
      e.preventDefault();
      return pickFiles(root, current.dir);
    }
  };
}

async function newMdFile(root, techId = null, dir = '') {
  const target = techId || current.techId || current.emptyTechId;
  if (!target) return toast('请先选一个技术栈', 'err');
  const form = await formDialog({
    title: '新建 md 文件',
    fields: [{ key: 'name', label: '文件名', placeholder: '例如：面试真题.md' }],
  });
  if (!form || !form.name || !form.name.trim()) return;
  const raw = form.name.trim();
  const name = raw.toLowerCase().endsWith('.md') ? raw : `${raw}.md`;
  const res = await api.post(`/api/library/tech/${target}/new`, { name });
  if (!res.ok) return toast(res.error.message, 'err');
  const folder = res.data.dir;
  expanded.add(folder);
  await loadTree(root);
  await openFile(root, res.data.path);
}

async function renameNode(root, path) {
  const currentName = path.split('/').pop().replace(/\.md$/i, '');
  const form = await formDialog({
    title: '重命名',
    fields: [{ key: 'name', label: '新文件名', value: currentName }],
  });
  if (!form || !form.name || !form.name.trim()) return;
  const res = await api.post('/api/library/rename', { path, name: form.name.trim() });
  if (!res.ok) return toast(res.error.message, 'err');
  toast('已重命名', 'ok');
  const wasOpen = current.path === path;
  await loadTree(root);
  if (wasOpen) await openFile(root, res.data.path);
}

async function deleteNode(root, path) {
  const ok = await confirmDanger({
    title: '删除这个文件？',
    message: `「${path.split('/').pop()}」会被永久删除。`,
    confirmText: '删除文件',
  });
  if (!ok) return;
  const res = await api.post('/api/library/remove', { path });
  if (!res.ok) return toast(res.error.message, 'err');
  toast('已删除', 'ok');
  if (current.path === path) {
    destroyEditor();
    const dir = path.replace(/\/[^/]+$/, '');
    // 删完还停在这个技术栈：保留 emptyTechId，空态才会有「新建 / 上传」入口
    const techId = current.emptyTechId || current.techId
      || fileIndex.find((f) => f.path === path)?.techId || null;
    current = { path: '', dir, techId, content: '', dirty: false,
                isMd: true, emptyTechId: techId };
    await loadTree(root);
    highlightCurrent(root);
    renderMain(root);
    return;
  }
  await refreshAttachments(root);
}

/* ---------------- 附件预览：图片 / PDF / 文本 / XMind / 其它 ---------------- */
const IMG_EXTS = ['png', 'jpg', 'jpeg', 'gif', 'webp', 'bmp', 'svg'];
const TEXT_EXTS = ['txt', 'json', 'csv', 'log', 'py', 'js', 'css', 'html', 'sql', 'xml',
  'yml', 'yaml', 'ini', 'bat', 'sh', 'java', 'c', 'cpp', 'h', 'ts', 'vue', 'go', 'rs', 'toml'];

function extOf(path) {
  return (path.split('.').pop() || '').toLowerCase();
}

function attachActions(name, reason) {
  return `<div class="lib-attach-card">
    <div class="ico">${extIcon(name)}</div>
    <div class="name">${esc(name)}</div>
    <div class="tiny muted">${esc(reason)}</div>
    <div class="lib-attach-acts">
      <button class="btn primary" data-attach-open>用系统程序打开</button>
      <button class="btn" data-attach-reveal>打开所在文件夹</button>
    </div>
  </div>`;
}

function bindAttachActs(host) {
  const open = host.querySelector('[data-attach-open]');
  if (open) {
    open.onclick = async () => {
      const res = await api.post('/api/library/open', { path: current.path });
      if (!res.ok) toast(res.error.message, 'err');
    };
  }
  const reveal = host.querySelector('[data-attach-reveal]');
  if (reveal) {
    reveal.onclick = async () => {
      const res = await api.post('/api/library/reveal', { path: current.path });
      if (!res.ok) toast(res.error.message, 'err');
    };
  }
}

async function renderAttachment(main, path) {
  const host = main.querySelector('#lib-attach');
  if (!host) return;
  const ext = extOf(path);
  const name = path.split('/').pop();
  const raw = `/api/library/raw?path=${encodeURIComponent(path)}`;

  if (IMG_EXTS.includes(ext)) {
    host.innerHTML = `<div class="lib-media-wrap"><img class="lib-media" alt="${esc(name)}" src="${raw}" /></div>`;
    const img = host.querySelector('img');
    img.onerror = () => {
      host.innerHTML = attachActions(name, '图片读不出来，可以用系统程序查看');
      bindAttachActs(host);
    };
    return;
  }

  if (ext === 'pdf') {
    host.innerHTML = `<iframe class="lib-pdf" src="${raw}" title="${esc(name)}"></iframe>`;
    return;
  }

  if (ext === 'xmind') {
    host.innerHTML = '<div class="lib-xmind"><div class="tiny muted">正在读取脑图…</div></div>';
    const res = await api.get('/api/library/xmind', { path });
    if (!res.ok) {
      host.innerHTML = attachActions(name, res.error.message || '脑图读不出来');
      bindAttachActs(host);
      return;
    }
    const items = res.data.items || [];
    host.innerHTML = `<div class="lib-xmind">${items.map((it) => `
      <div class="lib-xmind-item lv${Math.min(it.level, 2)}" style="padding-left:${it.level * 18}px">${esc(it.title)}</div>`).join('')}
      <div class="tiny muted" style="margin-top:16px">共 ${items.length} 个节点 · 需要看完整样式请用 XMind 打开</div>
    </div>`;
    return;
  }

  if (TEXT_EXTS.includes(ext)) {
    host.innerHTML = '<pre class="lib-text">正在读取…</pre>';
    const res = await api.get('/api/library/file', { path });
    if (!res.ok) {
      host.innerHTML = attachActions(name, res.error.message || '这个文件读不出来');
      bindAttachActs(host);
      return;
    }
    const pre = host.querySelector('.lib-text');
    if (pre) pre.textContent = res.data.content;
    return;
  }

  host.innerHTML = attachActions(name, '这个类型暂时不能在软件里预览');
  bindAttachActs(host);
}

const DEFAULT_WIDTH = { tree: 232, outline: 204 };
const WIDTH_RANGE = { tree: [190, 380], outline: [150, 340] };
const LS_KEY = 'agentpath.libWidth';
let libWidth = { ...DEFAULT_WIDTH };

function loadWidth() {
  try {
    const raw = JSON.parse(localStorage.getItem(LS_KEY) || '{}');
    ['tree', 'outline'].forEach((key) => {
      const value = Number(raw[key]);
      if (value) libWidth[key] = value;
    });
  } catch (err) { /* 本地存储不可用时用默认值 */ }
}

function applyWidth(root) {
  const wrap = root.querySelector('#lib-wrap');
  if (!wrap) return;
  wrap.style.setProperty('--tree-width', `${libWidth.tree}px`);
  wrap.style.setProperty('--outline-width', `${libWidth.outline}px`);
}

function saveWidth() {
  try {
    localStorage.setItem(LS_KEY, JSON.stringify(libWidth));
  } catch (err) { /* 忽略 */ }
}

function initSplitters(root) {
  loadWidth();
  applyWidth(root);
  root.querySelectorAll('.lib-splitter').forEach((bar) => {
    const kind = bar.dataset.split;
    const [min, max] = WIDTH_RANGE[kind];

    bar.addEventListener('pointerdown', (e) => {
      e.preventDefault();
      bar.setPointerCapture(e.pointerId);
      bar.classList.add('dragging');
      const startX = e.clientX;
      const startWidth = libWidth[kind];

      const onMove = (ev) => {
        const width = Math.max(min, Math.min(max, startWidth + (ev.clientX - startX)));
        libWidth[kind] = Math.round(width);
        applyWidth(root);
      };
      const onUp = () => {
        bar.classList.remove('dragging');
        bar.removeEventListener('pointermove', onMove);
        bar.removeEventListener('pointerup', onUp);
        saveWidth();
      };
      bar.addEventListener('pointermove', onMove);
      bar.addEventListener('pointerup', onUp);
    });

    bar.addEventListener('dblclick', () => {
      libWidth[kind] = DEFAULT_WIDTH[kind];
      applyWidth(root);
      saveWidth();
    });
  });
}

function renderFoot(root) {
  const foot = root.querySelector('#lib-side-foot');
  if (!foot) return;
  const name = current.path ? current.path.split('/').pop() : '';
  if (!current.path || !current.isMd) {
    foot.innerHTML = `<span class="name tiny muted">${current.path ? '不可编辑' : '未打开文件'}</span>`;
    return;
  }
  foot.innerHTML = `
    <span class="name truncate" title="${esc(current.path)}">
      ${esc(name)}${current.dirty ? ' <i class="dot-unsaved"></i>' : ''}
    </span>
    <button class="btn sm primary" id="lib-save">保存</button>`;
  foot.querySelector('#lib-save').onclick = () => save(root);
}

function showOpenError(host, root, err) {
  host.dataset.retried = '';
  host.innerHTML = `<div class="lib-open-error">
    <div class="ico">!</div>
    <div>这份文档排版失败：${esc(err && err.message ? err.message : String(err))}</div>
    <button class="btn sm" data-retry-open>重新打开</button>
  </div>`;
  const retry = host.querySelector('[data-retry-open]');
  if (retry) retry.onclick = () => openFile(root, current.path);
  toast('文档排版失败，点「重新打开」再试一次', 'err');
}

/* 把会让 Toast UI WYSIWYG 解析崩溃的 raw HTML 标签转义成可见源码，内容不丢 */
function sanitizeEditorMarkdown(src) {
  let text = String(src || '');
  // 只处理带 style 的 HTML 标签（含被 \ 转义的写法）
  text = text.replace(/(\\)?(<\/?[A-Za-z][^>]*\bstyle\s*=\s*(?:"[^"]*"|'[^']*')[^>]*>)/gi,
    (whole, slash, tag) => `\\${tag.replace(/</g, '&lt;').replace(/>/g, '&gt;')}`);
  return text;
}

function mountEditor(root, host, valueOverride = null) {
  destroyEditor();
  if (!host) return;
  if (!window.toastui) {
    host.innerHTML = '<div class="empty">编辑器没加载成功，请重启程序</div>';
    return;
  }
  // Toast UI 3.2.2 的 WYSIWYG 会在带 style 属性的 HTML 标签上崩：
  // 它内部对 style 值做正则匹配后直接取 [1]，匹配不到就抛
  // "Cannot read properties of null (reading '1')"。这里先把这类标签转义成源码显示。
  const initialValue = valueOverride !== null ? valueOverride : sanitizeEditorMarkdown(current.content);
  editor = new window.toastui.Editor({
    el: host,
    height: '100%',
    initialEditType: 'wysiwyg',
    hideModeSwitch: true,
    language: 'zh-CN',
    initialValue,
    usageStatistics: false,
    autofocus: false,
    toolbarItems: [
      ['heading', 'bold', 'italic', 'strike'],
      ['ul', 'ol', 'task'],
      ['table', 'link', 'image'],
      ['quote', 'code', 'codeblock'],
    ],
  });
  localizeToolbar(host);
  // 工具栏按钮不进 Tab 序列：否则在编辑器里按 Tab 会先跳到工具栏、再跳到侧边栏
  host.querySelectorAll('button').forEach((btn) => { btn.tabIndex = -1; });
  editor.on('change', () => {
    if (!current.isMd) return;
    // 关键：不要在每次按键时 getMarkdown() 序列化整篇文档。
    // 230KB 的笔记一次要 300ms 左右，打字会明显卡顿；保存时取一次就够。
    // 目录改为直接读编辑器 DOM 里的标题，同样不需要全文。
    if (!current.dirty) {
      current.dirty = true;
      renderFoot(root);
    }
    scheduleOutline(root);
  });
  host.addEventListener('keydown', (e) => {
    if (e.ctrlKey && e.key.toLowerCase() === 's') {
      e.preventDefault();
      save(root);
      return;
    }
    // Tab 只应在正文里缩进；若焦点跑到工具栏/容器，浏览器会把它送到外侧侧边栏。
    // 这里把焦点拉回可编辑区，并让编辑器自己处理缩进。
    if (e.key === 'Tab') {
      const prose = host.querySelector('.toastui-editor-contents[contenteditable="true"]');
      const code = host.querySelector('.toastui-editor-md-container textarea');
      const editable = prose || code;
      if (editable && !editable.contains(document.activeElement)
          && document.activeElement !== editable) {
        e.preventDefault();
        editable.focus();
      }
    }
  }, true);
  // 双击代码块 / 代码表格整段复制：表格写代码时不用再手动一点点选
  host.addEventListener('dblclick', async (e) => {
    let target = e.target.closest('.toastui-editor-contents pre');
    if (!target) {
      const cell = e.target.closest('th, td');
      const table = cell ? cell.closest('table') : null;
      const head = table ? table.querySelector('th') : null;
      const isCodeTable = table && table.querySelectorAll('th').length === 1
        && head && head.querySelectorAll('p').length > 1;
      if (isCodeTable) target = cell;
    }
    if (!target) return;
    const text = (target.innerText || '').replace(/\u00a0/g, ' ').replace(/\s+$/, '');
    if (!text.trim()) return;
    try {
      await navigator.clipboard.writeText(text);
      toast('已复制这段代码', 'ok');
    } catch (err) {
      toast('复制失败，请手动选中', 'err');
    }
  });
  setupEditorExtras(root, host);
}

/* ---------------- 编辑器增强：行内代码 / 代码块 / 表格工具条 ---------------- */
let ctxBarCleanup = null;

const TABLE_BAR_HTML = `
  <span class="ed-ctx-label">表格</span>
  <button type="button" data-ed="addRowToUp" title="在当前行上方插入一行">↑ 插行</button>
  <button type="button" data-ed="addRowToDown" title="在当前行下方插入一行">↓ 插行</button>
  <button type="button" data-ed="removeRow" title="删除当前行">删行</button>
  <i class="ed-ctx-sep"></i>
  <button type="button" data-ed="addColumnToLeft" title="在当前列左侧插入一列">← 插列</button>
  <button type="button" data-ed="addColumnToRight" title="在当前列右侧插入一列">→ 插列</button>
  <button type="button" data-ed="removeColumn" title="删除当前列">删列</button>
  <i class="ed-ctx-sep"></i>
  <button type="button" data-align="left" title="整列左对齐">左</button>
  <button type="button" data-align="center" title="整列居中">中</button>
  <button type="button" data-align="right" title="整列右对齐">右</button>
  <i class="ed-ctx-sep"></i>
  <button type="button" data-wide="1" title="切换表格撑满/自适应">撑满</button>
  <button type="button" data-ed="removeTable" class="danger" title="删除整个表格">删表格</button>
`;
const CODE_BAR_HTML = `
  <span class="ed-ctx-label">代码块</span>
  <button type="button" data-code-act="selectall">选中全部</button>
  <button type="button" data-code-act="copy">复制</button>
  <button type="button" data-code-act="unblock" title="把代码块转回普通段落">转为段落</button>
`;

function editorContext(host) {
  const sel = window.getSelection();
  if (!sel || !sel.rangeCount) return null;
  let node = sel.anchorNode;
  if (!node) return null;
  if (node.nodeType === 3) node = node.parentElement;
  const contents = host.querySelector('.toastui-editor-contents');
  if (!contents || !node || !contents.contains(node)) return null;
  if (node.closest('td, th')) return { type: 'table', cell: node.closest('td, th') };
  if (node.closest('pre')) return { type: 'code', pre: node.closest('pre') };
  return null;
}

/* 改了 DOM 选区后要等 ProseMirror 收到 selectionchange 同步状态，再执行命令 */
function deferEditorExec(name, payload) {
  setTimeout(() => {
    try { if (editor) editor.exec(name, payload); } catch (err) { /* 编辑器已关 */ }
  }, 0);
}

/* 行内代码：光标在 code 里 / 只选中一部分时，原生 toggle 只会叠加。这里扩选整个 code 再切换 */
function toggleInlineCodeFix() {
  const sel = window.getSelection();
  if (!sel || !sel.rangeCount) return false;
  const range = sel.getRangeAt(0);
  const asEl = (n) => (n && n.nodeType === 3 ? n.parentElement : n);
  const a = asEl(range.startContainer);
  const b = asEl(range.endContainer);
  const hit = (el) => (el && el.closest ? el.closest('code') : null);
  const code = hit(a) || hit(b);
  if (!code || code.closest('pre')) return false;   // 代码块里的 code 不走这里
  if (!code.contains(a) || !code.contains(b)) return false;
  const r = document.createRange();
  r.selectNodeContents(code);
  sel.removeAllRanges();
  sel.addRange(r);
  deferEditorExec('code');
  return true;
}

/* 代码块：Toast UI 的 codeBlock 命令不是 toggle，这里注册一个自定义命令把代码块拆回普通段落 */
function registerEditorCommands() {
  if (!editor || typeof editor.addCommand !== 'function') return;
  if (editor.__unblockRegistered) return;
  editor.__unblockRegistered = true;
  // eslint-disable-next-line no-unused-vars
  editor.addCommand('wysiwyg', 'unblockCode', (payload, state, dispatch) => {
    const doc = state.doc;
    let hit = null;
    doc.nodesBetween(state.selection.from, state.selection.to, (node, pos) => {
      if (hit) return false;
      if (node.type.name === 'codeBlock') { hit = { node, pos }; return false; }
      return true;
    });
    if (!hit) {
      const $from = state.selection.$from;
      for (let d = $from.depth; d > 0; d--) {
        if ($from.node(d).type.name === 'codeBlock') {
          hit = { node: $from.node(d), pos: $from.before(d) };
          break;
        }
      }
    }
    if (!hit) return false;
    const paragraph = state.schema.nodes.paragraph;
    if (!paragraph) return false;
    if (dispatch) {
      const lines = hit.node.textContent.split('\n');
      const nodes = lines.map((line) => (line
        ? paragraph.create(null, state.schema.text(line))
        : paragraph.create(null)));
      const tr = state.tr.replaceWith(hit.pos, hit.pos + hit.node.nodeSize,
        nodes.length ? nodes : paragraph.create(null));
      dispatch(tr.scrollIntoView());
    }
    return true;
  });
}

function exitCodeBlockFix() {
  const sel = window.getSelection();
  if (!sel || !sel.rangeCount) return false;
  let node = sel.anchorNode;
  if (!node) return false;
  if (node.nodeType === 3) node = node.parentElement;
  const pre = node.closest && node.closest('pre');
  if (!pre) return false;
  try { editor.exec('unblockCode'); } catch (err) { return false; }
  return true;
}

function selectCodeBlockContents(pre) {
  const sel = window.getSelection();
  const r = document.createRange();
  r.selectNodeContents(pre);
  sel.removeAllRanges();
  sel.addRange(r);
}

function setupEditorExtras(root, host) {
  const tb = host.querySelector('.toastui-editor-toolbar');
  if (!tb) return;
  registerEditorCommands();

  // 工具栏「行内代码 / 代码块」按钮：智能切换，解决光标在代码里消除不掉的问题
  const onTbClick = (e) => {
    const btn = e.target.closest('button');
    if (!btn) return;
    if (btn.classList.contains('code')) {
      if (toggleInlineCodeFix()) { e.preventDefault(); e.stopImmediatePropagation(); }
    } else if (btn.classList.contains('codeblock')) {
      if (exitCodeBlockFix()) { e.preventDefault(); e.stopImmediatePropagation(); }
    }
  };
  host.addEventListener('click', onTbClick, true);

  const bar = document.createElement('div');
  bar.className = 'ed-ctx';
  bar.hidden = true;
  tb.insertAdjacentElement('afterend', bar);

  const syncWide = () => {
    const wide = localStorage.getItem('lib.tblWide') === '1';
    host.classList.toggle('tbl-wide', wide);
    const b = bar.querySelector('[data-wide]');
    if (b) b.textContent = wide ? '自适应' : '撑满';
  };

  let lastKey = '';
  let raf = 0;
  const paintBar = () => {
    raf = 0;
    const ctx = editorContext(host);
    const key = ctx ? ctx.type : '';
    if (key === lastKey) return;
    lastKey = key;
    bar.hidden = !ctx;
    if (!ctx) { bar.innerHTML = ''; return; }
    bar.innerHTML = ctx.type === 'table' ? TABLE_BAR_HTML : CODE_BAR_HTML;
    bar.querySelectorAll('button').forEach((b) => { b.tabIndex = -1; });
    if (ctx.type === 'table') syncWide();
  };
  const onSel = () => { if (!raf) raf = requestAnimationFrame(paintBar); };
  document.addEventListener('selectionchange', onSel);

  // 点工具条按钮不能把正文选区弄丢（否则 exec 找不到表格/代码块）
  bar.addEventListener('mousedown', (e) => e.preventDefault());
  bar.addEventListener('click', async (e) => {
    const btn = e.target.closest('button');
    if (!btn) return;
    if (btn.dataset.wide) {
      localStorage.setItem('lib.tblWide', localStorage.getItem('lib.tblWide') === '1' ? '0' : '1');
      syncWide();
      return;
    }
    if (btn.dataset.align) {
      try { editor.exec('alignColumn', { align: btn.dataset.align }); } catch (err) { /* 老版本无此命令 */ }
      return;
    }
    if (btn.dataset.ed) {
      try { editor.exec(btn.dataset.ed); } catch (err) { toast('这个操作在当前版本不可用', 'err'); }
      return;
    }
    const act = btn.dataset.codeAct;
    if (!act) return;
    const ctx = editorContext(host);
    if (!ctx || ctx.type !== 'code') return;
    if (act === 'selectall') {
      selectCodeBlockContents(ctx.pre);
      return;
    }
    if (act === 'copy') {
      try {
        await navigator.clipboard.writeText(ctx.pre.innerText || '');
        toast('已复制这个代码块', 'ok');
      } catch (err) { toast('复制失败，请手动选中', 'err'); }
      return;
    }
    if (act === 'unblock') {
      try { editor.exec('unblockCode'); } catch (err) { /* 命令不可用 */ }
    }
  });

  ctxBarCleanup = () => {
    document.removeEventListener('selectionchange', onSel);
    if (raf) cancelAnimationFrame(raf);
    host.removeEventListener('click', onTbClick, true);
  };
}

let outlineTimer = null;

function scheduleOutline(root) {
  clearTimeout(outlineTimer);
  outlineTimer = setTimeout(() => buildOutline(root), 600);
}

let outlineLinks = [];
let headingNodes = [];
let lastActive = -1;

function buildOutline(root) {
  const box = root.querySelector('#lib-outline');
  if (!box || !editor) return;
  // 直接读编辑器里的标题节点，避免 getMarkdown() 把整篇文档序列化一遍
  const container = root.querySelector('.toastui-editor-ww-container .toastui-editor-contents');
  headingNodes = container ? Array.from(container.querySelectorAll('h1, h2, h3')) : [];
  const items = headingNodes.map((h) => ({
    level: Number(h.tagName.charAt(1)),
    text: cleanHeading(h.textContent || '') || '（无标题）',
  }));
  lastActive = -1;
  outlineLinks = [];
  if (!items.length) {
    box.innerHTML = '<p class="tiny muted" style="padding:2px 6px;line-height:1.7">这篇还没有标题<br/>用工具栏的「H」加小标题，就会出现在这里</p>';
    return;
  }
  box.innerHTML = items.map((item, index) =>
    `<a class="lv${item.level}" data-outline="${index}" title="${esc(item.text)}">${esc(item.text)}</a>`).join('');
  outlineLinks = Array.from(box.querySelectorAll('[data-outline]'));
  box.onclick = (e) => {
    const link = e.target.closest('[data-outline]');
    if (!link) return;
    e.preventDefault();
    const c = root.querySelector('.toastui-editor-ww-container .toastui-editor-contents');
    if (!c) return;
    const target = headingNodes[Number(link.dataset.outline)];
    if (!target) return;
    const offset = target.getBoundingClientRect().top
      - c.getBoundingClientRect().top
      + c.scrollTop - 12;
    c.scrollTo({ top: Number(link.dataset.outline) === 0 ? 0 : Math.max(0, offset), behavior: 'smooth' });
    outlineLinks.forEach((a) => a.classList.remove('on'));
    link.classList.add('on');
    lastActive = Number(link.dataset.outline);
  };
}

function bindScrollSpy(root) {
  const container = root.querySelector('.toastui-editor-ww-container .toastui-editor-contents');
  if (!container || container.dataset.spy === '1') return;
  container.dataset.spy = '1';

  let ticking = false;
  container.addEventListener('scroll', () => {
    if (ticking) return;
    ticking = true;
    requestAnimationFrame(() => {
      ticking = false;
      const box = root.querySelector('#lib-outline');
      if (!box || !headingNodes.length || !outlineLinks.length) return;
      // 标题自上而下有序：二分查找把 347 次 rect 读取降到约 9 次
      const line = container.getBoundingClientRect().top + 24;
      let lo = 0, hi = headingNodes.length - 1, active = 0;
      while (lo <= hi) {
        const mid = (lo + hi) >> 1;
        if (headingNodes[mid].getBoundingClientRect().top <= line) {
          active = mid; lo = mid + 1;
        } else {
          hi = mid - 1;
        }
      }
      if (lastActive !== active) {
        if (outlineLinks[lastActive]) outlineLinks[lastActive].classList.remove('on');
        outlineLinks[active].classList.add('on');
        lastActive = active;
      }
      const cur = outlineLinks[active];
      if (cur) {
        const boxRect = box.getBoundingClientRect();
        const linkRect = cur.getBoundingClientRect();
        if (linkRect.top < boxRect.top || linkRect.bottom > boxRect.bottom) {
          cur.scrollIntoView({ block: 'nearest' });
        }
      }
    });
  }, { passive: true });
}

function destroyEditor() {
  if (editor) {
    // 重建/切页前把未保存的内容同步进内存，避免丢失刚输入的字。
    // 打字过程中不调用（那会卡），只在销毁时做一次。
    if (current.isMd && current.dirty) {
      try { current.content = editor.getMarkdown(); } catch (err) { /* 编辑器已卸载 */ }
    }
    try { editor.destroy(); } catch (err) { /* 已被 DOM 移除 */ }
    editor = null;
  }
  if (ctxBarCleanup) { ctxBarCleanup(); ctxBarCleanup = null; }
}

async function loadTree(root) {
  const res = await api.get('/api/library/tree');
  if (!res.ok) return toast(res.error.message, 'err');
  if (!root.querySelector('#lib-tree')) return;   // 视图已切走
  tree = res.data.groups;
  fileIndex = [];
  tree.forEach((g) => indexTree(g.children || [], null));
  renderTree(root);
}

function bindTree(root) {
  const box = root.querySelector('#lib-tree');
  box.onclick = async (e) => {
    const guarded = async () => {
      if (!current.dirty) return true;
      const ok = await confirmDialog({
        title: '还有未保存的修改', message: '切换会丢掉修改，继续吗？',
        confirmText: '继续', danger: true,
      });
      // 用户已确认丢弃：销毁时别再 getMarkdown() 把 60 万字整篇序列化一遍
      if (ok) current.dirty = false;
      return ok;
    };

    const upBtn = e.target.closest('[data-up]');
    if (upBtn) {
      e.preventDefault();
      e.stopPropagation();
      pickFiles(root, upBtn.dataset.up);
      return;
    }

    const revealBtn = e.target.closest('[data-reveal-dir]');
    if (revealBtn) {
      e.preventDefault();
      e.stopPropagation();
      const res = await api.post('/api/library/reveal', { path: revealBtn.dataset.revealDir });
      if (!res.ok) toast(res.error.message, 'err');
      return;
    }

    const newMd = e.target.closest('[data-new-md]');
    if (newMd) {
      e.preventDefault();
      e.stopPropagation();
      if (!await guarded()) return;
      const dir = newMd.dataset.newMd;
      expanded.add(dir);
      return newMdFile(root, Number(newMd.dataset.tech), dir);
    }

    const renameBtn = e.target.closest('[data-rename]');
    if (renameBtn) {
      e.preventDefault();
      e.stopPropagation();
      if (!await guarded()) return;
      return renameNode(root, renameBtn.dataset.rename);
    }

    const delFile = e.target.closest('[data-del-file]');
    if (delFile) {
      e.preventDefault();
      e.stopPropagation();
      return deleteNode(root, delFile.dataset.delFile);
    }


    const pointEl = e.target.closest('[data-point]');
    if (pointEl) {
      const dir = pointEl.dataset.point;
      const alreadyOpen = expanded.has(dir);
      if (alreadyOpen && current.dir === dir) {
        expanded.delete(dir);       // 再点一次收起
        renderTree(root);
        return;
      }
      if (!await guarded()) return;
      const techId = Number(pointEl.dataset.tech || 0);
      current.dir = dir;
      expanded.add(dir);
      pointEl.classList.add('pending');   // 点下去立刻有反应，不等大文档排完版
      try {
        if (techId) {
          const info = await api.get(`/api/library/tech/${techId}`);
          if (info.ok) {
            renderTree(root);            // 树数据已在内存里，不必再请求一次全树
            const first = (info.data.files || [])[0];
            if (!first) {
              destroyEditor();
              current = { path: '', dir, techId, content: '', dirty: false,
                          isMd: true, emptyTechId: techId };
              highlightCurrent(root);
              renderMain(root);
              return;
            }
            await openFile(root, first.path);
            return;
          }
        }
        // 非自定义技术栈（说明文档等）：空目录就显示空态，不再硬找资料.md
        destroyEditor();
        current = { path: '', dir, techId: null, content: '', dirty: false,
                    isMd: true, emptyTechId: null };
        highlightCurrent(root);
        renderMain(root);
      } finally {
        pointEl.classList.remove('pending');
      }
      return;
    }

    const fileEl = e.target.closest('[data-file]');
    if (fileEl) {
      if (!await guarded()) return;
      fileEl.classList.add('pending');
      try {
        await openFile(root, fileEl.dataset.file);
      } finally {
        fileEl.classList.remove('pending');
      }
      return;
    }

    const dirEl = e.target.closest('[data-dir]');
    if (dirEl) {
      const path = dirEl.dataset.dir;
      if (expanded.has(path)) expanded.delete(path); else expanded.add(path);
      current.dir = path;
      renderTree(root);
    }
  };

  // 外部文件可以直接拖到某个技术栈节点上，上传到该技术栈目录
  // 注意 renderTree 每次都会重绑 onclick，但 addEventListener 会叠加，所以只挂一次
  if (box._dropBound) return;
  box._dropBound = true;
  box.addEventListener('dragover', (e) => {
    if (!hasDroppedFiles(e)) return;
    const point = e.target.closest('.lib-node.point');
    if (!point) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = 'copy';
    box.querySelectorAll('.drop-on').forEach((n) => { if (n !== point) n.classList.remove('drop-on'); });
    point.classList.add('drop-on');
  });
  box.addEventListener('dragleave', (e) => {
    const point = e.target.closest('.lib-node.point');
    if (point) point.classList.remove('drop-on');
  });
  box.addEventListener('drop', async (e) => {
    if (!hasDroppedFiles(e)) return;
    const point = e.target.closest('.lib-node.point');
    if (!point) return;
    e.preventDefault();
    point.classList.remove('drop-on');
    const files = Array.from(e.dataTransfer.files || []);
    if (!files.length) return;
    await uploadFiles(root, files, point.dataset.point);
  });
}

async function openFile(root, path) {
  if (!root.querySelector('#lib-main')) return;
  const token = ++openToken;
  try {
  const isMd = path.toLowerCase().endsWith('.md');
  const dir = path.replace(/\/[^/]+$/, '');
  const meta = fileIndex.find((f) => f.path === path) || {};
  const label = path.split('/').pop();

  if (!isMd) {
    hideBusy(root);
    destroyEditor();
    current = { path, dir, techId: meta.techId || null, content: '', dirty: false, isMd: false };
    highlightCurrent(root);
    renderMain(root);
    return;
  }

  // ① 点下去就挂上提示（小文件 120ms 内完成则不显示，避免一闪而过）
  armBusy(root, label);
  const res = await api.get('/api/library/file', { path });
  if (token !== openToken) return;      // 期间又点了别的文件，这次结果作废
  if (!res.ok) {
    hideBusy(root);
    destroyEditor();
    // 文件不存在就显示空态，让用户自己决定建什么；不再偷偷补建
    current = { path: '', dir, techId: meta.techId || null, content: '', dirty: false,
                isMd: true, emptyTechId: meta.techId || null };
    highlightCurrent(root);
    renderMain(root);
    return;
  }

  // ② 分阶段让出绘制帧：每一段慢活儿之前，提示文案都要真的画到屏幕上
  const chars = (res.data.content || '').length;
  showBusy(root, label, chars, '正在收起上一份…');
  await nextPaint();
  if (token !== openToken) return;
  destroyEditor();

  showBusy(root, label, chars, '正在排版全文…');
  await nextPaint();
  if (token !== openToken) return;

  // ③ 挂载新文档（最慢的一步，提示层一直盖着）
  current = {
    path: res.data.path,
    dir,
    techId: meta.techId || null,
    content: res.data.content,
    dirty: false,
    isMd: true,
  };
  highlightCurrent(root);
  renderMain(root);
  hideBusy(root);

  const active = root.querySelector('.lib-node[data-file].on') || root.querySelector('.lib-node.on');
  if (active) active.scrollIntoView({ block: 'nearest' });
  } catch (err) {
    if (token === openToken) {
      hideBusy(root);
      toast('打开失败：' + (err && err.message ? err.message : String(err)), 'err');
    }
  }
}

async function refreshAttachments(root) {
  await loadTree(root);
  renderMain(root);
}

async function save(root) {
  if (!current.path || !current.isMd) return;
  if (editor) current.content = editor.getMarkdown();
  const res = await api.put('/api/library/file', { path: current.path, content: current.content });
  if (!res.ok) return toast(res.error.message, 'err');
  current.dirty = false;
  toast('已保存', 'ok');
  renderFoot(root);
}

/* ---------------- 上传 ---------------- */
function pickFiles(root, dir = '') {
  const targetDir = dir || current.dir;
  if (!targetDir) return toast('请先选一个技术栈', 'err');
  if (!uploadInput) {
    uploadInput = document.createElement('input');
    uploadInput.type = 'file';
    uploadInput.multiple = true;
    uploadInput.accept = '.md,.txt,.png,.jpg,.jpeg,.gif,.webp,.pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.zip,.rar,.xmind,.json,.csv,.log,.py,.js,.css,.html,.sql';
    uploadInput.style.display = 'none';
    document.body.appendChild(uploadInput);
  }
  if (current.dirty) save(root);
  uploadInput.value = '';
  uploadInput.onchange = async () => {
    const files = Array.from(uploadInput.files || []);
    uploadInput.value = '';
    if (!files.length) return;
    await uploadFiles(root, files, targetDir);
  };
  uploadInput.click();
}

/* 选择文件与外部拖入共用：顺序上传、超限跳过、失败逐个提示 */
async function uploadFiles(root, files, dir, { insertIntoEditor = false } = {}) {
  const targetDir = dir || current.dir;
  if (!targetDir) return toast('请先选一个技术栈', 'err');
  let okCount = 0;
  const uploaded = [];
  for (const file of files) {
    if (!file || !file.name) continue;
    if (file.size > 20 * 1024 * 1024) {
      toast(`${file.name} 超过 20MB，跳过`, 'err');
      continue;
    }
    const data = await readAsBase64(file);
    const res = await api.post('/api/library/upload', {
      dir: targetDir, name: file.name, data,
    });
    if (res.ok) { okCount += 1; uploaded.push(res.data); }
    else toast(`${file.name}: ${res.error.message}`, 'err');
  }
  if (!okCount) return 0;
  toast(`已上传 ${okCount} 个文件`, 'ok');
  expanded.add(targetDir);
  await loadTree(root);
  // 正开着编辑器时别整块重渲染（会丢掉光标和撤销记录），只刷新树与底部
  if (insertIntoEditor && editor && current.isMd && current.dir === targetDir) {
    for (const item of uploaded) {
      if (!/\.(png|jpe?g|gif|webp|bmp)$/i.test(item.name)) continue;
      try {
        editor.exec('addImage', {
          imageUrl: `/api/library/raw?path=${encodeURIComponent(item.path)}`,
          altText: item.name.replace(/\.[^.]+$/, ''),
        });
      } catch (err) { /* 图片挂不上就留在目录里，手动插入 */ }
    }
  } else if (current.isMd && current.path && current.dir === targetDir) {
    highlightCurrent(root);
    renderFoot(root);
  } else if (current.path && !current.isMd && current.dir === targetDir) {
    highlightCurrent(root);
    renderFoot(root);
  } else {
    highlightCurrent(root);
    renderMain(root);
  }
  return okCount;
}

function hasDroppedFiles(e) {
  const types = e.dataTransfer && e.dataTransfer.types;
  return !!types && Array.from(types).includes('Files');
}

function bindDrop(root, main) {
  if (main._dropBound) return;      // main 是常驻节点，renderMain 会反复调用，别重复挂监听
  main._dropBound = true;
  let depth = 0;
  const end = () => { depth = 0; main.classList.remove('lib-drop'); };
  main.addEventListener('dragenter', (e) => {
    if (!hasDroppedFiles(e)) return;
    e.preventDefault();
    depth += 1;
    main.classList.add('lib-drop');
  });
  main.addEventListener('dragover', (e) => {
    if (!hasDroppedFiles(e)) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = 'copy';
  });
  main.addEventListener('dragleave', () => {
    depth -= 1;
    if (depth <= 0) end();
  });
  main.addEventListener('drop', async (e) => {
    if (!hasDroppedFiles(e)) return;
    e.preventDefault();
    end();
    const files = Array.from(e.dataTransfer.files || []);
    if (!files.length) return;
    if (!current.dir) return toast('请先选一个技术栈', 'err');
    const inEditor = !!e.target.closest('.toastui-editor-contents');
    await uploadFiles(root, files, current.dir, { insertIntoEditor: inEditor });
  });
}

function readAsBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(',')[1] || '');
    reader.onerror = reject;
    reader.readAsDataURL(file);
  });
}

/* 切离资料库时由 app.js 调用：在 DOM 被替换前销毁编辑器。
   Toast UI 有异步 setState，直接抽走 DOM 会让它 removeChild 报错，也会留下僵尸实例。 */
export function unmount() {
  openToken += 1;                 // 让进行中的打开流程作废，别往已切走的 DOM 里写
  clearTimeout(outlineTimer);
  clearTimeout(outlineBootTimer);
  clearTimeout(busyTimer);
  destroyEditor();
  outlineLinks = [];
  headingNodes = [];
  lastActive = -1;
}

export async function render(root, params = {}) {
  destroyEditor();          // 先销毁旧编辑器再换 DOM，否则 Toast UI 会对已移除的节点 removeChild
  root.innerHTML = `
    <div class="page">
      <div class="lib-wrap" id="lib-wrap">
        <aside class="lib-col tree-col">
          <div class="lib-tree" id="lib-tree"></div>
          <div class="lib-side-foot" id="lib-side-foot"></div>
        </aside>
        <div class="lib-splitter" data-split="tree" title="拖动调整宽度，双击恢复默认"></div>
        <aside class="lib-col outline-col">
          <div class="lib-outline-head">目录</div>
          <div class="lib-outline" id="lib-outline"></div>
        </aside>
        <div class="lib-splitter" data-split="outline" title="拖动调整宽度，双击恢复默认"></div>
        <section class="lib-main" id="lib-main"></section>
      </div>
    </div>`;
  initSplitters(root);

  destroyEditor();
  await loadTree(root);
  renderMain(root);

  if (params.techId) {
    const res = await api.get(`/api/library/tech/${params.techId}`);
    if (res.ok) {
      expanded.add(res.data.dir.split('/')[0]);
      expanded.add(res.data.dir);
      renderTree(root);              // 首次 loadTree 已取到全树，不再重复请求
      const files = res.data.files || [];
      const wanted = files.find((f) => f.name === params.file)
        || files.find((f) => f.path === params.path)
        || files[0];
      if (wanted) await openFile(root, wanted.path);
      else {
        current = { path: '', dir: res.data.dir, techId: Number(params.techId),
                    content: '', dirty: false, isMd: true,
                    emptyTechId: Number(params.techId) };
        highlightCurrent(root);
        renderMain(root);
      }
    } else {
      toast('没找到这个技术栈', 'err');
    }
    return;
  }

  if (params.path) {
    await openFile(root, params.path);
  }
}
