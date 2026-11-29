from pathlib import Path

from pptx import Presentation

from app.topic_terms import topic_variants


MIN_TOPIC_COVERAGE = 0.2


def _value(item, key, default=None):
    if isinstance(item, dict):
        return item.get(key, default)
    return getattr(item, key, default)


def _slide_text(slide):
    parts = []
    for shape in slide.shapes:
        if getattr(shape, 'has_text_frame', False):
            text = shape.text_frame.text.strip()
            if text:
                parts.append(text)
    return '\n'.join(parts)


def _terms(profile, key, fallback=()):
    values = _value(profile, key, fallback) or ()
    return [str(value).strip() for value in values if str(value).strip()]


def _is_reference_slide(text):
    head = text.strip().splitlines()[0].strip().casefold() if text.strip() else ''
    return head.startswith(('参考文献', 'references'))


def check_d_ppt_topic(pptx_path, profile, papers, reading_cards, manifest):
    path = Path(pptx_path)
    presentation = Presentation(str(path))
    slides = list(presentation.slides)
    if not slides:
        return ['D主题一致性：PPT 没有可检查页面']

    topic_terms = _terms(profile, 'topic_terms_zh')
    if not topic_terms:
        direction = str(_value(profile, 'direction', '') or '').strip()
        topic_terms = [direction] if direction else []

    exclude_terms = (
        _terms(profile, 'exclude_terms_zh')
        + _terms(profile, 'exclude_terms')
    )

    failures = []
    texts = [_slide_text(slide) for slide in slides]
    if topic_terms:
        variants = topic_variants(profile, topic_terms)
        content_texts = [text for text in texts if not _is_reference_slide(text)]
        covered = sum(
            1 for text in content_texts
            if any(term.casefold() in text.casefold() for term in variants)
        )
        coverage = covered / max(1, len(content_texts))
        cover_hit = any(term.casefold() in texts[0].casefold() for term in topic_terms)
        if not cover_hit:
            failures.append('D主题一致性：封面未出现主题词')
        if coverage < MIN_TOPIC_COVERAGE:
            failures.append(
                f'D主题一致性：正文主题词覆盖 {coverage:.0%}（{covered}/{len(content_texts)}，不含参考文献），'
                f'低于 {MIN_TOPIC_COVERAGE:.0%}'
            )

    for term in exclude_terms:
        hits = [index + 1 for index, text in enumerate(texts) if term.casefold() in text.casefold()]
        if hits:
            failures.append(
                f'D主题一致性：标题或正文出现排除词“{term}”（第 {",".join(map(str, hits))} 页）'
            )

    paper_refs = {
        int(_value(paper, 'ref_no', _value(paper, 'ref', 0)) or 0)
        for paper in papers
    }
    paper_refs.discard(0)
    reading_refs = {
        int(_value(card, 'ref', 0) or 0) for card in reading_cards
    }
    reading_refs.discard(0)
    if not reading_refs <= paper_refs:
        failures.append(
            'D主题一致性：精读论文 ref 不在当前论文池：'
            + ','.join(map(str, sorted(reading_refs - paper_refs)))
        )

    for asset in manifest.get('figure_acquisition', []) or []:
        if int(asset.get('figure_count') or 0) <= 0:
            continue
        ref = int(asset.get('ref_no') or 0)
        if ref not in paper_refs:
            failures.append(f'D主题一致性：图资产 ref {ref} 不在当前论文池')
    return failures