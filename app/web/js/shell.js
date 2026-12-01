/* 外壳状态同步：侧边栏得分 */
import { $ } from './utils.js';
import { store } from './store.js';

export function syncSidebar() {
  const dash = store.dashboard;
  if (!dash) return;
  const score = dash.overall || 0;
  $('#side-score').textContent = score.toFixed(1);
  $('#side-bar').style.width = `${Math.min(100, score)}%`;
  $('#side-level').textContent = `${dash.level.code} · ${dash.level.title}`;
}
