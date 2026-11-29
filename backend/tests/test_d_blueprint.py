from app.d_blueprint import validate_d_blueprint


def _components():
    return {
        'progress': [
            {'direction': '交通事故严重程度致因', 'summary': '交通事故严重程度与速度相关。', 'refs': [1]},
            {'direction': '交通事故严重程度预测', 'summary': '交通事故严重程度预测模型。', 'refs': [2]},
            {'direction': '交通事故严重程度干预', 'summary': '交通事故严重程度干预评估。', 'refs': [3]},
        ],
        'method_comparison': [
            {'family': '统计模型', 'technique': '逻辑回归', 'data': '事故记录', 'strength': '可解释', 'limitation': '线性假设', 'refs': [1]},
            {'family': '机器学习', 'technique': '随机森林', 'data': '事故记录', 'strength': '非线性', 'limitation': '可解释性弱', 'refs': [2]},
            {'family': '深度学习', 'technique': '神经网络', 'data': '事故记录', 'strength': '表达力强', 'limitation': '数据需求高', 'refs': [3]},
        ],
        'reading_cards': [
            {'ref': 1, 'title': '交通事故严重程度研究一', 'reason': '代表研究', 'research_question': '问题一', 'data': '数据一', 'method': '方法一', 'findings': '结果一', 'limitations': '局限一', 'team_relevance': '启发一', 'reading_depth': '仅摘要'},
            {'ref': 2, 'title': '交通事故严重程度研究二', 'reason': '代表研究', 'research_question': '问题二', 'data': '数据二', 'method': '方法二', 'findings': '结果二', 'limitations': '局限二', 'team_relevance': '启发二', 'reading_depth': '仅摘要'},
            {'ref': 3, 'title': '交通事故严重程度研究三', 'reason': '代表研究', 'research_question': '问题三', 'data': '数据三', 'method': '方法三', 'findings': '结果三', 'limitations': '局限三', 'team_relevance': '启发三', 'reading_depth': '仅摘要'},
        ],
        'ranking': [
            {'rank': 1, 'topic': '交通事故严重程度致因识别', 'reason': '优先', 'risk': '数据'},
            {'rank': 2, 'topic': '交通事故严重程度预测', 'reason': '次选', 'risk': '外部验证'},
        ],
        'discussion_questions': ['如何统一数据口径？', '如何验证外部效度？', '如何解释模型？'],
    }


def _papers():
    return [{'ref_no': ref, 'title': f'Paper {ref}'} for ref in range(1, 6)]


def _profile():
    return {
        'direction': '道路交通事故严重程度',
        'topic_terms_zh': ['交通事故', '严重程度'],
        'exclude_terms_zh': ['蜜蜂', '食品'],
    }


def test_valid_d_blueprint_passes():
    failures = validate_d_blueprint(_components(), _papers(), _profile(), [1, 2, 3])
    assert failures == []


def test_reading_refs_outside_allowed_pool_fail():
    failures = validate_d_blueprint(_components(), _papers(), _profile(), [1, 2])
    assert any('精读 ref' in failure for failure in failures)


def test_topic_coverage_below_threshold_fails():
    components = _components()
    for row in components['progress']:
        row['direction'] = '蜜蜂群落研究'
        row['summary'] = '蜜蜂群落研究。'
    for card in components['reading_cards']:
        card['title'] = '蜜蜂群落研究'
    components['ranking'][0]['topic'] = '蜜蜂群落研究'

    failures = validate_d_blueprint(components, _papers(), _profile(), [1, 2, 3])
    assert any('主题词覆盖' in failure for failure in failures)


def test_missing_refs_fail():
    components = _components()
    components['progress'][0]['refs'] = []

    failures = validate_d_blueprint(components, _papers(), _profile(), [1, 2, 3])
    assert any('progress' in failure for failure in failures)