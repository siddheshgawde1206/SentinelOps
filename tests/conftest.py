
import pytest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.connection import Base

from models.monitored_app import MonitoredApp
from models.app_health_check import AppHealthCheck
from models.incident import Incident
from models.incident_history import IncidentHistory
from models.monitoring_state import MonitoringState


@pytest.fixture
def db_session():

    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )

    test_tables = [
        MonitoredApp.__table__,
        AppHealthCheck.__table__,
        Incident.__table__,
        IncidentHistory.__table__,
        MonitoringState.__table__
    ]

    Base.metadata.create_all(
        bind=test_engine,
        tables=test_tables
    )

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine
    )

    db = TestingSessionLocal()

    try:
        yield db

    finally:
        db.close()

        Base.metadata.drop_all(
            bind=test_engine,
            tables=[
                MonitoringState.__table__,
                IncidentHistory.__table__,
                Incident.__table__,
                AppHealthCheck.__table__,
                MonitoredApp.__table__
            ]
        )

        test_engine.dispose()
