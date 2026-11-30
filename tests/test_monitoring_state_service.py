
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.connection import Base
from models.monitored_app import MonitoredApp
from models.monitoring_state import MonitoringState
from services.monitoring_state_service import (
    get_or_create_monitoring_state,
    save_monitoring_state,
)


def test_monitoring_state_persists_after_session_restart():

    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool
    )

    Base.metadata.create_all(
        bind=test_engine,
        tables=[
            MonitoredApp.__table__,
            MonitoringState.__table__
        ]
    )

    TestingSessionLocal = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=test_engine
    )

    try:
        # Create a monitored application.
        first_session = TestingSessionLocal()

        app = MonitoredApp(
            name="Persistence Test Application",
            health_url="http://localhost:9000/health",
            environment="testing",
            interval_seconds=10,
            failure_threshold=3,
            timeout_seconds=5.0,
            enabled=True
        )

        first_session.add(app)
        first_session.commit()
        first_session.refresh(app)

        app_id = app.id

        # Create and update monitoring state.
        state = get_or_create_monitoring_state(
            db=first_session,
            app_id=app_id
        )

        state.failure_count = 2
        state.recovery_success_count = 1
        state.alerted = True

        save_monitoring_state(
            db=first_session,
            state=state
        )

        first_session.close()

        # Simulate a new database session after restart.
        second_session = TestingSessionLocal()

        restored_state = get_or_create_monitoring_state(
            db=second_session,
            app_id=app_id
        )

        assert restored_state.failure_count == 2
        assert restored_state.recovery_success_count == 1
        assert restored_state.alerted is True

        second_session.close()

    finally:
        Base.metadata.drop_all(
            bind=test_engine,
            tables=[
                MonitoringState.__table__,
                MonitoredApp.__table__
            ]
        )

        test_engine.dispose()
