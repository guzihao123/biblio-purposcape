from urllib.parse import urlsplit, urlunsplit


_ARXIV_HOSTS = {'arxiv.org', 'www.arxiv.org'}


def _valid(url):
    if not isinstance(url, str):
        return ''
    url = url.strip()
    if url.startswith(('http://', 'https://')):
        return url
    return ''


def normalize_pdf_url(url):
    url = _valid(url)
    if not url:
        return ''
    parts = urlsplit(url)
    host = (parts.hostname or '').lower()
    if host in _ARXIV_HOSTS and parts.scheme == 'http':
        return urlunsplit(('https', parts.netloc, parts.path, parts.query, parts.fragment))
    if host == 'doi.org' and parts.scheme == 'http':
        return urlunsplit(('https', parts.netloc, parts.path, parts.query, parts.fragment))
    return url


def pdf_url_variants(url):
    url = normalize_pdf_url(url)
    if not url:
        return []
    variants = [url]
    parts = urlsplit(url)
    host = (parts.hostname or '').lower()
    if host in _ARXIV_HOSTS:
        export = urlunsplit(
            (parts.scheme, 'export.arxiv.org', parts.path, parts.query, parts.fragment)
        )
        if export not in variants:
            variants.append(export)
    return variants