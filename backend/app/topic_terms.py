TOPIC_ALIASES = {
    '大语言模型': ('大模型', '语言模型', 'LLM', 'large language model'),
    '科研文献': ('文献', '论文', '学术文献', 'research literature', 'scientific literature'),
    '文献分析': ('文献综述', '文献筛选', '文献调研', '文献挖掘', 'literature analysis', 'literature review'),
}

_STOP_FRAGMENTS = {
    '研究', '分析', '方法', '进展', '影响', '评估', '识别', '应用',
    '基于', '问题', '现状', '趋势', '文献', '论文', '模型', '系统',
}


def _term_fragments(term):
    text = str(term or '').strip()
    if not text or not any('\u4e00' <= char <= '\u9fff' for char in text):
        return ()
    chars = [char for char in text if char.strip()]
    fragments = []
    for size in (2, 3):
        for index in range(len(chars) - size + 1):
            fragment = ''.join(chars[index:index + size])
            if fragment not in _STOP_FRAGMENTS:
                fragments.append(fragment)
    return tuple(fragments)


def topic_variants(profile, topic_terms):
    variants = set(topic_terms)
    for term in topic_terms:
        variants.update(TOPIC_ALIASES.get(term, ()))
        variants.update(_term_fragments(term))
    values = getattr(profile, 'match_terms', None)
    if values is None and isinstance(profile, dict):
        values = profile.get('match_terms')
    for term in values or ():
        term = str(term).strip()
        if term:
            variants.add(term)
    synonyms = getattr(profile, 'topic_synonyms_zh', None)
    if synonyms is None and isinstance(profile, dict):
        synonyms = profile.get('topic_synonyms_zh')
    for term in synonyms or ():
        term = str(term).strip()
        if term:
            variants.add(term)
    return [term for term in variants if term]