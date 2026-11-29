import os
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.request import Request, urlopen

from app.oa_urls import pdf_url_variants


@dataclass(frozen=True)
class PdfProbe:
    ref_no: int
    url: str
    reachable: bool
    status: int = 0
    content_type: str = ''
    reason: str = ''


def _paper_url(paper):
    for key in ('pdf_url', 'oa_url'):
        value = paper.get(key)
        if isinstance(value, str) and value.startswith(('http://', 'https://')):
            return value
    return ''


def _probe_single(url, timeout):
    try:
        request = Request(url, method='HEAD', headers={'User-Agent': 'purpose-landscape/1.0'})
        with urlopen(request, timeout=timeout) as response:
            status = int(getattr(response, 'status', 200) or 200)
            content_type = str(response.headers.get('Content-Type') or '').lower()
        if status in (200, 206) and 'pdf' in content_type:
            return True, status, content_type, 'HEAD PDF'
        if status in (403, 405) or 'pdf' not in content_type:
            request = Request(
                url,
                headers={
                    'User-Agent': 'purpose-landscape/1.0',
                    'Range': 'bytes=0-2047',
                },
            )
            with urlopen(request, timeout=timeout) as response:
                status = int(getattr(response, 'status', 200) or 200)
                content_type = str(response.headers.get('Content-Type') or '').lower()
                prefix = response.read(8)
            if status in (200, 206) and prefix.startswith(b'%PDF'):
                return True, status, content_type, 'Range %PDF'
            return False, status, content_type, '响应不是 PDF'
        return False, status, content_type, 'HEAD 不是 PDF'
    except Exception as error:
        return False, 0, '', f'{type(error).__name__}: {str(error)[:120]}'


def _probe_url(paper, timeout=20):
    ref = int(paper.get('ref_no') or paper.get('ref') or 0)
    variants = pdf_url_variants(_paper_url(paper))
    if not variants:
        return PdfProbe(ref, '', False, reason='没有 PDF/OA 直链')
    failures = []
    for url in variants:
        reachable, status, content_type, reason = _probe_single(url, timeout)
        if reachable:
            return PdfProbe(ref, url, True, status, content_type, reason)
        failures.append(reason)
    return PdfProbe(
        ref, variants[0], False, reason='；'.join(dict.fromkeys(failures))[:240],
    )


def preflight_enabled():
    for name in ('PDF_PREFLIGHT_NETWORK', 'FULLTEXT_PLAN_NETWORK'):
        raw = os.environ.get(name)
        if raw and raw.strip().lower() in {'0', 'false', 'no', 'off'}:
            return False
    return True


def _ordered_candidates(papers):
    return sorted(
        papers,
        key=lambda paper: (
            1 if _paper_url(paper) else 0,
            int(paper.get('cited_by_count') or 0),
            int(paper.get('year') or 0),
            int(paper.get('ref_no') or 0),
        ),
        reverse=True,
    )


def preflight_d_reading_pool(papers, target=7, batch=3, workers=3, timeout=8, budget=40):
    if not preflight_enabled():
        return [], []
    ordered = _ordered_candidates(papers)
    reachable = []
    probes = []
    deadline = time.monotonic() + budget if budget and budget > 0 else None
    for start in range(0, len(ordered), batch):
        if deadline is not None and time.monotonic() >= deadline:
            break
        chunk = ordered[start:start + batch]
        with ThreadPoolExecutor(max_workers=min(4, max(1, workers))) as pool:
            results = list(pool.map(lambda paper: _probe_url(paper, timeout), chunk))
        probes.extend(results)
        for probe in results:
            if probe.reachable and probe.ref_no not in reachable:
                reachable.append(probe.ref_no)
        if len(reachable) >= target:
            break
    return reachable, probes


def write_preflight_report(task_dir, reachable, probes, enforced=True):
    import json
    output = Path(task_dir) / 'pdf_preflight.json'
    output.write_text(json.dumps({
        'reachable_refs': list(reachable),
        'enforced': bool(enforced),
        'probes': [asdict(probe) for probe in probes],
    }, ensure_ascii=False, indent=2), encoding='utf-8')
    return output