from app.oa_urls import normalize_pdf_url, pdf_url_variants


def test_arxiv_http_is_upgraded_and_mirror_is_appended():
    url = 'http://arxiv.org/pdf/2608.27998v1'

    assert normalize_pdf_url(url) == 'https://arxiv.org/pdf/2608.27998v1'
    assert pdf_url_variants(url) == [
        'https://arxiv.org/pdf/2608.27998v1',
        'https://export.arxiv.org/pdf/2608.27998v1',
    ]


def test_non_arxiv_http_is_left_unchanged():
    url = 'http://example.org/paper.pdf'

    assert normalize_pdf_url(url) == url
    assert pdf_url_variants(url) == [url]
