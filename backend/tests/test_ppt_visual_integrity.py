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


def test_reading_page_titles_keep_full_reason_without_ellipsis(d_delivery):
    deck = next(path for path in d_delivery.artifacts.values() if path.name.endswith('组会汇报.pptx'))
    checked = 0
    with zipfile.ZipFile(deck) as archive:
        slides = sorted(
            name for name in archive.namelist()
            if re.fullmatch(r'ppt/slides/slide\d+\.xml', name)
        )
        for name in slides:
            xml = archive.read(name).decode('utf-8')
            if '05 代表作精读' not in xml:
                continue
            texts = re.findall(r'<a:t>([^<]*)</a:t>', xml)
            assert len(texts) >= 2, name
            title = texts[1]
            assert title and title != '05 代表作精读', (name, title)
            assert not title.endswith('…'), (name, title)
            assert not title.endswith('。'), (name, title)
            assert not re.match(r'^\[\d+\]', title), (name, title)
            checked += 1
    assert checked >= 3


def test_reference_pages_have_plain_title_and_table_rows(d_delivery):
    deck = next(path for path in d_delivery.artifacts.values() if path.name.endswith('组会汇报.pptx'))
    checked = 0
    with zipfile.ZipFile(deck) as archive:
        slides = sorted(
            name for name in archive.namelist()
            if re.fullmatch(r'ppt/slides/slide\d+\.xml', name)
        )
        for name in slides:
            xml = archive.read(name).decode('utf-8')
            texts = re.findall(r'<a:t>([^<]*)</a:t>', xml)
            if '参考文献' not in texts:
                continue
            assert '编号与正文引用一致' not in xml, name
            assert '<p:graphicFrame' in xml, name
            checked += 1
    assert checked >= 1


def test_citations_render_as_superscript_markers(d_delivery):
    deck = next(path for path in d_delivery.artifacts.values() if path.name.endswith('组会汇报.pptx'))
    with zipfile.ZipFile(deck) as archive:
        count = 0
        for name in archive.namelist():
            if not re.fullmatch(r'ppt/slides/slide\d+\.xml', name):
                continue
            count += archive.read(name).decode('utf-8').count('baseline="30000"')
    assert count >= 3


def test_figure_caption_shrinks_without_ellipsis(tmp_path):
    from PIL import Image
    from pptx import Presentation

    from app.d_deck import DDeck

    image_path = tmp_path / 'fig.png'
    Image.new('RGB', (12, 12), 'white').save(image_path)

    deck = object.__new__(DDeck)
    deck.b_refs = set()
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])

    caption = 'Fig.1，原文 p【待核实】，正式版 · 证据：摘要原句'
    deck.picture(slide, image_path, 716, 166, 492, 452, caption)

    texts = [shape.text_frame.text for shape in slide.shapes if shape.has_text_frame]
    caption_text = next((text for text in texts if '证据' in text), '')
    assert caption_text == caption
    assert '…' not in caption_text


def test_d_deck_contains_no_ellipsis(d_delivery):
    deck = next(path for path in d_delivery.artifacts.values() if path.name.endswith('组会汇报.pptx'))
    clipped = []
    with zipfile.ZipFile(deck) as archive:
        for name in archive.namelist():
            if not re.fullmatch(r'ppt/slides/slide\d+\.xml', name):
                continue
            xml = archive.read(name).decode('utf-8')
            clipped.extend(t for t in re.findall(r'<a:t>([^<]*)</a:t>', xml) if '…' in t)
    assert not clipped, clipped[:5]


def test_summary_and_trend_pages_avoid_content_ellipsis(d_delivery):
    deck = next(path for path in d_delivery.artifacts.values() if path.name.endswith('组会汇报.pptx'))
    checked = 0
    with zipfile.ZipFile(deck) as archive:
        slides = sorted(
            name for name in archive.namelist()
            if re.fullmatch(r'ppt/slides/slide\d+\.xml', name)
        )
        for name in slides:
            xml = archive.read(name).decode('utf-8')
            if '06 研究不足与发展趋势' not in xml and '08 总结与讨论' not in xml:
                continue
            texts = re.findall(r'<a:t>([^<]*)</a:t>', xml)
            clipped = [t for t in texts if t.endswith('…')]
            assert not clipped, (name, clipped)
            checked += 1
    assert checked >= 3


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


def test_long_titles_shrink_to_fit_without_ellipsis():
    from app.d_deck import FS_TITLE, _fit_text, _title_size

    title = '[18] 探讨深度学习在事故严重度预测中的架构优化与敏感性分析'
    assert _fit_text(title, 1136, 66, FS_TITLE).endswith('…')

    size = _title_size(title)
    assert 18 <= size < FS_TITLE
    assert _fit_text(title, 1136, 66, size) == title

    assert _title_size('[3] 方法对比') == FS_TITLE


def test_reading_page_title_uses_paper_title_not_reason_sentence():
    from app.d_deck import _reading_title

    card = {
        'ref': 18,
        'title': '基于前馈神经网络的致命事故严重度风险因素探索研究。',
        'reason': '探讨深度学习在事故严重度预测中的架构优化与敏感性分析。',
    }
    assert _reading_title(card) == '基于前馈神经网络的致命事故严重度风险因素探索研究'

    fallback = {'ref': 7, 'reason': '聚焦可持续交通背景下弱势道路使用者的伤害机制。'}
    assert _reading_title(fallback) == '聚焦可持续交通背景下弱势道路使用者的伤害机制'


def test_long_english_title_gets_two_line_budget_without_ellipsis():
    from app.d_deck import _fit_text, _title_size

    title = ('Sphingolipid synthesis in tumor-associated macrophages confers '
             'immunotherapy resistance in hepatocellular carcinoma')
    size = _title_size(title)
    assert size == 20
    assert _fit_text(title, 1136, 66, size, lines_override=2) == title


def test_card_body_shrinks_to_fit_without_ellipsis():
    from app.d_deck import _fit_text, _shrink_size

    body = '六隐藏层FFNN模型表现最优，年龄与未系安全带显著增加致死率'
    assert _fit_text(body, 320, 136, 22).endswith('…')
    size = _shrink_size(body, 320, 136, 22)
    assert 13.5 <= size < 22
    assert _fit_text(body, 320, 136, size) == body


def test_method_page_titles_stay_distinct_within_a_family():
    from app.d_deck import _method_title

    first = {'family': '数据驱动与机器学习', 'technique': '随机森林与SHAP解释方法'}
    second = {'family': '数据驱动与机器学习', 'technique': 'GIS核密度与空间热点分析'}
    assert _method_title(first) == '数据驱动与机器学习 · 随机森林与SHAP解释方法'
    assert _method_title(first) != _method_title(second)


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
