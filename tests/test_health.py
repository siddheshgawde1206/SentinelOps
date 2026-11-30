
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.health import router as health_router


# Create an isolated test application
app = FastAPI()
app.include_router(health_router)

client = TestClient(app)


def test_health_check():
    response = client.get("/health")

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "Healthy"
    assert data["service"] == "SentinelOps API"
    assert data["message"] == "Health check successful"
