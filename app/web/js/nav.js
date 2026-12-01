/* 视图间跳转的注册表，避免 app 与 views 循环依赖 */
let handler = null;

export function registerNav(fn) {
  handler = fn;
}

export function go(name, params = {}) {
  if (handler) handler(name, params);
}
