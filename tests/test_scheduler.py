
from unittest.mock import AsyncMock, Mock

import pytest

from app.monitoring import scheduler
from models.monitored_app import MonitoredApp
from models.incident import Incident
from models.monitoring_state import MonitoringState


@pytest.fixture(autouse=True)
def reset_scheduler_state():
    scheduler.active_tasks.clear()
    scheduler.next_check_times.clear()
    scheduler.inactive_app_ids.clear()

    yield

    scheduler.active_tasks.clear()
    scheduler.next_check_times.clear()
    scheduler.inactive_app_ids.clear()


@pytest.fixture
def test_app(db_session):
    app = MonitoredApp(
        name="Test Application",
        health_url="http://localhost:9000/health",
        environment="testing",
        interval_seconds=10,
        failure_threshold=2,
        timeout_seconds=5.0,
        enabled=True
    )

    db_session.add(app)
    db_session.commit()
    db_session.refresh(app)

    return app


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
async def test_failure_below_threshold_does_not_create_incident(
    db_session,
    test_app,
    monkeypatch
):
    app_id = test_app.id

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
        "id": app_id,
        "name": test_app.name,
        "health_url": test_app.health_url,
        "timeout_seconds": test_app.timeout_seconds,
        "failure_threshold": 2
    }

    await scheduler.check_registered_app(app_config)

    state = (
        db_session.query(MonitoringState)
        .filter(MonitoringState.app_id == app_id)
        .first()
    )

    assert state is not None
    assert state.failure_count == 1
    assert state.recovery_success_count == 0
    assert state.alerted is False

    create_incident_mock.assert_not_called()


@pytest.mark.asyncio
async def test_failure_at_threshold_creates_incident(
    db_session,
    test_app,
    monkeypatch
):
    app_id = test_app.id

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

    incident = Incident(
        incident_id="INC-SCHEDULER-001",
        app_id=app_id,
        fingerprint="TEST-FINGERPRINT-001",
        title="Test Application is unhealthy",
        description="Test application failure",
        severity="HIGH",
        status="OPEN"
    )

    def create_and_save_incident(*args, **kwargs):
        db_session.add(incident)
        db_session.commit()
        return incident

    create_incident_mock = Mock(
        side_effect=create_and_save_incident
    )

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
        AsyncMock(return_value={
            "logs_url": "http://localhost:9000/api/logs",
            "logs": {"entries": ["Test application failure"]}
        })
    )

    rca_mock = AsyncMock()

    monkeypatch.setattr(
        scheduler,
        "run_automatic_rca",
        rca_mock
    )

    state = MonitoringState(
        app_id=app_id,
        failure_count=1,
        recovery_success_count=0,
        alerted=False
    )

    db_session.add(state)
    db_session.commit()

    app_config = {
        "id": app_id,
        "name": test_app.name,
        "health_url": test_app.health_url,
        "timeout_seconds": test_app.timeout_seconds,
        "failure_threshold": 2
    }

    await scheduler.check_registered_app(app_config)

    state = (
        db_session.query(MonitoringState)
        .filter(MonitoringState.app_id == app_id)
        .first()
    )

    assert state.failure_count == 2
    assert state.alerted is True
    assert state.active_incident_id == "INC-SCHEDULER-001"

    create_incident_mock.assert_called_once()
    rca_mock.assert_awaited_once()


@pytest.mark.asyncio
async def test_three_healthy_checks_verify_recovery(
    db_session,
    test_app,
    monkeypatch
):
    app_id = test_app.id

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

    incident = Incident(
        incident_id="INC-SCHEDULER-002",
        app_id=app_id,
        fingerprint="TEST-FINGERPRINT-002",
        title="Test Application is unhealthy",
        description="Test application failure",
        severity="HIGH",
        status="OPEN"
    )

    db_session.add(incident)

    state = MonitoringState(
        app_id=app_id,
        failure_count=0,
        recovery_success_count=2,
        alerted=True,
        active_incident_id="INC-SCHEDULER-002"
    )

    db_session.add(state)
    db_session.commit()

    recovery = Mock(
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

    app_config = {
        "id": app_id,
        "name": test_app.name,
        "health_url": test_app.health_url,
        "timeout_seconds": test_app.timeout_seconds,
        "failure_threshold": 2
    }

    await scheduler.check_registered_app(app_config)

    verify_mock.assert_called_once()

    state = (
        db_session.query(MonitoringState)
        .filter(MonitoringState.app_id == app_id)
        .first()
    )

    assert state.failure_count == 0
    assert state.recovery_success_count == 0
    assert state.alerted is False
    assert state.active_incident_id is None
