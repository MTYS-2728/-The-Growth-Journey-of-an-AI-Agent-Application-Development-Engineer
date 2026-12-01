/* 通用工具 */

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

/** 所有用户输入上屏前必须经过 */
export function esc(value) {
  if (value === null || value === undefined) return '';
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

export const fmtScore = (n) => Number(n || 0).toFixed(1);
export const fmtPct = (n) => `${Math.round(Number(n || 0) * 100)}%`;

export function relTime(iso) {
  if (!iso) return '';
  const t = new Date(String(iso).replace(' ', 'T')).getTime();
  if (Number.isNaN(t)) return String(iso).slice(0, 10);
  const min = Math.floor((Date.now() - t) / 60000);
  if (min < 1) return '刚刚';
  if (min < 60) return `${min} 分钟前`;
  const hour = Math.floor(min / 60);
  if (hour < 24) return `${hour} 小时前`;
  const day = Math.floor(hour / 24);
  if (day < 8) return `${day} 天前`;
  return String(iso).slice(0, 10);
}

export function debounce(fn, wait = 240) {
  let timer = null;
  return (...args) => {
    clearTimeout(timer);
    timer = setTimeout(() => fn(...args), wait);
  };
}

const MAX_TOASTS = 3;
export function toast(message, type = '') {
  const host = $('#toast-host');
  if (!host) return;
  const node = document.createElement('div');
  node.className = `toast ${type}`;
  node.textContent = message;
  host.appendChild(node);
  // 每条提示各自计时消失；最多留 3 条，避免失败提示永久堆叠在页面上
  const all = host.querySelectorAll('.toast');
  for (let i = 0; i < all.length - MAX_TOASTS; i += 1) all[i].remove();
  setTimeout(() => node.remove(), 2200);
}

export const STATUS_LABELS = ['未开始', '学习中', '已掌握'];

export function statusColor(status) {
  return ['#B3BCCB', '#DF8B26', '#22A06B'][status] || '#B3BCCB';
}

/** 三态切换控件 */
export function triControl(pointId, status) {
  return `<div class="tri" data-point="${pointId}">
    ${STATUS_LABELS.map((label, value) => `
      <button data-status="${value}" class="${status === value ? `on-${value}` : ''}">${label}</button>`).join('')}
  </div>`;
}
