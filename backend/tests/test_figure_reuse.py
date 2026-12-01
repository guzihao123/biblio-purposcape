import json
from pathlib import Path

import pytest


def _seed_figure(output_dir: Path, ref: int) -> Path:
    figure_dir = output_dir / 'figures'
    figure_dir.mkdir(parents=True, exist_ok=True)
    image = figure_dir / f'ref{ref}_fig1_seeded.png'
    image.write_bytes(b'%PDF-1.4 seeded-placeholder')
    record = {
        'ref_no': ref,
        'fig_no': '1',
        'name': 'seeded',
        'path': str(image.resolve()),
        'caption': 'seed',
        'description': '',
        'source_url': 'https://example.org/paper',
        'version': '正式版',
        'original_page': '3',
        'acquisition': '预检缓存',
    }
    (figure_dir / f'ref{ref}_assets.json').write_text(
        json.dumps([record], ensure_ascii=False), encoding='utf-8',
    )
    return image


def test_prepare_d_figures_reuses_preflight_assets_without_network(tmp_path):
    import app.ppt_figures as ppt_figures

    image = _seed_figure(tmp_path, 7)

    class ForbiddenService:
        def read_for_components(self, paper, purpose=''):
            raise AssertionError('预检缓存存在时不应再联网取全文')

    bundle = ppt_figures.prepare_d_figures(
        [{'ref_no': 7, 'title': 'Seeded paper'}],
        [{'ref': 7}],
        tmp_path,
        allow_doi_fallback=False,
        service=ForbiddenService(),
    )

    assert len(bundle.assets) == 1
    assert Path(bundle.assets[0].path) == image
    assert any('复用预检' in str(attempt.get('status')) for attempt in bundle.attempts)


def test_prepare_d_figures_ignores_stale_manifest(tmp_path, monkeypatch):
    import app.ppt_figures as ppt_figures

    image = _seed_figure(tmp_path, 7)
    image.unlink()

    class OfflineService:
        def __init__(self, *args, **kwargs):
            pass

        def read_for_components(self, paper, purpose=''):
            raise AssertionError('stale manifest should fall back to network branch')

    monkeypatch.setattr(ppt_figures, 'FullTextService', OfflineService)

    bundle = ppt_figures.prepare_d_figures(
        [{'ref_no': 7, 'title': 'Seeded paper'}],
        [{'ref': 7}],
        tmp_path,
        allow_doi_fallback=False,
    )

    assert bundle.assets == []
    assert bundle.attempts