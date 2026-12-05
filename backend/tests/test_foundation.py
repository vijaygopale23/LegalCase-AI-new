from datetime import timedelta
from uuid import uuid4

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from backend.app.config import COOKIE_NAME
from backend.app.db import utc_now
from backend.app.main import create_app
from backend.app.models import AdvocateProfile, AuditLog, CaseMembership, Claim, GraphNode, Role, User
from backend.app.security import ISSUER, PASSWORDS

HEADER = {"X-LegalCase-Request": "1"}
PASSWORD = "Fictional-Test-2026!"
NEW_CASE = {
    "title": "Fictional services dispute",
    "category": "Civil",
    "description": "The test account alleges a payment was delayed.",
}


def register(client, role, alias):
    fields = {"email": f"{alias}@example.com", "name": "Fictional User", "password": PASSWORD}
    if role == "advocate":
        fields.update(enrolment_number="DEMO/123", bar_council="Fictional Bar Council")
    response = client.post("/api/auth/register/" + role, json=fields)
    assert response.status_code == 201, response.text
    return response.json()


def login(client, role, alias):
    response = client.post("/api/auth/login/" + role, json={"email": f"{alias}@example.com", "password": PASSWORD})
    assert response.status_code == 200, response.text
    return response


def create_case(client) -> dict:
    response = client.post("/api/cases", json=NEW_CASE)
    assert response.status_code == 201, response.text
    return response.json()


def provision_admin(client):
    with Session(client.app.state.engine) as db:
        user = User(name="Fictional Admin", email="admin@example.com", role=Role.ADMIN, password_hash=PASSWORDS.hash(PASSWORD))
        db.add(user)
        db.flush()
        user_id = user.id
        db.commit()
    return user_id


@pytest.mark.parametrize("role", ["citizen", "advocate"])
def test_register_login_and_revoke_session(client, role):
    account = register(client, role, role)
    assert account["role"] == role
    assert account["verification_status"] == ("pending" if role == "advocate" else None)
    assert "password" not in account
    with Session(client.app.state.engine) as db:
        user = db.get(User, account["id"])
        assert user.password_hash.startswith("$argon2id$")
        assert user.password_hash != PASSWORD

    mismatch = "advocate" if role == "citizen" else "citizen"
    assert client.post("/api/auth/login/" + mismatch, json={
        "email": account["email"], "password": PASSWORD,
    }).status_code == 401
    assert client.post("/api/auth/login/" + role, json={
        "email": account["email"], "password": "wrong-password",
    }).status_code == 401

    response = login(client, role, role)
    flags = response.headers["set-cookie"].lower()
    assert all(flag in flags for flag in ("httponly", "samesite=strict", "path=/api"))
    assert response.headers["cache-control"] == "no-store"
    token = client.cookies.get(COOKIE_NAME)
    assert client.get("/api/auth/me").json() == account
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    client.cookies.set(COOKIE_NAME, token, path="/api")
    assert client.get("/api/auth/me").status_code == 401


def test_rejects_malformed_or_expired_jwt(client, settings):
    register(client, "citizen", "citizen")
    login(client, "citizen", "citizen")
    token = client.cookies.get(COOKIE_NAME)
    payload = jwt.decode(token, settings.jwt_secret.get_secret_value(), algorithms=["HS256"], issuer=ISSUER)
    now = utc_now()
    expired_token = jwt.encode(
        {**payload, "iat": now - timedelta(minutes=2), "exp": now - timedelta(minutes=1)},
        settings.jwt_secret.get_secret_value(), algorithm="HS256",
    )
    unsigned_change = ("A" if token[0] != "A" else "B") + token[1:]
    for invalid in (expired_token, unsigned_change):
        client.cookies.clear()
        client.cookies.set(COOKIE_NAME, invalid, path="/api")
        assert client.get("/api/auth/me").status_code == 401


def test_duplicate_and_invalid_registration(client):
    register(client, "citizen", "record")
    duplicate = client.post("/api/auth/register/citizen", json={
        "name": "Duplicate User", "email": "RECORD@example.com", "password": PASSWORD,
    })
    assert duplicate.status_code == 409
    invalid = client.post("/api/auth/register/citizen", json={
        "name": "Other User", "email": "other@example.com", "password": "private1",
    })
    assert invalid.status_code == 422
    assert "private1" not in invalid.text


def test_write_header_required(client):
    with TestClient(client.app, headers={"Origin": "https://outside.example.com"}) as browser:
        response = browser.post("/api/auth/register/citizen", json={
            "name": "Example User", "email": "browser@example.com", "password": PASSWORD,
        })
        assert response.status_code == 403
        assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize("role", ["citizen", "advocate"])
def test_case_lifecycle(client, role):
    register(client, role, role)
    login(client, role, role)
    assert client.get("/api/cases").json() == []
    record = create_case(client)
    path = "/api/cases/" + record["id"]
    assert record["status"] == "open"
    assert record["can_edit"] is True
    assert client.get("/api/cases").json() == [record]
    assert client.get(path).json() == record

    changed = client.patch(path, json={"title": "Updated matter", "status": "closed"}).json()
    assert changed["status"] == "closed"
    assert changed["title"] == "Updated matter"
    assert changed["description"] == record["description"]
    assert changed["created_at"] == record["created_at"]
    assert changed["updated_at"] > record["updated_at"]
    assert client.patch(path, json={"title": None}).status_code == 422
    assert client.patch(path, json={"owner_id": str(uuid4())}).status_code == 422

    with Session(client.app.state.engine) as db:
        db.add(Claim(case_id=record["id"], statement="An allegation", verification_status="alleged"))
        db.add(GraphNode(case_id=record["id"], label="A fictional party", kind="party"))
        db.commit()

    assert client.delete(path).status_code == 204
    assert client.get(path).status_code == 404
    assert client.get("/api/cases").json() == []
    with Session(client.app.state.engine) as db:
        assert not db.scalars(select(Claim)).all()
        assert not db.scalars(select(GraphNode)).all()
        assert set(db.scalars(select(AuditLog.action).where(AuditLog.subject_id == record["id"]))) == {
            "case.created", "case.updated", "case.deleted",
        }


def test_case_access_requires_ownership_or_verified_read_grant(client):
    register(client, "citizen", "owner")
    other = register(client, "citizen", "other")
    advocate = register(client, "advocate", "advocate")
    admin_id = provision_admin(client)
    login(client, "citizen", "owner")
    record = create_case(client)
    path = "/api/cases/" + record["id"]
    client.post("/api/auth/logout")
    for method, target, payload in [
        ("GET", "/api/cases", None), ("GET", path, None), ("POST", "/api/cases", NEW_CASE),
        ("PATCH", path, {"title": "Forbidden"}), ("DELETE", path, None),
    ]:
        assert client.request(method, target, json=payload).status_code == 401

    login(client, "citizen", "other")
    assert client.get("/api/cases").json() == []
    assert client.get(path).status_code == 404
    assert client.patch(path, json={"title": "Forbidden"}).status_code == 404
    assert client.delete(path).status_code == 404

    with Session(client.app.state.engine) as db:
        db.add_all([CaseMembership(case_id=record["id"], user_id=user["id"]) for user in (other, advocate)])
        db.commit()
    assert client.get(path).status_code == 404

    login(client, "advocate", "advocate")
    assert client.get(path).status_code == 404
    login(client, "admin", "admin")
    assert client.get("/api/cases").status_code == 403
    assert client.get(path).status_code == 403
    assert client.post(f"/api/admin/advocates/{advocate['id']}/verify").status_code == 200

    login(client, "advocate", "advocate")
    assert client.get(path).json()["can_edit"] is False
    assert client.get("/api/cases").json()[0]["id"] == record["id"]
    assert client.patch(path, json={"title": "Forbidden"}).status_code == 403
    assert client.delete(path).status_code == 403
    with Session(client.app.state.engine) as db:
        assert db.get(AdvocateProfile, advocate["id"]).verified_by_id == admin_id
        db.delete(db.get(CaseMembership, (record["id"], advocate["id"])))
        db.commit()
    assert client.get(path).status_code == 404


def test_advocate_verification_and_role_controls(client):
    citizen = register(client, "citizen", "citizen")
    advocate = register(client, "advocate", "advocate")
    admin_id = provision_admin(client)
    path = f"/api/admin/advocates/{advocate['id']}/verify"
    assert client.get("/api/admin/advocates").status_code == 401
    for role in ("citizen", "advocate"):
        login(client, role, role)
        assert client.get("/api/admin/advocates").status_code == 403
        assert client.post(path).status_code == 403

    forged = client.post("/api/auth/register/advocate", json={
        "name": "Privilege Attempt", "email": "forged@example.com", "password": PASSWORD,
        "enrolment_number": "DEMO/999", "bar_council": "Fictional Council",
        "role": "admin", "verification_status": "verified",
    })
    assert forged.status_code == 422
    assert client.post("/api/auth/register/admin", json={}).status_code == 404

    login(client, "admin", "admin")
    assert client.get("/api/admin/advocates").json()[0]["verification_status"] == "pending"
    assert client.post(f"/api/admin/advocates/{admin_id}/verify").status_code == 403
    assert client.post(f"/api/admin/advocates/{citizen['id']}/verify").status_code == 404
    verification = client.post(path)
    assert verification.status_code == 200
    assert verification.json()["verification_status"] == "verified"
    assert verification.json()["verified_at"]
    assert client.post(path).status_code == 409
    with Session(client.app.state.engine) as db:
        logs = db.scalars(select(AuditLog).where(AuditLog.action == "advocate.verified")).all()
        assert len(logs) == 1 and logs[0].actor_id == admin_id and logs[0].subject_id == advocate["id"]


def test_records_and_session_survive_fresh_app(settings):
    with TestClient(create_app(settings), headers=HEADER) as first:
        account = register(first, "citizen", "persistent")
        login(first, "citizen", "persistent")
        record = create_case(first)
        token = first.cookies.get(COOKIE_NAME)

    with TestClient(create_app(settings), headers=HEADER) as second:
        second.cookies.set(COOKIE_NAME, token, path="/api")
        assert second.get("/api/auth/me").json() == account
        assert second.get("/api/cases/" + record["id"]).json() == record
        assert settings.database_path.exists()
        assert settings.private_storage_path.is_dir()
        assert {
            "users", "advocate_profiles", "cases", "case_memberships", "documents", "claims",
            "interview_answers", "graph_nodes", "graph_edges", "contradictions", "evidence_gaps",
            "invitations", "messages", "evidence_requests", "drafts", "audit_logs", "auth_sessions",
        } <= set(inspect(second.app.state.engine).get_table_names())
