/* 极简 Markdown 渲染（够用即可，不引第三方库） */
import { esc } from './utils.js';

function inline(text) {
  let out = esc(text);
  out = out.replace(/`([^`]+)`/g, '<code>$1</code>');
  out = out.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  out = out.replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<em>$2</em>');
  out = out.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (whole, label, href) => {
    // 只放行 http/https/mailto/站内相对路径；javascript: / data: 一律降级成纯文本
    const low = href.toLowerCase();
    const safe = /^(https?:|mailto:|#|\/|\.{0,2}\/)/.test(low) || !/^[a-z][a-z0-9+.-]*:/.test(low);
    return safe
      ? `<a href="${href}" target="_blank" rel="noreferrer">${label}</a>`
      : label;
  });
  return out;
}

export function renderMarkdown(src) {
  const lines = String(src || '').replace(/\r\n/g, '\n').split('\n');
  const html = [];
  let inCode = false;
  let codeBuf = [];
  let listType = null;
  let inTable = false;
  let tableRows = [];

  const flushList = () => {
    if (listType) { html.push(`</${listType}>`); listType = null; }
  };
  const flushTable = () => {
    if (!inTable) return;
    const rows = tableRows.filter((r) => !/^\s*\|?[\s:|-]+\|?\s*$/.test(r));
    if (rows.length) {
      const cells = (row) => row.replace(/^\||\|$/g, '').split('|').map((c) => c.trim());
      const head = cells(rows[0]);
      html.push('<table><thead><tr>' + head.map((c) => `<th>${inline(c)}</th>`).join('') + '</tr></thead><tbody>');
      rows.slice(1).forEach((row) => {
        html.push('<tr>' + cells(row).map((c) => `<td>${inline(c)}</td>`).join('') + '</tr>');
      });
      html.push('</tbody></table>');
    }
    inTable = false; tableRows = [];
  };

  for (const raw of lines) {
    const line = raw;

    if (/^```/.test(line.trim())) {
      if (inCode) {
        html.push(`<pre><code>${esc(codeBuf.join('\n'))}</code></pre>`);
        codeBuf = []; inCode = false;
      } else {
        flushList(); flushTable(); inCode = true;
      }
      continue;
    }
    if (inCode) { codeBuf.push(line); continue; }

    if (/^\s*\|.*\|\s*$/.test(line)) { inTable = true; tableRows.push(line.trim()); continue; }
    flushTable();

    const heading = /^(#{1,6})\s+(.*)$/.exec(line);
    if (heading) {
      flushList();
      const level = heading[1].length;
      const text = heading[2].trim();
      const id = `h-${text.replace(/[^\w\u4e00-\u9fa5]+/g, '-').slice(0, 40)}`;
      html.push(`<h${level} id="${id}">${inline(text)}</h${level}>`);
      continue;
    }

    if (/^\s*(-{3,}|\*{3,})\s*$/.test(line)) { flushList(); html.push('<hr/>'); continue; }

    if (/^\s*>\s?/.test(line)) {
      flushList();
      html.push(`<blockquote>${inline(line.replace(/^\s*>\s?/, ''))}</blockquote>`);
      continue;
    }

    const ul = /^\s*[-*+]\s+(.*)$/.exec(line);
    if (ul) {
      if (listType !== 'ul') { flushList(); html.push('<ul>'); listType = 'ul'; }
      html.push(`<li>${inline(ul[1])}</li>`);
      continue;
    }
    const ol = /^\s*\d+\.\s+(.*)$/.exec(line);
    if (ol) {
      if (listType !== 'ol') { flushList(); html.push('<ol>'); listType = 'ol'; }
      html.push(`<li>${inline(ol[1])}</li>`);
      continue;
    }

    if (!line.trim()) { flushList(); continue; }

    flushList();
    html.push(`<p>${inline(line)}</p>`);
  }

  flushList(); flushTable();
  if (inCode && codeBuf.length) html.push(`<pre><code>${esc(codeBuf.join('\n'))}</code></pre>`);
  return html.join('\n');
}

/** 目录标题只保留文字与数字：去掉 **、\、`、#、链接语法等 */
export function cleanHeading(text) {
  return String(text || '')
    .replace(/!?\[([^\]]*)\]\([^)]*\)/g, '$1')   // [文字](链接)
    .replace(/`{1,3}([^`]*)`{1,3}/g, '$1')            // 行内/围栏代码
    .replace(/\*\*|__|~~/g, '')                      // 粗体、删除线
    .replace(/\*+|_+/g, '')                           // 斜体星号与下划线
    .replace(/\\([\\`*_{}\[\]()#+\-.!>~|/])/g, '$1') // 反转义 \.
    .replace(/<[^>]+>/g, '')                          // html 标签
    .replace(/[\\`*#]+/g, '')                        // 残留符号
    .replace(/\s*\/\s*/g, ' ')                      // 斜杠换成空格
    .replace(/\s{2,}/g, ' ')
    .trim();
}

export function tocOf(src) {
  const items = [];
  String(src || '').split('\n').forEach((line) => {
    const m = /^(#{1,3})\s+(.*)$/.exec(line);
    if (m) {
      const raw = m[2].trim();
      const text = cleanHeading(raw) || raw;
      items.push({
        level: m[1].length,
        text,
        id: `h-${text.replace(/[^\w\u4e00-\u9fa5]+/g, '-').slice(0, 40)}`,
      });
    }
  });
  return items;
}
