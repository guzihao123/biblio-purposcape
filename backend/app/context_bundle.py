import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path


_GENERIC_TERMS = {
    "risk", "assessment", "evaluation", "review", "study", "analysis",
    "research", "model", "models", "method", "methods", "approach",
    "approaches", "framework", "system", "systems", "management",
    "policy", "policies",
}

_GENERIC_ZH = {
    "研究", "分析", "方法", "进展", "影响", "评估", "识别", "应用",
    "基于", "问题", "现状", "趋势", "文献", "论文", "模型", "系统",
    "数据", "技术", "机制", "综述", "探索", "实践",
}


@dataclass(frozen=True)
class DirectionProfile:
    mode: str
    direction: str
    queries: tuple
    expanded_queries: tuple
    match_terms: tuple
    exclude_terms: tuple
    content_hash: str
    topic_terms_zh: tuple = ()
    exclude_terms_zh: tuple = ()
    topic_synonyms_zh: tuple = ()


def _clean(values, limit):
    result = []
    seen = set()
    for value in values or []:
        text = " ".join(str(value or "").split())
        key = text.casefold()
        if text and len(text) <= 120 and key not in seen:
            seen.add(key)
            result.append(text)
        if len(result) >= limit:
            break
    return tuple(result)


def _drop_generic(values, minimum):
    kept = [
        value for value in values
        if any(
            token not in _GENERIC_TERMS
            for token in re.findall(r"[a-z]{3,}", value.casefold())
        )
    ]
    return kept if len(kept) >= minimum else list(values)


def _profile(mode, direction, queries, expanded, match_terms, exclude_terms,
             topic_terms_zh=(), exclude_terms_zh=(), topic_synonyms_zh=()):
    payload = {
        "mode": mode,
        "direction": direction,
        "queries": list(queries),
        "expanded_queries": list(expanded),
        "match_terms": list(match_terms),
        "exclude_terms": list(exclude_terms),
        "topic_terms_zh": list(topic_terms_zh),
        "exclude_terms_zh": list(exclude_terms_zh),
        "topic_synonyms_zh": list(topic_synonyms_zh),
    }
    digest = hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    return DirectionProfile(
        mode=mode,
        direction=direction,
        queries=tuple(queries),
        expanded_queries=tuple(expanded),
        match_terms=tuple(match_terms),
        exclude_terms=tuple(exclude_terms),
        content_hash=digest,
        topic_terms_zh=tuple(topic_terms_zh),
        exclude_terms_zh=tuple(exclude_terms_zh),
        topic_synonyms_zh=tuple(topic_synonyms_zh),
    )


@dataclass(frozen=True)
class ContextSnapshot:
    task_id: str
    version_id: str
    answers: dict
    direction_profile: object
    search_plan: dict
    papers_all: list
    papers: list
    analysis: dict
    materials: list
    fulltext_results: list
    artifacts: dict


def model_paper_cards(papers, abstract_chars=1200, quote_sentences=6):
    cards = []
    truncated_refs = []
    for paper in papers:
        ref = int(paper.get("ref_no") or paper.get("ref") or 0)
        abstract = " ".join(str(paper.get("abstract") or "").split())
        excerpt = abstract[:abstract_chars]
        if len(abstract) > abstract_chars:
            truncated_refs.append(ref)
        sentences = [
            part.strip()
            for part in re.split(r"(?<=[.!?。！？])\s+", abstract)
            if part.strip()
        ]
        cards.append({
            "ref": ref,
            "title": paper.get("title") or "",
            "year": paper.get("year"),
            "citations": paper.get("cited_by_count") or 0,
            "evidence_level": paper.get("evidence_level") or "C",
            "abstract": excerpt,
            "abstract_excerpt": excerpt,
            "quote_candidates": sentences[:quote_sentences],
            "doi": paper.get("doi") or "",
            "oa_url": paper.get("oa_url") or paper.get("pdf_url") or "",
        })
    manifest = {
        "input_count": len(papers),
        "output_count": len(cards),
        "abstract_chars": abstract_chars,
        "quote_sentences": quote_sentences,
        "truncated_refs": truncated_refs,
        "selection_rule": (
            "all refs in stable papers.json order; abstract excerpt and quote candidates only"
        ),
    }
    return cards, manifest


def write_context_snapshot(snapshot, task_dir):
    task_dir = Path(task_dir)
    cards, paper_manifest = model_paper_cards(snapshot.papers)
    payload = asdict(snapshot)
    payload["paper_cards"] = cards
    payload["paper_manifest"] = paper_manifest
    snapshot_path = task_dir / "context_snapshot.json"
    manifest_path = task_dir / "context_manifest.json"
    snapshot_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    manifest_path.write_text(
        json.dumps({
            "task_id": snapshot.task_id,
            "version_id": snapshot.version_id,
            "papers": paper_manifest,
            "artifacts": snapshot.artifacts,
        }, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    return manifest_path


def build_direction_profile(model, direction, mode, rule_brief=""):
    response = None
    for _ in range(2):
        try:
            response = model.complete_json(
                "你是科研检索方向规划器。保留用户研究方向，提取英文领域锚点。"
                "D 模式用于硬过滤，其他模式用于软排序。返回 JSON："
                '{"queries":["2-4词检索式"],"expanded_queries":["同义扩展式"],'
                '"match_terms":["领域关键词"],"exclude_terms":["明确跨领域词"],'
                '"topic_terms_zh":["3-8个中文主题词，用于检查成稿是否跑偏"],'
                '"topic_synonyms_zh":["3-8个该方向常见中文同义词、简称或缩写"],'
                '"exclude_terms_zh":["中文排除词"]}。'
                "不得把 risk、assessment、review、study、analysis 等泛词当作唯一领域词；"
                "同义词必须是该方向本身可能出现在文献标题/摘要里的短词，不能是研究、分析、方法等泛词。"
                + (f"\n阶段规则：\n{rule_brief}" if rule_brief else ""),
                {"direction": direction, "mode": mode, "rule_brief": rule_brief},
            )
        except Exception:
            response = None
        if isinstance(response, dict) and response.get("queries") and response.get("match_terms"):
            break
    if not isinstance(response, dict):
        raise ValueError("direction profile response must be an object")
    queries = _drop_generic(_clean(response.get("queries"), 3), 1)
    expanded = _drop_generic(_clean(response.get("expanded_queries"), 6), 1)
    match_terms = _drop_generic(_clean(response.get("match_terms"), 8), 2)
    exclude_terms = _clean(response.get("exclude_terms"), 8)
    topic_terms_zh = _clean(response.get("topic_terms_zh"), 8)
    exclude_terms_zh = _clean(response.get("exclude_terms_zh"), 8)
    topic_synonyms_zh = tuple(
        value for value in _clean(response.get("topic_synonyms_zh"), 8)
        if 2 <= len(value) <= 12
        and value not in _GENERIC_ZH
        and value not in topic_terms_zh
        and value not in exclude_terms_zh
        and not any(term and term in value for term in exclude_terms_zh)
    )
    if not queries or not match_terms:
        raise ValueError("direction profile requires queries and match_terms")
    return _profile(
        mode, direction, queries, expanded, match_terms, exclude_terms,
        topic_terms_zh, exclude_terms_zh, topic_synonyms_zh,
    )


def load_or_build_direction_profile(task_dir, model, direction, mode, rule_brief=""):
    task_dir = Path(task_dir)
    path = task_dir / "direction_profile.json"
    key = hashlib.sha256((mode + "\n" + direction).encode("utf-8")).hexdigest()
    if path.is_file():
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("key") == key:
            profile = data["profile"]
            return _profile(
                profile["mode"],
                profile["direction"],
                profile["queries"],
                profile["expanded_queries"],
                profile["match_terms"],
                profile["exclude_terms"],
                profile.get("topic_terms_zh") or (),
                profile.get("exclude_terms_zh") or (),
                profile.get("topic_synonyms_zh") or (),
            )
    profile = build_direction_profile(model, direction, mode, rule_brief)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps({"key": key, "profile": asdict(profile)}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary.replace(path)
    return profile