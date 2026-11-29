import json
import os
import time
from dataclasses import dataclass
from pathlib import Path

from app.fulltext import FullTextResult, FullTextService


@dataclass(frozen=True)
class FullTextEntry:
    ref_no: int
    purpose: str


@dataclass(frozen=True)
class FullTextPlan:
    mode: str
    entries: tuple
    minimum_assets: int = 0
    required_for_delivery: bool = False


def _ranked_refs(papers, limit):
    ranked = sorted(
        papers,
        key=lambda paper: (
            1 if _has_oa_hint(paper) else 0,
            int(paper.get("cited_by_count") or 0),
            int(paper.get("year") or 0),
            int(paper.get("ref_no") or 0),
        ),
        reverse=True,
    )
    return [
        int(paper.get("ref_no") or paper.get("ref") or 0)
        for paper in ranked[:limit]
    ]


def plan_fulltext(mode, papers, analysis, target_journal="", project_draft="", refs=None):
    mode = mode.upper()
    if mode == "D" and refs:
        allowed = []
        for ref in refs:
            try:
                ref = int(ref)
            except (TypeError, ValueError):
                continue
            if ref > 0 and ref not in allowed:
                allowed.append(ref)
            if len(allowed) >= 7:
                break
        return FullTextPlan(
            mode,
            tuple(FullTextEntry(ref, "D_READING_CARD") for ref in allowed),
            minimum_assets=2,
            required_for_delivery=True,
        )
    if mode == "A":
        refs = _ranked_refs(papers, 3)
        return FullTextPlan(mode, tuple(FullTextEntry(ref, "A_DATA_AVAILABILITY") for ref in refs))
    if mode == "B":
        refs = _ranked_refs(papers, 5)
        return FullTextPlan(mode, tuple(FullTextEntry(ref, "B_CHAIN_SUPPORT") for ref in refs))
    if mode == "C1":
        refs = _ranked_refs(papers, 3) if target_journal else []
        return FullTextPlan(mode, tuple(FullTextEntry(ref, "C1_STYLE_REFERENCE") for ref in refs))
    if mode == "C2":
        refs = _ranked_refs(papers, 5)
        return FullTextPlan(mode, tuple(FullTextEntry(ref, "C2_COMPARABLE") for ref in refs))
    if mode == "D":
        refs = _ranked_refs(papers, 5)
        return FullTextPlan(
            mode,
            tuple(FullTextEntry(ref, "D_READING_CARD") for ref in refs),
            minimum_assets=2,
            required_for_delivery=True,
        )
    return FullTextPlan(mode, ())


def _has_oa_hint(paper):
    for key in ("oa_url", "pdf_url", "open_access", "best_oa_location", "is_oa"):
        value = paper.get(key)
        if isinstance(value, dict):
            if any(value.get(k) for k in ("oa_url", "pdf_url", "is_oa", "landing_page_url")):
                return True
        elif value:
            return True
    return bool(paper.get("user_provided") and paper.get("local_pdf"))


def _network_allowed():
    return os.environ.get("FULLTEXT_PLAN_NETWORK", "true").strip().lower() not in {
        "0", "false", "no", "off",
    }


def _budget_deadline():
    raw = os.environ.get("FULLTEXT_PLAN_BUDGET_SECONDS", "180").strip()
    try:
        budget = float(raw)
    except ValueError:
        budget = 180.0
    return time.monotonic() + budget if budget > 0 else None


def execute_fulltext_plan(plan, output_dir, service=None):
    output_dir = Path(output_dir)
    papers_path = output_dir / "papers.json"
    if not papers_path.is_file():
        return []
    papers = json.loads(papers_path.read_text(encoding="utf-8")).get("papers") or []
    by_ref = {
        int(paper.get("ref_no") or paper.get("ref") or 0): paper
        for paper in papers
    }
    service = service or FullTextService(output_dir=output_dir)
    results = []
    deadline = _budget_deadline()
    for entry in plan.entries:
        paper = by_ref.get(entry.ref_no)
        if paper is None:
            results.append(FullTextResult(
                ref_no=entry.ref_no,
                purpose=entry.purpose,
                failures=["papers.json 中没有该 ref"],
            ))
            continue
        if deadline is not None and time.monotonic() >= deadline:
            results.append(FullTextResult(
                ref_no=entry.ref_no,
                purpose=entry.purpose,
                failures=["全文计划时间预算用尽，未发起获取"],
            ))
            continue
        if not _has_oa_hint(paper):
            results.append(FullTextResult(
                ref_no=entry.ref_no,
                purpose=entry.purpose,
                failures=["题录没有 OA 线索，未发起网络获取"],
            ))
            continue
        if not _network_allowed():
            results.append(FullTextResult(
                ref_no=entry.ref_no,
                purpose=entry.purpose,
                failures=["当前环境禁用全文网络，未发起获取"],
            ))
            continue
        try:
            results.append(service.read_for_components(paper, purpose=entry.purpose))
        except Exception as error:
            results.append(FullTextResult(
                ref_no=entry.ref_no,
                purpose=entry.purpose,
                failures=[f"全文获取失败: {type(error).__name__}: {error}"],
            ))
    return results