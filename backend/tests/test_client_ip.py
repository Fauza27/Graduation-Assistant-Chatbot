from types import SimpleNamespace

from src.utils.client_ip import client_ip


def make_request(forwarded_for=None, host="169.254.1.1"):
    headers = {} if forwarded_for is None else {"x-forwarded-for": forwarded_for}
    return SimpleNamespace(headers=headers, client=SimpleNamespace(host=host))


def test_uses_last_forwarded_entry_added_by_cloud_run():
    assert client_ip(make_request("203.0.113.9")) == "203.0.113.9"
    assert client_ip(make_request("1.2.3.4, 203.0.113.9")) == "203.0.113.9"


def test_falls_back_to_connection_address_without_header():
    assert client_ip(make_request()) == "169.254.1.1"
    assert client_ip(make_request("  ")) == "169.254.1.1"
    assert client_ip(make_request(host=None)) == "unknown"
