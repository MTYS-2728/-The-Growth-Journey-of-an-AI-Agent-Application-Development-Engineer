/* 全局状态 */
import { api } from './api.js';

export const store = {
  meta: null,
  dashboard: null,
  settings: null,
  techs: [],

  async loadMeta() {
    const res = await api.get('/api/meta');
    if (res.ok) this.meta = res.data;
    return res;
  },

  async loadDashboard() {
    const res = await api.get('/api/dashboard');
    if (res.ok) {
      this.dashboard = res.data;
      this.techs = res.data.techs || [];
    }
    return res;
  },

  async loadSettings() {
    const res = await api.get('/api/settings');
    if (res.ok) this.settings = res.data;
    return res;
  },

  async reloadAll() {
    await Promise.all([this.loadMeta(), this.loadDashboard()]);
  },
};
