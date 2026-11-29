TOPIC_ALIASES = {
    '大语言模型': ('大模型', '语言模型', 'LLM', 'large language model'),
    '科研文献': ('文献', '论文', '学术文献', 'research literature', 'scientific literature'),
    '文献分析': ('文献综述', '文献筛选', '文献调研', '文献挖掘', 'literature analysis', 'literature review'),
}


def topic_variants(profile, topic_terms):
    variants = set(topic_terms)
    for term in topic_terms:
        variants.update(TOPIC_ALIASES.get(term, ()))
    values = getattr(profile, 'match_terms', None)
    if values is None and isinstance(profile, dict):
        values = profile.get('match_terms')
    for term in values or ():
        term = str(term).strip()
        if term:
            variants.add(term)
    return [term for term in variants if term]