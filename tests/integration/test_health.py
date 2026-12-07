"""Integration smoke tests for FastAPI app, healthcheck, CORS, and error envelopes."""

from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel

from app.core.config import Settings
from app.core.exceptions import RecallError
from app.main import create_app


async def test_healthcheck_returns_200_and_expected_payload() -> None:
    settings = Settings(environment="development", byok_mode="optional")
    app = create_app(settings=settings)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["app_name"] == "Recall Backend"
    assert data["version"] == "0.1.0"
    assert data["byok_mode"] == "optional"
    assert data["database_status"] == "not_configured"
    assert data["embedding_status"] == "not_loaded"


async def test_cors_headers_on_allowed_origin() -> None:
    settings = Settings(cors_origins=["http://localhost:8501"])
    app = create_app(settings=settings)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.options(
            "/api/v1/health",
            headers={
                "Origin": "http://localhost:8501",
                "Access-Control-Request-Method": "GET",
            },
        )

    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:8501"


async def test_domain_and_validation_error_envelopes() -> None:
    app = create_app(settings=Settings())

    class Payload(BaseModel):
        count: int

    @app.get("/api/v1/_test-domain-error")
    async def trigger_domain_error() -> None:
        raise RecallError(code="INVALID_API_KEY", message="Provided key was rejected.", status_code=401)

    @app.post("/api/v1/_test-validation-error")
    async def trigger_validation_error(payload: Payload) -> dict:
        return {"count": payload.count}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        domain_resp = await client.get("/api/v1/_test-domain-error")
        val_resp = await client.post("/api/v1/_test-validation-error", json={"count": "not-an-int"})

    assert domain_resp.status_code == 401
    assert domain_resp.json() == {
        "error": {
            "code": "INVALID_API_KEY",
            "message": "Provided key was rejected.",
            "details": None,
        }
    }

    assert val_resp.status_code == 422
    val_body = val_resp.json()
    assert val_body["error"]["code"] == "VALIDATION_ERROR"
    assert isinstance(val_body["error"]["details"], list)
