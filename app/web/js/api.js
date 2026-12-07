/* 本地 HTTP API 封装 */

async function request(method, path, { query, body } = {}) {
  let url = path;
  if (query) {
    const usp = new URLSearchParams();
    Object.entries(query).forEach(([k, v]) => {
      if (v !== undefined && v !== null && v !== '') usp.append(k, v);
    });
    const qs = usp.toString();
    if (qs) url += `?${qs}`;
  }
  const init = { method, headers: {} };
  // 写请求统一带 JSON：服务端据此挡掉跨站表单提交
  if (method !== 'GET') {
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body === undefined ? {} : body);
  }
  let payload;
  // AI 评估要走外网，可能几十秒；其余接口 60 秒足够，卡住就明确报错而不是一直转
  const slow = path.startsWith('/api/ai/');
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), slow ? 300000 : 60000);
  init.signal = ctrl.signal;
  try {
    const res = await fetch(url, init);
    const text = await res.text();
    try {
      payload = JSON.parse(text);
    } catch (parseErr) {
      return { ok: false, error: { code: 'BAD_JSON', message: `服务端返回异常（HTTP ${res.status}）` } };
    }
  } catch (err) {
    const aborted = err.name === 'AbortError';
    return {
      ok: false,
      error: {
        code: aborted ? 'TIMEOUT' : 'NETWORK',
        message: aborted ? '本地服务响应超时，请重试' : `无法连接本地服务：${err.message}`,
      },
    };
  } finally {
    clearTimeout(timer);
  }
  return payload;
}

export const api = {
  get: (path, query) => request('GET', path, { query }),
  post: (path, body) => request('POST', path, { body }),
  patch: (path, body) => request('PATCH', path, { body }),
  put: (path, body) => request('PUT', path, { body }),
  del: (path) => request('DELETE', path),
};
