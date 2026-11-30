
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import aiohttp
import pytest

from app.monitoring.health_checker import check_application_health


@pytest.mark.asyncio
async def test_application_healthy():

    mock_response = SimpleNamespace(
        status_code=200
    )

    with patch(
        "app.monitoring.health_checker.safe_get",
        new_callable=AsyncMock
    ) as mock_safe_get:

        mock_safe_get.return_value = mock_response

        result = await check_application_health(
            "https://test.com/health"
        )

    assert result["status"] == "healthy"
    assert result["http_status_code"] == 200
    assert result["error"] is None


@pytest.mark.asyncio
async def test_application_unhealthy():

    mock_response = SimpleNamespace(
        status_code=503
    )

    with patch(
        "app.monitoring.health_checker.safe_get",
        new_callable=AsyncMock
    ) as mock_safe_get:

        mock_safe_get.return_value = mock_response

        result = await check_application_health(
            "https://test.com/health"
        )

    assert result["status"] == "unhealthy"
    assert result["http_status_code"] == 503
    assert result["error"] is None


@pytest.mark.asyncio
async def test_application_unreachable():

    with patch(
        "app.monitoring.health_checker.safe_get",
        new_callable=AsyncMock
    ) as mock_safe_get:

        mock_safe_get.side_effect = aiohttp.ClientConnectionError(
            "Connection refused"
        )

        result = await check_application_health(
            "https://test.com/health"
        )

    assert result["status"] == "unhealthy"
    assert result["http_status_code"] is None
    assert result["error"] is not None
