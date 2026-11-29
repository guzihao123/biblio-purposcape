from dataclasses import dataclass, field

from app.topic_terms import topic_variants


MIN_TOPIC_COVERAGE = 0.6
GENERIC_TITLES = {'研究现状', '方法分析', '趋势展望', '总结'}


@dataclass
class DBlueprint:
    topic_terms: tuple = ()
    exclude_terms: tuple = ()
    units: list = field(default_factory=list)
    failures: list = field(default_factory=list)
    warnings: list = field(default_factory=list)

    def as_dict(self):
        return {
            'topic_terms': list(self.topic_terms),
            'exclude_terms': list(self.exclude_terms),
            'units': list(self.units),
            'failures': list(self.failures),
            'warnings': list(self.warnings),
        }


def _value(item, key, default=None):
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


def _terms(profile, key):
    values = _value(profile, key, ()) or ()
    return [str(value).strip() for value in values if str(value).strip()]


def _texts(components):
    units = []
    for row in components.get('progress', []) or []:
        units.append(('progress', ' '.join(str(row.get(k) or '') for k in ('direction', 'summary'))))
    for row in components.get('method_comparison', []) or []:
        units.append(('method_comparison', ' '.join(str(row.get(k) or '') for k in ('family', 'technique', 'data'))))
    for card in components.get('reading_cards', []) or []:
        units.append(('reading_card', ' '.join(str(card.get(k) or '') for k in ('title', 'reason', 'method'))))
    for row in components.get('ranking', []) or []:
        units.append(('ranking', ' '.join(str(row.get(k) or '') for k in ('topic', 'reason'))))
    return units


def build_d_blueprint(components, papers, profile, allowed_reading_refs=()):
    paper_refs = {
        int(_value(paper, 'ref_no', _value(paper, 'ref', 0)) or 0)
        for paper in papers
    }
    paper_refs.discard(0)
    allowed = {int(ref) for ref in allowed_reading_refs if int(ref) > 0}
    topic_terms = _terms(profile, 'topic_terms_zh')
    if not topic_terms:
        direction = str(_value(profile, 'direction', '') or '').strip()
        topic_terms = [direction] if direction else []
    exclude_terms = _terms(profile, 'exclude_terms_zh')

    blueprint = DBlueprint(tuple(topic_terms), tuple(exclude_terms))
    failures = blueprint.failures

    reading_cards = components.get('reading_cards', []) or []
    reading_refs = [int(card.get('ref') or 0) for card in reading_cards]
    if not 3 <= len(reading_cards) <= 5:
        failures.append(f'D 蓝图：精读页应为 3–5 张，实得 {len(reading_cards)}')
    for ref in reading_refs:
        if ref not in paper_refs:
            failures.append(f'D 蓝图：精读 ref {ref} 不在当前论文池')
        if allowed and ref not in allowed:
            failures.append(f'D 蓝图：精读 ref {ref} 不在预检图文池')

    for index, row in enumerate(components.get('progress', []) or [], 1):
        refs = [int(ref) for ref in row.get('refs', []) or []]
        if not refs:
            failures.append(f'D 蓝图：progress 第 {index} 行没有 refs')
        for ref in refs:
            if ref not in paper_refs:
                failures.append(f'D 蓝图：progress 第 {index} 行 ref {ref} 不在论文池')

    for index, row in enumerate(components.get('method_comparison', []) or [], 1):
        refs = [int(ref) for ref in row.get('refs', []) or []]
        if not refs:
            failures.append(f'D 蓝图：method_comparison 第 {index} 行没有 refs')
        for ref in refs:
            if ref not in paper_refs:
                failures.append(f'D 蓝图：method_comparison 第 {index} 行 ref {ref} 不在论文池')

    for row in components.get('ranking', []) or []:
        topic = str(row.get('topic') or '').strip()
        if not topic:
            failures.append('D 蓝图：选题排序缺少 topic')
        if topic in GENERIC_TITLES:
            failures.append(f'D 蓝图：选题标题过泛“{topic}”')

    if not (components.get('discussion_questions') or []):
        failures.append('D 蓝图：缺少组会讨论问题')

    if topic_terms:
        units = _texts(components)
        variants = topic_variants(profile, topic_terms)
        covered = sum(
            1 for _kind, text in units
            if any(term.casefold() in text.casefold() for term in variants)
        )
        coverage = covered / max(1, len(units))
        if coverage < MIN_TOPIC_COVERAGE:
            blueprint.warnings.append(
                f'D 蓝图：主题词覆盖 {coverage:.0%}（{covered}/{len(units)}），低于 {MIN_TOPIC_COVERAGE:.0%}'
            )
        for kind, text in units:
            for term in exclude_terms:
                if term.casefold() in text.casefold():
                    blueprint.warnings.append(f'D 蓝图：{kind} 出现排除词“{term}”')
    return blueprint


def validate_d_blueprint(components, papers, profile, allowed_reading_refs=()):
    blueprint = build_d_blueprint(
        components, papers, profile, allowed_reading_refs
    )
    return blueprint.failures + blueprint.warnings