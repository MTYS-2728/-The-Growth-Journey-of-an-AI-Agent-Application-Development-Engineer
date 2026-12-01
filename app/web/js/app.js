/* 应用入口：导航 + 视图调度 */
import { store } from './store.js';
import { $, $$, toast } from './utils.js';
import { syncSidebar } from './shell.js';
import { registerNav } from './nav.js';
import { close } from './ui.js';

import * as dashboardView from './views/dashboard.js';
import * as pointsView from './views/points.js';
import * as techsView from './views/techs.js';
import * as aiView from './views/ai.js';
import * as libraryView from './views/library.js';
import * as hobbiesView from './views/hobbies.js';
import * as projectsView from './views/projects.js';
import * as resumeView from './views/resume.js';
import * as settingsView from './views/settings.js';

const VIEWS = {
  dashboard: dashboardView,
  points: pointsView,
  techs: techsView,
  ai: aiView,
  library: libraryView,
  hobbies: hobbiesView,
  projects: projectsView,
  resume: resumeView,
  settings: settingsView,
};

let booted = false;
let currentView = '';

function setTitle(view) {
  $('#page-title').textContent = view.title;
  $('#page-sub').textContent = view.subtitle;
  document.title = `${view.title} · AgentPath`;
}

export async function refreshShell() {
  await store.reloadAll();
  syncSidebar();
}

export async function navigate(name, params = {}) {
  const view = VIEWS[name];
  if (!view) return;
  close();

  // 切离资料库时先卸载编辑器，避免 DOM 被直接替换后 Toast UI 的异步更新报错
  if (currentView === 'library' && name !== 'library') {
    libraryView.unmount();
  }

  $$('.nav-item').forEach((btn) => {
    btn.classList.toggle('active', btn.dataset.view === name);
  });
  if (location.hash !== `#${name}`) history.replaceState(null, '', `#${name}`);

  // 资料库是全宽阅读/写作场景，侧边栏自动收窄
  document.getElementById('app').classList.toggle('narrow', name === 'library');

  currentView = name;
  setTitle(view);
  const content = $('#content');
  content.innerHTML = '<div class="page" style="padding:70px 0;text-align:center;color:var(--text-4)">加载中…</div>';
  content.scrollTop = 0;

  try {
    await view.render(content, params);
  } catch (err) {
    console.error(err);
    content.innerHTML = `<div class="page empty"><div class="ico">!</div>页面渲染失败：${err.message}</div>`;
    toast(`渲染失败：${err.message}`, 'err');
  }
}

async function boot() {
  if (booted) return;
  booted = true;

  const metaRes = await store.loadMeta();
  if (!metaRes.ok) {
    $('#content').innerHTML = `<div class="page empty"><div class="ico">!</div>
      无法连接本地服务：${metaRes.error.message}<br/>请重启 AgentPath.exe</div>`;
    return;
  }

  await refreshShell();
  registerNav(navigate);

  $('#nav').addEventListener('click', (e) => {
    const btn = e.target.closest('.nav-item');
    if (btn) navigate(btn.dataset.view);
  });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') close(); });

  // 支持手改地址栏 / 前进后退 / 从外部带 #view 打开
  window.addEventListener('hashchange', () => {
    const name = (location.hash || '').replace('#', '').split('?')[0];
    if (VIEWS[name] && name !== currentView) navigate(name);
  });

  const counts = store.meta?.counts || {};
  $('#topbar-actions').innerHTML = `
    <span class="badge gray lg">${counts.techs || 0} 个技术栈 · ${counts.points || 0} 个知识点</span>`;

  const initial = (location.hash || '').replace('#', '');
  await navigate(VIEWS[initial] ? initial : 'dashboard');
}

window.addEventListener('DOMContentLoaded', boot);
