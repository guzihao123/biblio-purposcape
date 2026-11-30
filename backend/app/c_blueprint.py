import re


C1_FUNCTIONS = ('背景重要性', '研究进展', '现有研究不足', '研究思路与方法', '研究贡献')
C2_DIMENSIONS = ('理论基础', '研究对象', '研究问题', '技术方法', '数据与实验', '研究结论', '研究局限')


def _refs(item):
    refs = set()
    for value in item.get('refs', []) or []:
        try:
            refs.add(int(value))
        except (TypeError, ValueError):
            pass
    for evidence in item.get('evidence', []) or []:
        if not isinstance(evidence, dict):
            continue
        for value in evidence.get('refs', []) or []:
            try:
                refs.add(int(value))
            except (TypeError, ValueError):
                pass
        quotes = evidence.get('quotes')
        if not isinstance(quotes, dict):
            continue
        for key in quotes.keys():
            try:
                refs.add(int(key))
            except (TypeError, ValueError):
                pass
    return refs


def _paper_refs(papers):
    refs = set()
    for paper in papers:
        try:
            refs.add(int(paper.get('ref_no') or paper.get('ref') or 0))
        except (TypeError, ValueError):
            pass
    refs.discard(0)
    return refs


def _validate_rows(rows, label, paper_refs, failures, minimum=1):
    if not isinstance(rows, list):
        failures.append(f'C 蓝图：{label} 必须是数组')
        return
    if len(rows) < minimum:
        failures.append(f'C 蓝图：{label} 至少 {minimum} 行，实得 {len(rows)}')
    for index, row in enumerate(rows, 1):
        refs = _refs(row) if isinstance(row, dict) else set()
        if not refs:
            failures.append(f'C 蓝图：{label} 第 {index} 行没有 refs')
        missing = refs - paper_refs
        if missing:
            failures.append(f'C 蓝图：{label} 第 {index} 行 ref {",".join(map(str, sorted(missing)))} 不在论文池')


def _validate_c1(components, papers):
    failures = []
    cards = components.get('paragraph_cards') or []
    if not isinstance(cards, list):
        cards = []
    if not 4 <= len(cards) <= 6:
        failures.append(f'C 蓝图：C1 段落卡应为 4–6 张，实得 {len(cards)}')
    functions = [str(card.get('function') or '').strip() for card in cards]
    missing = [name for name in C1_FUNCTIONS if name not in functions]
    if missing:
        failures.append('C 蓝图：C1 段落卡职能缺失：' + '、'.join(missing))
    _validate_rows(cards, 'C1 段落卡', _paper_refs(papers), failures, minimum=4)
    _validate_rows(components.get('gaps', []) or [], 'C1 Gap 表', _paper_refs(papers), failures, minimum=1)
    return failures


def _validate_c2(components, papers):
    failures = []
    scope = components.get('scope')
    scope = scope if isinstance(scope, dict) else {}
    if not str(scope.get('topic') or '').strip():
        failures.append('C 蓝图：C2 缺少研究主题')
    classification = components.get('classification')
    classification = classification if isinstance(classification, list) else []
    classification = [str(item).strip() for item in classification]
    missing = [name for name in C2_DIMENSIONS if name not in classification]
    if missing:
        failures.append('C 蓝图：C2 七维分类缺失：' + '、'.join(missing))
    paper_refs = _paper_refs(papers)
    _validate_rows(components.get('comparison', []) or [], 'C2 比较表', paper_refs, failures, minimum=2)
    _validate_rows(components.get('gaps', []) or [], 'C2 空白表', paper_refs, failures, minimum=2)
    if len(components.get('route_comparison', []) or []) < 2:
        failures.append('C 蓝图：C2 技术路线比较至少 2 项')
    if len(components.get('synthesis', []) or []) < 2:
        failures.append('C 蓝图：C2 综合分析至少 2 项')
    if len(components.get('future_directions', []) or []) < 2:
        failures.append('C 蓝图：C2 未来方向至少 2 项')
    return failures


def validate_c_blueprint(mode, components, papers):
    mode = str(mode).upper()
    if mode == 'C1':
        return _validate_c1(components, papers)
    if mode == 'C2':
        return _validate_c2(components, papers)
    return [f'C 蓝图：不支持的模式 {mode}']