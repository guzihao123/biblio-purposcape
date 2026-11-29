from pathlib import Path
from types import SimpleNamespace

from app.figure_preflight import preflight_d_figures


def test_figure_preflight_collects_verified_refs_and_writes_report(tmp_path, monkeypatch):
    def fake_prepare(papers, cards, output, **kwargs):
        ref = int(cards[0]['ref'])
        found = ref in (3, 4)
        return SimpleNamespace(
            assets=[object()] if found else [],
            attempts=[{
                'ref_no': ref,
                'status': '已取得 1 张原图' if found else '未取得原图',
                'source_url': f'https://example.org/{ref}.pdf' if found else '',
                'failures': [] if found else ['PDF 下载失败'],
            }],
        )

    monkeypatch.setattr('app.figure_preflight.prepare_d_figures', fake_prepare)
    papers = [
        {'ref_no': ref, 'title': f'Paper {ref}', 'pdf_url': f'https://example.org/{ref}.pdf',
         'cited_by_count': 10 - ref, 'year': 2024}
        for ref in (1, 2, 3, 4, 5)
    ]

    verified, probes = preflight_d_figures(
        papers, tmp_path, target=2, max_candidates=5, workers=2, timeout=1, budget=10,
    )

    assert verified == [3, 4]
    assert [probe.ref_no for probe in probes] == [1, 2, 3, 4]
    report = (Path(tmp_path) / 'figure_preflight.json').read_text(encoding='utf-8')
    assert '"verified_refs": [' in report
    assert '3' in report and '4' in report