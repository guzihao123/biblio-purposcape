import json

from app.pdf_preflight import PdfProbe, preflight_d_reading_pool, write_preflight_report


def test_preflight_skips_unreachable_and_expands_batch(tmp_path, monkeypatch):
    papers = [
        {'ref_no': 1, 'pdf_url': 'https://example.org/1.pdf', 'cited_by_count': 30},
        {'ref_no': 2, 'pdf_url': 'https://example.org/2.pdf', 'cited_by_count': 20},
        {'ref_no': 3, 'pdf_url': 'https://example.org/3.pdf', 'cited_by_count': 10},
        {'ref_no': 4, 'pdf_url': 'https://example.org/4.pdf', 'cited_by_count': 5},
    ]

    def fake_probe(paper, timeout=20):
        ref = int(paper['ref_no'])
        ok = ref in (3, 4)
        return PdfProbe(ref, paper['pdf_url'], ok, 200 if ok else 404, '', 'ok' if ok else 'missing')

    monkeypatch.setenv('PDF_PREFLIGHT_NETWORK', 'true')
    monkeypatch.setenv('FULLTEXT_PLAN_NETWORK', 'true')
    monkeypatch.setattr('app.pdf_preflight._probe_url', fake_probe)
    reachable, probes = preflight_d_reading_pool(papers, target=2, batch=2)

    assert reachable == [3, 4]
    assert len(probes) == 4
    report = write_preflight_report(tmp_path, reachable, probes)
    payload = json.loads(report.read_text(encoding='utf-8'))
    assert payload['reachable_refs'] == [3, 4]
    assert len(payload['probes']) == 4