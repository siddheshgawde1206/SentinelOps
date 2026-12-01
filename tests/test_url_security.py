
import socket

import pytest

from core.url_security import (
    UnsafeURL,
    resolve_and_validate_url,
    validate_url
)


def mock_dns(monkeypatch, address):
    def fake_getaddrinfo(
        hostname,
        port,
        type=socket.SOCK_STREAM
    ):
        return [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                "",
                (address, port)
            )
        ]

    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        fake_getaddrinfo
    )


def test_public_url_is_allowed(monkeypatch):

    mock_dns(monkeypatch, "8.8.8.8")

    result = resolve_and_validate_url(
        "https://example.com/health"
    )

    assert result["hostname"] == "example.com"
    assert result["addresses"] == ["8.8.8.8"]
    assert result["scheme"] == "https"


def test_private_ip_is_blocked(monkeypatch):

    mock_dns(monkeypatch, "192.168.1.10")

    with pytest.raises(UnsafeURL):
        validate_url("http://example.com/health")


def test_loopback_ip_is_blocked_without_allowlist():

    with pytest.raises(UnsafeURL):
        validate_url("http://127.0.0.1:8000/health")


def test_trusted_localhost_is_allowed(monkeypatch):

    mock_dns(monkeypatch, "127.0.0.1")

    result = resolve_and_validate_url(
        "http://localhost:8000/health",
        allowed_hosts=["localhost"]
    )

    assert result["hostname"] == "localhost"
    assert result["addresses"] == ["127.0.0.1"]


def test_credentials_in_url_are_rejected():

    with pytest.raises(UnsafeURL):
        validate_url(
            "http://username:password@example.com/health"
        )


def test_non_http_scheme_is_rejected():

    with pytest.raises(UnsafeURL):
        validate_url("file:///etc/passwd")


def test_url_fragment_is_rejected():

    with pytest.raises(UnsafeURL):
        validate_url("https://example.com/health#section")
