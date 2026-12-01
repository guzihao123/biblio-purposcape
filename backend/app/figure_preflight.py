import json
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path

from app.ppt_figures import prepare_d_figures


@dataclass(frozen=True)
class FigureProbe:
    ref_no: int
    figure_count: int
    status: str
    source_url: str = ''
    failures: tuple = ()


def _ref(paper):
    try:
        return int(paper.get('ref_no') or paper.get('ref') or 0)
    except (TypeError, ValueError):
        return 0


def _has_candidate(paper):
    if paper.get('pdf_url') or paper.get('oa_url') or paper.get('doi'):
        return True
    open_access = paper.get('open_access') if isinstance(paper.get('open_access'), dict) else {}
    best = paper.get('best_oa_location') if isinstance(paper.get('best_oa_location'), dict) else {}
    return bool(
        paper.get('is_oa')
        or open_access.get('is_oa')
        or best.get('is_oa')
        or best.get('pdf_url')
        or best.get('landing_page_url')
    )


def _ordered_candidates(papers, refs=None, limit=15):
    by_ref = {_ref(paper): paper for paper in papers if _ref(paper)}
    if refs:
        ordered = [by_ref[ref] for ref in refs if ref in by_ref]
    else:
        ordered = [paper for paper in papers if _has_candidate(paper)]
    ordered = sorted(
        ordered,
        key=lambda paper: (
            int(paper.get('cited_by_count') or 0),
            int(paper.get('year') or 0),
            _ref(paper),
        ),
        reverse=True,
    )
    return ordered[:limit]


def _probe_one(paper, output_dir, timeout):
    ref = _ref(paper)
    try:
        bundle = prepare_d_figures(
            [paper],
            [{'ref': ref}],
            output_dir,
            include_supporting=False,
            max_refs=1,
            allow_doi_fallback=True,
            deadline=time.monotonic() + timeout,
        )
    except Exception as error:
        return FigureProbe(ref, 0, '异常', failures=(f'{type(error).__name__}: {error}'[:200],))
    assets = list(bundle.assets or [])
    if assets:
        figure_dir = Path(output_dir) / 'figures'
        figure_dir.mkdir(parents=True, exist_ok=True)
        records = []
        for asset in assets:
            asset_path = getattr(asset, 'path', None)
            if asset_path is None:
                continue
            try:
                record = asdict(asset)
            except TypeError:
                record = dict(getattr(asset, '__dict__', {}))
            record['path'] = str(Path(asset_path).resolve())
            records.append(record)
        if records:
            (figure_dir / f'ref{ref}_assets.json').write_text(
                json.dumps(records, ensure_ascii=False, indent=2),
                encoding='utf-8',
            )
    attempt = next(
        (item for item in (bundle.attempts or []) if int(item.get('ref_no') or 0) == ref),
        {},
    )
    return FigureProbe(
        ref,
        len(assets),
        str(attempt.get('status') or ('已取得原图' if assets else '未取得原图')),
        str(attempt.get('source_url') or ''),
        tuple(str(item)[:200] for item in (attempt.get('failures') or [])[:5]),
    )


def preflight_d_figures(
    papers,
    output_dir,
    refs=None,
    target=7,
    max_candidates=15,
    workers=3,
    timeout=150,
    budget=480,
):
    output_dir = Path(output_dir)
    candidates = _ordered_candidates(papers, refs=refs, limit=max_candidates)
    verified = []
    probes = []
    deadline = time.monotonic() + budget if budget and budget > 0 else None
    batch = max(1, workers)
    for start in range(0, len(candidates), batch):
        if deadline is not None and time.monotonic() >= deadline:
            break
        chunk = candidates[start:start + batch]
        with ThreadPoolExecutor(max_workers=min(3, max(1, workers))) as pool:
            results = list(pool.map(lambda paper: _probe_one(paper, output_dir, timeout), chunk))
        probes.extend(results)
        for probe in results:
            if probe.figure_count > 0 and probe.ref_no not in verified:
                verified.append(probe.ref_no)
        if len(verified) >= target:
            break
    report = {
        'target': target,
        'verified_refs': verified,
        'probes': [asdict(probe) for probe in probes],
        'generated_at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
    }
    (output_dir / 'figure_preflight.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding='utf-8',
    )
    return verified[:target], probes