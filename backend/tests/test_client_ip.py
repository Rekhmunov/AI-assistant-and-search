from starlette.requests import Request

from app.core.auth_limits import client_ip


def _request(peer: str, headers: dict[str, str]) -> Request:
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": [(key.lower().encode(), value.encode()) for key, value in headers.items()],
        "client": (peer, 1234),
    }
    return Request(scope)


def test_direct_client_ignores_spoofed_forwarded_header():
    request = _request("8.8.8.8", {"X-Forwarded-For": "1.1.1.1", "X-Real-IP": "1.1.1.1"})
    assert client_ip(request) == "8.8.8.8"


def test_proxy_uses_public_real_ip():
    request = _request(
        "172.18.0.1",
        {"X-Real-IP": "8.8.4.4", "X-Forwarded-For": "1.1.1.1, 8.8.4.4, 172.18.0.1"},
    )
    assert client_ip(request) == "8.8.4.4"


def test_proxy_ignores_spoofed_first_forwarded_hop():
    request = _request(
        "172.18.0.1",
        {"X-Real-IP": "172.18.0.1", "X-Forwarded-For": "1.1.1.1, 8.8.4.4, 172.18.0.1"},
    )
    assert client_ip(request) == "8.8.4.4"
