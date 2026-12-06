from datetime import timedelta
from hashlib import sha256
from uuid import uuid4

from sqlalchemy.orm import Session

from backend.app.db import utc_now
from backend.app.models import CaseIntelligence, Claim, Invitation
from backend.tests.test_documents import upload
from backend.tests.test_foundation import create_case, login, provision_admin, register


def accounts(client):
    citizen = register(client, "citizen", "citizen")
    advocate = register(client, "advocate", "lawyer")
    other = register(client, "advocate", "other-lawyer")
    provision_admin(client)
    login(client, "admin", "admin")
    for user in (advocate, other):
        assert client.post(f"/api/admin/advocates/{user['id']}/verify").status_code == 200
    login(client, "citizen", "citizen")
    return citizen, advocate, other


def api_case(client):
    return "/api/cases/" + create_case(client)["id"]


def invite(client, path, address="lawyer@example.com", **permissions):
    response = client.post(path + "/sharing", json={"email": address, **permissions})
    assert response.status_code == 201, response.text
    return response.json()


def test_recipient_bound_selection_messages_evidence_private_notes_and_revocation(client):
    _, advocate, _ = accounts(client)
    path = api_case(client)
    first = upload(client, path, "selected.txt", b"Fictional Pune tenant paid a deposit of INR 30,000.", "payment").json()
    hidden = upload(client, path, "unshared.txt", b"Private fictional material SCOPE_SENTINEL").json()
    invitation = invite(client, path, document_ids=[first["id"]], messages=True, evidence_requests=True)
    token = invitation["token"]
    with Session(client.app.state.engine) as db:
        row = db.get(Invitation, invitation["id"])
        assert row.token_digest == sha256(token.encode()).hexdigest()
        assert row.token_digest != token
    assert all("token" not in item for item in client.get(path + "/sharing").json())
    login(client, "advocate", "other-lawyer")
    assert client.get("/api/sharing/inbox").json() == []
    assert client.post("/api/sharing/decision", json={"token": token, "decision": "accept"}).status_code == 404
    login(client, "advocate", "lawyer")
    pending = client.get("/api/sharing/inbox").json()[0]
    assert pending["case_id"] == "" and not pending["selection"]
    own = api_case(client)
    assert client.get(path).status_code == 404
    accepted = client.post("/api/sharing/decision", json={"token": token, "decision": "accept"})
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["status"] == "accepted"
    assert client.post("/api/sharing/decision", json={"token": token, "decision": "accept"}).status_code == 409
    assert client.get(path).json()["description"] == ""
    assert [item["id"] for item in client.get(path + "/documents").json()] == [first["id"]]
    assert client.get(path + "/documents/" + hidden["id"]).status_code == 404
    assert client.get(path + "/documents/" + hidden["id"] + "/download").status_code == 404
    assert client.get(path + "/documents/" + first["id"] + "/download").status_code == 200
    assert "SCOPE_SENTINEL" not in client.get(path + "/workbench").text
    assert client.patch(path, json={"title": "Forbidden change"}).status_code == 403

    lane = path + "/threads/" + invitation["id"]
    assert client.get(path + "/threads").json()[0]["id"] == invitation["id"]
    assert client.post(lane + "/messages", json={"body": "Please locate the original receipt."}).status_code == 201
    request = client.post(lane + "/requests", json={"body": "Please provide written proof of key return."})
    assert request.status_code == 201, request.text
    response_url = lane + "/requests/" + request.json()["id"] + "/response"
    assert client.put(path + "/private-note", json={"body": "Private advocate note"}).status_code == 200
    draft = client.post("/api/drafts", json={"case_id": invitation["case_id"], "kind": "case_brief"})
    assert draft.status_code == 201, draft.text

    login(client, "citizen", "citizen")
    assert client.get(path + "/private-note").status_code == 403
    received = client.get(lane + "/messages").json()
    assert received[0]["sender_id"] == advocate["id"]
    assert client.post(lane + "/messages", json={"body": "I found the fictional key record."}).status_code == 201
    assert client.post(lane + "/requests", json={"body": "Forbidden direction"}).status_code == 403
    record = upload(client, path, "handover.txt", b"The tenant returned the keys on 31 March 2026.", "handover").json()
    assert client.post(response_url, json={"body": "Attached the fictional record.", "document_id": record["id"]}).status_code == 200
    assert client.post(response_url, json={"body": "Duplicate", "document_id": record["id"]}).status_code == 409

    login(client, "advocate", "lawyer")
    assert len(client.get(lane + "/messages").json()) == 2
    assert client.get(lane + "/requests").json()[0]["document_id"] == record["id"]
    assert any(item["document_id"] == record["id"] for item in client.get(path + "/workbench").json()["documents"])
    assert client.get(path + "/private-note").json()["body"] == "Private advocate note"

    login(client, "citizen", "citizen")
    assert client.delete(path + "/sharing/" + invitation["id"]).status_code == 204
    login(client, "advocate", "lawyer")
    for target in (path, path + "/workbench", path + "/documents", lane + "/messages", "/api/drafts/" + draft.json()["id"]):
        assert client.get(target).status_code == 404
    assert client.get(own).status_code == 200
    assert client.post("/api/sharing/decision", json={"token": token, "decision": "accept"}).status_code == 409


def test_invitation_expiry_decline_and_disabled_lanes(client):
    accounts(client)
    path = api_case(client)
    expired = invite(client, path)
    with Session(client.app.state.engine) as db:
        db.get(Invitation, expired["id"]).expires_at = utc_now() - timedelta(minutes=1)
        db.commit()
    login(client, "advocate", "lawyer")
    assert client.get("/api/sharing/inbox").json()[0]["status"] == "expired"
    assert client.post("/api/sharing/decision", json={"token": expired["token"], "decision": "accept"}).status_code == 409
    login(client, "citizen", "citizen")
    row = invite(client, path)
    login(client, "advocate", "lawyer")
    assert client.post("/api/sharing/decision", json={"token": row["token"], "decision": "decline"}).json()["status"] == "declined"
    assert client.get(path).status_code == 404

    login(client, "citizen", "citizen")
    assert client.post(path + "/sharing", json={"email": "lawyer@example.com", "document_ids": [str(uuid4())]}).status_code == 422
    row = invite(client, path, description=True)
    case_identifier = path.rsplit("/", 1)[-1]
    with Session(client.app.state.engine) as db:
        db.add(CaseIntelligence(case_id=case_identifier, intake="Hidden fictional intake history"))
        db.add(Claim(case_id=case_identifier, statement="Hidden fictional intake history", source_location="intake"))
        db.commit()
    login(client, "advocate", "lawyer")
    assert client.post("/api/sharing/decision", json={"token": row["token"], "decision": "accept"}).status_code == 200
    assert client.get(path).json()["description"]
    assert "Hidden fictional intake history" not in client.get(path + "/workbench").text
    lane = path + "/threads/" + row["id"]
    assert client.post(lane + "/messages", json={"body": "Messages were not shared."}).status_code == 403
    assert client.post(lane + "/requests", json={"body": "Requests were not shared."}).status_code == 403


def test_advocate_rejection_and_audit_are_admin_only(client):
    applicant = register(client, "advocate", "candidate")
    provision_admin(client)
    login(client, "advocate", "candidate")
    path = "/api/admin/advocates/" + applicant["id"] + "/reject"
    assert client.post(path, json={"reason": "Requires original enrolment evidence."}).status_code == 403
    assert client.get("/api/admin/audit").status_code == 403
    login(client, "admin", "admin")
    decision = client.post(path, json={"reason": "Requires original enrolment evidence."})
    assert decision.status_code == 200, decision.text
    assert decision.json()["verification_status"] == "rejected"
    assert client.get("/api/admin/audit").json()[0]["action"] == "advocate.rejected"
    assert client.post(path, json={"reason": "Duplicate review."}).status_code == 409
    login(client, "advocate", "candidate")
    assert client.get("/api/auth/me").json()["verification_reason"] == "Requires original enrolment evidence."
    assert api_case(client)
