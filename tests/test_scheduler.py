
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.monitoring import scheduler

@pytest.fixture(autouse=True)
def reset_scheduler_state():

    scheduler.failure_counts.clear()
    scheduler.recovery_success_counts.clear()
    scheduler.alerted_apps.clear()
    scheduler.active_incidents.clear()
    scheduler.active_tasks.clear()
    scheduler.next_check_times.clear()

    yield

    scheduler.failure_counts.clear()
    scheduler.recovery_success_counts.clear()
    scheduler.alerted_apps.clear()
    scheduler.active_incidents.clear()
    scheduler.active_tasks.clear()
    scheduler.next_check_times.clear()

def unhealthy_result():

    return {
        "url": "http://localhost:9000/health",
        "status": "unhealthy",
        "http_status_code": 503,
        "response_time_ms": 150.0,
        "error": "Service unavailable",
        "checked_at": "2026-11-30T19:00:00"
    }

def healthy_result():

    return {
        "url": "http://localhost:9000/health",
        "status": "healthy",
        "http_status_code": 200,
        "response_time_ms": 100.0,
        "error": None,
        "checked_at": "2026-11-30T19:01:00"
    }

@pytest.mark.asyncio
async def test_failure_below_threshold_does_not_create_incident(db_session, monkeypatch):

    monkeypatch.setattr(
        scheduler,
        "SessionLocal",
        lambda: db_session
    )

    monkeypatch.setattr(
        scheduler,
        "check_application_health",
        AsyncMock(return_value=unhealthy_result())
    )

    monkeypatch.setattr(
        scheduler,
        "save_health_check",
        Mock()
    )

    create_incident_mock = Mock()

    monkeypatch.setattr(
        scheduler,
        "create_incident",
        create_incident_mock
    )

    app_config = {
        "id": 101,
        "name": "Test Application",
        "health_url": "http://localhost:9000/health",
        "timeout_seconds": 5.0,
        "failure_threshold": 2
    }

    await scheduler.check_registered_app(app_config)

    assert scheduler.failure_counts[101] == 1
    assert 101 not in scheduler.alerted_apps
    create_incident_mock.assert_not_called()

@pytest.mark.asyncio
async def test_failure_at_threshold_creates_incident(
    db_session,
    monkeypatch
):

    monkeypatch.setattr(
        scheduler,
        "SessionLocal",
        lambda: db_session
    )

    monkeypatch.setattr(
        scheduler,
        "check_application_health",
        AsyncMock(return_value=unhealthy_result())
    )

    monkeypatch.setattr(
        scheduler,
        "save_health_check",
        Mock()
    )

    incident = SimpleNamespace(
        incident_id="INC-SCHEDULER-001"
    )

    create_incident_mock = Mock(return_value=incident)

    monkeypatch.setattr(
        scheduler,
        "create_incident",
        create_incident_mock
    )

    monkeypatch.setattr(
        scheduler,
        "save_incident_evidence",
        Mock()
    )

    monkeypatch.setattr(
        scheduler,
        "collect_application_logs",
        AsyncMock(
            return_value={
                "logs_url": "http://localhost:9000/api/logs",
                "logs": {"entries": ["Test application failure"]}
            }
        )
    )

    rca_mock = AsyncMock()

    monkeypatch.setattr(
        scheduler,
        "run_automatic_rca",
        rca_mock
    )

    scheduler.failure_counts[101] = 1

    app_config = {
        "id": 101,
        "name": "Test Application",
        "health_url": "http://localhost:9000/health",
        "timeout_seconds": 5.0,
        "failure_threshold": 2
    }

    await scheduler.check_registered_app(app_config)

    assert scheduler.failure_counts[101] == 2
    assert 101 in scheduler.alerted_apps
    assert scheduler.active_incidents[101] == "INC-SCHEDULER-001"

    create_incident_mock.assert_called_once()
    rca_mock.assert_awaited_once()

@pytest.mark.asyncio
async def test_three_healthy_checks_verify_recovery(
    db_session,
    monkeypatch
):

    monkeypatch.setattr(
        scheduler,
        "SessionLocal",
        lambda: db_session
    )

    monkeypatch.setattr(
        scheduler,
        "check_application_health",
        AsyncMock(return_value=healthy_result())
    )

    monkeypatch.setattr(
        scheduler,
        "save_health_check",
        Mock()
    )

    recovery = SimpleNamespace(
        recovery_id="RCV-SCHEDULER-001",
        status="VERIFIED"
    )

    verify_mock = Mock(
        return_value=(recovery, "Recovery verified")
    )

    monkeypatch.setattr(
        scheduler,
        "verify_monitored_app_recovery",
        verify_mock
    )

    scheduler.alerted_apps.add(101)
    scheduler.active_incidents[101] = "INC-SCHEDULER-001"
    scheduler.recovery_success_counts[101] = 2

    app_config = {
        "id": 101,
        "name": "Test Application",
        "health_url": "http://localhost:9000/health",
        "timeout_seconds": 5.0,
        "failure_threshold": 2
    }

    await scheduler.check_registered_app(app_config)

    verify_mock.assert_called_once()

    assert 101 not in scheduler.alerted_apps
    assert 101 not in scheduler.active_incidents
    assert 101 not in scheduler.recovery_success_counts