
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from models.monitoring_state import MonitoringState


def get_or_create_monitoring_state(
    db: Session,
    app_id: int
):
    try:
        state = (
            db.query(MonitoringState)
            .filter(MonitoringState.app_id == app_id)
            .first()
        )

        if state:
            return state

        state = MonitoringState(
            app_id=app_id,
            failure_count=0,
            recovery_success_count=0,
            alerted=False,
            active_incident_id=None
        )

        db.add(state)
        db.commit()
        db.refresh(state)

        return state

    except IntegrityError:
        db.rollback()

        # Another worker may have created this state
        # at the same time.
        state = (
            db.query(MonitoringState)
            .filter(MonitoringState.app_id == app_id)
            .first()
        )

        if state:
            return state

        raise

    except Exception:
        db.rollback()
        raise


def save_monitoring_state(
    db: Session,
    state: MonitoringState
):
    try:
        db.add(state)
        db.commit()
        db.refresh(state)

        return state

    except Exception:
        db.rollback()
        raise


def reset_monitoring_state(
    db: Session,
    app_id: int
):
    try:
        state = (
            db.query(MonitoringState)
            .filter(MonitoringState.app_id == app_id)
            .first()
        )

        if not state:
            return None

        state.failure_count = 0
        state.recovery_success_count = 0
        state.alerted = False
        state.active_incident_id = None

        db.commit()
        db.refresh(state)

        return state

    except Exception:
        db.rollback()
        raise
