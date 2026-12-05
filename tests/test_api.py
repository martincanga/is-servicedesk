"""Real HTTP + PostgreSQL tests, isolated in a temporary database schema."""
import os
import re
import threading
import uuid
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import jwt
import pytest
import requests
import yaml
from flask_jwt_extended import create_access_token
from jsonschema import Draft4Validator, FormatChecker, RefResolver
from prometheus_client.parser import text_string_to_metric_families
from sqlalchemy import create_engine, text
from werkzeug.serving import make_server

from app.backend import create_app
from app.backend.db.models import Comment, db

SPEC = yaml.safe_load(Path("docs/openapi.yaml").read_text())
ERROR_CODES = {400: "bad_request", 401: "unauthorized", 404: "not_found", 500: "internal_error"}
INCIDENT = {"title": "Title", "description": "Description", "priority": "low"}


def nullable(schema):
    """Rewrite OpenAPI 3.0 `nullable: true` as a JSON Schema null type, in place."""
    if isinstance(schema, dict):
        if schema.pop("nullable", False):
            schema["type"] = [schema["type"], "null"]
        for value in schema.values():
            nullable(value)
    elif isinstance(schema, list):
        for value in schema:
            nullable(value)


nullable(SPEC)


def assert_matches_spec(method, path, status, data):
    route = re.sub(r"/\d+", "/{id}", path.split("?")[0])
    response = SPEC["paths"][route][method.lower()]["responses"][str(status)]
    schema = response["content"]["application/json"]["schema"]
    validator = Draft4Validator(
        schema, resolver=RefResolver.from_schema(SPEC), format_checker=FormatChecker()
    )
    validator.validate(data)


@pytest.fixture()
def live():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to a real PostgreSQL database")

    schema = "test_" + uuid.uuid4().hex
    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))

    app = create_app({
        "SQLALCHEMY_DATABASE_URI": url,
        "JWT_SECRET_KEY": "test-only-secret-key-at-least-32-characters",
        "SQLALCHEMY_ENGINE_OPTIONS": {"connect_args": {"options": f"-csearch_path={schema}"}},
    })
    runner = app.test_cli_runner()
    assert runner.invoke(args=["init-db"]).exit_code == 0
    result = runner.invoke(
        args=["create-user", "--name", "Ana", "--email", "ana@example.com"],
        input="s3cret\ns3cret\n",
    )
    assert result.exit_code == 0, result.output

    server = make_server("127.0.0.1", 0, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"

    def call(method, path, status=200, token=None, **kwargs):
        """Send a request, assert its status, and check the body against the spec."""
        headers = kwargs.pop("headers", {})
        if token:
            headers["Authorization"] = f"Bearer {token}"
        response = requests.request(method, base + path, headers=headers, timeout=10, **kwargs)
        assert response.status_code == status, (path, response.status_code, response.text)
        assert response.headers["Cache-Control"] == "no-store"

        if status == 204:
            assert response.content == b""
            return None
        data = response.json()
        if status >= 400:
            assert set(data) == {"error", "message"}
            assert data["error"] == ERROR_CODES[status]
        else:
            assert_matches_spec(method, path, status, data)
        return data

    try:
        yield app, call
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
        with app.app_context():
            db.session.remove()
            db.engine.dispose()
        with engine.begin() as conn:
            conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        engine.dispose()


def login(call):
    credentials = {"email": "ana@example.com", "password": "s3cret"}
    return call("POST", "/api/auth/login", json=credentials)


def test_end_to_end(live):
    _, call = live

    # Tokens
    tokens = login(call)
    access = tokens["access_token"]
    for name, lifetime in [("access_token", 3600), ("refresh_token", 2_592_000)]:
        claims = jwt.decode(tokens[name], options={"verify_signature": False})
        assert claims["sub"] == "1"
        assert claims["exp"] - claims["iat"] == lifetime
    fresh = call("POST", "/api/auth/refresh", token=tokens["refresh_token"])["access_token"]
    assert call("GET", "/api/incidents", token=fresh)["items"] == []

    # Create and read
    data = {"title": "Database down", "description": "Investigate", "priority": "high"}
    incidents = [call("POST", "/api/incidents", 201, access, json=data) for _ in range(12)]
    incident = incidents[0]
    assert incident["status"] == "open"
    path = f"/api/incidents/{incident['id']}"
    assert call("GET", path, token=access) == incident

    # Pagination
    page = call("GET", "/api/incidents", token=access)
    assert (page["page"], page["per_page"], page["total"], page["pages"]) == (1, 10, 12, 2)
    newest_first = [i["id"] for i in reversed(incidents)]
    assert [i["id"] for i in page["items"]] == newest_first[:10]
    assert len(call("GET", "/api/incidents?page=2", token=access)["items"]) == 2
    assert len(call("GET", "/api/incidents?per_page=50", token=access)["items"]) == 12
    huge_page = call("GET", "/api/incidents?page=999999999999999999999", token=access)
    assert huge_page["items"] == []

    # Update, including an unchanged PUT that must still refresh updated_at
    closed = {**data, "status": "closed"}
    updated = call("PUT", path, token=access, json=closed)
    assert updated["created_at"] == incident["created_at"]
    assert updated["updated_at"] > incident["updated_at"]
    again = call("PUT", path, token=access, json=closed)
    assert again["updated_at"] > updated["updated_at"]

    # Comments
    comments = [
        call("POST", path + "/comments", 201, access, json={"comment": message})
        for message in ["First", "Second"]
    ]
    assert all(comment["user_id"] == 1 for comment in comments)
    assert all(comment["user_name"] == "Ana" for comment in comments)
    assert call("GET", path + "/comments", token=access) == comments

    # Delete
    call("DELETE", path, 204, access)
    call("GET", path, 404, access)
    call("GET", path + "/comments", 404, access)
    call("POST", path + "/comments", 404, access, json={"comment": "missing"})
    call("PUT", path, 404, access, json={**data, "status": "open"})
    call("DELETE", path, 404, access)


def test_validation_and_auth(live):
    app, call = live
    tokens = login(call)
    access = tokens["access_token"]

    # Missing, malformed, wrong-type, expired and tampered tokens
    routes = [
        ("POST", "/api/auth/refresh"),
        ("GET", "/api/incidents"),
        ("POST", "/api/incidents"),
        ("GET", "/api/incidents/1"),
        ("PUT", "/api/incidents/1"),
        ("DELETE", "/api/incidents/1"),
        ("GET", "/api/incidents/1/comments"),
        ("POST", "/api/incidents/1/comments"),
    ]
    for method, path in routes:
        call(method, path, 401)
        call(method, path, 401, "garbage")
    call("POST", "/api/auth/refresh", 401, access)
    call("GET", "/api/incidents", 401, tokens["refresh_token"])
    with app.app_context():
        expired = create_access_token(identity="1", expires_delta=timedelta(seconds=-1))
    call("GET", "/api/incidents", 401, expired)
    call("GET", "/api/incidents", 401, access[:-8] + "xxxxxxxx")

    # Login
    for email, password in [
        ("ana@example.com", "wrong"),
        ("missing@example.com", "s3cret"),
        ("bad", "x"),
    ]:
        call("POST", "/api/auth/login", 401, json={"email": email, "password": password})
    for payload in [
        {},
        [],
        None,
        {"email": 3, "password": "x"},
        {"email": "ana@example.com", "password": "x", "extra": 1},
    ]:
        call("POST", "/api/auth/login", 400, json=payload)

    # Incident bodies
    for payload in [
        {},
        [],
        None,
        {**INCIDENT, "title": ""},
        {**INCIDENT, "title": "x" * 256},
        {**INCIDENT, "description": ""},
        {**INCIDENT, "priority": "urgent"},
        {**INCIDENT, "title": True},
        {**INCIDENT, "description": None},
        {**INCIDENT, "status": "open"},
    ]:
        call("POST", "/api/incidents", 400, access, json=payload)
    json_header = {"Content-Type": "application/json"}
    call("POST", "/api/incidents", 400, access, data="{", headers=json_header)
    call("POST", "/api/incidents", 400, access, data="plain text")

    incident = call("POST", "/api/incidents", 201, access, json={**INCIDENT, "title": "x" * 255})
    path = f"/api/incidents/{incident['id']}"
    call("PUT", path, 400, access, json=INCIDENT)
    call("PUT", path, 400, access, json={**INCIDENT, "status": "invalid"})

    # Comment bodies
    for payload in [{}, {"comment": ""}, {"comment": 1}, {"comment": "ok", "user_id": 1}]:
        call("POST", path + "/comments", 400, access, json=payload)

    # Query parameters and out-of-range IDs
    for query in ["page=0", "page=x", "per_page=0", "per_page=51"]:
        call("GET", "/api/incidents?" + query, 400, access)
    call("GET", "/api/incidents/999999999999999999999", 404, access)


def test_database_defaults_and_user_deletion(live):
    app, _ = live
    with app.app_context():
        row = db.session.execute(text(
            "INSERT INTO incidents (title, description, priority) "
            "VALUES ('SQL', 'defaults', 'low') "
            "RETURNING id, status, created_at, updated_at"
        )).one()
        assert row.status == "open" and row.created_at and row.updated_at

        comment = Comment(incident_id=row.id, user_id=1, comment="Retained")
        db.session.add(comment)
        db.session.commit()

        db.session.execute(text("DELETE FROM users WHERE id = 1"))
        db.session.commit()
        assert db.session.get(Comment, comment.id).user_id is None
        assert db.session.get(Comment, comment.id).to_dict()["user_name"] is None

        db.session.execute(text("DELETE FROM incidents WHERE id = :id"), {"id": row.id})
        db.session.commit()
        assert db.session.scalar(db.select(db.func.count()).select_from(Comment)) == 0


def test_internal_error_rollback(live):
    _, call = live
    access = login(call)["access_token"]
    failing_commit = patch(
        "sqlalchemy.orm.scoping.scoped_session.commit",
        side_effect=RuntimeError("private database details"),
    )
    with failing_commit:
        result = call("POST", "/api/incidents", 500, access, json=INCIDENT)
        assert "private" not in result["message"]
    assert call("GET", "/api/incidents", token=access)["total"] == 0


def test_metrics(live):
    app, call = live
    call("GET", "/api/incidents/1", 401)
    call("GET", "/api/incidents/1", 401)
    exposition = app.test_client().get("/metrics").get_data(as_text=True)
    labels = {"method": "GET", "endpoint": "api.get_incident", "status": "401"}
    samples = {
        (sample.name, sample.labels.get("le")): sample.value
        for family in text_string_to_metric_families(exposition)
        for sample in family.samples
        if labels.items() <= sample.labels.items()
    }
    assert samples["flask_http_request_duration_seconds_count", None] == 2
    assert samples["flask_http_request_duration_seconds_bucket", "1.0"] == 2
