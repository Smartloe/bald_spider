import pytest

from bald_spider import Request, Response


@pytest.mark.parametrize(
    ("content_type", "encoding"),
    [
        ("text/plain; x-charset=latin1; charset=gbk", "gbk"),
        ('text/plain; note="a; charset=latin1"; charset=gbk', "gbk"),
        ('text/plain; Charset = "gbk"', "gbk"),
        ("text/plain; charset=GBK", "GBK"),
    ],
)
def test_response_fallback_reads_only_the_charset_parameter(content_type, encoding):
    request = Request("https://example.invalid/")
    response = Response(request.url, request=request, headers={"Content-Type": content_type}, body="中文".encode("gbk"))

    assert response.text == "中文"
    assert response.encoding == encoding
