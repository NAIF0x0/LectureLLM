"""
Integration tests for the FastAPI layer.
Uses an in-memory SQLite database — does NOT require Ollama or whisper.cpp.
"""

from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from lecture_llm.api.app import create_app
from lecture_llm.infrastructure.persistence.database import Base, _get_engine


@pytest.fixture(scope="session", autouse=True)
def configure_test_settings(tmp_path_factory):
    """Override data_dir to a temp directory for tests."""
    import os
    tmp = tmp_path_factory.mktemp("test_data")
    os.environ["LECTURE_LLM__PATHS__DATA_DIR"] = str(tmp)
    os.environ["LECTURE_LLM__PATHS__DB_PATH"] = str(tmp / "test.db")
    # Clear the settings cache so tests get fresh settings
    from lecture_llm.config import get_settings
    get_settings.cache_clear()


@pytest_asyncio.fixture
async def client():
    app = create_app()
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as c:
        yield c


@pytest.mark.asyncio
async def test_health(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"


@pytest.mark.asyncio
async def test_create_and_get_lecture(client):
    # Create
    resp = await client.post(
        "/api/v1/lectures/",
        json={"title": "Test Lecture", "subject": "Testing"},
    )
    assert resp.status_code == 201
    lecture = resp.json()
    assert lecture["title"] == "Test Lecture"
    assert lecture["status"] == "idle"

    lecture_id = lecture["id"]

    # Get
    resp2 = await client.get(f"/api/v1/lectures/{lecture_id}")
    assert resp2.status_code == 200
    assert resp2.json()["id"] == lecture_id


@pytest.mark.asyncio
async def test_list_lectures(client):
    for i in range(3):
        await client.post("/api/v1/lectures/", json={"title": f"Lecture {i}"})

    resp = await client.get("/api/v1/lectures/")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] >= 3


@pytest.mark.asyncio
async def test_404_on_missing_lecture(client):
    from uuid import uuid4
    resp = await client.get(f"/api/v1/lectures/{uuid4()}")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_start_stop_recording(client):
    resp = await client.post("/api/v1/lectures/", json={"title": "Live Lecture"})
    lecture_id = resp.json()["id"]

    # Start
    start = await client.post(f"/api/v1/lectures/{lecture_id}/start")
    assert start.status_code == 200
    assert start.json()["status"] == "recording"

    # Stop
    stop = await client.post(f"/api/v1/lectures/{lecture_id}/stop")
    assert stop.status_code == 200
    assert stop.json()["status"] == "processing"
