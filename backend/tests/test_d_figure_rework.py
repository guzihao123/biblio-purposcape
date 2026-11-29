from types import SimpleNamespace

from app.delivery import _ppt_asset_manifest, _write_pptx
from app.ppt_figures import DFigureGateError, prepare_d_figures_with_retry


def test_retry_expands_candidates_and_enables_doi_fallback(tmp_path, monkeypatch):
    calls = []

    def fake_prepare(papers, reading_cards, output_dir, **kwargs):
        calls.append(kwargs)
        count = 1 if len(calls) == 1 else 2
        return SimpleNamespace(assets=[SimpleNamespace(ref_no=1) for _ in range(count)], attempts=[])

    monkeypatch.setattr("app.ppt_figures.prepare_d_figures", fake_prepare)
    bundle = prepare_d_figures_with_retry([{"ref_no": 1}], [{"ref": 1}], tmp_path)

    assert len(bundle.assets) == 1
    assert len(calls) == 1
    assert calls[0]["max_refs"] == 1
    assert calls[0]["allow_doi_fallback"] is True


def test_manifest_does_not_claim_fulltext_reading_from_extraction(tmp_path):
    asset = SimpleNamespace(
        ref_no=1,
        fig_no="1",
        name="fig",
        path=tmp_path / "fig.png",
        caption="caption",
        description="description",
        source_url="https://example.org/paper",
        version="正式版",
        original_page="2",
        acquisition="OA PDF",
        slot="reading",
        asset_url="",
        crop_mode="",
        crop_meta={},
    )
    asset.caption_line = lambda: "[1] Fig.1，原文 p2，正式版 OA 版本"
    asset.manifest_entry = lambda page, root: {"page": page, "kind": "image", "name": asset.caption_line()}
    bundle = SimpleNamespace(
        assets=[asset],
        attempts=[{"ref_no": 1, "depth": "已读全文"}],
        by_ref=lambda ref: [asset] if ref == 1 else [],
    )

    manifest = _ppt_asset_manifest([], base_dir=tmp_path, figure_bundle=bundle)

    assert manifest["figure_acquisition"][0]["reading_depth"] == "已提取全文（取图）"

def test_d_figure_gate_distinguishes_no_oa_from_download_failure():
    from app.delivery import _attempts_have_oa_candidates

    assert not _attempts_have_oa_candidates([{'ref_no': 1, 'failures': ['没有 PDF/OA 直链']}])
    assert _attempts_have_oa_candidates([{'ref_no': 1, 'pdf_url': 'https://example.org/a.pdf'}])
    assert _attempts_have_oa_candidates([{'ref_no': 1, 'source_url': 'https://example.org/a.pdf'}])
