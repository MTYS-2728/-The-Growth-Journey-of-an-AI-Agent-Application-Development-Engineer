"""把简历 JSON 渲染成一份适合 A4 打印的 HTML。"""
from __future__ import annotations

import base64
import html

from app import config

PHOTO_EXTS = ("png", "jpg", "jpeg", "webp")


def _esc(value) -> str:
    return html.escape(str(value or ""), quote=True)


def _photo_data_uri() -> str:
    for ext in PHOTO_EXTS:
        path = config.resume_dir() / f"photo.{ext}"
        if path.is_file():
            mime = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext}"
            data = base64.b64encode(path.read_bytes()).decode("ascii")
            return f"data:{mime};base64,{data}"
    return ""


def _bullets(text: str) -> str:
    lines = [x.strip(" -•\t") for x in (text or "").splitlines() if x.strip()]
    if not lines:
        return ""
    return "<ul>" + "".join(f"<li>{_esc(x)}</li>" for x in lines) + "</ul>"


def _period(start: str, end: str) -> str:
    a, b = (start or "").strip(), (end or "").strip()
    if not a and not b:
        return ""
    return f"{a} – {b}" if a and b else (a or b)


def _section(title: str, body: str) -> str:
    if not body.strip():
        return ""
    return f'<section class="section"><h2>{_esc(title)}</h2>{body}</section>'


def _item(left: str, right: str, sub: str, detail: str) -> str:
    head = f'<div class="row"><span class="strong">{_esc(left)}</span>'
    if right:
        head += f'<span class="period">{_esc(right)}</span>'
    head += "</div>"
    if sub:
        head += f'<div class="meta">{_esc(sub)}</div>'
    return f'<div class="item">{head}{_bullets(detail)}</div>'


def build_html(data: dict) -> str:
    data = data if isinstance(data, dict) else {}
    basic = data.get("basic") or {}
    name = _esc(basic.get("name") or "未填写姓名")
    title = _esc(basic.get("title") or "")
    photo = _photo_data_uri()

    contacts = [x for x in [
        basic.get("phone"), basic.get("email"), basic.get("city"),
        basic.get("github"), basic.get("website"),
    ] if str(x or "").strip()]
    contact_line = "".join(f"<span>{_esc(x)}</span>" for x in contacts)

    edu = ""
    for e in (data.get("educations") or []):
        if not any(e.values()):
            continue
        sub = " · ".join(x for x in [_esc(e.get("major")), _esc(e.get("degree"))] if x)
        edu += _item(e.get("school") or "", _period(e.get("start"), e.get("end")), sub,
                     e.get("detail") or "")

    work = ""
    for w in (data.get("works") or []):
        if not any(w.values()):
            continue
        work += _item(w.get("company") or "", _period(w.get("start"), w.get("end")),
                      w.get("role") or "", w.get("detail") or "")

    proj = ""
    for p in (data.get("projects") or []):
        if not any(p.values()):
            continue
        sub = " · ".join(x for x in [_esc(p.get("role")), _esc(p.get("tech"))] if x)
        proj += _item(p.get("name") or "", _period(p.get("start"), p.get("end")), sub,
                      p.get("detail") or "")

    skills = [s.strip() for s in (data.get("skills") or []) if str(s).strip()]
    skill_html = ""
    if skills:
        skill_html = '<div class="skills">' + "".join(
            f"<span>{_esc(s)}</span>" for s in skills) + "</div>"

    others = ""
    for o in (data.get("others") or []):
        if not o.get("title") and not o.get("detail"):
            continue
        others += _item(o.get("title") or "", "", "", o.get("detail") or "")

    summary = data.get("summary") or ""
    summary_html = f'<p class="summary">{_esc(summary)}</p>' if summary.strip() else ""

    head_right = f'<img class="photo" src="{photo}" alt="照片" />' if photo else ""

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<title>{name} · 简历</title>
<style>
  @page {{ size: A4; margin: 18mm 16mm 16mm; }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 0;
    font-family: "Microsoft YaHei", "PingFang SC", "Source Han Sans SC", sans-serif;
    font-size: 10.5pt; line-height: 1.65; color: #1b1b1b;
    -webkit-print-color-adjust: exact; print-color-adjust: exact;
  }}
  .page {{ max-width: 178mm; margin: 0 auto; padding: 6mm 0; }}
  header {{ display: flex; gap: 8mm; align-items: flex-start; }}
  .head-main {{ flex: 1; min-width: 0; }}
  h1 {{ font-size: 20pt; margin: 0 0 1mm; letter-spacing: .5pt; font-weight: 700; }}
  .job {{ font-size: 11pt; color: #333; margin-bottom: 1.5mm; }}
  .contact {{ font-size: 9.5pt; color: #555; word-break: break-all; }}
  .photo {{ width: 28mm; height: 36mm; object-fit: cover; border-radius: 2mm; border: .3mm solid #ddd; }}
  .summary {{ margin: 4mm 0 0; font-size: 10.5pt; color: #333; }}
  .section {{ margin-top: 6mm; }}
  .section h2 {{
    font-size: 12pt; margin: 0 0 2.5mm; padding-bottom: 1.2mm;
    border-bottom: .4mm solid #333; letter-spacing: .5pt;
  }}
  .item {{ margin-bottom: 3.5mm; break-inside: avoid; page-break-inside: avoid; }}
  .row {{ display: flex; justify-content: space-between; align-items: baseline; gap: 4mm; }}
  .strong {{ font-weight: 600; font-size: 10.8pt; }}
  .period {{ font-size: 9.2pt; color: #666; white-space: nowrap; }}
  .meta {{ font-size: 9.6pt; color: #555; margin-top: .6mm; }}
  ul {{ margin: 1.2mm 0 0; padding-left: 5mm; }}
  li {{ margin-bottom: 1mm; break-inside: avoid; }}
  .skills {{ display: flex; flex-wrap: wrap; gap: 2mm; }}
  .skills span {{
    border: .25mm solid #ccc; border-radius: 1.2mm;
    padding: .6mm 2.4mm; font-size: 9.6pt; color: #333;
  }}
  .empty {{ color: #999; font-size: 9.6pt; }}
  .contact span + span::before {{
    content: "｜"; color: #bbb; margin: 0 1.6mm;
  }}
  .contact span {{ white-space: nowrap; }}
  @media print {{
    .page {{ padding: 0; max-width: none; }}
    body {{ font-size: 10.5pt; }}
  }}
</style>
</head>
<body>
<div class="page">
  <header>
    <div class="head-main">
      <h1>{name}</h1>
      {f'<div class="job">{title}</div>' if title else ''}
      {f'<div class="contact">{contact_line}</div>' if contact_line else ''}
      {summary_html}
    </div>
    {head_right}
  </header>
  {_section("教育经历", edu)}
  {_section("工作经历", work)}
  {_section("项目经历", proj)}
  {_section("专业技能", skill_html)}
  {_section("其他", others)}
  {"<p class=\"empty\">简历还没有填写内容，回到软件里补上基本信息与项目经历后再导出。</p>"
   if not any([edu, work, proj, skill_html, others, summary.strip(), contact_line]) else ""}
</div>
</body>
</html>"""


def to_text(data: dict) -> str:
    """把简历 JSON 转成可读文本，供 AI 评估阅读。"""
    data = data if isinstance(data, dict) else {}
    basic = data.get("basic") or {}
    out = []
    pairs = [("姓名", basic.get("name")), ("求职意向", basic.get("title")),
             ("电话", basic.get("phone")), ("邮箱", basic.get("email")),
             ("城市", basic.get("city")), ("GitHub", basic.get("github")),
             ("主页", basic.get("website"))]
    for label, value in pairs:
        if value:
            out.append(f"{label}：{value}")
    if data.get("summary"):
        out.append(f"自我评价：{data['summary']}")

    def block(title, items, keys):
        rows = []
        for it in (items or []):
            vals = [str(it.get(k) or "").strip() for k in keys]
            if not any(vals):
                continue
            head = " | ".join(v for v in vals[:3] if v)
            rows.append(f"  - {head}" + (f"\n    {it.get('detail')}" if it.get("detail") else ""))
        if rows:
            out.append(f"{title}：\n" + "\n".join(rows))

    block("教育经历", data.get("educations"), ("school", "major", "degree", "start", "end"))
    block("工作经历", data.get("works"), ("company", "role", "start", "end"))
    block("项目经历", data.get("projects"), ("name", "role", "tech", "start", "end"))
    block("其他", data.get("others"), ("title",))
    skills = [x for x in (data.get("skills") or []) if str(x).strip()]
    if skills:
        out.append("技能：" + "、".join(skills))
    return "\n".join(out) if out else ""
