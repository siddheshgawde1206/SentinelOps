
import socket

import pytest

from core.safe_http import PinnedResolver, safe_get
from core.url_security import UnsafeURL


@pytest.mark.asyncio
async def test_resolver_uses_validated_ip():

    resolver = PinnedResolver(
        hostname="example.com",
        addresses=["8.8.8.8"]
    )

    result = await resolver.resolve(
        "example.com",
        port=80,
        family=socket.AF_UNSPEC
    )

    assert len(result) == 1
    assert result[0]["host"] == "8.8.8.8"
    assert result[0]["port"] == 80

    await resolver.close()


@pytest.mark.asyncio
async def test_resolver_rejects_unexpected_hostname():

    resolver = PinnedResolver(
        hostname="example.com",
        addresses=["8.8.8.8"]
    )

    with pytest.raises(OSError):
        await resolver.resolve(
            "internal.example.com",
            port=80
        )

    await resolver.close()


@pytest.mark.asyncio
async def test_safe_get_rejects_unsafe_scheme():

    with pytest.raises(UnsafeURL):
        await safe_get(
            "file:///etc/passwd"
        )


@pytest.mark.asyncio
async def test_redirect_destination_is_revalidated(monkeypatch):

    import core.safe_http as safe_http

    validation_calls = []

    def fake_validate(url, allowed_hosts=None):

        validation_calls.append(url)

        if len(validation_calls) == 1:
            return {
                "url": url,
                "hostname": "example.com",
                "scheme": "http",
                "port": 80,
                "addresses": ["8.8.8.8"]
            }

        raise UnsafeURL(
            "URL resolves to a private or restricted IP address"
        )

    class FakeResponse:

        status = 302

        headers = {
            "Location": "http://127.0.0.1:8000/admin"
        }

        async def __aenter__(self):
            return self

        async def __aexit__(
            self,
            exc_type,
            exc_value,
            traceback
        ):
            return False

    class FakeSession:

        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(
            self,
            exc_type,
            exc_value,
            traceback
        ):
            return False

        def get(self, *args, **kwargs):
            return FakeResponse()

    monkeypatch.setattr(
        safe_http,
        "resolve_and_validate_url",
        fake_validate
    )

    monkeypatch.setattr(
        safe_http.aiohttp,
        "ClientSession",
        FakeSession
    )

    with pytest.raises(UnsafeURL):
        await safe_get(
            "http://example.com/health"
        )

    assert len(validation_calls) == 2

    assert validation_calls[1] == (
        "http://127.0.0.1:8000/admin"
    )
