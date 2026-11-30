from pathlib import Path
from types import SimpleNamespace

import copy
import json

import pytest

from app.writing import (
    B_PROJECT_GENERATION_RULE,
    B_SYSTEM_GENERATED_PLACEHOLDER,
    WritingInputError,
    WritingService,
    WritingTask,
    _a_body_shape_errors,
    _a_word_count,
    _rebuild_a_body,
    _b_body_shape_errors,
    _b_word_count,
    _c1_body_shape_errors,
    _c1_word_count,
    _c2_body_shape_errors,
    _c2_word_count,
    _normalize_b_headings,
    _normalize_c2_aliases,
    _rebuild_c1_body,
    _rebuild_c2_body,
    _render_b,
    _repair_c1_body,
)


PAPERS = [
    {
        'ref_no': 1,
        'title': 'Drainage resilience study',
        'abstract': 'The calibrated model reduced urban flood loss estimation error.',
        'evidence_level': 'B',
        'claim_eligible': True,
    },
    {
        'ref_no': 2,
        'title': 'Underground garage survey',
        'abstract': 'The survey describes garage exposure and recovery across three districts.',
        'evidence_level': 'A',
        'claim_eligible': True,
    },
    {
        'ref_no': 3,
        'title': 'Bibliographic only study',
        'abstract': '',
        'evidence_level': 'C',
        'claim_eligible': False,
    },
]

def valid_b_body(filler_repeats=80):
    filler = '本项目围绕联合校准方法开展研究，现有证据支持继续推进[1]。'
    return '\n'.join([
        '# 项目甲',
        '',
        '本项目拟建立联合校准方法，若不开展本项目，风险将持续累积 [1]。',
        '',
        '## 已有研究对本项目技术路线的支撑（强制构件二：逐项挂研究内容编号）',
        '',
        '- 研究内容（一）：资产 [1]。',
        '- 研究内容（二）：资产 [1]。',
        '- 研究内容（三）：资产 [1]。',
        '',
        '## 关键不足',
        '',
        '| 不足 | 科学问题 | 研究内容 |',
        '|---|---|---|',
        '| 证据不足 | 如何校准 | 研究内容（一） |',
        '',
        '## 六段论证链',
        '',
        '**研究需求**：需求 [1]。**已有进展**：进展 [1]。**现有不足**：不足 [1]。',
        '**科学问题**：问题 [1]。**项目切入点**：本项目切入 [1]。**预期贡献**：贡献 [1]。',
        '',
        '## 研究内容',
        '',
        filler * filler_repeats,
        '',
        '## 参考文献',
        '[1] X',
    ])


EVIDENCE = {
    'claim': 'The calibrated model improved loss estimation.',
    'refs': [1],
    'quotes': {'1': 'The calibrated model reduced urban flood loss estimation error.'},
}

SECOND_EVIDENCE = {
    'claim': 'The survey describes exposure and recovery.',
    'refs': [2],
    'quotes': {'2': 'The survey describes garage exposure and recovery across three districts.'},
}


def component_data(mode):
    if mode == 'E':
        return {
            'markdown': '## 用途落实\n\n按自定义用途组织的构件 [1]（据摘要）。',
            'evidence': [EVIDENCE],
        }
    if mode == 'A_DIALOGUE':
        categories = ['理论创新型选题', '方法创新型选题', '研究对象拓展型选题', '数据与实证创新型选题', '机制解释型选题', '前沿交叉型选题', '应用需求驱动型选题']
        groups = []
        for category_index, category in enumerate(categories, 1):
            slots = []
            for slot_index in (1, 2):
                slots.append({
                    'title': f'{category}方向 {slot_index}',
                    'core_question': f'问题 {category_index}-{slot_index}如何形成可验证机制？',
                    'data_availability': '池内研究提供数据线索 [1][2]，公开性未确认。',
                    'research_value': '高', 'feasibility': '中', 'innovation_potential': '高', 'implementation_difficulty': '中',
                    'rank': slot_index,
                    'opportunity': f'对应{category}机会（分析）',
                    'risk': '数据公开性未确认',
                    'evidence': [EVIDENCE, SECOND_EVIDENCE],
                })
            groups.append({'category': category, 'slots': slots})
        return {
            **component_data('A'),
            'topic_groups': groups,
            'overall_first': {
                'topic': '方法创新型选题方向 1',
                'reason': '直接连接损失校准与暴露证据（分析）',
                'risk': '公开数据可得性未确认',
                'evidence': [EVIDENCE, SECOND_EVIDENCE],
            },
        }
    if mode == 'A':
        return {
            'landscape': [
                {'direction': '损失评估', 'paper_refs': [1, 2], 'share': '2/2', 'venues': '池内统计'},
            ],
            'gaps': [
                {'gap': '损失模型与车库暴露恢复数据尚未形成联合校准', 'reason': '数据与方法衔接不足', 'evidence': [EVIDENCE, SECOND_EVIDENCE]},
                {'gap': '恢复过程尚未作为损失模型的动态约束', 'reason': '机制变量尚未进入现有校准流程', 'evidence': [EVIDENCE, SECOND_EVIDENCE]},
                {'gap': '跨区验证缺少统一暴露口径', 'reason': '数据口径影响模型迁移与比较', 'evidence': [EVIDENCE, SECOND_EVIDENCE]},
            ],
            'directions': [
                {
                    'title': '车库暴露约束下的损失校准',
                    'core_question': '暴露与恢复数据如何约束损失模型？',
                    'data_availability': '池内调查研究提供数据线索 [2]，公开性未确认。',
                    'research_value': '高', 'feasibility': '中', 'innovation_potential': '高', 'implementation_difficulty': '中',
                    'rank': 1,
                    'first_reason': '直接回应联合校准缺口（分析）',
                    'risk': '数据公开性未确认',
                    'evidence': [EVIDENCE, SECOND_EVIDENCE],
                },
                {
                    'title': '恢复过程的情景比较',
                    'core_question': '不同恢复路径如何改变损失评估？',
                    'data_availability': '现有摘要仅提供情景线索 [1][2]。',
                    'research_value': '中', 'feasibility': '中', 'innovation_potential': '中', 'implementation_difficulty': '高',
                    'rank': 2,
                    'first_reason': '', 'risk': '情景参数不足', 'evidence': [EVIDENCE, SECOND_EVIDENCE],
                },
                {
                    'title': '储备方向：跨区迁移验证',
                    'core_question': '模型跨区迁移时误差如何变化？',
                    'data_availability': '跨区数据可得性未确认。',
                    'research_value': '中', 'feasibility': '低', 'innovation_potential': '中', 'implementation_difficulty': '高',
                    'rank': 3,
                    'first_reason': '', 'risk': '外部验证数据不足', 'evidence': [EVIDENCE, SECOND_EVIDENCE],
                },
            ],
        }
    if mode == 'B':
        return {
            'demand': {'text': '若不开展本项目，车库损失评估仍缺少暴露与恢复联合校准。', 'evidence': [EVIDENCE, SECOND_EVIDENCE]},
            'assets': [
                {'name': '损失校准模型', 'research_content': '研究内容（1）', 'evidence': [EVIDENCE]},
                {'name': '暴露与恢复调查', 'research_content': '研究内容（2）', 'evidence': [SECOND_EVIDENCE]},
                {'name': '跨区比较框架', 'research_content': '研究内容（3）', 'evidence': [EVIDENCE, SECOND_EVIDENCE]},
            ],
            'mappings': [
                {'limitation': '模型校准缺少暴露约束', 'scientific_question': '暴露如何约束损失误差？', 'research_content': '研究内容（1）', 'evidence': [EVIDENCE, SECOND_EVIDENCE]},
            ],
            'chain': {
                '研究需求': {'text': '本项目需要联合校准。', 'evidence': [EVIDENCE]},
                '已有进展': {'text': '已有模型与调查可复用。', 'evidence': [SECOND_EVIDENCE]},
                '现有不足': {'text': '两类证据尚未联动。', 'evidence': [EVIDENCE, SECOND_EVIDENCE]},
                '关键科学问题': {'text': '本项目拟解释暴露约束机制。', 'evidence': [EVIDENCE]},
                '项目切入点': {'text': '本项目将建立联合校准流程。', 'evidence': [SECOND_EVIDENCE]},
                '预期贡献': {'text': '本项目将形成可核验的校准协议。', 'evidence': [EVIDENCE, SECOND_EVIDENCE]},
            },
            'innovations': [
                {'innovation': '暴露—恢复联合校准', 'difference': '区别于单独损失建模', 'evidence': [EVIDENCE, SECOND_EVIDENCE]},
            ],
        }
    if mode == 'C1':
        functions = ['背景重要性', '研究进展', '现有研究不足', '研究思路与方法', '研究贡献']
        return {
            'paragraph_cards': [
                {'function': function, 'claim': f'{function}围绕本文问题展开。', 'evidence': [EVIDENCE]}
                for function in functions
            ],
            'gaps': [
                {'gap': '联合校准不足', 'evidence': [EVIDENCE, SECOND_EVIDENCE], 'response': '本文将暴露数据纳入校准。'},
            ],
        }
    if mode == 'C2':
        return {
            'classification': ['数据驱动评估', '暴露与恢复调查'],
            'comparison': [
                {
                    'literature': '[1]', 'research_question': '损失误差', 'data': '摘要未说明',
                    'method': '校准模型', 'findings': '误差降低 [1]', 'limitation': '暴露约束未确认',
                    'evidence': [EVIDENCE],
                },
                {
                    'literature': '[2]', 'research_question': '暴露与恢复', 'data': '三个地区（据摘要）',
                    'method': '调查', 'findings': '描述恢复差异 [2]', 'limitation': '模型联动未确认',
                    'evidence': [SECOND_EVIDENCE],
                },
            ],
            'gaps': [
                {
                    'direction': '联合评估', 'progress': '模型与调查分别发展', 'limitation': '缺少联合校准',
                    'evidence_text': '[1][2]', 'future_question': '如何建立联合校准机制？',
                    'evidence': [EVIDENCE, SECOND_EVIDENCE],
                },
            ],
        }
    if mode == 'D':
        return {
            'progress': [
                {'direction': '损失评估', 'refs': [1], 'summary': '校准模型降低误差 [1]', 'evidence': [EVIDENCE]},
                {'direction': '暴露与恢复', 'refs': [2], 'summary': '调查描述暴露与恢复 [2]', 'evidence': [SECOND_EVIDENCE]},
                {'direction': '联合校准', 'refs': [1, 2], 'summary': '两类证据提供联合研究线索（分析）', 'evidence': [EVIDENCE, SECOND_EVIDENCE]},
            ],
            'method_comparison': [
                {'family': '计算建模与仿真', 'technique': '校准模型', 'data': '摘要未说明', 'strength': '误差评估', 'limitation': '暴露约束未确认', 'refs': [1], 'evidence': [EVIDENCE]},
                {'family': '问卷调查与观察性数据', 'technique': '地区调查', 'data': '三个地区（据摘要）', 'strength': '恢复情景', 'limitation': '模型联动未确认', 'refs': [2], 'evidence': [SECOND_EVIDENCE]},
                {'family': '文献与二手数据', 'technique': '比较综合', 'data': '池内摘要', 'strength': '跨方法对照', 'limitation': '仅摘要', 'refs': [1, 2], 'evidence': [EVIDENCE, SECOND_EVIDENCE]},
            ],
            'reading_cards': [
                {
                    'ref': 1, 'title': PAPERS[0]['title'], 'reason': '方法代表', 'research_question': '损失误差',
                    'data': '摘要未说明', 'method': '校准模型', 'findings': '误差降低 [1]',
                    'limitations': '细节未确认', 'team_relevance': '可借鉴校准流程', 'reading_depth': '仅摘要',
                    'evidence': [EVIDENCE],
                },
                {
                    'ref': 2, 'title': PAPERS[1]['title'], 'reason': '数据代表', 'research_question': '暴露与恢复',
                    'data': '三个地区（据摘要）', 'method': '调查', 'findings': '描述恢复差异 [2]',
                    'limitations': '模型联动未确认', 'team_relevance': '可借鉴调查设计', 'reading_depth': '仅摘要',
                    'evidence': [SECOND_EVIDENCE],
                },
                {
                    'ref': 1, 'title': PAPERS[0]['title'] + '：复核', 'reason': '交叉复核', 'research_question': '联合校准',
                    'data': '摘要未说明', 'method': '比较分析', 'findings': '提供联合线索（分析）',
                    'limitations': '仅摘要', 'team_relevance': '形成讨论问题', 'reading_depth': '仅摘要',
                    'evidence': [EVIDENCE, SECOND_EVIDENCE],
                },
            ],
            'ranking': [
                {'rank': 1, 'topic': '联合校准机制', 'reason': '直接连接两类证据（分析）', 'risk': '数据未确认'},
                {'rank': 2, 'topic': '恢复情景比较', 'reason': '利用现有调查线索（分析）', 'risk': '情景不足'},
                {'rank': 3, 'topic': '跨区迁移', 'reason': '检验模型泛化（分析）', 'risk': '外部数据不足'},
            ],
            'discussion_questions': ['联合校准需要哪些新增数据？', '团队能否复用现有调查？'],
        }
    raise AssertionError(mode)


def make_task(mode, tmp_path, **overrides):
    values = {
        'id': f'{mode}-task',
        'mode': mode,
        'direction': '城市内涝与地下车库韧性',
        'papers': PAPERS,
        'component_data': component_data(mode),
        'search_overview': {
            'databases': ['OpenAlex'],
            'queries': ['urban flooding'],
            'from_year': 2021,
            'pool_count': 2,
        },
        'project': {
            'name': '车库暴露约束下的损失联合校准',
            'goal': '建立暴露、恢复与损失联合校准方法',
            'funding': '未指定',
            'research_contents': ['研究内容（1）联合建模', '研究内容（2）调查校准', '研究内容（3）跨区验证'],
            'technical_route': '输入→联合建模→跨区验证→输出',
            'feasibility': '数据公开性未确认；工具可复用；团队与预实验基础未提供。',
            'expected_outcomes': '联合校准方法、验证协议与论文。',
        },
        'team_context': '未提供团队背景',
        'analysis': {'clusters': ['损失评估', '暴露调查']},
    }
    values.update(overrides)
    return WritingTask(**values)


def successful_body(text, evidence=None):
    return {'text': text, 'evidence': evidence if evidence is not None else [EVIDENCE]}


def test_components_outline_and_sample_precede_body(tmp_path):
    task = make_task('A', tmp_path)
    service = WritingService(workspace_root=tmp_path)

    def body_writer(context):
        assert (tmp_path / task.id / 'outline.md').exists()
        assert (tmp_path / task.id / 'sample.md').exists()
        return successful_body('领域格局与方向卡正文 [1]。')

    output = service.produce(task, body_writer=body_writer)

    assert [event.kind for event in task.events] == [
        'components_ready', 'outline_ready', 'sample_ready', 'body_ready',
    ]
    assert output.body_path.name == '综述初稿.md'
    ledger = (tmp_path / task.id / 'evidence_ledger.md').read_text(encoding='utf-8')
    assert '| 1 | The calibrated model reduced urban flood loss estimation error. | B |' in ledger
    assert '| [1] |' not in ledger
    assert '核心研究问题' in output.sample
    assert '数据可得性' in output.sample
    assert '第 1 推荐' in output.sample


def test_landscape_pool_refs_are_not_treated_as_evidence_citations(tmp_path):
    data = component_data('A')
    data['landscape'][0]['paper_refs'] = [3]
    service = WritingService(workspace_root=tmp_path)
    task = make_task('A', tmp_path, component_data=data)

    output = service.produce_components(task)

    assert '篇号 3' in output.markdown
    assert '[3]' not in output.markdown.split('空白证据表')[0]


def test_d_reading_card_structural_ref_does_not_require_evidence(tmp_path):
    data = component_data('D')
    data['reading_cards'][0]['ref'] = 3
    data['reading_cards'][0].pop('evidence', None)
    task = make_task('D', tmp_path, component_data=data)

    output = WritingService(workspace_root=tmp_path).produce_components(task)

    assert '精读页·[3]' in output.markdown
    assert 3 in output.structural_refs


def test_c_body_invalid_evidence_quote_is_repaired_before_retry(tmp_path):
    class InvalidEvidenceModel:
        def __init__(self):
            self.body_calls = 0

        def complete_json(self, system_prompt, payload):
            if payload['stage'] == 'components':
                return {'components': component_data('C1')}
            self.body_calls += 1
            return {
                'body': '正文引用不合法证据 [1]。',
                'evidence': [{
                    'claim': 'Unsupported',
                    'refs': [1],
                    'quotes': {'1': 'Not present in the abstract.'},
                }],
            }

    model = InvalidEvidenceModel()
    task = make_task('C1', tmp_path, component_data=None)
    output = WritingService(workspace_root=tmp_path, model=model).produce(task)

    assert model.body_calls == 1
    assert 'Not present in the abstract' not in output.body
    assert any('calibrated model' in item.get('quote', '') for item in output.evidence)


def test_unsupported_prose_citation_is_repaired_after_strict_retries(tmp_path):
    class InvalidCitationModel:
        def __init__(self):
            self.calls = 0

        def complete_json(self, system_prompt, payload):
            self.calls += 1
            data = component_data('A')
            data['directions'][0]['core_question'] = '无证据的正文引用 [3] 如何保留？'
            return {'components': data}

    model = InvalidCitationModel()
    task = make_task('A', tmp_path, component_data=None)
    output = WritingService(workspace_root=tmp_path, model=model).produce_components(task)

    assert model.calls == 3
    assert '[3]' not in output.markdown
    assert '引用修复：已移除 1 处无证据编号' in output.markdown
    assert any(
        event.kind == 'citation_repair' and event.payload.get('stage') == 'components'
        for event in task.events
    )
    assert all(item['ref'] != 3 for item in output.evidence)


def test_a_components_include_ranked_direction_cards_and_real_evidence(tmp_path):
    service = WritingService(workspace_root=tmp_path)
    output = service.produce_components(make_task('A', tmp_path))

    assert '空白证据表' in output.markdown
    assert '研究价值' in output.markdown
    assert '可行性' in output.markdown
    assert '创新潜力' in output.markdown
    assert '实施难度' in output.markdown
    assert '[1][2]' in output.markdown


def test_a_dialogue_has_seven_ordered_categories_with_two_slots_and_overall_first(tmp_path):
    service = WritingService(workspace_root=tmp_path)
    task = make_task('A_DIALOGUE', tmp_path)
    output = service.produce_components(task)

    categories = ['理论创新型选题', '方法创新型选题', '研究对象拓展型选题', '数据与实证创新型选题', '机制解释型选题', '前沿交叉型选题', '应用需求驱动型选题']
    positions = [output.markdown.index(category) for category in categories]
    assert positions == sorted(positions)
    assert output.markdown.count('选题 1') == 7
    assert output.markdown.count('选题 2') == 7
    assert '类内第 1 推荐' in output.markdown
    assert '综合第 1 推荐' in output.markdown
    sample = service.produce_outline_and_sample(task, output).sample
    assert '核心研究问题' in sample
    assert '数据可得性' in sample


def test_a_dialogue_rejects_a_category_without_two_slots(tmp_path):
    task = make_task('A_DIALOGUE', tmp_path)
    task.component_data['topic_groups'][0]['slots'] = task.component_data['topic_groups'][0]['slots'][:1]

    with pytest.raises(WritingInputError, match='two slots'):
        WritingService(workspace_root=tmp_path).produce_components(task)


def test_b_support_heading_annotation_is_normalized_and_shape_passes():
    body = valid_b_body()
    assert any('固定节名' in error for error in _b_body_shape_errors(body))
    normalized = _normalize_b_headings(body)
    assert '## 已有研究对本项目技术路线的支撑' in normalized
    assert '强制构件二' not in normalized
    assert _b_body_shape_errors(normalized) == []


def test_b_overlong_body_is_repaired_before_delivery(tmp_path):
    class OverlongModel:
        def __init__(self):
            self.compactions = 0

        def complete_json(self, system_prompt, payload):
            if payload.get('stage') == 'components':
                return {'components': component_data('B')}
            if 'validation_errors' in payload:
                self.compactions += 1
                return {'body': valid_b_body()}
            return {'body': valid_b_body(filler_repeats=140), 'evidence': [EVIDENCE]}

    model = OverlongModel()
    task = make_task('B', tmp_path, component_data=None, project={'name': '项目甲', 'goal': '目标乙'})
    output = WritingService(workspace_root=tmp_path, model=model).produce(task)

    assert model.compactions == 0
    assert 2000 <= _b_word_count(output.body) <= 3000
    assert any(event.kind == 'b_body_repaired' for event in task.events)


def test_b_components_include_project_demand_mapping_and_six_link_chain(tmp_path):
    service = WritingService(workspace_root=tmp_path)
    output = service.produce_components(make_task('B', tmp_path))

    assert '若不开展本项目' in output.markdown
    assert '不足↔科学问题↔研究内容' in output.markdown
    for name in ('研究需求', '已有进展', '现有不足', '关键科学问题', '项目切入点', '预期贡献'):
        assert name in output.markdown
    sample = service.produce_outline_and_sample(make_task('B', tmp_path), output).sample
    assert '项目名称' in sample
    assert '技术路线' not in sample or '对解表' in sample or '刚性需求' in sample


def test_b_minimal_project_generates_components_and_body_without_key_error(tmp_path):
    project = {
        'name': '车库暴露约束下的损失联合校准',
        'goal': '建立暴露、恢复与损失联合校准方法',
        'funding': '未指定',
    }
    task = make_task('B', tmp_path, project=project)
    service = WritingService(workspace_root=tmp_path)

    output = service.produce(
        task,
        body_writer=lambda context: successful_body('本项目拟建立联合校准方法 [1]。'),
    )

    for section in ('研究内容与技术路线', '技术路线', '可行性', '预期成果'):
        assert section in output.components.markdown
    assert output.components.markdown.count(B_SYSTEM_GENERATED_PLACEHOLDER) == 4
    assert output.body_path.exists()
    assert '本项目拟建立联合校准方法 [1]' in output.body_path.read_text(encoding='utf-8')


def test_b_render_uses_placeholder_for_missing_or_empty_project_fields(tmp_path):
    task = make_task('B', tmp_path, project={'name': '项目甲', 'goal': '目标乙', 'funding': '未指定'})
    markdown = _render_b(task, component_data('B'))
    assert markdown.count(B_SYSTEM_GENERATED_PLACEHOLDER) == 4

    task = make_task('B', tmp_path, project={
        'name': '项目甲', 'goal': '目标乙', 'funding': '未指定',
        'research_contents': [], 'technical_route': '', 'feasibility': '  ', 'expected_outcomes': '',
    })
    assert _render_b(task, component_data('B')).count(B_SYSTEM_GENERATED_PLACEHOLDER) == 4


def test_b_full_project_still_renders_user_supplied_plan_fields(tmp_path):
    output = WritingService(workspace_root=tmp_path).produce_components(make_task('B', tmp_path))

    assert '研究内容（1）联合建模' in output.markdown
    assert '技术路线：输入→联合建模→跨区验证→输出' in output.markdown
    assert '可行性：数据公开性未确认' in output.markdown
    assert '预期成果：联合校准方法、验证协议与论文。' in output.markdown
    assert B_SYSTEM_GENERATED_PLACEHOLDER not in output.markdown


def test_c1_has_five_paragraph_cards_and_research_gap(tmp_path):
    service = WritingService(workspace_root=tmp_path)
    output = service.produce_components(make_task('C1', tmp_path))

    assert output.markdown.count('段落卡·') == 5
    assert 'Research Gap 分析表' in output.markdown
    assert '现有研究不足' in output.markdown


def test_c1_repair_preserves_unstructured_model_prose(tmp_path):
    task = make_task('C1', tmp_path)
    paragraphs = [
        '城市内涝与地下车库韧性研究需要同时关注损失估计、暴露变化和恢复过程，已有校准模型为损失评估提供了可核验起点[1]。' * 2,
        '现有调查进一步描述了不同地区的车库暴露与恢复差异，说明单一损失指标难以覆盖完整风险链条，需要把调查证据与模型结果放在同一框架中比较[2]。' * 2,
        '现有研究不足在于两类证据尚未形成统一的联合校准流程，样本范围、指标定义和外部验证条件也存在差异，这些局限决定了当前不能直接给出协同效果的确定结论[1][2]。' * 2,
        '本研究拟针对上述不足，先把暴露与恢复变量转化为可追溯的校准输入，再比较模型与调查在不同场景下的一致性和差异性，具体参数仍以实际数据验证为准[2]。' * 2,
        '本文预计贡献在于形成一套可复现的联合校准思路，明确哪些结论有摘要证据支持，哪些属于分析假设，并为后续跨区验证保留清晰的证据边界[1]。' * 2,
    ]
    malformed = '\n\n'.join(paragraphs) + '\n\n## 参考文献\n\n[1] X\n[2] Y\n'

    repaired = _repair_c1_body(malformed, task)

    assert _c1_body_shape_errors(repaired) == []
    assert repaired.count('段落卡·') == 5
    assert 'Research Gap 分析表' in repaired
    for paragraph in paragraphs:
        assert paragraph in repaired


def test_c1_empty_card_claims_get_nonempty_fallback(tmp_path):
    data = component_data('C1')
    data['paragraph_cards'][3]['claim'] = ''
    data['paragraph_cards'][4]['claim'] = ''
    task = make_task('C1', tmp_path, component_data=data)

    rebuilt = _rebuild_c1_body(task)

    assert rebuilt is not None
    assert _c1_body_shape_errors(rebuilt.text) == []
    assert '本文拟围绕上述不足设计研究思路' in rebuilt.text
    assert '本文拟形成可追溯的研究贡献' in rebuilt.text


def test_c1_long_component_claims_are_compacted_into_word_range(tmp_path):
    data = component_data('C1')
    long_claim = '该方向需要同时核对方法、数据、样本与证据边界，并保留可追溯的摘要依据。' * 6
    for card in data['paragraph_cards']:
        card['claim'] = long_claim
    data['gaps'][0]['limitation'] = long_claim
    data['gaps'][0]['response'] = long_claim
    task = make_task('C1', tmp_path, component_data=data)

    repaired = _repair_c1_body('', task)

    assert _c1_body_shape_errors(repaired) == []
    assert 800 <= _c1_word_count(repaired) <= 1200


def test_c1_compaction_keeps_intro_claims_instead_of_label_only(tmp_path):
    data = component_data('C1')
    claims = [
        '道路交通事故伤害是全球重大公共健康与交通安全问题，识别严重程度致因是提升事故预测与干预有效性的基础。',
        '已有研究沿统计建模、机器学习、空间分析与可解释性路线推进事故严重程度预测，并报告了不同场景下的因素差异。',
        '现有研究仍存在方法比较不充分、特征交互分析不足、严重程度分层与空间模式脱节以及类别不平衡等具体不足。',
        '本研究拟把多源人车路环境因素纳入统一框架，结合统计建模、机器学习分类、特征重要性与分层验证识别关键致因。',
        '本文预计贡献在于形成可复现的致因清单与可解释风险评估方法，并明确结论适用的数据与证据边界。',
    ]
    for card, claim in zip(data['paragraph_cards'], claims):
        card['claim'] = claim
    long_gap = '既有研究虽按人车路环境分维建模，但道路与环境特征交互、严重程度分层和跨场景验证仍缺少统一口径与可比证据。'
    data['gaps'] = [
        {
            'direction': f'研究方向{i}：{long_gap}',
            'progress': '池内已有相关研究。',
            'limitation': f'现有不足：{long_gap}',
            'response': '本文将多源因素纳入统一可解释框架，并保留证据边界。' * 2,
            'evidence': [EVIDENCE, SECOND_EVIDENCE],
        }
        for i in range(4)
    ]
    task = make_task('C1', tmp_path, component_data=data)

    rebuilt = _rebuild_c1_body(task)

    assert rebuilt is not None
    assert _c1_body_shape_errors(rebuilt.text) == []
    assert 800 <= _c1_word_count(rebuilt.text) <= 1200
    intro = rebuilt.text.split('## 完整引言', 1)[1].split('## 写作逻辑', 1)[0]
    paragraphs = [
        part.strip() for part in intro.split('\n\n')
        if part.strip() and not part.lstrip().startswith(('#', '|'))
    ]
    for paragraph in paragraphs:
        assert _c1_word_count(paragraph) >= 20
        assert '。' in paragraph.split('**', 2)[-1]


def test_c1_verbose_components_keep_shape_and_word_range(tmp_path):
    data = component_data('C1')
    long_text = '该方向需要同时核对方法、数据、样本与证据边界，并保留可追溯的摘要依据。' * 3
    for card in data['paragraph_cards']:
        card['claim'] = long_text
        card['evidence'] = [EVIDENCE, SECOND_EVIDENCE]
    data['gaps'] = [
        {
            'direction': f'研究方向{i}：{long_text}',
            'progress': '池内已有相关研究。',
            'limitation': f'现有不足：{long_text}',
            'response': '本文将暴露数据纳入校准，并保留证据边界。' * 2,
            'evidence': [EVIDENCE, SECOND_EVIDENCE],
        }
        for i in range(4)
    ]
    task = make_task('C1', tmp_path, component_data=data)

    rebuilt = _rebuild_c1_body(task)

    assert rebuilt is not None
    assert _c1_body_shape_errors(rebuilt.text) == []
    assert 800 <= _c1_word_count(rebuilt.text) <= 1200
    assert rebuilt.text.count('段落卡·') == 5
    assert 'Research Gap 分析表' in rebuilt.text


def test_deepseek_profile_uses_deterministic_c_body_without_model_prose(tmp_path):
    class ProfileModel:
        profile = SimpleNamespace(deterministic_c_body=True)

        def complete_json(self, *args, **kwargs):
            raise AssertionError('deterministic C body must not call the model')

    for mode, marker in (
        ('C1', 'Research Gap 分析表'),
        ('C2', '## 不同研究方向的综合分析'),
    ):
        task = make_task(mode, tmp_path / mode)
        output = WritingService(workspace_root=tmp_path / mode, model=ProfileModel()).produce(task)
        assert marker in output.body
        assert '降级交付' not in output.body


def test_c2_without_user_results_contains_comparison_template_and_no_invented_findings(tmp_path):
    service = WritingService(workspace_root=tmp_path)
    task = make_task('C2', tmp_path, user_results='')
    output = service.produce_components(task)

    assert '文献比较表' in output.markdown
    assert '研究空白分析表' in output.markdown
    assert '本研究发现' not in output.markdown
    assert '比较表模板' in output.c2


def test_c2_core_method_aliases_do_not_degrade_delivery(tmp_path):
    data = component_data('C2')
    for row in data['comparison']:
        row['core_method'] = row.pop('method')
        row['main_findings'] = row.pop('findings')
    task = make_task('C2', tmp_path, component_data=data)
    service = WritingService(workspace_root=tmp_path)

    output = service.produce_components(task)
    rendered = service.produce_outline_and_sample(task, output)

    assert '校准模型' in output.markdown
    assert '误差降低' in output.markdown
    assert '核心方法' in rendered.sample
    assert '校准模型' in rendered.sample
    assert '降级交付' not in rendered.outline


def test_c2_citation_labels_are_replaced_with_evidence_refs():
    data = component_data('C2')
    data['comparison'][0]['literature'] = '[9] Alkhateeb et al. 2021'
    data['gaps'][0]['evidence_text'] = '[9][10]'

    _normalize_c2_aliases(data)

    assert data['comparison'][0]['literature'].startswith('[1] Alkhateeb')
    assert data['gaps'][0]['evidence_text'] == '[1][2]'


def test_c2_unbacked_inline_citations_are_removed_from_synthesis():
    data = component_data('C2')
    data['synthesis'] = [
        {'direction': '方向一', 'progress': '已有进展 [1][9]', 'representative_methods': 'XGBoost [9]',
         'scenarios': '场景', 'limit': '局限 [1]'},
    ]

    _normalize_c2_aliases(data)

    row = data['synthesis'][0]
    assert '[9]' not in row['progress']
    assert '[9]' not in row['representative_methods']
    assert '[1]' not in row['progress']


def test_c2_list_rows_are_normalized_before_render(tmp_path):
    data = component_data('C2')
    data['synthesis'] = [
        ['方向一', '已有进展', '代表方法', '适用场景', '局限'],
        ['方向二', '已有进展', '代表方法', '适用场景', '局限'],
    ]
    data['route_comparison'] = [
        ['路线一', '问题', '性能', '条件', '局限', '互补'],
        ['路线二', '问题', '性能', '条件', '局限', '互补'],
    ]
    data['future_directions'] = [
        ['未来方向一', '依据', '问题'],
        ['未来方向二', '依据', '问题'],
    ]
    data['keywords'] = [['概念', '中文词', '英文词', '布尔式', '用途']]
    task = make_task('C2', tmp_path, component_data=data)

    output = WritingService(workspace_root=tmp_path).produce_components(task)

    assert '## 不同研究方向的综合分析' in output.markdown
    assert '## 主要技术路线比较' in output.markdown
    assert '## 未来研究方向' in output.markdown


def test_c2_list_sections_stay_rebuildable(tmp_path):
    data = component_data('C2')
    data['synthesis'] = [
        ['方向一', '已有进展', '代表方法', '适用场景', '局限'],
        ['方向二', '已有进展', '代表方法', '适用场景', '局限'],
    ]
    data['route_comparison'] = [
        ['路线一', '问题', '性能', '条件', '局限', '互补'],
        ['路线二', '问题', '性能', '条件', '局限', '互补'],
    ]
    task = make_task('C2', tmp_path, component_data=data)

    rebuilt = _rebuild_c2_body(task)

    assert rebuilt is not None
    assert _c2_body_shape_errors(rebuilt.text, check_count=True) == []


@pytest.mark.parametrize(
    ('mode', 'section'),
    [
        ('A', 'directions'),
        ('B', 'assets'),
        ('C1', 'paragraph_cards'),
        ('D', 'reading_cards'),
        ('A_DIALOGUE', 'topic_groups'),
    ],
)
def test_non_object_component_rows_raise_input_error(mode, section, tmp_path):
    data = component_data(mode)
    data[section] = [['malformed-row']]
    task = make_task(mode, tmp_path, component_data=data)

    with pytest.raises(WritingInputError):
        WritingService(workspace_root=tmp_path).produce_components(task)


def test_c2_top_level_list_components_raise_input_error(tmp_path):
    task = make_task('C2', tmp_path, component_data=[])

    with pytest.raises(WritingInputError):
        WritingService(workspace_root=tmp_path).produce_components(task)


def test_c2_rebuild_backfills_gap_evidence_and_uses_aliases(tmp_path):
    data = component_data('C2')
    data['comparison'][0]['core_method'] = data['comparison'][0].pop('method')
    data['comparison'][0]['main_findings'] = data['comparison'][0].pop('findings')
    data['gaps'][0]['evidence'] = []
    data['gaps'][0]['evidence_text'] = '[2]'
    task = make_task('C2', tmp_path, component_data=data)

    rebuilt = _rebuild_c2_body(task)

    assert rebuilt is not None
    assert '## 不同研究方向的综合分析' in rebuilt.text
    assert '## 现有研究不足' in rebuilt.text
    assert '## 研究空白分析表' in rebuilt.text
    assert '[2]' in rebuilt.text
    assert '降级' not in rebuilt.text


def test_c2_verbose_components_stay_inside_word_range(tmp_path):
    long_text = '既有研究从人车路环境多维度展开分析，并在方法、数据与验证条件上保留差异，需要统一口径比较。' * 5
    data = component_data('C2')
    data['scope'] = {
        'topic': long_text, 'objects': long_text, 'time_range': long_text,
        'disciplines': long_text, 'evidence_boundary': long_text,
    }
    data['search_strategy'] = {
        'screening': long_text, 'databases': long_text,
        'queries': [long_text] * 5, 'tracing': long_text,
    }
    data['classification'] = [
        dim + '：' + long_text
        for dim in ('理论基础', '研究对象', '研究问题', '技术方法', '数据与实验', '研究结论', '研究局限')
    ]
    data['keywords'] = [
        {'concept': long_text, 'cn': long_text, 'en_synonyms': long_text, 'boolean': long_text, 'use': long_text}
        for _ in range(8)
    ]
    data['synthesis'] = [
        {'direction': long_text, 'progress': long_text, 'representative_methods': long_text,
         'scenarios': long_text, 'limit': long_text}
        for _ in range(6)
    ]
    data['route_comparison'] = [
        {'route': long_text, 'problem': long_text, 'performance': long_text,
         'conditions': long_text, 'limitation': long_text, 'complementarity': long_text}
        for _ in range(6)
    ]
    data['comparison'] = [
        {'literature': f'[{i % 2 + 1}]', 'research_question': long_text, 'data': long_text,
         'method': long_text, 'findings': long_text + f' [{i % 2 + 1}]', 'limitation': long_text,
         'evidence': [EVIDENCE if i % 2 == 0 else SECOND_EVIDENCE]}
        for i in range(8)
    ]
    data['gaps'] = [
        {'direction': long_text, 'progress': long_text, 'limitation': long_text,
         'evidence_text': '[1][2]', 'future_question': long_text + '（据摘要）',
         'evidence': [EVIDENCE, SECOND_EVIDENCE]}
        for _ in range(6)
    ]
    data['future_directions'] = [
        {'direction': long_text, 'basis': long_text, 'question': long_text}
        for _ in range(6)
    ]
    task = make_task('C2', tmp_path, component_data=data)
    task.direction = long_text

    rebuilt = _rebuild_c2_body(task)

    assert rebuilt is not None
    assert _c2_word_count(rebuilt.text) <= 1200
    assert _c2_body_shape_errors(rebuilt.text, check_count=True) == []
    linked = rebuilt.text + (
        '\n## 衔接与重复检查\n\n'
        '- 一致性：C1/C2 Research Gap 表通过。\n'
        '- 重复检查与处理：原始归一化重复 0 段，处理后剩余 0 段。\n'
        '- 交叉指向：C1 的本文定位指向本综述的技术比较与空白表。\n'
    )
    assert _c2_word_count(linked) <= 1200


def test_c2_gap_rows_label_abstract_citations_and_stay_in_range(tmp_path):
    task = make_task('C2', tmp_path)

    rebuilt = _rebuild_c2_body(task)

    assert rebuilt is not None
    assert '（据摘要）' in rebuilt.text
    assert _c2_body_shape_errors(rebuilt.text, check_count=True) == []
    assert _c2_word_count(rebuilt.text) <= 1200


def test_d_has_nine_part_inputs_method_table_and_three_complete_reading_pages(tmp_path):
    service = WritingService(workspace_root=tmp_path)
    task = make_task('D', tmp_path)
    components = service.produce_components(task)
    outline = service.produce_outline_and_sample(task, components)

    assert '检索概况' in components.markdown
    assert '方法对比表' in components.markdown
    assert components.markdown.count('精读页·') == 3
    assert '阅读深度：仅摘要' in components.markdown
    assert '选题排序' in components.markdown
    assert '组会讨论问题' in components.markdown
    assert '检索概况' in outline.sample and '精读页·' in outline.sample


def test_invalid_component_quote_is_rejected_before_body(tmp_path):
    task = make_task('A', tmp_path)
    bad = {'claim': 'Unsupported', 'refs': [1], 'quotes': {'1': 'This sentence is not in the abstract.'}}
    task.component_data['gaps'][0]['evidence'] = [bad, SECOND_EVIDENCE]
    service = WritingService(workspace_root=tmp_path)

    with pytest.raises(WritingInputError, match='abstract'):
        service.produce(task, body_writer=lambda context: successful_body('不得生成'))

    assert task.events == []


def test_bibliographic_only_paper_cannot_support_components(tmp_path):
    task = make_task('A', tmp_path)
    bad = {'claim': 'Unsupported', 'refs': [3], 'quotes': {'3': 'No abstract exists.'}}
    task.component_data['gaps'][0]['evidence'] = [bad, SECOND_EVIDENCE]

    with pytest.raises(WritingInputError, match='claim-eligible'):
        WritingService(workspace_root=tmp_path).produce_components(task)


def test_body_evidence_is_bound_to_abstract_and_written_to_ledger(tmp_path):
    task = make_task('C1', tmp_path)
    service = WritingService(workspace_root=tmp_path)

    output = service.produce(
        task,
        body_writer=lambda context: successful_body('研究问题重要，现有模型改善了损失估计 [1]。'),
    )

    ledger = (tmp_path / task.id / 'evidence_ledger.md').read_text()
    assert 'The calibrated model reduced urban flood loss estimation error.' in ledger
    assert '| B |' in ledger
    assert output.evidence[0]['level'] == 'B'


def test_missing_body_composer_fails_honestly(tmp_path):
    task = make_task('A', tmp_path)

    with pytest.raises(WritingInputError, match='body composer'):
        WritingService(workspace_root=tmp_path).produce(task)


def test_model_can_generate_components_and_body_without_a_custom_writer(tmp_path):
    class FakeModel:
        def __init__(self):
            self.stages = []
            self.payloads = []

        def complete_json(self, system_prompt, payload):
            self.stages.append(payload['stage'])
            self.payloads.append(payload)
            if payload['stage'] == 'components':
                return {'components': component_data('A')}
            return {
                'body': '该领域分为损失评估与暴露调查两块，模型改善了损失估计 [1]。',
                'evidence': [EVIDENCE],
            }

    model = FakeModel()
    task = make_task('A', tmp_path, component_data=None)
    output = WritingService(workspace_root=tmp_path, model=model).produce(task)

    assert model.stages == ['components', 'body']
    assert all('方向卡' in payload['mode_template'] for payload in model.payloads)
    assert all(payload['analysis'] == {'clusters': ['损失评估', '暴露调查']} for payload in model.payloads)
    assert output.body_path.exists()
    assert '（据摘要）' in output.body


def test_components_with_uncited_reference_are_retried_once(tmp_path):
    class RetryModel:
        def __init__(self):
            self.components_calls = 0

        def complete_json(self, system_prompt, payload):
            self.components_calls += 1
            data = component_data('A')
            if self.components_calls == 1:
                data['landscape'][0]['direction'] = '损失评估与暴露调查 [3]'
            return {'components': data}

    model = RetryModel()
    task = make_task('A', tmp_path, component_data=None)
    output = WritingService(workspace_root=tmp_path, model=model).produce(
        task, body_writer=lambda context: successful_body('领域格局与方向卡正文 [1]。'),
    )

    assert model.components_calls == 2
    assert '方向卡' in output.components.markdown


def test_body_prompt_carries_length_and_blank_row_rules(tmp_path):
    class FakeModel:
        def __init__(self):
            self.payloads = []

        def complete_json(self, system_prompt, payload):
            self.payloads.append(payload)
            if payload['stage'] == 'components':
                return {'components': component_data('A')}
            return {'body': '领域格局与方向卡正文 [1]。', 'evidence': [EVIDENCE]}

    model = FakeModel()
    task = make_task('A', tmp_path, component_data=None)
    WritingService(workspace_root=tmp_path, model=model).produce(task)

    body_payload = [p for p in model.payloads if p['stage'] == 'body'][0]
    assert body_payload['length_target'] == '1500-2500'
    assert '空白1：' in body_payload['format_rules']


def test_b_model_payloads_require_system_generated_plan_sections(tmp_path):
    class FakeModel:
        def __init__(self):
            self.calls = []

        def complete_json(self, system_prompt, payload):
            self.calls.append((system_prompt, payload))
            if payload['stage'] == 'components':
                return {'components': component_data('B')}
            return {'body': valid_b_body(), 'evidence': [EVIDENCE]}

    model = FakeModel()
    task = make_task('B', tmp_path, component_data=None, project={'name': '项目甲', 'goal': '目标乙'})
    WritingService(workspace_root=tmp_path, model=model).produce(task)

    assert [payload['stage'] for _, payload in model.calls] == ['components', 'body']
    for system_prompt, payload in model.calls:
        assert payload['project_generation_rules'] == B_PROJECT_GENERATION_RULE
        assert '研究内容（3–4 项）' in payload['project_generation_rules']
        assert '不得留空' in payload['project_generation_rules']
        assert B_PROJECT_GENERATION_RULE in system_prompt


def test_model_body_unsupported_citation_is_repaired_after_retries(tmp_path):
    class InvalidCitationModel:
        def __init__(self):
            self.body_calls = 0

        def complete_json(self, system_prompt, payload):
            if payload['stage'] == 'components':
                return {'components': component_data('A')}
            self.body_calls += 1
            return {
                'body': '正文引用未入账文献 [3]，但仍保留有效引用 [1]。',
                'evidence': [EVIDENCE],
            }

    model = InvalidCitationModel()
    task = make_task('A', tmp_path, component_data=None)
    output = WritingService(workspace_root=tmp_path, model=model).produce(task)

    assert model.body_calls == 2
    assert '[3]' not in output.body
    assert '第 1 推荐' in output.body
    assert 1500 <= _a_word_count(output.body) <= 2500
    assert any(
        event.kind == 'citation_repair' and event.payload.get('stage') == 'body'
        for event in task.events
    )


def test_body_with_uncited_reference_is_retried_once(tmp_path):
    class RetryModel:
        def __init__(self):
            self.body_calls = 0

        def complete_json(self, system_prompt, payload):
            if payload['stage'] == 'components':
                return {'components': component_data('A')}
            self.body_calls += 1
            if self.body_calls == 1:
                return {'body': '领域格局引用未入账文献 [3]。', 'evidence': [EVIDENCE]}
            return {'body': '领域格局与方向卡正文 [1]。', 'evidence': [EVIDENCE]}

    model = RetryModel()
    task = make_task('A', tmp_path, component_data=None)
    output = WritingService(workspace_root=tmp_path, model=model).produce(task)

    assert model.body_calls == 2
    assert '[1]' in output.body


def test_component_prompt_carries_machine_readable_schema(tmp_path):
    class FakeModel:
        def __init__(self):
            self.payloads = []

        def complete_json(self, system_prompt, payload):
            self.payloads.append(payload)
            return {'components': component_data('A')}

    model = FakeModel()
    task = make_task('A', tmp_path, component_data=None)
    WritingService(workspace_root=tmp_path, model=model).produce_components(task)

    schema = model.payloads[0]['components_schema']
    assert 'directions' in schema
    assert 'gaps' in schema
    assert '3' in schema


def test_invalid_generated_component_shape_is_retried_once(tmp_path):
    class RetryModel:
        def __init__(self):
            self.components_calls = 0

        def complete_json(self, system_prompt, payload):
            self.components_calls += 1
            broken = component_data('A')
            broken['directions'] = broken['directions'][:1]
            if self.components_calls == 1:
                return {'components': broken}
            return {'components': component_data('A')}

    model = RetryModel()
    task = make_task('A', tmp_path, component_data=None)
    output = WritingService(workspace_root=tmp_path, model=model).produce(
        task, body_writer=lambda context: successful_body('领域格局与方向卡正文 [1]。'),
    )

    assert model.components_calls == 2
    assert '方向卡' in output.components.markdown


def test_generated_component_shape_failure_after_retry_is_reported(tmp_path):
    class BadModel:
        def __init__(self):
            self.components_calls = 0

        def complete_json(self, system_prompt, payload):
            self.components_calls += 1
            broken = component_data('A')
            broken['directions'] = broken['directions'][:1]
            return {'components': broken}

    model = BadModel()
    task = make_task('A', tmp_path, component_data=None)

    with pytest.raises(WritingInputError, match='3–5 direction cards'):
        WritingService(workspace_root=tmp_path, model=model).produce(
            task, body_writer=successful_body('正文 [1]。'),
        )
    assert model.components_calls == 3


def test_template_override_is_used_for_both_model_calls(tmp_path):
    class FakeModel:
        def __init__(self):
            self.templates = []

        def complete_json(self, system_prompt, payload):
            self.templates.append(payload['mode_template'])
            if payload['stage'] == 'components':
                return {'components': component_data('A')}
            return {'body': '领域格局 [1]。', 'evidence': [EVIDENCE]}

    model = FakeModel()
    task = make_task('A', tmp_path, component_data=None)
    WritingService(
        workspace_root=tmp_path,
        model=model,
        template_overrides={'A': 'PINNED VERSION TEMPLATE'},
    ).produce(task)

    assert model.templates == ['PINNED VERSION TEMPLATE', 'PINNED VERSION TEMPLATE']


def test_body_prompt_requests_json_mode(tmp_path):
    class PromptModel:
        def __init__(self):
            self.prompts = []

        def complete_json(self, system_prompt, payload):
            self.prompts.append(system_prompt)
            if payload['stage'] == 'components':
                return {'components': component_data('A')}
            return {'body': '领域格局正文 [1]。', 'evidence': [EVIDENCE]}

    model = PromptModel()
    task = make_task('A', tmp_path, component_data=None)
    WritingService(workspace_root=tmp_path, model=model).produce(task)

    assert 'JSON' in model.prompts[-1]


def test_b_component_invalid_evidence_is_dropped_after_retries(tmp_path):
    class InvalidEvidenceModel:
        def __init__(self):
            self.calls = 0

        def complete_json(self, system_prompt, payload):
            self.calls += 1
            data = component_data('B')
            data['demand']['evidence'] = [{
                'claim': 'Unsupported', 'refs': [3],
                'quotes': {'3': 'No abstract exists.'},
            }]
            return {'components': data}

    model = InvalidEvidenceModel()
    task = make_task('B', tmp_path, component_data=None)
    output = WritingService(workspace_root=tmp_path, model=model).produce_components(task)

    assert model.calls == 3
    assert '证据修复' in output.markdown
    assert any(event.kind == 'evidence_repair' for event in task.events)
    assert 'No abstract exists' not in output.markdown


def test_c2_body_prompt_requires_the_structured_review_sections(tmp_path):
    class PromptModel:
        def __init__(self):
            self.prompts = []

        def complete_json(self, system_prompt, payload):
            self.prompts.append(system_prompt)
            if payload['stage'] == 'components':
                return {'components': component_data('C2')}
            return {'body': '结构化综述 [1]。', 'evidence': [EVIDENCE]}

    model = PromptModel()
    task = make_task('C2', tmp_path, component_data=None)
    WritingService(workspace_root=tmp_path, model=model).produce(task)

    prompt = model.prompts[-1]
    for marker in ('研究主题与检索范围', '文献分类框架', '完整综述文本', '800–1200'):
        assert marker in prompt


def test_body_citation_without_a_ledger_entry_is_rejected(tmp_path):
    task = make_task('A', tmp_path)

    with pytest.raises(WritingInputError, match='no evidence'):
        WritingService(workspace_root=tmp_path).produce(
            task,
            body_writer=lambda context: successful_body('两篇研究形成互补 [1][2]。'),
        )

    assert not (tmp_path / task.id / '综述初稿.md').exists()


def test_invalid_body_quote_does_not_emit_body_ready(tmp_path):
    task = make_task('A', tmp_path)
    bad = {'claim': 'Unsupported', 'refs': [1], 'quotes': {'1': 'Not present in the abstract.'}}

    with pytest.raises(WritingInputError, match='abstract'):
        WritingService(workspace_root=tmp_path).produce(
            task,
            body_writer=lambda context: successful_body('错误论断 [1]。', [bad]),
        )

    assert [event.kind for event in task.events] == ['components_ready', 'outline_ready', 'sample_ready']


def test_component_shape_requirements_are_enforced(tmp_path):
    service = WritingService(workspace_root=tmp_path)

    a = make_task('A', tmp_path)
    a.component_data['directions'] = a.component_data['directions'][:2]
    with pytest.raises(WritingInputError, match='3–5 direction'):
        service.produce_components(a)

    b = make_task('B', tmp_path)
    del b.component_data['chain']['预期贡献']
    with pytest.raises(WritingInputError, match='six-link'):
        service.produce_components(b)

    c1 = make_task('C1', tmp_path)
    c1.component_data['paragraph_cards'] = c1.component_data['paragraph_cards'][:3]
    with pytest.raises(WritingInputError, match='4–6 paragraph'):
        service.produce_components(c1)

    d = make_task('D', tmp_path)
    d.component_data['reading_cards'] = d.component_data['reading_cards'][:2]
    with pytest.raises(WritingInputError, match='3–5 reading'):
        service.produce_components(d)


def test_a_requires_three_to_five_evidence_backed_gaps(tmp_path):
    task = make_task('A', tmp_path)
    task.component_data['gaps'] = task.component_data['gaps'][:2]

    with pytest.raises(WritingInputError, match='3–5 gap'):
        WritingService(workspace_root=tmp_path).produce_components(task)


def test_e_mode_uses_custom_purpose_markdown_component_and_body_file(tmp_path):
    class EModel:
        def __init__(self):
            self.calls = []

        def complete_json(self, system_prompt, payload):
            self.calls.append((system_prompt, payload))
            if payload['stage'] == 'components':
                return {'components': {
                    'markdown': '## 用途落实\n\n按政策简报用途组织证据 [1]（据摘要）。',
                    'evidence': [EVIDENCE],
                }}
            return {'body': '政策简报用途下的综述正文 [1]（据摘要）。', 'evidence': [EVIDENCE]}

    model = EModel()
    task = make_task(
        'E',
        tmp_path,
        component_data=None,
        custom_purpose='为学院写一份面向政策制定的交通安全证据简报',
    )
    output = WritingService(workspace_root=tmp_path, model=model).produce(task)

    assert [payload['stage'] for _, payload in model.calls] == ['components', 'body']
    for system_prompt, payload in model.calls:
        assert payload['custom_purpose'] == task.custom_purpose
        assert payload['custom_purpose_rules']
        assert 'E 模式是用户自定义用途' in system_prompt
    assert '用途落实' in output.components.markdown
    assert output.body_path.name == '综述初稿.md'
    assert '按用户用途定制的提纲' in output.outline


def test_b_project_theme_is_rendered_into_components(tmp_path):
    theme = {
        'name': '车库暴露约束下的损失联合校准',
        'goal': '建立暴露、恢复与损失联合校准方法',
        'object': '城市地下车库',
        'method': '联合建模与情景比较',
        'expected_output': '校准方法与验证协议',
    }
    task = make_task(
        'B',
        tmp_path,
        project={
            'name': '车库暴露约束下的损失联合校准',
            'goal': '建立暴露、恢复与损失联合校准方法',
            'funding': '未指定',
            'theme': theme,
        },
    )
    output = WritingService(workspace_root=tmp_path).produce(
        task,
        body_writer=lambda context: successful_body('本项目拟建立联合校准方法 [1]。'),
    )

    markdown = output.components.markdown
    assert '## 项目主题（用户选定）' in markdown
    assert '- 研究对象：城市地下车库' in markdown
    assert '- 方法：联合建模与情景比较' in markdown
    assert '- 预期产出：校准方法与验证协议' in markdown


def test_quote_repair_substitutes_verbatim_abstract_sentence():
    from app.writing import EvidenceAuditor, _audit_items_with_quote_repair

    auditor = EvidenceAuditor(PAPERS)
    items = [{'claim': 'calibrated model loss', 'refs': [1], 'quotes': {'1': 'paraphrased not verbatim'}}]
    out = _audit_items_with_quote_repair(auditor, items, PAPERS)
    assert out and out[0]['quote'] in PAPERS[0]['abstract']


def test_c2_gaps_from_c1_backfills_evidence_before_validation():
    from app.orchestration import _c2_gaps_from_c1
    from app.writing import _backfill_c2_row_evidence

    c1_text = '\n'.join([
        '## Research Gap 分析表',
        '',
        '| 研究方向 | 已有进展 | 现有不足 | 文献证据 | 与本文研究问题的联系 |',
        '|---|---|---|---|---|',
        '| 方向A | 进展A | 不足A | [1] | 回应A |',
        '',
    ])
    rows = _c2_gaps_from_c1(c1_text, {'gaps': []})
    assert rows[0]['evidence'] == []

    data, filled = _backfill_c2_row_evidence({'gaps': rows}, PAPERS)

    assert filled == 1
    assert data['gaps'][0]['evidence']
    assert data['gaps'][0]['evidence'][0]['refs'] == [1]


def test_c2_review_section_gets_evidence_refs_when_missing():
    from app.writing import _ensure_c2_review_citations

    text = '\n'.join([
        '# 题目',
        '',
        '## 完整综述文本',
        '',
        '现有研究不足集中于若干方向。',
        '',
        '## 衔接与重复检查',
        '',
        '- 一致性：通过。',
        '',
    ])
    evidence = [
        {'ref': 1, 'quote': 'Q1', 'level': 'B'},
        {'ref': 2, 'quote': 'Q2', 'level': 'A'},
    ]

    fixed = _ensure_c2_review_citations(text, evidence)

    assert '[1]' in fixed.split('## 完整综述文本')[1].split('## 衔接')[0]
    assert '[2]' in fixed.split('## 完整综述文本')[1].split('## 衔接')[0]


def test_c2_emergency_body_is_valid_when_normal_rebuild_fails(tmp_path):
    from app.writing import EvidenceAuditor, _rebuild_c2_emergency

    task = make_task('C2', tmp_path, component_data=component_data('C2'))
    evidence = EvidenceAuditor(PAPERS).audit_data(task.component_data)

    rebuilt = _rebuild_c2_emergency(task, evidence)

    assert rebuilt is not None
    assert _c2_body_shape_errors(rebuilt.text, check_count=True) == []
    assert 800 <= _c2_word_count(rebuilt.text) <= 1200


def test_c2_body_uses_c1_gap_override_without_touching_components(tmp_path):
    data = component_data('C2')
    task = make_task('C2', tmp_path, component_data=data)
    task.c1_gaps = [
        {
            'direction': 'C1 对齐方向',
            'progress': 'C1 进展',
            'limitation': 'C1 不足',
            'evidence_text': '[1]',
            'future_question': '如何验证？（据摘要）',
            'evidence': [{'claim': 'c1 claim', 'refs': [1], 'quotes': {'1': PAPERS[0]['abstract']}}],
        },
    ]

    rebuilt = _rebuild_c2_body(task)

    assert rebuilt is not None
    assert 'C1 对齐方向' in rebuilt.text
    assert _c2_body_shape_errors(rebuilt.text, check_count=True) == []


def test_outline_failure_falls_back_to_components_without_degrading_body(tmp_path):
    class ProfileModel:
        profile = SimpleNamespace(deterministic_c_body=True)

        def complete_json(self, *args, **kwargs):
            raise AssertionError('deterministic path must not call the model')

    service = WritingService(workspace_root=tmp_path, model=ProfileModel())
    task = make_task('C2', tmp_path)

    def broken_outline(*args, **kwargs):
        raise AttributeError("'list' object has no attribute 'get'")

    service.produce_outline_and_sample = broken_outline
    output = service.produce(task)

    assert '降级交付' not in output.body
    assert '研究空白分析表' in output.body
    assert any(event.kind == 'outline_fallback' for event in task.events)
    dump = tmp_path / task.id / 'failure_context_outline_sample.json'
    assert dump.exists()
    payload = json.loads(dump.read_text(encoding='utf-8'))
    assert payload['error_type'] == 'AttributeError'
    assert 'component_data' in payload


def test_component_failure_dumps_failure_context(tmp_path):
    class EmptyComponentModel:
        def complete_json(self, system_prompt, payload):
            return {'components': {}}

    task = make_task('C1', tmp_path, component_data=None)
    service = WritingService(workspace_root=tmp_path, model=EmptyComponentModel())

    service.produce(task)

    dump = tmp_path / task.id / 'failure_context_components_attempt1.json'
    assert dump.exists()
    payload = json.loads(dump.read_text(encoding='utf-8'))
    assert payload['stage'] == 'components_attempt1'
    assert payload['mode'] == 'C1'
    assert payload['error_type'] == 'WritingInputError'
    assert 'candidate' in payload
    assert payload['attempt_errors']


def test_body_failure_dumps_failure_context(tmp_path):
    class BadBodyModel:
        def complete_json(self, system_prompt, payload):
            return {'body': '只有一句话。', 'evidence': []}

    task = make_task('C2', tmp_path)
    WritingService(workspace_root=tmp_path, model=BadBodyModel()).produce(task)

    dumps = sorted((tmp_path / task.id).glob('failure_context_body_attempt*.json'))
    assert dumps, 'body stage failure should dump a failure context'
    payload = json.loads(dumps[0].read_text(encoding='utf-8'))
    assert payload['stage'] == 'body_attempt1'
    assert payload['error_type'] == 'WritingInputError'
    assert 'model_result' in payload


def test_c2_scope_as_list_does_not_crash_components(tmp_path):
    data = component_data('C2')
    data['scope'] = ['事故严重程度', '多源数据']
    task = make_task('C2', tmp_path, component_data=data)

    output = WritingService(workspace_root=tmp_path).produce_components(task)

    assert '研究主题与检索范围' in output.markdown


def test_c2_section_as_dict_fails_as_input_error_not_attribute_error(tmp_path):
    data = component_data('C2')
    data['comparison'] = {'literature': '[1] 文献', 'method': '模型'}
    task = make_task('C2', tmp_path, component_data=data)

    with pytest.raises(WritingInputError):
        WritingService(workspace_root=tmp_path).produce_components(task)


def test_c2_blueprint_tolerates_non_dict_scope():
    from app.c_blueprint import validate_c_blueprint

    failures = validate_c_blueprint('C2', {'scope': ['a', 'b']}, PAPERS)

    assert any('研究主题' in failure for failure in failures)


def test_a_dialogue_overall_first_shape_is_input_error(tmp_path):
    data = component_data('A_DIALOGUE')
    data['overall_first'] = ['x']
    task = make_task('A_DIALOGUE', tmp_path, component_data=data)

    with pytest.raises(WritingInputError):
        WritingService(workspace_root=tmp_path).produce_components(task)


def test_b_demand_shape_is_input_error(tmp_path):
    data = component_data('B')
    data['demand'] = {'x': 'y'}
    task = make_task('B', tmp_path, component_data=data)

    with pytest.raises(WritingInputError):
        WritingService(workspace_root=tmp_path).produce_components(task)


def test_b_chain_link_without_text_is_input_error(tmp_path):
    data = component_data('B')
    data['chain']['研究需求'] = {'evidence': []}
    task = make_task('B', tmp_path, component_data=data)

    with pytest.raises(WritingInputError):
        WritingService(workspace_root=tmp_path).produce_components(task)


def test_evidence_as_dict_does_not_crash_render(tmp_path):
    data = component_data('A')
    data['gaps'][0]['evidence'] = {'x': 'y'}
    task = make_task('A', tmp_path, component_data=data)

    try:
        WritingService(workspace_root=tmp_path).produce_components(task)
    except WritingInputError:
        pass


def test_d_reading_card_ref_shape_is_input_error(tmp_path):
    data = component_data('D')
    data['reading_cards'][0]['ref'] = [1]
    task = make_task('D', tmp_path, component_data=data)

    with pytest.raises(WritingInputError):
        WritingService(workspace_root=tmp_path).produce_components(task)


def test_c2_evidence_quotes_as_list_is_input_error(tmp_path):
    data = copy.deepcopy(component_data('C2'))
    quotes = data['comparison'][0]['evidence'][0]['quotes']
    data['comparison'][0]['evidence'][0]['quotes'] = list(quotes.values()) * 2
    task = make_task('C2', tmp_path, component_data=data)

    with pytest.raises(WritingInputError):
        WritingService(workspace_root=tmp_path).produce_components(task)


def test_component_quotes_as_list_does_not_crash_c1_render(tmp_path):
    data = copy.deepcopy(component_data('C1'))
    quotes = data['paragraph_cards'][0]['evidence'][0]['quotes']
    data['paragraph_cards'][0]['evidence'][0]['quotes'] = list(quotes.values())
    task = make_task('C1', tmp_path, component_data=data)

    try:
        WritingService(workspace_root=tmp_path).produce_components(task)
    except WritingInputError:
        pass


def test_body_evidence_quotes_as_list_degrades_without_crash(tmp_path):
    class QuotesListModel:
        def complete_json(self, system_prompt, payload):
            if payload.get('stage') == 'components':
                return {'components': component_data('C1')}
            return {
                'body': '正文引用 [1]。',
                'evidence': [{
                    'claim': 'The calibrated model improved loss estimation.',
                    'refs': [1],
                    'quotes': [
                        'The calibrated model reduced urban flood loss estimation error.',
                        'The survey describes garage exposure and recovery across three districts.',
                    ],
                }],
            }

    task = make_task('C1', tmp_path, component_data=None)
    output = WritingService(workspace_root=tmp_path, model=QuotesListModel()).produce(task)

    assert output.body
    assert (tmp_path / task.id / 'failure_context_body_attempt1.json').exists()


def test_c2_evidence_quotes_parallel_list_is_coerced(tmp_path):
    data = copy.deepcopy(component_data('C2'))
    quotes = data['comparison'][0]['evidence'][0]['quotes']
    data['comparison'][0]['evidence'][0]['quotes'] = list(quotes.values())
    task = make_task('C2', tmp_path, component_data=data)

    output = WritingService(workspace_root=tmp_path).produce_components(task)

    assert '## 文献比较表' in output.markdown


def test_a_verbose_model_body_falls_back_into_word_range(tmp_path):
    filler = '该方向与领域格局相关，需在证据边界内继续验证（分析）。' * 120

    class LongBodyModel:
        def complete_json(self, system_prompt, payload):
            if payload.get('stage') == 'components':
                return {'components': component_data('A')}
            return {'body': '领域格局与方向卡正文。\n' + filler + ' [1]', 'evidence': [EVIDENCE]}

    task = make_task('A', tmp_path, component_data=None)
    output = WritingService(workspace_root=tmp_path, model=LongBodyModel()).produce(task)

    assert 1500 <= _a_word_count(output.body) <= 2500
    assert '降级交付' not in output.body


def test_a_verbose_components_rebuild_within_range(tmp_path):
    data = copy.deepcopy(component_data('A'))
    long_text = '该方向围绕事故致因与风险评估展开，需要在证据边界内继续验证并比较多源数据口径是否一致。' * 6
    for direction in data['directions']:
        direction.update({
            'core_question': long_text, 'data_availability': long_text,
            'research_value': long_text, 'feasibility': long_text,
            'innovation_potential': long_text, 'implementation_difficulty': long_text,
            'risk': long_text,
        })
    for gap in data['gaps']:
        gap.update({'gap': long_text, 'reason': long_text})
    for row in data['landscape']:
        row.update({'direction': long_text, 'share': long_text, 'venues': long_text})
    task = make_task('A', tmp_path, component_data=data)

    rebuilt = _rebuild_a_body(task)

    assert rebuilt is not None
    assert 1500 <= _a_word_count(rebuilt.text) <= 2500
    assert _a_body_shape_errors(rebuilt.text) == []


def test_a_repair_path_falls_back_when_body_exceeds_range(tmp_path):
    filler = '该方向与领域格局相关，需在证据边界内继续验证（分析）。' * 90

    class LongBodyModel:
        def complete_json(self, system_prompt, payload):
            if payload.get('stage') == 'components':
                return {'components': component_data('A')}
            return {'body': '领域格局与方向卡正文。\n' + filler + ' [1]', 'evidence': []}

    task = make_task('A', tmp_path, component_data=None)
    output = WritingService(workspace_root=tmp_path, model=LongBodyModel()).produce(task)

    assert 1500 <= _a_word_count(output.body) <= 2500
    assert _a_body_shape_errors(output.body) == []
