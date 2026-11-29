import json
import re
import sys
import zipfile
from pathlib import Path

import pytest


@pytest.fixture
def d_delivery(tmp_path):
    from test_mode_delivery_regression import deliver_mode, produce_mode
    from dev.real_backend.offline_providers import offline_stats

    task, output = produce_mode('D', tmp_path)
    output.components.data['stats'] = offline_stats(tmp_path, ['hepatocellular carcinoma'], None)
    return deliver_mode('D', task, output, tmp_path, form='C')


@pytest.fixture(autouse=True)
def allow_offline_d_without_live_figures(monkeypatch):
    monkeypatch.setenv('D_REQUIRE_MIN_FIGURES', 'false')


def slide_xml(result, page):
    deck = next(path for path in result.artifacts.values() if path.name.endswith('组会汇报.pptx'))
    with zipfile.ZipFile(deck) as archive:
        return archive.read(f'ppt/slides/slide{page}.xml').decode('utf-8')


def test_theme_declares_real_cjk_font(d_delivery):
    deck = next(path for path in d_delivery.artifacts.values() if path.name.endswith('组会汇报.pptx'))
    with zipfile.ZipFile(deck) as archive:
        theme = archive.read('ppt/theme/theme1.xml').decode('utf-8')
    assert re.search(r'<a:ea typeface="PingFang SC"', theme)


def test_charts_have_readable_data_labels(d_delivery):
    deck = next(path for path in d_delivery.artifacts.values() if path.name.endswith('组会汇报.pptx'))
    with zipfile.ZipFile(deck) as archive:
        charts = [name for name in archive.namelist() if re.fullmatch(r'ppt/charts/chart\d+\.xml', name)]
        assert len(charts) >= 2
        bars = [n for n in charts if '<c:barChart>' in archive.read(n).decode('utf-8')]
        assert bars
        for name in bars:
            xml = archive.read(name).decode('utf-8')
            assert '<c:dLbls>' in xml, name
            assert '<c:showVal val="1"/>' in xml, name
        for name in charts:
            xml = archive.read(name).decode('utf-8').upper()
            assert '23342E' in xml or 'EAF1FF' in xml, name


def test_flow_pages_have_real_nodes(d_delivery):
    deck = next(path for path in d_delivery.artifacts.values() if path.name.endswith('组会汇报.pptx'))
    with zipfile.ZipFile(deck) as archive:
        for page, expected in ((3, '研究主题'), (4, '数据源')):
            xml = archive.read(f'ppt/slides/slide{page}.xml').decode('utf-8')
            assert xml.count('<p:sp>') >= 8, page
            assert expected in xml
        all_text = ''.join(
            archive.read(n).decode('utf-8', 'replace')
            for n in archive.namelist() if re.fullmatch(r'ppt/slides/slide\d+\.xml', n)
        )
        assert '方法族' in all_text


def test_year_and_topic_pages_exist(d_delivery):
    assert '年度发文持续升温' in slide_xml(d_delivery, 5)
    assert '主题分布' in slide_xml(d_delivery, 6)


LEGEND_ENTRY_BUDGET_EM = 8.0
_LATIN_EM = 0.56
_SPACE_EM = 0.4


def _label_em_width(label):
    """Estimate single-line legend text width in CJK em units at the legend font size."""
    width = 0.0
    for char in label:
        if (
            '\u4e00' <= char <= '\u9fff'
            or '\u3000' <= char <= '\u303f'
            or '\uff00' <= char <= '\uffef'
        ):
            width += 1.0
        elif char == ' ':
            width += _SPACE_EM
        else:
            width += _LATIN_EM
    return width


def _pie_chart_labels(archive, name):
    xml = archive.read(name).decode('utf-8')
    if '<c:pieChart>' not in xml:
        return []
    labels = []
    for category_cache in re.findall(r'<c:cat>.*?</c:cat>', xml, flags=re.S):
        labels.extend(re.findall(r'<c:v>([^<]*)</c:v>', category_cache))
    return labels


def test_topic_chart_keeps_all_categories(d_delivery):
    deck = next(path for path in d_delivery.artifacts.values() if path.name.endswith('组会汇报.pptx'))
    with zipfile.ZipFile(deck) as archive:
        charts = [name for name in archive.namelist() if re.fullmatch(r'ppt/charts/chart\d+\.xml', name)]
        labels = []
        for name in charts:
            xml = archive.read(name).decode('utf-8')
            if '<c:barChart>' not in xml:
                continue
            for category_cache in re.findall(r'<c:cat>.*?</c:cat>', xml, flags=re.S):
                labels.extend(re.findall(r'<c:v>([^<]*)</c:v>', category_cache))
        normalized = {re.sub(r'[\s\v]+', '', label) for label in labels}
        assert normalized == {
            '髓系代谢与S1P',
            'IL-8/CXCR2动态分层',
            '乳酸化与PD-L1',
            '免疫微环境综述',
        }


def test_fit_text_clips_to_box_capacity_and_keeps_short_text():
    from app.d_deck import _fit_text

    short = '大语言模型文献分析'
    assert _fit_text(short, 1136, 66, 30) == short

    long_text = '这是一段明显超过文本框容量的大语言模型文献分析说明。' * 8
    fitted = _fit_text(long_text, 300, 120, 22)
    assert fitted.endswith('…')
    assert len(fitted) < len(long_text)


def test_ppt_citations_add_abstract_labels_for_b_level_refs():
    from app.d_deck import _label_abstract_refs

    assert _label_abstract_refs('代表文献 [2][4] 报告了结果。', {2, 4}) == '代表文献 [2][4]（据摘要） 报告了结果。'
    assert _label_abstract_refs('代表文献 [2][5] 报告了结果。', {2}) == '代表文献 [2][5]（部分据摘要） 报告了结果。'
    assert _label_abstract_refs('代表文献 [2]（据摘要）报告了结果。', {2}) == '代表文献 [2]（据摘要）报告了结果。'


def test_d_references_only_include_refs_cited_on_slides():
    from app.d_deck import DDeck

    deck = object.__new__(DDeck)
    deck.references = [{'text': f'[{number}] Reference {number}'} for number in range(1, 51)]
    deck.components = {
        'progress': [{'refs': [1, 2]}],
        'method_comparison': [{'refs': [3, 4]}],
        'reading_cards': [{'ref': 5}],
    }

    entries = deck._reference_entries()

    assert [deck._entry_ref(entry) for entry in entries] == [1, 2, 3, 4, 5]
    total, plan = deck.plan()
    assert plan['refs'] == 1
    assert total <= 30
