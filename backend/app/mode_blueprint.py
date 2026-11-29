CHAIN_KEYS = ('研究需求', '已有进展', '现有不足', '关键科学问题', '项目切入点', '预期贡献')
A_FIELDS = (
    'title', 'core_question', 'data_availability', 'research_value',
    'feasibility', 'innovation_potential', 'implementation_difficulty', 'risk',
)
A_FIELD_LABELS = {
    'title': '标题',
    'core_question': '核心研究问题',
    'data_availability': '数据可得性',
    'research_value': '研究价值',
    'feasibility': '可行性',
    'innovation_potential': '创新潜力',
    'implementation_difficulty': '实施难度',
    'risk': '风险',
}


def _refs(item):
    refs = set()
    for evidence in item.get('evidence', []) or []:
        if not isinstance(evidence, dict):
            continue
        for value in evidence.get('refs', []) or []:
            try:
                refs.add(int(value))
            except (TypeError, ValueError):
                pass
        for key in (evidence.get('quotes') or {}).keys():
            try:
                refs.add(int(key))
            except (TypeError, ValueError):
                pass
    return refs


def _paper_refs(papers):
    return {
        int(paper.get('ref_no') or paper.get('ref') or 0)
        for paper in papers
        if int(paper.get('ref_no') or paper.get('ref') or 0) > 0
    }


def _check_refs(items, label, paper_refs, failures):
    for index, item in enumerate(items or [], 1):
        refs = _refs(item) if isinstance(item, dict) else set()
        if not refs:
            failures.append(f'{label} 第 {index} 项没有 refs')
        missing = refs - paper_refs
        if missing:
            failures.append(f'{label} 第 {index} 项 ref {",".join(map(str, sorted(missing)))} 不在论文池')


def _validate_b(components, papers):
    failures = []
    chain = components.get('chain') or {}
    missing = [key for key in CHAIN_KEYS if not str((chain.get(key) or {}).get('text') or '').strip()]
    if missing:
        failures.append('B 蓝图：六段链缺失：' + '、'.join(missing))
    _check_refs([chain[key] for key in CHAIN_KEYS if key in chain], 'B 六段链', _paper_refs(papers), failures)
    assets = components.get('assets', []) or []
    if len(assets) < 3:
        failures.append(f'B 蓝图：项目资产至少 3 项，实得 {len(assets)}')
    _check_refs(assets, 'B 项目资产', _paper_refs(papers), failures)
    mappings = components.get('mappings', []) or []
    if len(mappings) < 2:
        failures.append(f'B 蓝图：对解表至少 2 行，实得 {len(mappings)}')
    _check_refs(mappings, 'B 对解表', _paper_refs(papers), failures)
    innovations = components.get('innovations', []) or []
    if not innovations:
        failures.append('B 蓝图：缺少创新点')
    _check_refs(innovations, 'B 创新点', _paper_refs(papers), failures)
    return failures


def _validate_a(components, papers):
    failures = []
    gaps = components.get('gaps', []) or []
    if not 3 <= len(gaps) <= 5:
        failures.append(f'A 蓝图：研究空白应为 3–5 条，实得 {len(gaps)}')
    _check_refs(gaps, 'A 研究空白', _paper_refs(papers), failures)
    directions = components.get('directions', []) or []
    if not 3 <= len(directions) <= 5:
        failures.append(f'A 蓝图：方向卡应为 3–5 张，实得 {len(directions)}')
    ranks = []
    for index, card in enumerate(directions, 1):
        missing = [field for field in A_FIELDS if not str(card.get(field) or '').strip()]
        if missing:
            failures.append(
                f'A 蓝图：方向卡 {index} 缺字段：'
                + '、'.join(A_FIELD_LABELS.get(field, field) for field in missing)
            )
        try:
            ranks.append(int(card.get('rank')))
        except (TypeError, ValueError):
            failures.append(f'A 蓝图：方向卡 {index} 排序不是整数')
    if ranks and ranks != list(range(1, len(ranks) + 1)):
        failures.append('A 蓝图：方向卡排序必须从 1 连续编号')
    _check_refs(directions, 'A 方向卡', _paper_refs(papers), failures)
    return failures


def _validate_e(components, papers):
    failures = []
    if not str(components.get('markdown') or '').strip():
        failures.append('E 蓝图：markdown 内容不能为空')
    _check_refs([components], 'E 证据', _paper_refs(papers), failures)
    return failures


def validate_mode_blueprint(mode, components, papers):
    mode = str(mode).upper()
    if mode == 'B':
        return _validate_b(components, papers)
    if mode in {'A', 'A_DIALOGUE'}:
        if mode == 'A_DIALOGUE':
            groups = components.get('topic_groups', []) or []
            return [] if len(groups) == 7 else [f'A_DIALOGUE 蓝图：七类选题应为 7 类，实得 {len(groups)}']
        return _validate_a(components, papers)
    if mode == 'E':
        return _validate_e(components, papers)
    return []