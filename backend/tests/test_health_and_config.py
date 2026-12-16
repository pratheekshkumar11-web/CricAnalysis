"""Tests for central configuration, health endpoints, error handling, and overview API."""

import pytest

from app.core.config import get_settings


def test_settings_derives_sync_url() -> None:
    settings = get_settings()
    assert settings.effective_sync_database_url.startswith("postgresql+")
    assert "http://localhost:3000" in settings.cors_origin_list


@pytest.mark.asyncio
async def test_root_health_endpoint(async_client) -> None:
    response = await async_client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] in ("healthy", "degraded")
    assert "database" in data
    assert "lakehouse" in data
    assert data["lakehouse"]["ready"] is True
    assert response.headers.get("X-Content-Type-Options") == "nosniff"
    assert response.headers.get("X-Frame-Options") == "DENY"
    assert response.headers.get("X-Request-ID") is not None


@pytest.mark.asyncio
async def test_system_health_and_modules_endpoints(async_client) -> None:
    health_res = await async_client.get("/api/v1/system/health")
    assert health_res.status_code == 200

    modules_res = await async_client.get("/api/v1/system/modules")
    assert modules_res.status_code == 200
    modules = modules_res.json()
    routes = {item["route"] for item in modules}
    assert {
        "/",
        "/players",
        "/intelligence",
        "/compare",
        "/auction",
        "/data-management",
        "/security",
        "/settings",
    }.issubset(routes)


@pytest.mark.asyncio
async def test_overview_endpoint_returns_valid_contract(async_client) -> None:
    res = await async_client.get("/api/v1/system/overview")
    assert res.status_code == 200
    body = res.json()
    assert "database_connected" in body
    assert "counts" in body
    assert isinstance(body["modules"], list)


@pytest.mark.asyncio
async def test_unknown_route_returns_structured_error(async_client) -> None:
    res = await async_client.get("/api/v1/nonexistent-endpoint")
    assert res.status_code == 404
    body = res.json()
    assert body["error"]["code"] == "HTTP_404"
    assert body["error"]["request_id"] is not None
