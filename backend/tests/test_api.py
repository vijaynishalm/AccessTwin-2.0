import json

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def client():
    with TestClient(create_app(Settings(log_level="INFO"))) as test_client:
        yield test_client


@pytest.mark.parametrize(("path", "expected"), [
    ("/health", {"status": "ok"}),
    ("/api/v1/status", {"service": "AccessTwin", "api_version": "v1", "status": "ok"}),
])
def test_endpoint(client, path, expected):
    response = client.get(path)
    assert response.status_code == 200
    assert response.json() == expected
    assert client.post(path).status_code == 405


def test_no_readiness_claim(client):
    assert client.get("/ready").status_code == 404


def test_log_omits_request_data(capsys):
    marker = "synthetic-private-value"
    # Bind StreamHandler to the test-call stderr stream after fixture setup.
    with TestClient(create_app(Settings(log_level="INFO"))) as client:
        response = client.get("/health", params={"q": marker}, headers={"X-Test": marker})
    assert response.status_code == 200
    output = capsys.readouterr().err
    assert output.strip(), 'Expected a response log on stderr'
    assert marker not in output
    event = json.loads(output)
    assert set(event) == {"timestamp", "level", "event", "status_code"}
    assert event['level'] == 'INFO'
    assert event["event"] == "http_response"
    assert event["status_code"] == 200


def test_process_configuration(monkeypatch):
    monkeypatch.setenv("ACCESSTWIN_LOG_LEVEL", "WARNING")
    assert Settings().log_level == "WARNING"
