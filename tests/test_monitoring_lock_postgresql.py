
import os

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from services.monitoring_lock_service import (
    try_acquire_monitoring_lock,
    release_monitoring_lock
)


@pytest.mark.postgresql
def test_two_workers_cannot_acquire_same_monitoring_lock():

    database_url = os.getenv("TEST_DATABASE_URL")

    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not configured")

    engine = create_engine(
        database_url,
        pool_size=2,
        max_overflow=0
    )

    app_id = 2147483000

    worker_one = Session(engine)
    worker_two = Session(engine)

    try:

        # Worker 1 acquires the application lock.
        first_result = try_acquire_monitoring_lock(
            db=worker_one,
            app_id=app_id
        )

        assert first_result is True

        # Worker 2 must not acquire the same lock.
        second_result = try_acquire_monitoring_lock(
            db=worker_two,
            app_id=app_id
        )

        assert second_result is False

        # Worker 1 releases its lock.
        release_monitoring_lock(
            db=worker_one,
            app_id=app_id
        )

        # Worker 2 should now acquire the lock.
        third_result = try_acquire_monitoring_lock(
            db=worker_two,
            app_id=app_id
        )

        assert third_result is True

    finally:

        # Clean up both sessions safely.
        try:
            release_monitoring_lock(worker_one, app_id)
        except Exception:
            worker_one.invalidate()

        try:
            release_monitoring_lock(worker_two, app_id)
        except Exception:
            worker_two.invalidate()

        worker_one.close()
        worker_two.close()
        engine.dispose()
