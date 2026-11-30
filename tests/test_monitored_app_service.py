
from models.monitored_app import MonitoredApp

from schemas.monitored_app import (
    MonitoredAppCreate,
    MonitoredAppUpdate
)

from services.monitored_app_service import (
    create_monitored_app,
    get_all_monitored_apps,
    get_monitored_app_by_id,
    update_monitored_app,
    delete_monitored_app
)

def test_create_monitored_app(db_session):

    app_data = MonitoredAppCreate(
        name="Test Application",
        health_url="http://localhost:9000/health"
    )

    result = create_monitored_app(
        db_session,
        app_data
    )

    assert result.id is not None
    assert result.name == "Test Application"
    assert result.health_url == "http://localhost:9000/health"
    assert result.environment == "development"
    assert result.enabled is True

def test_get_all_monitored_apps(db_session):

    first_app = MonitoredAppCreate(
        name="Application One",
        health_url="http://localhost:9001/health"
    )

    second_app = MonitoredAppCreate(
        name="Application Two",
        health_url="http://localhost:9002/health"
    )

    create_monitored_app(db_session, first_app)
    create_monitored_app(db_session, second_app)

    results = get_all_monitored_apps(db_session)

    assert len(results) == 2
    assert results[0].name == "Application One"
    assert results[1].name == "Application Two"

def test_get_monitored_app_by_id(db_session):

    app_data = MonitoredAppCreate(
        name="Lookup Application",
        health_url="http://localhost:9003/health"
    )

    created = create_monitored_app(
        db_session,
        app_data
    )

    result = get_monitored_app_by_id(
        db_session,
        created.id
    )

    assert result is not None
    assert result.id == created.id
    assert result.name == "Lookup Application"

def test_update_monitored_app(db_session):

    app_data = MonitoredAppCreate(
        name="Old Application Name",
        health_url="http://localhost:9004/health"
    )

    created = create_monitored_app(
        db_session,
        app_data
    )

    update_data = MonitoredAppUpdate(
        name="Updated Application Name",
        interval_seconds=15
    )

    updated = update_monitored_app(
        db_session,
        created.id,
        update_data
    )

    assert updated is not None
    assert updated.name == "Updated Application Name"
    assert updated.interval_seconds == 15
    assert updated.health_url == "http://localhost:9004/health"

def test_delete_monitored_app(db_session):

    app_data = MonitoredAppCreate(
        name="Application To Delete",
        health_url="http://localhost:9005/health"
    )

    created = create_monitored_app(
        db_session,
        app_data
    )

    deleted = delete_monitored_app(
        db_session,
        created.id
    )

    assert deleted is not None
    assert deleted.id == created.id

    result = get_monitored_app_by_id(
        db_session,
        created.id
    )

    assert result is None

def test_update_missing_monitored_app(db_session):

    update_data = MonitoredAppUpdate(
        name="Updated Name"
    )

    result = update_monitored_app(
        db_session,
        9999,
        update_data
    )

    assert result is None

def test_delete_missing_monitored_app(db_session):

    result = delete_monitored_app(
        db_session,
        9999
    )

    assert result is None