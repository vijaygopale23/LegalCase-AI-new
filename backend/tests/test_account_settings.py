from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image

from backend.app.config import COOKIE_NAME
from backend.app.main import create_app
from backend.tests.test_collaboration import accounts, api_case, invite
from backend.tests.test_foundation import HEADER, PASSWORD, login, register

PROFILE = "/api/account/profile"
SESSIONS = "/api/account/sessions"


def test_profile_sessions_password_rotation_photo_and_restart(settings):
    with TestClient(create_app(settings), headers=HEADER) as client, TestClient(create_app(settings), headers=HEADER) as other:
        register(client, "citizen", "settings")
        register(client, "citizen", "taken")
        login(client, "citizen", "settings")
        login(other, "citizen", "settings")
        details = {"name": "Fictional Citizen", "email": "settings@example.com", "phone": "+91 00000 11111",
                   "location": "Pune", "language": "mr"}
        assert client.put(PROFILE, json=details).status_code == 200
        assert client.get(PROFILE).json()["language"] == "mr"
        assert client.post("/api/legal-aid/conversations", json={}).json()["language"] == "mr"
        assert len(client.get(SESSIONS).json()) == 2
        assert client.delete(SESSIONS + "/others").json() == {"signed_out": 1}
        assert other.get("/api/auth/me").status_code == 401
        assert client.get("/api/auth/me").status_code == 200
        assert client.put(PROFILE, json=details | {"email": "new@example.com"}).status_code == 403
        assert client.put(PROFILE, json=details | {"email": "taken@example.com", "current_password": PASSWORD}).status_code == 409
        change = client.put(PROFILE, json=details | {"email": "NEW@example.com", "current_password": PASSWORD})
        assert change.status_code == 200 and change.json()["account"]["email"] == "new@example.com"
        assert client.put(PROFILE, json=details | {"role": "admin"}).status_code == 422
        assert client.put(PROFILE, json=details | {"practice": "Civil"}).status_code == 422
        token = client.cookies.get(COOKIE_NAME)
        assert client.put("/api/account/password", json={"current_password": PASSWORD, "new_password": "Fictional-Changed-2026!"}).status_code == 200
        assert other.get("/api/auth/me", headers={"Cookie": f"{COOKIE_NAME}={token}"}).status_code == 401
        assert client.get(SESSIONS).json()[0]["current"]
        assert client.put("/api/account/photo", content=b"not an image").status_code == 422
        photo = BytesIO()
        Image.new("RGB", (500, 400), (51, 80, 64)).save(photo, "PNG")
        assert client.put("/api/account/photo", content=photo.getvalue()).status_code == 200
        result = client.get("/api/account/photo")
        with Image.open(BytesIO(result.content)) as image:
            assert image.format == "JPEG" and image.width == 360
        assert other.get("/api/account/photo").status_code == 401
    with TestClient(create_app(settings), headers=HEADER) as client:
        assert client.post("/api/auth/login/citizen", json={"email": "new@example.com", "password": PASSWORD}).status_code == 401
        assert client.post("/api/auth/login/citizen", json={"email": "new@example.com", "password": "Fictional-Changed-2026!"}).status_code == 200
        assert client.get(PROFILE).json()["has_image"]
        assert client.get(PROFILE).json()["phone"] == "+91 00000 11111"
        assert client.delete("/api/account/photo").status_code == 204
        assert client.get("/api/account/photo").status_code == 404


def test_advocate_reverification_preserves_owned_cases_and_bound_sharing(client):
    _, advocate, _ = accounts(client)
    case = api_case(client)
    invitation = invite(client, case, consent=True, purpose="Review the available records", evidence_analysis=True)
    login(client, "advocate", "lawyer")
    own = api_case(client)
    assert client.post("/api/sharing/inbox/" + invitation["id"] + "/decision", json={"decision": "accept"}).status_code == 200
    assert client.get(case).status_code == 200
    update = {"name": "Fictional Updated Advocate", "email": "new-lawyer@example.com", "bar_council": "Fictional State Bar",
              "enrolment_number": "DEMO/321", "practice": "Consumer and rental", "experience": 3, "introduction": "Demo profile"}
    assert client.put(PROFILE, json=update).status_code == 403
    result = client.put(PROFILE, json=update | {"current_password": PASSWORD})
    assert result.status_code == 200 and result.json()["account"]["verification_status"] == "pending"
    assert client.get(case).status_code == 404
    assert client.get(case + "/professional/investigation").status_code == 404
    assert client.get(own).status_code == 200
    assert client.post(f"/api/admin/advocates/{advocate['id']}/verify").status_code == 403
    login(client, "admin", "admin")
    assert client.get(case).status_code == 403
    assert any(row["action"] == "advocate.reverification_requested" for row in client.get("/api/admin/audit").json())
    assert client.post(f"/api/admin/advocates/{advocate['id']}/verify").status_code == 200
    login(client, "advocate", "new-lawyer")
    assert client.get(case).status_code == 200
    assert client.get(PROFILE).json()["experience"] == 3
