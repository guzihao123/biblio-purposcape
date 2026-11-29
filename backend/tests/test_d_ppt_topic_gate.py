from pptx import Presentation
from pptx.util import Inches

from app.ppt_topic_gate import check_d_ppt_topic


def _deck(path, titles):
    prs = Presentation()
    for title in titles:
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        box = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(8), Inches(2))
        box.text_frame.text = title
    prs.save(path)
    return path


def _profile(topic_terms, exclude_terms=()):
    return {
        'topic_terms_zh': list(topic_terms),
        'exclude_terms_zh': list(exclude_terms),
        'match_terms': [],
        'exclude_terms': [],
        'direction': '道路交通事故严重程度',
    }


def _manifest(refs):
    return {
        'figure_acquisition': [
            {'ref_no': ref, 'figure_count': 1} for ref in refs
        ]
    }


def test_topic_gate_passes_with_core_terms_and_matching_refs(tmp_path):
    path = _deck(tmp_path / 'ok.pptx', [
        '道路交通事故严重程度研究',
        '交通事故严重程度致因分析',
        '事故严重程度方法对比',
    ])
    papers = [{'ref_no': 1}, {'ref_no': 2}, {'ref_no': 3}]
    reading_cards = [{'ref': 1}, {'ref': 2}]

    failures = check_d_ppt_topic(
        path,
        _profile(['交通事故', '严重程度']),
        papers,
        reading_cards,
        _manifest([1, 2]),
    )

    assert failures == []


def test_topic_gate_blocks_off_topic_and_excluded_titles(tmp_path):
    path = _deck(tmp_path / 'bad.pptx', [
        '蜜蜂群落风险评估',
        '食品毒理风险评估',
        '道路交通事故严重程度',
    ])
    papers = [{'ref_no': 1}, {'ref_no': 2}]
    reading_cards = [{'ref': 1}, {'ref': 2}]

    failures = check_d_ppt_topic(
        path,
        _profile(['交通事故', '严重程度'], ['蜜蜂', '食品']),
        papers,
        reading_cards,
        _manifest([1, 2]),
    )

    assert any('封面未出现主题词' in failure for failure in failures)
    assert any('排除词' in failure for failure in failures)


def test_topic_gate_falls_back_to_chinese_direction_not_english_terms(tmp_path):
    path = _deck(tmp_path / 'fallback.pptx', [
        '道路交通事故严重程度研究',
        '道路交通事故严重程度致因分析',
    ])
    papers = [{'ref_no': 1}, {'ref_no': 2}]
    reading_cards = [{'ref': 1}]
    profile = {
        'topic_terms_zh': [],
        'exclude_terms_zh': [],
        'match_terms': ['traffic', 'crash'],
        'exclude_terms': [],
        'direction': '道路交通事故严重程度',
    }

    failures = check_d_ppt_topic(
        path,
        profile,
        papers,
        reading_cards,
        _manifest([1]),
    )

    assert failures == []


def test_topic_gate_blocks_figure_ref_outside_paper_pool(tmp_path):
    path = _deck(tmp_path / 'asset.pptx', ['道路交通事故严重程度'])
    papers = [{'ref_no': 1}, {'ref_no': 2}]
    reading_cards = [{'ref': 1}]

    failures = check_d_ppt_topic(
        path,
        _profile(['交通事故', '严重程度']),
        papers,
        reading_cards,
        _manifest([9]),
    )

    assert any('图资产' in failure for failure in failures)

def test_topic_gate_accepts_llm_and_literature_aliases(tmp_path):
    path = _deck(tmp_path / 'aliases.pptx', [
        '大语言模型在科研文献分析中的应用',
        'LLM 驱动的文献筛选流程',
        '基于大模型的文献综述与证据抽取',
    ])
    papers = [{'ref_no': 1}]
    reading_cards = [{'ref': 1}]
    profile = {
        'topic_terms_zh': ['大语言模型', '科研文献', '文献分析'],
        'exclude_terms_zh': [],
        'match_terms': ['large language model', 'literature analysis'],
        'exclude_terms': [],
        'direction': '大语言模型在科研文献分析中的应用',
    }

    failures = check_d_ppt_topic(
        path,
        profile,
        papers,
        reading_cards,
        _manifest([1]),
    )

    assert failures == []


def test_topic_gate_excludes_reference_pages_from_coverage(tmp_path):
    path = _deck(tmp_path / 'refs.pptx', [
        '大语言模型在科研文献分析中的应用',
        '方法路线与证据表',
        '参考文献',
        '参考文献（续）',
        '参考文献（续）',
    ])
    papers = [{'ref_no': 1}]
    reading_cards = [{'ref': 1}]
    profile = {
        'topic_terms_zh': ['大语言模型', '科研文献', '文献分析'],
        'exclude_terms_zh': [],
        'match_terms': ['large language model', 'literature analysis'],
        'exclude_terms': [],
        'direction': '大语言模型在科研文献分析中的应用',
    }

    failures = check_d_ppt_topic(path, profile, papers, reading_cards, _manifest([1]))

    assert failures == []


def test_topic_gate_generalizes_to_traffic_terms(tmp_path):
    path = _deck(tmp_path / 'traffic.pptx', [
        '道路交通事故严重程度致因识别与风险评估研究',
        '事故严重程度影响因素分析',
        '事故致因与风险预测',
        '机器学习在事故严重度预测中的应用',
        '事故风险分层与治理建议',
    ])
    papers = [{'ref_no': 1}]
    reading_cards = [{'ref': 1}]
    profile = {
        'topic_terms_zh': ['交通事故', '严重程度', '风险评估'],
        'exclude_terms_zh': [],
        'match_terms': ['traffic accident severity', 'risk assessment'],
        'exclude_terms': [],
        'direction': '道路交通事故严重程度致因识别与风险评估研究',
    }

    failures = check_d_ppt_topic(path, profile, papers, reading_cards, _manifest([1]))

    assert failures == []


def test_topic_gate_allows_a_mostly_structural_deck_above_twenty_percent(tmp_path):
    titles = ['道路交通事故严重程度研究']
    titles += ['事故严重程度分析'] * 5
    titles += ['方法路线与证据表'] * 20
    path = _deck(tmp_path / 'structural.pptx', titles)
    papers = [{'ref_no': 1}]
    reading_cards = [{'ref': 1}]
    profile = {
        'topic_terms_zh': ['交通事故', '严重程度', '风险评估'],
        'exclude_terms_zh': [],
        'match_terms': ['traffic accident severity'],
        'exclude_terms': [],
        'direction': '道路交通事故严重程度研究',
    }

    failures = check_d_ppt_topic(path, profile, papers, reading_cards, _manifest([1]))

    assert failures == []


def test_topic_variants_include_generated_synonyms():
    from app.topic_terms import topic_variants

    variants = topic_variants(
        {'topic_synonyms_zh': ['碰撞', '事故严重度']},
        ['交通事故', '严重程度'],
    )

    assert '碰撞' in variants
    assert '事故严重度' in variants
