from app.mode_blueprint import validate_mode_blueprint


def _evidence(ref=1):
    return {'refs': [ref], 'quotes': {str(ref): 'Evidence sentence.'}}


def _b():
    return {
        'demand': {'text': '刚性需求。', 'evidence': [_evidence()]},
        'assets': [
            {'name': '资产一', 'research_content': '研究内容（1）', 'evidence': [_evidence()]},
            {'name': '资产二', 'research_content': '研究内容（2）', 'evidence': [_evidence(2)]},
            {'name': '资产三', 'research_content': '研究内容（3）', 'evidence': [_evidence(3)]},
        ],
        'mappings': [
            {'limitation': '不足一', 'scientific_question': '问题一', 'research_content': '内容一', 'evidence': [_evidence()]},
            {'limitation': '不足二', 'scientific_question': '问题二', 'research_content': '内容二', 'evidence': [_evidence(2)]},
        ],
        'chain': {
            '研究需求': {'text': '需求', 'evidence': [_evidence()]},
            '已有进展': {'text': '进展', 'evidence': [_evidence(2)]},
            '现有不足': {'text': '不足', 'evidence': [_evidence(3)]},
            '关键科学问题': {'text': '问题', 'evidence': [_evidence()]},
            '项目切入点': {'text': '切入点', 'evidence': [_evidence(2)]},
            '预期贡献': {'text': '贡献', 'evidence': [_evidence(3)]},
        },
        'innovations': [{'innovation': '创新', 'difference': '差异', 'evidence': [_evidence()]}],
    }


def _a():
    return {
        'landscape': [{'direction': '方向', 'share': '10/50', 'paper_refs': [1]}],
        'gaps': [
            {'gap': '空白一', 'reason': '方法型', 'evidence': [_evidence()]},
            {'gap': '空白二', 'reason': '数据型', 'evidence': [_evidence(2)]},
            {'gap': '空白三', 'reason': '机制型', 'evidence': [_evidence(3)]},
        ],
        'directions': [
            {
                'rank': rank, 'title': f'方向{rank}', 'core_question': '问题',
                'data_availability': '可得', 'research_value': '价值',
                'feasibility': '可行', 'innovation_potential': '创新',
                'implementation_difficulty': '中', 'risk': '风险',
                'first_reason': '理由' if rank == 1 else '',
                'evidence': [_evidence(rank)],
            }
            for rank in (1, 2, 3)
        ],
    }


def _papers():
    return [{'ref_no': ref} for ref in range(1, 6)]


def test_valid_b_a_e_blueprints_pass():
    assert validate_mode_blueprint('B', _b(), _papers()) == []
    assert validate_mode_blueprint('A', _a(), _papers()) == []
    assert validate_mode_blueprint('E', {'markdown': '内容', 'evidence': [_evidence()]}, _papers()) == []


def test_b_missing_chain_link_fails():
    components = _b()
    components['chain'].pop('预期贡献')
    failures = validate_mode_blueprint('B', components, _papers())
    assert any('六段链' in failure for failure in failures)


def test_a_missing_direction_field_fails():
    components = _a()
    components['directions'][0].pop('data_availability')
    failures = validate_mode_blueprint('A', components, _papers())
    assert any('数据可得性' in failure for failure in failures)


def test_e_empty_markdown_fails():
    failures = validate_mode_blueprint('E', {'markdown': '', 'evidence': []}, _papers())
    assert any('markdown' in failure for failure in failures)