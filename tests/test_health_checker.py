
import pytest
import httpx

from unittest.mock import AsyncMock, patch

from app.monitoring.health_checker import check_application_health


@pytest.mark.asyncio
async def test_application_healthy():

    mock_response = httpx.Response(
        200,
        request=httpx.Request("GET", "http://test.com/health")
    )

    with patch(
        "app.monitoring.health_checker.httpx.AsyncClient"
    ) as mock_client:

        mock_client.return_value.__aenter__ = AsyncMock()
        mock_client.return_value.__aexit__ = AsyncMock(return_value=False)

        mock_client.return_value.__aenter__.return_value.get = AsyncMock(
            return_value=mock_response
        )

        result = await check_application_health(
            "http://test.com/health"
        )

    assert result["status"] == "healthy"
    assert result["http_status_code"] == 200
    assert result["error"] is None


@pytest.mark.asyncio
async def test_application_unhealthy():

    mock_response = httpx.Response(
        503,
        request=httpx.Request("GET", "http://test.com/health")
    )

    with patch(
        "app.monitoring.health_checker.httpx.AsyncClient"
    ) as mock_client:

        mock_client.return_value.__aenter__ = AsyncMock()
        mock_client.return_value.__aexit__ = AsyncMock(return_value=False)

        mock_client.return_value.__aenter__.return_value.get = AsyncMock(
            return_value=mock_response
        )

        result = await check_application_health(
            "http://test.com/health"
        )

    assert result["status"] == "unhealthy"
    assert result["http_status_code"] == 503


@pytest.mark.asyncio
async def test_application_unreachable():

    with patch(
        "app.monitoring.health_checker.httpx.AsyncClient"
    ) as mock_client:

        mock_client.return_value.__aenter__ = AsyncMock()
        mock_client.return_value.__aexit__ = AsyncMock(return_value=False)

        mock_client.return_value.__aenter__.return_value.get = AsyncMock(
            side_effect=httpx.ConnectError("Connection failed")
        )

        result = await check_application_health(
            "http://test.com/health"
        )

    assert result["status"] == "unhealthy"
    assert result["http_status_code"] is None
    assert result["error"] is not None
