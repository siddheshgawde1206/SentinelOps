
from models.incident import Incident
from models.incident_history import IncidentHistory

from services.incident_service import (
    create_incident,
    get_all_incidents,
    get_incident_by_id,
    update_incident_status,
)


def test_create_incident_and_history(db_session):

    incident = create_incident(
        db=db_session,
        title="Test incident",
        description="Testing incident creation",
        severity="high",
        fingerprint="test-fingerprint"
    )

    assert incident.incident_id.startswith("INC-")
    assert incident.severity == "HIGH"
    assert incident.status == "OPEN"

    history = (
        db_session.query(IncidentHistory)
        .filter_by(incident_id=incident.incident_id)
        .all()
    )

    assert len(history) == 1
    assert history[0].event_type == "INCIDENT_CREATED"


def test_duplicate_incident_detection(db_session):

    first = create_incident(
        db=db_session,
        title="High CPU",
        description="CPU usage is high",
        severity="high",
        fingerprint="duplicate-test"
    )

    second = create_incident(
        db=db_session,
        title="High CPU",
        description="CPU usage is high",
        severity="high",
        fingerprint="duplicate-test"
    )

    assert first.incident_id == second.incident_id
    assert db_session.query(Incident).count() == 1
    assert db_session.query(IncidentHistory).count() == 1


def test_get_incident_by_id(db_session):

    incident = create_incident(
        db=db_session,
        title="Database issue",
        description="Testing incident retrieval",
        severity="medium"
    )

    result = get_incident_by_id(
        db_session,
        incident.incident_id
    )

    assert result is not None
    assert result.incident_id == incident.incident_id


def test_get_all_incidents(db_session):

    create_incident(
        db=db_session,
        title="Incident One",
        description="First test",
        severity="high"
    )

    create_incident(
        db=db_session,
        title="Incident Two",
        description="Second test",
        severity="medium"
    )

    incidents = get_all_incidents(db_session)

    assert len(incidents) == 2


def test_update_incident_status(db_session):

    incident = create_incident(
        db=db_session,
        title="Recovery test",
        description="Testing status update",
        severity="high"
    )

    updated = update_incident_status(
        db=db_session,
        incident_id=incident.incident_id,
        new_status="resolved",
        performed_by="TEST"
    )

    assert updated.status == "RESOLVED"
    assert updated.resolved_at is not None

    history = (
        db_session.query(IncidentHistory)
        .filter_by(incident_id=incident.incident_id)
        .order_by(IncidentHistory.id)
        .all()
    )

    assert len(history) == 2
    assert history[1].previous_status == "OPEN"
    assert history[1].new_status == "RESOLVED"
    assert history[1].performed_by == "TEST"


def test_update_missing_incident(db_session):

    result = update_incident_status(
        db=db_session,
        incident_id="INC-NOT-FOUND",
        new_status="RESOLVED"
    )

    assert result is None
