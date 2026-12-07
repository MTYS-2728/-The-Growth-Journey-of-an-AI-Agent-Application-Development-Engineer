"""AI 评估：组装上下文 → 调 DeepSeek → 解析结构化结果 → 落库。"""
from __future__ import annotations

import http.client
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from datetime import datetime

from app import config
from app.repositories import ai_repo, domain_repo, point_repo, project_repo, resume_repo, tech_repo
from app.services import dashboard as dashboard_service
from app.services import scoring
from app.services import project as project_service
from app.services import prompts
from app.services import resume_export

API_BASE = os.environ.get("AGENTPATH_LLM_BASE", "https://api.deepseek.com")
API_PATH = "/chat/completions"
MODEL = os.environ.get("AGENTPATH_LLM_MODEL", "deepseek-chat")
TIMEOUT = 120

MODE_LABELS = {
    "point": "知识点",
    "tech": "技术栈",
    "overall": "岗位要求",
    "calibrate": "参数评定",
    "hobby": "其他技能",
    "project": "项目评估",
    "resume": "简历评估",
}


class AIError(Exception):
    def __init__(self, message: str, code: str = "AI_ERROR"):
        super().__init__(message)
        self.message = message
        self.code = code


def api_key() -> str:
    return (os.environ.get("DEEPSEEK_API_KEY") or "").strip()


def is_ready() -> bool:
    return bool(api_key())


# ---------------------------------------------------------------- 市场知识库
def kb_files() -> list[dict]:
    folder = config.kb_dir()
    items = []
    for path in sorted(folder.glob("*.md")):
        items.append({"name": path.name, "size": path.stat().st_size,
                      "mtime": datetime.fromtimestamp(path.stat().st_mtime)
                      .strftime("%Y-%m-%d %H:%M")})
    return items


# 每个评估模式只取相关的知识库分类，避免把无关内容塞进上下文
KB_FILES_BY_MODE = {
    "point": ("02", "04", "05"),      # 锚点 + 扣分点 + 面试考察
    "tech": ("01", "03", "04"),       # 基准 + 技术栈分级 + 扣分点
    "domain": ("01", "03", "04"),
    "overall": ("01", "02", "04"),    # 基准 + 锚点 + 扣分点
    "calibrate": ("01", "03"),        # 基准 + 技术栈分级
    "hobby": ("01",),
}


def kb_text(mode: str = "", limit_chars: int = 9000) -> str:
    files = sorted(config.kb_dir().glob("*.md"))
    prefixes = KB_FILES_BY_MODE.get(mode)
    if prefixes:
        picked = [f for f in files if any(f.name.startswith(p) for p in prefixes)]
        if picked:
            files = picked
    parts = []
    for path in files:
        try:
            parts.append(f"### {path.stem}\n{path.read_text(encoding='utf-8')}")
        except OSError:
            continue
    return "\n\n".join(parts)[:limit_chars]


def _kb_path(name: str) -> Path:
    """知识库只允许 kb_dir 下的 .md 文件；「..」、子目录、特殊保留名一律拒绝。"""
    raw = (name or "").strip()
    if not raw or raw in (".", "..") or ".." in raw:
        raise AIError("文件名不合法", "BAD_NAME")
    if os.path.basename(raw) != raw:
        raise AIError("文件名不能包含目录", "BAD_NAME")
    if not raw.lower().endswith(".md"):
        raise AIError("知识库只能是 .md 文件", "BAD_NAME")
    folder = config.kb_dir().resolve()
    path = (folder / raw).resolve()
    if not path.is_relative_to(folder):
        raise AIError("文件名不合法", "BAD_NAME")
    return path


def kb_read(name: str) -> dict:
    path = _kb_path(name)
    if not path.is_file():
        raise AIError("知识库文件不存在", "NOT_FOUND")
    return {"name": path.name, "content": path.read_text(encoding="utf-8")}


def kb_save(name: str, content: str) -> dict:
    raw = (name or "").strip()
    if not raw:
        raise AIError("文件名不能为空")
    if not raw.lower().endswith(".md"):
        raw += ".md"
    if len(content.encode("utf-8")) > 512 * 1024:
        raise AIError("内容过大（上限 512KB）")
    path = _kb_path(raw)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return {"name": path.name, "size": path.stat().st_size}


def kb_delete(name: str) -> dict:
    path = _kb_path(name)
    if path.is_file():
        path.unlink()
    return {"name": path.name}


def ensure_kb_seed() -> None:
    """首次启动时把分类知识库模板复制到 data/kb（模板随 exe 打包在 app/web/kb_seed）。"""
    folder = config.kb_dir()
    if any(folder.glob("*.md")):
        return
    seed = config.web_dir() / "kb_seed"
    if seed.is_dir():
        import shutil as _shutil
        for src in sorted(seed.glob("*.md")):
            _shutil.copy2(src, folder / src.name)
        return
    (folder / "01-岗位能力基准.md").write_text(
        "# 岗位能力基准\n\n（模板缺失，可自行补充；AI 评估会参考这个目录下的所有 md）\n",
        encoding="utf-8")


# ---------------------------------------------------------------- 模型调用
def _post(body: dict) -> dict:
    key = api_key()
    if not key:
        raise AIError("没有找到 DEEPSEEK_API_KEY 环境变量，请先设置后重启程序", "NO_KEY")

    req = urllib.request.Request(
        API_BASE.rstrip("/") + API_PATH,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            raw = resp.read().decode("utf-8", "replace")
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            # 代理 / 网关返回 200 但内容是 HTML 错误页：必须降级，不能 500
            raise AIError("模型服务返回了非 JSON 内容（可能是代理拦截或网关错误）",
                          "BAD_RESPONSE") from exc
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = json.loads(exc.read().decode("utf-8")).get("error", {}).get("message", "")
        except Exception:  # noqa: BLE001
            pass
        if exc.code in (401, 403):
            raise AIError("API Key 无效或已过期，请检查环境变量 DEEPSEEK_API_KEY", "AUTH") from exc
        if exc.code == 402:
            raise AIError("账户余额不足，请先充值", "NO_BALANCE") from exc
        if exc.code == 429:
            raise AIError("请求太频繁，等几秒再试", "RATE_LIMIT") from exc
        raise AIError(f"模型服务返回 {exc.code}：{detail or '未知错误'}", "UPSTREAM") from exc
    except urllib.error.URLError as exc:
        raise AIError(f"网络不通，检查代理或网络：{exc.reason}", "NETWORK") from exc
    except TimeoutError as exc:
        raise AIError("模型响应超时，请稍后重试", "TIMEOUT") from exc
    except AIError:
        raise
    except (OSError, ConnectionError, http.client.HTTPException) as exc:
        # 上游在响应前断开（RemoteDisconnected 不是 URLError）、socket 重置等
        raise AIError(f"和模型服务的连接中断：{exc}", "NETWORK") from exc
    except Exception as exc:  # noqa: BLE001  兜底：任何未知传输异常都走降级，不抛 500
        raise AIError(f"模型请求异常：{exc}", "UPSTREAM") from exc


def _parse_json(text: str) -> dict:
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start, end = text.find("{"), text.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except json.JSONDecodeError:
            pass
    raise AIError("模型返回的不是合法 JSON，请重试一次", "BAD_JSON")


def chat(messages: list[dict], temperature: float = 0.3, max_tokens: int = 1800) -> tuple[dict, str]:
    """调模型并解析 JSON。解析失败时补一次更强的约束再试，网络/超时不重试（重试也是白等）。"""
    base = list(messages)
    last: AIError | None = None
    for attempt in range(2):
        payload = {
            "model": MODEL,
            "messages": base,
            "temperature": temperature if attempt == 0 else min(temperature, 0.1),
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
            "stream": False,
        }
        data = _post(payload)
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError) as exc:
            raise AIError("模型返回结构异常", "BAD_RESPONSE") from exc
        try:
            return _parse_json(content), content if isinstance(content, str) else json.dumps(content)
        except AIError as exc:
            last = exc
            if attempt == 0:
                base = list(messages) + [{
                    "role": "user",
                    "content": "上一条输出不是合法 JSON。请严格只输出一个 JSON 对象，"
                               "不要解释文字、不要 Markdown 代码块标记。",
                }]
                continue
            raise
    raise last or AIError("模型返回的不是合法 JSON", "BAD_JSON")


# ---------------------------------------------------------------- 上下文组装
def _point_ctx(point_id: int, note: str) -> dict:
    row = point_repo.get(point_id)
    if not row:
        raise AIError("知识点不存在", "NOT_FOUND")
    detail = row["detail"]
    return {
        "kb": kb_text("point"),
        "tech_name": row["tech_name"],
        "domain_label": row["domain"],
        "title": row["title"],
        "detail": detail,
        "importance_label": {1: "了解", 2: "常用", 3: "核心"}.get(row["importance"], "常用"),
        "difficulty": row["difficulty"],
        "status": row["status"],
        "status_label": ["未开始", "学习中", "已掌握"][row["status"]],
        "note": note,
    }


def _tech_ctx(tech_id: int, note: str) -> dict:
    tech = tech_repo.get(tech_id)
    if not tech:
        raise AIError("技术栈不存在", "NOT_FOUND")
    dom = domain_repo.get(tech["domain"])
    points = [r for r in point_repo.list_all(tech_id=tech_id)]
    if not points:
        raise AIError("这个技术栈下还没有知识点", "EMPTY")
    return {
        "kb": kb_text("tech"),
        "tech_name": tech["name"],
        "domain_label": dom["name"] if dom else tech["domain"],
        "points": [{
            "title": r["title"],
            "status_label": ["未开始", "学习中", "已掌握"][r["status"]],
            "importance_label": {1: "了解", 2: "常用", 3: "核心"}.get(r["importance"], "常用"),
            "difficulty": r["difficulty"],
        } for r in points],
        "note": note,
    }


def _domain_ctx(domain: str, note: str) -> dict:
    dom = domain_repo.get(domain)
    if not dom:
        raise AIError("领域不存在", "NOT_FOUND")
    points = [r for r in point_repo.list_all(domain=domain)]
    if not points:
        raise AIError("这个领域下还没有知识点", "EMPTY")
    return {
        "kb": kb_text("domain"),
        "domain_label": dom["name"],
        "points": [{
            "title": r["title"],
            "status_label": ["未开始", "学习中", "已掌握"][r["status"]],
            "importance_label": {1: "了解", 2: "常用", 3: "核心"}.get(r["importance"], "常用"),
            "difficulty": r["difficulty"],
        } for r in points],
        "note": note,
    }


def _overall_ctx(note: str) -> dict:
    data = dashboard_service.build()
    gaps = [g for g in point_repo.list_all() if g["status"] < 2 and g["importance"] >= 2]
    gaps.sort(key=lambda g: (-g["importance"], -g["difficulty"]))
    return {
        "kb": kb_text("overall"),
        "counts": data["counts"],
        "overall": data["overall"],
        "domains": data["domains"],
        "techs": data["techs"],
        "gaps": [{
            "title": g["title"],
            "tech_name": g["tech_name"],
            "importance_label": {1: "了解", 2: "常用", 3: "核心"}.get(g["importance"], "常用"),
        } for g in gaps[:40]],
        "note": note,
    }


def _project_ctx(project_id: int, note: str) -> dict:
    row = project_repo.get(project_id)
    if not row:
        raise AIError("项目不存在", "NOT_FOUND")
    ids = [x for x in (row["tech_ids"] or "").split(",") if x.strip().isdigit()]
    techs = []
    for tid in ids:
        t = tech_repo.get(int(tid))
        if t:
            techs.append({"id": t["id"], "name": t["name"]})
    status = row["status"] if 0 <= row["status"] <= 2 else 0
    return {
        "kb": kb_text("tech"),
        "name": row["name"],
        "intro": row["intro"] or "",
        "role": row["role"] or "",
        "highlights": row["highlights"] or "",
        "link": row["link"] or "",
        "status_label": ["构思中", "开发中", "已完成"][status],
        "techs": techs,
        "files": project_service.project_text(project_id),
        "file_names": project_service.text_files(project_id),
        "note": note,
    }


def _mentioned(term: str, text: str) -> bool:
    # 保留 ASCII 词边界以区分 Java 与 JavaScript，同时支持“熟悉Python”等中文表达。
    term = term.strip()
    if not term:
        return False
    return bool(re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])",
                          text, re.IGNORECASE | re.ASCII))


def _resume_ctx(note: str) -> dict:
    data = resume_repo.get()["data"]
    resume = resume_export.to_text(data)
    skills_text = resume_export.to_text({**data, "basic": {"title": (data.get("basic") or {}).get("title")}})
    rows = point_repo.list_all()
    techs = tech_repo.list_all()
    matched = set()
    for tech in techs:
        terms = [tech["name"], *tech["name"].split(" / ")]
        terms.extend(re.findall(r"(?<![a-zA-Z])[A-Za-z][A-Za-z0-9+-]{2,}", tech["name"]))
        if any(_mentioned(term, skills_text) for term in terms):
            matched.add(tech["id"])

    direct, related = [], []
    for row in rows:
        if _mentioned(row["title"], skills_text):
            direct.append(row)
        elif row["tech_id"] in matched:
            related.append(row)
    candidates = direct + related
    evidence = [{"code": r["code"], "tech": r["tech_name"], "title": r["title"],
                 "status": config.STATUS_LABELS.get(r["status"], "未知")}
                for r in candidates[:80]]
    lines = [f"[{e['code']}] {e['tech']} / {e['title']}：{e['status']}" for e in evidence]
    if len(candidates) > len(lines):
        lines.append("只展示前 80 条匹配记录，其余未知。")
    matched.update(r["tech_id"] for r in direct)
    tech_names = {str(t["id"]): t["name"] for t in techs if t["id"] in matched}
    projects = []
    for project in project_repo.list_all():
        names = [tech_names[i.strip()] for i in project["tech_ids"].split(",") if i.strip() in tech_names]
        if names:
            projects.append(f"{project['name']}（关联技术栈：{'、'.join(names)}）")
    dash = dashboard_service.build()
    domains = "、".join(f"{d['label']} {d['score']:.0f}" for d in dash["domains"])
    summary = (f"整体得分 {dash['overall']:.1f}，掌握 {dash['counts']['done']}/{dash['counts']['total']}。"
               f"各领域得分：{domains}。")
    learning = (summary + "\n匹配的知识点记录：\n" + ("\n".join(lines) or "缺少记录")
                + "\n关联项目：\n" + ("\n".join(projects[:20]) or "缺少记录"))
    return {"kb": kb_text("overall"), "resume": resume, "learning": learning,
            "evidence": evidence, "note": note}


def _calibrate_ctx(kind: str, name: str, domain_label: str, note: str) -> dict:
    return {
        "kb": kb_text("calibrate"),
        "kind_label": {"tech": "技术栈", "point": "知识点"}.get(kind, "技术栈"),
        "name": name,
        "domain_label": domain_label,
        "note": note,
    }


def _resolve_calibrate_target(params: dict) -> tuple[str, str, str, str, int | None]:
    """把 tech_id / point_id 解析成 (kind, name, domain_label, note, target_id)。"""
    kind = params.get("kind") or "tech"
    note = (params.get("note") or "").strip()[:1000]
    if kind == "point" and params.get("point_id"):
        row = point_repo.get(int(params["point_id"]))
        if not row:
            raise AIError("知识点不存在", "NOT_FOUND")
        dom = domain_repo.get(row["domain"])
        return "point", row["title"], dom["name"] if dom else row["domain"], note, row["id"]
    if kind == "tech" and params.get("tech_id"):
        tech = tech_repo.get(int(params["tech_id"]))
        if not tech:
            raise AIError("技术栈不存在", "NOT_FOUND")
        dom = domain_repo.get(tech["domain"])
        return "tech", tech["name"], dom["name"] if dom else tech["domain"], note, tech["id"]
    name = (params.get("name") or "").strip()
    if not name:
        raise AIError("请选择或填写要评定的对象")
    return kind, name, params.get("domain_label") or "", note, None


# ---------------------------------------------------------------- 对外接口
DEGRADABLE = ("TIMEOUT", "NETWORK", "RATE_LIMIT", "UPSTREAM", "BAD_JSON", "BAD_RESPONSE")

_REASON = {
    "TIMEOUT": "模型响应超时",
    "NETWORK": "网络不通",
    "RATE_LIMIT": "请求太频繁",
    "UPSTREAM": "模型服务异常",
    "BAD_JSON": "模型两次都返回了非法 JSON",
    "BAD_RESPONSE": "模型返回结构异常",
}


def _rule_score(mode: str, ctx: dict):
    """模型不可用时，用系统内的进度分兜底。"""
    try:
        if mode == "point":
            return scoring.point_score(int(ctx.get("status") or 0), {})
        data = dashboard_service.build()
        if mode == "tech":
            for t in data["techs"]:
                if t["name"] == ctx.get("tech_name"):
                    return t["score"]
            return None
        if mode in ("overall", "resume"):
            return data["overall"]
    except Exception:  # noqa: BLE001
        return None
    return None


def _fallback_result(mode: str, ctx: dict, exc: AIError) -> dict:
    reason = _REASON.get(exc.code, exc.message)
    score = _rule_score(mode, ctx)
    if score is None:
        level = "未评级"
    elif score >= 75:
        level = "优秀"
    elif score >= 60:
        level = "胜任"
    elif score >= 40:
        level = "接近"
    else:
        level = "不达标"
    return {
        "score": None if score is None else round(float(score), 1),
        "level": level,
        "verdict": f"AI 评估未完成（{reason}），这里给的是按你当前进度算的规则分",
        "dimensions": [],
        "strengths": [],
        "gaps": [{"item": "这次没有拿到 AI 点评", "why": f"{reason}，稍后重试即可", "priority": "中"}],
        "suggestions": ["过几分钟再点一次「开始评估」",
                        "反复失败时检查 DEEPSEEK_API_KEY 是否有效、网络是否通"],
        "interview_questions": [],
        "degraded": True,
        "degraded_reason": reason,
    }


def review(mode: str, params: dict) -> dict:
    if mode not in ("point", "tech", "domain", "overall", "project", "resume"):
        raise AIError("不支持的评估模式", "BAD_MODE")

    note = (params.get("note") or "").strip()[:2000]
    target_type, target_id, title = "all", None, "整体岗位匹配度"

    if mode == "point":
        point_id = int(params.get("point_id") or 0)
        ctx = _point_ctx(point_id, note)
        target_type, target_id, title = "point", point_id, ctx["title"]
    elif mode == "tech":
        tech_id = int(params.get("tech_id") or 0)
        ctx = _tech_ctx(tech_id, note)
        target_type, target_id, title = "tech", tech_id, ctx["tech_name"]
    elif mode == "domain":
        domain = params.get("domain") or ""
        ctx = _domain_ctx(domain, note)
        target_type, target_id, title = "domain", None, ctx["domain_label"]
    elif mode == "project":
        project_id = int(params.get("project_id") or 0)
        ctx = _project_ctx(project_id, note)
        target_type, target_id, title = "project", project_id, ctx["name"]
    elif mode == "resume":
        ctx = _resume_ctx(note)
        target_type, target_id, title = "resume", None, "简历评估"
    else:
        ctx = _overall_ctx(note)

    messages = prompts.build_messages(mode, ctx)
    degraded = False
    try:
        result, raw = chat(messages)
    except AIError as exc:
        if exc.code not in DEGRADABLE:
            raise
        result, raw, degraded = _fallback_result(mode, ctx, exc), "", True

    if mode == "resume":
        evidence = {e["code"]: e for e in ctx["evidence"]}
        result["learning_evidence"] = list(evidence.values())
        for gap in result.get("gaps") or []:
            if isinstance(gap, dict):
                code = gap.get("point_code")
                gap["point_code"] = code if isinstance(code, str) and code in evidence else None

    score = result.get("score")
    try:
        score = max(0, min(100, int(score)))
    except (TypeError, ValueError):
        score = None
    verdict = str(result.get("verdict") or result.get("level") or "")[:40]

    review_id = None
    if not params.get("_no_persist"):
        review_id = ai_repo.create(mode, target_type, target_id, title, score, verdict,
                                   result, MODEL)
    return {
        "id": review_id,
        "mode": mode,
        "mode_label": MODE_LABELS[mode],
        "title": title,
        "score": score,
        "result": result,
        "raw": raw[:4000],
        "model": MODEL,
        "degraded": degraded,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }


def stability(mode: str, params: dict, times: int = 3) -> dict:
    """同一输入连跑几次，看分数波动——判断这个分数可不可信。"""
    if mode not in ("point", "tech", "project", "resume", "overall"):
        raise AIError("这个模式不支持稳定性测试", "BAD_MODE")
    times = max(2, min(5, int(times or 3)))
    scores, items, degraded = [], [], 0
    for _ in range(times):
        one = review(mode, {**params, "_no_persist": True})
        if one.get("degraded"):
            degraded += 1
        elif one["score"] is not None:
            scores.append(float(one["score"]))
        items.append({"score": one["score"],
                      "verdict": str((one.get("result") or {}).get("verdict") or "")[:40]})
    mean = sum(scores) / len(scores) if scores else None
    std = spread = stable = None
    if len(scores) >= 2:
        std = (sum((x - mean) ** 2 for x in scores) / len(scores)) ** 0.5
        spread = round(max(scores) - min(scores), 1)
        stable = std <= 5.0
    return {
        "mode": mode,
        "times": times,
        "valid": len(scores),
        "scores": scores,
        "mean": round(mean, 1) if mean is not None else None,
        "std": round(std, 1) if std is not None else None,
        "spread": spread,
        "stable": stable,
        "degraded": degraded,
        "items": items,
    }


def review_hobby(item: dict) -> dict:
    ctx = {
        "kb": kb_text("hobby"),
        "name": item["name"],
        "category": item.get("category") or "技能",
        "level": item.get("level") or 3,
        "years": item.get("years") or 0,
        "note": item.get("note") or "",
    }
    messages = prompts.build_messages("hobby", ctx)
    result, raw = chat(messages, temperature=0.3, max_tokens=1200)
    ai_repo.create("hobby", "hobby", item["id"], item["name"],
                   result.get("score"), str(result.get("verdict") or "")[:40], result, MODEL)
    return result


def calibrate(params: dict) -> dict:
    kind, name, domain_label, note, target_id = _resolve_calibrate_target(params)
    ctx = _calibrate_ctx(kind, name, domain_label, note)
    messages = prompts.build_messages("calibrate", ctx)
    result, raw = chat(messages, temperature=0.2, max_tokens=1200)

    importance = result.get("importance")
    difficulty = result.get("difficulty")
    try:
        importance = max(1, min(3, int(importance)))
    except (TypeError, ValueError):
        importance = 2
    try:
        difficulty = max(1, min(5, int(difficulty)))
    except (TypeError, ValueError):
        difficulty = 3
    result["importance"] = importance
    result["difficulty"] = difficulty

    ai_repo.create("calibrate", "tech" if kind == "tech" else "point",
                   target_id, name, None, str(result.get("level") or "")[:40], result, MODEL)
    return {"result": result, "raw": raw[:3000], "name": name,
            "kind": kind, "target_id": target_id}


def history(limit: int = 20) -> list[dict]:
    rows = ai_repo.list_recent(limit)
    return [{**dict(r), "mode_label": MODE_LABELS.get(r["mode"], r["mode"])} for r in rows]


def history_detail(review_id: int) -> dict:
    row = ai_repo.get(review_id)
    if not row:
        raise AIError("记录不存在", "NOT_FOUND")
    row["mode_label"] = MODE_LABELS.get(row["mode"], row["mode"])
    return row


def status() -> dict:
    return {
        "ready": is_ready(),
        "model": MODEL,
        "key_hint": "未检测到 DEEPSEEK_API_KEY" if not is_ready() else "已从环境变量读取",
        "modes": [{"key": k, "label": v} for k, v in MODE_LABELS.items()],
        "kb_files": kb_files(),
    }
