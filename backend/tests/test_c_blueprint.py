from app.c_blueprint import validate_c_blueprint


def _c1():
    functions = ['背景重要性', '研究进展', '现有研究不足', '研究思路与方法', '研究贡献']
    return {
        'paragraph_cards': [
            {
                'function': function,
                'claim': f'{function}的核心论点。',
                'evidence': [{'refs': [1], 'quotes': {'1': 'Evidence sentence.'}}],
            }
            for function in functions
        ],
        'gaps': [
            {'gap': '空白一', 'response': '本文回应一', 'evidence': [{'refs': [2], 'quotes': {'2': 'Evidence sentence.'}}]},
            {'gap': '空白二', 'response': '本文回应二', 'evidence': [{'refs': [3], 'quotes': {'3': 'Evidence sentence.'}}]},
        ],
    }


def _c2():
    return {
        'scope': {'topic': '测试主题', 'objects': '研究对象'},
        'classification': ['理论基础', '研究对象', '研究问题', '技术方法', '数据与实验', '研究结论', '研究局限'],
        'comparison': [
            {'literature': '[1]', 'research_question': '问题', 'data': '数据', 'method': '方法', 'findings': '发现', 'limitation': '局限', 'evidence': [{'refs': [1], 'quotes': {'1': 'Evidence sentence.'}}]},
            {'literature': '[2]', 'research_question': '问题', 'data': '数据', 'method': '方法', 'findings': '发现', 'limitation': '局限', 'evidence': [{'refs': [2], 'quotes': {'2': 'Evidence sentence.'}}]},
        ],
        'synthesis': [{'direction': '方向一'}, {'direction': '方向二'}],
        'route_comparison': [{'route': '路线一'}, {'route': '路线二'}],
        'gaps': [
            {'direction': '空白一', 'future_question': '问题一', 'evidence': [{'refs': [1], 'quotes': {'1': 'Evidence sentence.'}}]},
            {'direction': '空白二', 'future_question': '问题二', 'evidence': [{'refs': [2], 'quotes': {'2': 'Evidence sentence.'}}]},
        ],
        'future_directions': [{'direction': '方向一'}, {'direction': '方向二'}],
    }


def _papers():
    return [{'ref_no': ref} for ref in range(1, 6)]


def test_valid_c1_and_c2_blueprints_pass():
    assert validate_c_blueprint('C1', _c1(), _papers()) == []
    assert validate_c_blueprint('C2', _c2(), _papers()) == []


def test_c1_missing_paragraph_function_fails():
    components = _c1()
    components['paragraph_cards'] = components['paragraph_cards'][:4]
    failures = validate_c_blueprint('C1', components, _papers())
    assert any('段落卡' in failure for failure in failures)


def test_c2_missing_classification_dimension_fails():
    components = _c2()
    components['classification'] = components['classification'][:6]
    failures = validate_c_blueprint('C2', components, _papers())
    assert any('七维分类' in failure for failure in failures)


def test_c2_unknown_ref_fails():
    components = _c2()
    components['comparison'][0]['evidence'] = [{'refs': [99], 'quotes': {'99': 'Evidence sentence.'}}]
    failures = validate_c_blueprint('C2', components, _papers())
    assert any('ref 99' in failure for failure in failures)