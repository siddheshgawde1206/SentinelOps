
from sqlalchemy import text
from sqlalchemy.orm import Session


LOCK_NAMESPACE = 1179799888


def try_acquire_monitoring_lock(
    db: Session,
    app_id: int
) -> bool:
    """
    Try to acquire a PostgreSQL session-level lock
    for one monitored application.

    Returns False if another worker already owns it.
    """

    if db.get_bind().dialect.name != "postgresql":
        return True

    result = db.execute(
        text(
            """
            SELECT pg_try_advisory_lock(
                :namespace,
                :app_id
            )
            """
        ),
        {
            "namespace": LOCK_NAMESPACE,
            "app_id": app_id
        }
    )

    return bool(result.scalar())


def release_monitoring_lock(
    db: Session,
    app_id: int
):
    """
    Release the PostgreSQL session-level monitoring lock.
    """

    if db.get_bind().dialect.name != "postgresql":
        return

    db.execute(
        text(
            """
            SELECT pg_advisory_unlock(
                :namespace,
                :app_id
            )
            """
        ),
        {
            "namespace": LOCK_NAMESPACE,
            "app_id": app_id
        }
    )
