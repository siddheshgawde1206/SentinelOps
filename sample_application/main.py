
from fastapi import FastAPI, HTTPException
from datetime import datetime
from pathlib import Path
from collections import deque
from logging.handlers import RotatingFileHandler
import logging
import time


# ----------------------------------
# APPLICATION LOGGING
# ----------------------------------

LOG_FILE = Path(__file__).resolve().parent / "sample_application.log"

logger = logging.getLogger("SampleApplication")
logger.setLevel(logging.INFO)

if not logger.handlers:
    file_handler = RotatingFileHandler(
        LOG_FILE,
        maxBytes=1024 * 1024,
        backupCount=3,
        encoding="utf-8"
    )

    formatter = logging.Formatter(
        "%(asctime)s - %(levelname)s - %(message)s"
    )

    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)


app = FastAPI(title="SentinelOps Sample Application")


app_status = {
    "healthy": True,
    "failure_type": None,
    "high_latency": False,
    "database_failure": False
}


@app.get("/")
def home():
    logger.info("Home endpoint accessed")

    return {
        "message": "Sample Application is running!"
    }


@app.get("/health")
def health():

    if not app_status["healthy"]:
        logger.error("Health check failed: Application unhealthy")

        raise HTTPException(
            status_code=503,
            detail="Application is unhealthy"
        )

    if app_status["database_failure"]:
        logger.error("Health check failed: Database connection failure")

        raise HTTPException(
            status_code=503,
            detail="Simulated database connection failure"
        )

    if app_status["high_latency"]:
        logger.warning("High latency simulation active")
        time.sleep(5)

    logger.info("Health check successful")

    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat()
    }


@app.get("/api/status")
def get_status():
    return {
        "application": "Sample Application",
        "status": "healthy" if app_status["healthy"] else "unhealthy",
        "failure_type": app_status["failure_type"]
    }


@app.get("/api/data")
def get_data():
    logger.info("Data endpoint accessed")

    return {
        "message": "Sample application data",
        "data": [10, 20, 30, 40, 50]
    }


# ----------------------------------
# APPLICATION LOGS API
# ----------------------------------

@app.get("/api/logs")
def get_application_logs():

    try:
        if not LOG_FILE.exists():
            return {
                "total_logs": 0,
                "logs": []
            }

        with open(LOG_FILE, "r", encoding="utf-8") as file:
            logs = deque(file, maxlen=50)

        return {
            "total_logs": len(logs),
            "logs": list(logs)
        }

    except Exception:
        logger.exception("Unable to retrieve application logs")

        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve application logs"
        )


# ----------------------------------
# FAILURE SIMULATION
# ----------------------------------

@app.get("/api/failure-simulation")
def get_failure_options():
    return {
        "available_failures": [
            "HTTP_500",
            "HTTP_503",
            "HIGH_LATENCY",
            "DATABASE_FAILURE",
            "APPLICATION_UNAVAILABLE"
        ],
        "current_failure": app_status["failure_type"]
    }


@app.post("/api/failure-simulation")
def simulate_failure(failure_type: str):

    failure_type = failure_type.upper()

    if failure_type == "HTTP_500":
        app_status["healthy"] = False
        app_status["failure_type"] = "HTTP_500"

        logger.error("Failure simulation activated: HTTP 500")

        raise HTTPException(
            status_code=500,
            detail="Simulated HTTP 500 error"
        )

    elif failure_type == "HTTP_503":
        app_status["healthy"] = False
        app_status["failure_type"] = "HTTP_503"

        logger.error("Failure simulation activated: HTTP 503")

        raise HTTPException(
            status_code=503,
            detail="Simulated HTTP 503 error"
        )

    elif failure_type == "HIGH_LATENCY":
        app_status["healthy"] = True
        app_status["high_latency"] = True
        app_status["failure_type"] = "HIGH_LATENCY"

        logger.warning("Failure simulation activated: HIGH LATENCY")

    elif failure_type == "DATABASE_FAILURE":
        app_status["healthy"] = True
        app_status["database_failure"] = True
        app_status["failure_type"] = "DATABASE_FAILURE"

        logger.error("Failure simulation activated: DATABASE FAILURE")

    elif failure_type == "APPLICATION_UNAVAILABLE":
        app_status["healthy"] = False
        app_status["failure_type"] = "APPLICATION_UNAVAILABLE"

        logger.error("Failure simulation activated: APPLICATION UNAVAILABLE")

    else:
        raise HTTPException(
            status_code=400,
            detail="Invalid failure type"
        )

    return {
        "message": "Failure simulation activated",
        "failure_type": failure_type
    }


# ----------------------------------
# APPLICATION RECOVERY
# ----------------------------------

@app.post("/api/recovery")
def recover_application():

    app_status["healthy"] = True
    app_status["failure_type"] = None
    app_status["high_latency"] = False
    app_status["database_failure"] = False

    logger.info("Application recovery initiated successfully")

    return {
        "message": "Application recovered successfully",
        "status": "healthy"
    }
