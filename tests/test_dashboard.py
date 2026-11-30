
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient

from database.connection import get_db
from app.api.dashboard import router as dashboard_router

from models.monitored_app import MonitoredApp
from models.app_health_check import AppHealthCheck
from models.incident import Incident

app = FastAPI()
app.include_router(dashboard_router)

def create_test_client(db_session):

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    return TestClient(app)

def test_dashboard_overview(db_session):

    client = create_test_client(db_session)

    monitored_app = MonitoredApp(
        name="Dashboard Test App",
        health_url="http://localhost:9000/health",
        environment="testing",
        enabled=True
    )

    db_session.add(monitored_app)
    db_session.commit()
    db_session.refresh(monitored_app)

    db_session.add(
        AppHealthCheck(
            app_id=monitored_app.id,
            status="healthy",
            http_status_code=200,
            response_time_ms=120.0
        )
    )

    db_session.add(
        Incident(
            incident_id="INC-TEST-001",
            app_id=monitored_app.id,
            title="Test active incident",
            description="Testing dashboard overview",
            severity="HIGH",
            status="OPEN"
        )
    )

    db_session.commit()

    response = client.get("/api/dashboard/overview")

    assert response.status_code == 200

    data = response.json()

    assert data["total_applications"] == 1
    assert data["healthy_applications"] == 1
    assert data["unhealthy_or_unknown_applications"] == 0
    assert data["active_incidents"] == 1
    assert data["total_incidents"] == 1

def test_dashboard_applications(db_session):

    client = create_test_client(db_session)

    monitored_app = MonitoredApp(
        name="Application Details Test",
        health_url="http://localhost:9001/health",
        environment="testing",
        enabled=True
    )

    db_session.add(monitored_app)
    db_session.commit()
    db_session.refresh(monitored_app)

    db_session.add(
        AppHealthCheck(
            app_id=monitored_app.id,
            status="healthy",
            http_status_code=200,
            response_time_ms=150.0
        )
    )

    db_session.commit()

    response = client.get("/api/dashboard/applications")

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 1

    application = data["applications"][0]

    assert application["name"] == "Application Details Test"
    assert application["health_status"] == "healthy"
    assert application["last_http_status_code"] == 200
    assert application["last_response_time_ms"] == 150.0

def test_dashboard_incidents(db_session):

    client = create_test_client(db_session)

    incident = Incident(
        incident_id="INC-TEST-002",
        title="Dashboard incident",
        description="Testing incident listing",
        severity="HIGH",
        status="OPEN"
    )

    db_session.add(incident)
    db_session.commit()

    response = client.get("/api/dashboard/incidents")

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 1

    result = data["incidents"][0]

    assert result["incident_id"] == "INC-TEST-002"
    assert result["title"] == "Dashboard incident"
    assert result["severity"] == "HIGH"
    assert result["status"] == "OPEN"

def test_dashboard_health_history(db_session):

    client = create_test_client(db_session)

    monitored_app = MonitoredApp(
        name="Health History Test",
        health_url="http://localhost:9002/health",
        environment="testing",
        enabled=True
    )

    db_session.add(monitored_app)
    db_session.commit()
    db_session.refresh(monitored_app)

    db_session.add(
        AppHealthCheck(
            app_id=monitored_app.id,
            status="healthy",
            http_status_code=200,
            response_time_ms=100.0
        )
    )

    db_session.add(
        AppHealthCheck(
            app_id=monitored_app.id,
            status="unhealthy",
            http_status_code=503,
            response_time_ms=200.0,
            error="Test failure"
        )
    )

    db_session.commit()

    response = client.get(
        f"/api/dashboard/health-history?app_id={monitored_app.id}"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 2
    assert len(data["history"]) == 2

    statuses = {
        item["status"] for item in data["history"]
    }

    assert statuses == {"healthy", "unhealthy"}

def test_dashboard_health_history_limit(db_session):

    client = create_test_client(db_session)

    response = client.get(
        "/api/dashboard/health-history?limit=0"
    )

    assert response.status_code == 200

    assert response.json()["total"] == 0

def teardown_function():

    app.dependency_overrides.clear()