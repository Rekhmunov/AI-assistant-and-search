import pytest

from app.services.safe_http import UnsafeURL, assert_public_http_url


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/admin",
        "http://localhost/admin",
        "http://169.254.169.254/latest/meta-data",
        "http://10.0.0.5/",
        "http://192.168.1.10/",
        "http://[::1]/",
        "https://example.com:8443/page",
        "file:///etc/passwd",
        "https://user:pass@example.com/",
    ],
)
def test_rejects_non_public_urls(url: str):
    with pytest.raises(UnsafeURL):
        assert_public_http_url(url)


def test_allows_public_https_url():
    assert assert_public_http_url("https://example.com/article") == "https://example.com/article"
