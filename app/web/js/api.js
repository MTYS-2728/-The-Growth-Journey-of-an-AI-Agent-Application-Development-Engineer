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
  if (body !== undefined) {
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(body);
  }
  let payload;
  try {
    const res = await fetch(url, init);
    payload = await res.json();
  } catch (err) {
    return { ok: false, error: { code: 'NETWORK', message: `无法连接本地服务：${err.message}` } };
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
