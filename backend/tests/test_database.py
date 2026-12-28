from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, text
from sqlalchemy.pool import QueuePool

from app.core.config import DatabaseSettings
from app.core.database import Database, get_session
from app.main import create_app


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setenv("ACCESSTWIN_DB_PASSWORD", "synthetic@:/%?#")
    return DatabaseSettings()


def test_url_and_redaction(configured):
    url = configured.url()
    assert url.password == "synthetic@:/%?#"
    assert url.drivername == "postgresql+psycopg"
    assert (url.database, url.username) == ("accesstwin", "accesstwin_app")
    assert "synthetic" not in repr(configured) + str(url) + configured.model_dump_json()


@pytest.mark.parametrize("field,value", [
    ("NAME", "keycloak"), ("USER", "postgres"), ("PORT", "65536"), ("PASSWORD", "")
])
def test_invalid_settings(configured, monkeypatch, field, value):
    monkeypatch.setenv("ACCESSTWIN_DB_" + field, value)
    with pytest.raises(ValidationError):
        DatabaseSettings()


def test_probe_and_shutdown(configured, monkeypatch, capsys, caplog):
    engine = MagicMock()
    monkeypatch.setattr("app.main.build_engine", lambda settings: engine)
    with TestClient(create_app()) as client:
        response = client.get("/ready")
        assert response.status_code == 200
        assert response.json() == {"status": "ready"}
        connection = engine.connect.return_value.__enter__.return_value
        assert str(connection.execute.call_args.args[0]) == "SELECT 1"
        engine.connect.return_value.__exit__.assert_called_once()
        engine.connect.side_effect = RuntimeError("private diagnostic synthetic@:/%?#")
        response = client.get("/ready")
        assert response.status_code == 503
        assert response.json() == {"status": "unavailable"}
        assert client.get("/health").status_code == 200
        assert engine.connect.call_count == 2
    engine.dispose.assert_called_once()
    output = capsys.readouterr().err + caplog.text + response.text
    assert "private diagnostic" not in output and "synthetic" not in output


def test_readiness_deadline(configured, monkeypatch):
    from threading import Event

    gate = Event()
    engine = MagicMock()
    engine.connect.side_effect = lambda: (gate.wait(2), MagicMock())[1]
    monkeypatch.setattr("app.main.build_engine", lambda settings: engine)
    monkeypatch.setattr("app.api.health.READY_TIMEOUT", 0.05)
    with TestClient(create_app()) as client:
        try:
            assert client.get("/ready").status_code == 503
        finally:
            gate.set()


def test_transaction_lifecycle():
    engine = create_engine("sqlite://", poolclass=QueuePool)
    state = SimpleNamespace(database=Database(engine))
    request = SimpleNamespace(app=SimpleNamespace(state=state))
    transaction = contextmanager(get_session)
    try:
        with transaction(request) as session:
            session.execute(text("CREATE TABLE sample (id INTEGER)"))
            session.execute(text("INSERT INTO sample VALUES (1)"))
        assert engine.pool.checkedout() == 0
        with pytest.raises(ValueError):
            with transaction(request) as session:
                session.execute(text("INSERT INTO sample VALUES (2)"))
                raise ValueError
        assert engine.pool.checkedout() == 0
        with transaction(request) as session:
            assert session.execute(text("SELECT id FROM sample")).scalars().all() == [1]
    finally:
        engine.dispose()
