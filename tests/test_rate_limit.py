"""The rate limiter counts per client, not per reverse proxy."""

import pytest
from starlette.requests import Request

from hop_core.config import get_settings
from hop_core.core.rate_limit import (
    DEFAULT_TRUSTED_PROXIES,
    client_ip,
    parse_trusted_proxies,
    resolve_client_ip,
)

TRUSTED = parse_trusted_proxies(DEFAULT_TRUSTED_PROXIES)


class TestResolveClientIp:
    def test_direct_client_is_its_own_key(self):
        assert resolve_client_ip("203.0.113.7", [], TRUSTED) == "203.0.113.7"

    def test_untrusted_peer_cannot_forge_the_header(self):
        """Someone reaching the app directly can't pick their own key."""
        assert resolve_client_ip("203.0.113.7", ["198.51.100.1"], TRUSTED) == "203.0.113.7"

    def test_behind_a_proxy_the_client_is_used(self):
        assert resolve_client_ip("10.0.0.2", ["203.0.113.7"], TRUSTED) == "203.0.113.7"

    def test_header_is_read_from_the_right(self):
        """The client wrote the leftmost entry; the proxy appended the real one."""
        assert resolve_client_ip("10.0.0.2", ["1.2.3.4, 203.0.113.7"], TRUSTED) == "203.0.113.7"

    def test_trusted_hops_are_skipped(self):
        assert resolve_client_ip(
            "10.0.0.2", ["1.2.3.4, 203.0.113.7, 172.16.5.5, 192.168.1.1"], TRUSTED,
        ) == "203.0.113.7"

    def test_repeated_headers_are_joined_in_order(self):
        assert resolve_client_ip("10.0.0.2", ["1.2.3.4", "203.0.113.7"], TRUSTED) == "203.0.113.7"

    def test_trusted_peer_without_a_header_is_the_key(self):
        """Docker port forwarding with no proxy: the peer is all there is."""
        assert resolve_client_ip("172.17.0.1", [], TRUSTED) == "172.17.0.1"

    def test_garbage_stops_the_walk(self):
        assert resolve_client_ip("10.0.0.2", ["203.0.113.7, not-an-ip"], TRUSTED) == "10.0.0.2"

    def test_ports_and_ipv6(self):
        assert resolve_client_ip("::1", ["[2001:db8::1]:443"], TRUSTED) == "2001:db8::1"
        assert resolve_client_ip("10.0.0.2", ["203.0.113.7:51234"], TRUSTED) == "203.0.113.7"
        assert resolve_client_ip("10.0.0.2", ["2001:db8::2"], TRUSTED) == "2001:db8::2"

    def test_nothing_trusted_means_the_peer(self):
        assert resolve_client_ip("10.0.0.2", ["203.0.113.7"], parse_trusted_proxies("")) == "10.0.0.2"

    def test_a_specific_proxy(self):
        trusted = parse_trusted_proxies("10.0.0.2")
        assert resolve_client_ip("10.0.0.2", ["203.0.113.7"], trusted) == "203.0.113.7"
        assert resolve_client_ip("10.0.0.3", ["203.0.113.7"], trusted) == "10.0.0.3"

    def test_invalid_entries_are_skipped(self):
        assert parse_trusted_proxies("10.0.0.0/8, nonsense, ") == parse_trusted_proxies("10.0.0.0/8")


def _request(peer, *forwarded):
    headers = [(b"x-forwarded-for", value.encode()) for value in forwarded]
    return Request({"type": "http", "client": (peer, 1234), "headers": headers})


def test_client_ip_uses_the_setting(monkeypatch):
    monkeypatch.setattr(get_settings(), "trusted_proxies", "10.0.0.0/8")
    assert client_ip(_request("10.1.1.1", "203.0.113.7")) == "203.0.113.7"
    monkeypatch.setattr(get_settings(), "trusted_proxies", "")
    assert client_ip(_request("10.1.1.1", "203.0.113.7")) == "10.1.1.1"


class TestLoginLimitIsPerClient:
    """One client exhausting its login budget leaves others unaffected."""

    @pytest.fixture
    def via_proxy(self, app):
        from starlette.testclient import TestClient

        # Every request arrives from the same proxy address, as in production.
        return TestClient(app, client=("10.0.0.2", 50000))

    def _login(self, client, ip):
        return client.post("/api/v1/auth/login", json={"email": "nobody@example.com", "password": "x"},
                           headers={"X-Forwarded-For": ip})

    def test_buckets_are_separate(self, via_proxy):
        statuses = {self._login(via_proxy, "203.0.113.7").status_code for _ in range(31)}
        assert 429 in statuses
        assert self._login(via_proxy, "198.51.100.9").status_code != 429

    def test_a_forged_left_entry_does_not_escape_the_bucket(self, via_proxy):
        for _ in range(31):
            self._login(via_proxy, "203.0.113.7")
        assert self._login(via_proxy, "1.1.1.1, 203.0.113.7").status_code == 429
