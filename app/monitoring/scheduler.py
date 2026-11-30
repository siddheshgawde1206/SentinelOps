
import asyncio
import json
import logging
import time

from core.safe_http import safe_get

from database.connection import SessionLocal
from models.incident import Incident

from services.monitored_app_service import get_all_monitored_apps
from services.app_health_service import save_health_check
from services.incident_service import create_incident
from services.evidence_service import save_incident_evidence
from services.rca_service import investigate_incident
from services.investigation_service import (
    save_investigation,
    get_incident_investigations
)
from services.recovery_service import verify_monitored_app_recovery

from app.monitoring.health_checker import check_application_health


logger = logging.getLogger("SentinelOps.Scheduler")

failure_counts = {}
recovery_success_counts = {}

alerted_apps = set()
active_incidents = {}

active_tasks = {}
next_check_times = {}

REQUIRED_RECOVERY_CHECKS = 3

ACTIVE_STATUSES = [
    "OPEN",
    "INVESTIGATING",
    "PENDING_APPROVAL",
    "REMEDIATING",
    "VERIFYING"
]


async def collect_application_logs(health_url, timeout_seconds):

    logs_url = health_url.rsplit("/", 1)[0] + "/api/logs"

    try:
        response = await safe_get(
            url=logs_url,
            timeout_seconds=timeout_seconds
        )

        if response.status_code >= 400:
            raise RuntimeError(
                f"Log endpoint returned HTTP {response.status_code}"
            )

        return {
            "logs_url": logs_url,
            "status_code": response.status_code,
            "logs": response.json()
        }

    except Exception as error:
        logger.warning(
            "Could not collect application logs from %s: %s",
            logs_url,
            error
        )

        return {
            "logs_url": logs_url,
            "error": str(error),
            "logs": None
        }


def find_active_app_incident(db, app_id):

    return (
        db.query(Incident)
        .filter(
            Incident.app_id == app_id,
            Incident.status.in_(ACTIVE_STATUSES)
        )
        .order_by(Incident.created_at.desc())
        .first()
    )


async def run_automatic_rca(db, incident, health_evidence, logs_result):

    incident_id = incident.incident_id

    try:

        existing_investigations = get_incident_investigations(
            db,
            incident_id
        )

        if existing_investigations:
            logger.info(
                "RCA already exists for incident %s. Skipping.",
                incident_id
            )
            return

        incident_details = f"""
Incident ID: {incident_id}
Incident Title: {incident.title}
Original Severity: {incident.severity}
Incident Description: {incident.description}
"""

        evidence_details = json.dumps(
            {
                "application_health": health_evidence,
                "application_logs": logs_result.get("logs"),
                "log_collection_error": (
                    logs_result.get("error")
                    if logs_result.get("logs") is None
                    else None
                )
            },
            indent=2,
            default=str
        )

        print("\n================================")
        print(" AUTOMATIC AI ROOT CAUSE ANALYSIS")
        print("================================")
        print("Incident ID:", incident_id)
        print("Sending evidence to Groq AI...")

        result = await asyncio.to_thread(
            investigate_incident,
            incident=incident_details,
            evidence=evidence_details,
            incident_id=incident_id
        )

        if result.get("status") != "success":

            logger.error(
                "Automatic RCA failed for %s: %s",
                incident_id,
                result.get("message")
            )

            print("Automatic RCA failed:", result.get("message"))
            return

        saved_investigation = save_investigation(
            db=db,
            incident_id=incident_id,
            investigation_data=result["data"]
        )

        if not saved_investigation:
            logger.error(
                "Could not save RCA for incident %s",
                incident_id
            )
            return

        print("\nAI INVESTIGATION COMPLETED!")
        print("Incident ID:", incident_id)
        print("Investigation ID:", saved_investigation.id)
        print(
            "Failure Category:",
            result["data"].get("failure_category")
        )
        print(
            "Probable Root Cause:",
            result["data"].get("probable_root_cause")
        )
        print(
            "Confidence:",
            result["data"].get("confidence")
        )
        print("Investigation saved in PostgreSQL.")

        logger.info(
            "Automatic RCA completed for incident %s",
            incident_id
        )

    except Exception:
        logger.exception(
            "Automatic RCA processing failed for incident %s",
            incident_id
        )


async def check_registered_app(app_config):

    app_id = app_config["id"]
    app_name = app_config["name"]

    db = SessionLocal()

    try:

        result = await check_application_health(
            app_config["health_url"],
            app_config["timeout_seconds"]
        )

        save_health_check(db, app_id, result)

        print("\n------------------------------")
        print(f"Application: {app_name}")
        print(f"App ID: {app_id}")
        print(f"Status: {result['status']}")
        print(f"HTTP Code: {result['http_status_code']}")
        print(f"Response Time: {result['response_time_ms']} ms")

        # ----------------------------------
        # APPLICATION IS UNHEALTHY
        # ----------------------------------

        if result["status"] == "unhealthy":

            failure_counts[app_id] = (
                failure_counts.get(app_id, 0) + 1
            )

            # A failed check resets recovery progress.
            recovery_success_counts[app_id] = 0

            print(f"Failure count: {failure_counts[app_id]}")

            if (
                failure_counts[app_id] >= app_config["failure_threshold"]
                and app_id not in alerted_apps
            ):

                incident = create_incident(
                    db=db,
                    title=f"{app_name} is unhealthy",
                    description=(
                        f"Application: {app_name}\n"
                        f"Health URL: {app_config['health_url']}\n"
                        f"HTTP Status: {result['http_status_code']}\n"
                        f"Response Time: {result['response_time_ms']} ms\n"
                        f"Error: {result['error']}\n"
                        f"Failure Count: {failure_counts[app_id]}"
                    ),
                    severity="HIGH",
                    fingerprint=f"MONITORED_APP:{app_id}:HEALTH_FAILURE",
                    app_id=app_id
                )

                incident_id = incident.incident_id

                active_incidents[app_id] = incident_id
                alerted_apps.add(app_id)

                print("\nALERT: Application is DOWN!")
                print("PostgreSQL Incident ID:", incident_id)

                health_evidence = {
                    "application": app_name,
                    "app_id": app_id,
                    "health_url": app_config["health_url"],
                    "status": result["status"],
                    "http_status_code": result["http_status_code"],
                    "response_time_ms": result["response_time_ms"],
                    "error": result["error"],
                    "checked_at": result["checked_at"],
                    "consecutive_failures": failure_counts[app_id]
                }

                save_incident_evidence(
                    db=db,
                    incident_id=incident_id,
                    evidence_type="APPLICATION_HEALTH",
                    evidence_data=json.dumps(health_evidence),
                    source="Automatic Application Monitor"
                )

                print("Health evidence saved.")

                logs_result = await collect_application_logs(
                    app_config["health_url"],
                    app_config["timeout_seconds"]
                )

                if logs_result["logs"] is not None:

                    save_incident_evidence(
                        db=db,
                        incident_id=incident_id,
                        evidence_type="APPLICATION_LOGS",
                        evidence_data=json.dumps(
                            logs_result["logs"],
                            default=str
                        ),
                        source="Application Log Collector"
                    )

                    print("Application logs saved.")

                else:

                    save_incident_evidence(
                        db=db,
                        incident_id=incident_id,
                        evidence_type="APPLICATION_LOG_COLLECTION_ERROR",
                        evidence_data=json.dumps(
                            logs_result,
                            default=str
                        ),
                        source="Application Log Collector"
                    )

                    print("Application log collection failed.")

                await run_automatic_rca(
                    db=db,
                    incident=incident,
                    health_evidence=health_evidence,
                    logs_result=logs_result
                )

            elif app_id in alerted_apps:

                print(
                    "Recovery verification reset: application failed again."
                )

        # ----------------------------------
        # APPLICATION IS HEALTHY
        # ----------------------------------

        else:

            failure_counts[app_id] = 0

            # Restore active incident tracking after backend restart.
            if app_id not in alerted_apps:

                existing_incident = find_active_app_incident(
                    db,
                    app_id
                )

                if existing_incident:

                    active_incidents[app_id] = (
                        existing_incident.incident_id
                    )

                    alerted_apps.add(app_id)
                    recovery_success_counts[app_id] = 0

                    print(
                        "Restored active incident:",
                        existing_incident.incident_id
                    )

            if app_id in alerted_apps:

                recovery_success_counts[app_id] = (
                    recovery_success_counts.get(app_id, 0) + 1
                )

                successful_checks = recovery_success_counts[app_id]

                print(
                    f"Recovery verification: "
                    f"{successful_checks}/{REQUIRED_RECOVERY_CHECKS}"
                )

                incident_id = active_incidents.get(app_id)

                if not incident_id:

                    incident = find_active_app_incident(db, app_id)

                    if incident:

                        incident_id = incident.incident_id
                        active_incidents[app_id] = incident_id

                if not incident_id:

                    logger.warning(
                        "No active incident found for recovered app %s",
                        app_name
                    )

                    alerted_apps.discard(app_id)
                    recovery_success_counts.pop(app_id, None)

                    return

                if successful_checks >= REQUIRED_RECOVERY_CHECKS:

                    recovery, message = verify_monitored_app_recovery(
                        db=db,
                        incident_id=incident_id,
                        successful_checks=successful_checks,
                        required_checks=REQUIRED_RECOVERY_CHECKS
                    )

                    if recovery:

                        print("\n================================")
                        print(" APPLICATION RECOVERY VERIFIED")
                        print("================================")
                        print("Application:", app_name)
                        print("Incident ID:", incident_id)
                        print("Recovery ID:", recovery.recovery_id)
                        print("Recovery Status:", recovery.status)
                        print(message)

                        logger.info(
                            "Incident %s automatically resolved",
                            incident_id
                        )

                        alerted_apps.discard(app_id)
                        active_incidents.pop(app_id, None)
                        recovery_success_counts.pop(app_id, None)

                    else:

                        logger.warning(
                            "Recovery verification pending: %s",
                            message
                        )

                        print(message)

                else:

                    print(
                        "Application is healthy, but incident remains open."
                    )

    except Exception:

        logger.exception(
            "Monitoring failed for application %s",
            app_name
        )

    finally:
        db.close()


async def monitoring_scheduler(stop_event):

    logger.info("Automatic application monitoring started")

    while not stop_event.is_set():

        db = SessionLocal()

        try:

            applications = get_all_monitored_apps(db)

            current_app_ids = set()

            for app in applications:

                if not app.enabled:
                    continue

                app_id = app.id
                current_app_ids.add(app_id)

                current_time = time.monotonic()

                if (
                    app_id not in active_tasks
                    and current_time >= next_check_times.get(app_id, 0)
                ):

                    app_config = {
                        "id": app.id,
                        "name": app.name,
                        "health_url": app.health_url,
                        "timeout_seconds": app.timeout_seconds,
                        "interval_seconds": app.interval_seconds,
                        "failure_threshold": app.failure_threshold
                    }

                    active_tasks[app_id] = asyncio.create_task(
                        check_registered_app(app_config)
                    )

                    next_check_times[app_id] = (
                        current_time + app.interval_seconds
                    )

            # Clean up deleted or disabled applications.
            for app_id in list(next_check_times):

                if app_id not in current_app_ids:

                    next_check_times.pop(app_id, None)
                    failure_counts.pop(app_id, None)
                    recovery_success_counts.pop(app_id, None)
                    alerted_apps.discard(app_id)
                    active_incidents.pop(app_id, None)

        except Exception:

            logger.exception("Monitoring scheduler error")

        finally:
            db.close()

        # Clean completed tasks.
        for app_id, task in list(active_tasks.items()):

            if task.done():
                active_tasks.pop(app_id, None)

        await asyncio.sleep(1)

    if active_tasks:

        await asyncio.gather(
            *active_tasks.values(),
            return_exceptions=True
        )

    logger.info("Automatic application monitoring stopped")
