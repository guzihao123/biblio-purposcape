import hashlib
import json
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class RuleSource:
    name: str
    path: str
    sha256: str


@dataclass(frozen=True)
class RulePackage:
    version_id: str
    content_hash: str
    sources: tuple
    mode_rules: dict
    evidence_rules: str
    graph_rules: str
    delivery_rules: dict
    stage_briefs: dict
    script_manifest: dict


def _section(text, heading_pattern):
    match = re.search(heading_pattern, text or "", flags=re.MULTILINE)
    if not match:
        return ""
    tail = text[match.end():]
    next_heading = re.search(r"^#{1,3}\s+", tail, flags=re.MULTILINE)
    return tail[:next_heading.start()].strip() if next_heading else tail.strip()


def _c_subsection(modes, mode):
    return _section(modes, rf"^###\s+{re.escape(mode)}[^\n]*$")


def _mode_section(modes, mode):
    if mode == "C1":
        return _c_subsection(modes, "C1")
    if mode == "C2":
        return _c_subsection(modes, "C2")
    if mode == "E":
        return _section(modes, r"^##\s+E\s+其他[^\n]*$") or "E 模式沿用 A 基线，并按 custom_purpose 定制。"
    label = {"A": "模式 A", "B": "模式 B", "D": "模式 D"}.get(mode, "")
    return _section(modes, rf"^##\s+{re.escape(label)}[^\n]*$") if label else ""


def _graph_brief(visual):
    parts = []
    for number in ("3", "4", "5", "7", "9"):
        part = _section(visual, rf"^##\s+{number}\.[^\n]*$")
        if part:
            parts.append(part)
    return "\n\n".join(parts) or visual


def _hash(content):
    payload = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def compile_rule_package(content, version_id, script_root):
    documents = content.get("documents") or {}
    skill = documents.get("SKILL.md", "")
    modes = documents.get("modes.md", "")
    visual = documents.get("visualizations.md", "")
    gbt = documents.get("gbt7714.md", "")

    evidence_rules = _section(skill, r"^##\s+硬性约束[^\n]*$")
    delivery_step = _section(skill, r"^###\s+第 11 步[^\n]*$")
    graph_rules = visual
    graph_brief = _graph_brief(visual)

    mode_rules = {}
    delivery_rules = {}
    for mode in ("A", "B", "C1", "C2", "D", "E"):
        body = _mode_section(modes, mode)
        mode_rules[mode] = body
        delivery_rules[mode] = body

    stage_briefs = {}
    for stage in ("search", "analysis", "components", "body", "delivery"):
        for mode, rules in mode_rules.items():
            pieces = [f"模式 {mode} 规则：\n{rules}", f"证据规则：\n{evidence_rules}"]
            if stage in {"analysis", "delivery"}:
                pieces.append(f"图谱规则：\n{graph_brief}")
            if stage == "delivery":
                pieces.append(
                    f"交付规则：\n{delivery_step}\n{delivery_rules[mode]}\n著录规则：\n{gbt}"
                )
            stage_briefs[(stage, mode)] = "\n\n".join(
                piece for piece in pieces if piece.strip()
            )

    sources = tuple(
        RuleSource(
            name=name,
            path=name,
            sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        )
        for name, text in sorted(documents.items())
    )
    return RulePackage(
        version_id=str(version_id),
        content_hash=_hash(content),
        sources=sources,
        mode_rules=mode_rules,
        evidence_rules=evidence_rules,
        graph_rules=graph_rules,
        delivery_rules=delivery_rules,
        stage_briefs=stage_briefs,
        script_manifest=dict(content.get("script_manifest") or {}),
    )


def stage_brief(package, stage, mode):
    return package.stage_briefs.get((stage, mode), "")