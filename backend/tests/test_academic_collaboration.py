from uuid import uuid4
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from backend.app.main import create_app
from backend.app.db import utc_now
from backend.app.models import Invitation
from scripts.seed_discovery_demo import PASSWORD, seed


def response(result, expected=200):
    assert result.status_code == expected, result.text
    return result.json() if expected != 204 else None


def sign_in(client, role, key):
    return response(client.post('/api/auth/login/' + role, json={"email": f"academic-{key}@example.com", "password": PASSWORD}))


def test_fictional_rank_and_complete_scoped_evidence_workflow(settings):
    settings.academic_discovery = True
    app = create_app(settings)
    headers = {"X-LegalCase-Request": "1"}
    with TestClient(app, headers=headers) as citizen:
        advocate = TestClient(app, headers=headers)
        outsider = TestClient(app, headers=headers)
        with Session(app.state.engine) as db:
            roster = seed(db)
        sign_in(citizen, "citizen", "citizen")
        counsel = sign_in(advocate, "advocate", "sana-kulkarni")
        sign_in(outsider, "advocate", "dev-patil")
        consumer = response(citizen.post('/api/assistant/preparation', json={"request_id": str(uuid4()), "location": "Pune",
            "description": "My laptop cost INR 65,000. The 12-month product warranty was refused after charging problems."}), 201)
        rental = response(citizen.post('/api/assistant/preparation', json={"request_id": str(uuid4()), "location": "Pune",
            "description": "My landlord retained the security deposit after key handover at the end of my rental tenancy."}), 201)
        def directory(case):
            return response(citizen.get('/api/advocate-directory', params={"case_id": case["id"]}))["profiles"]
        laptop = directory(consumer)
        assert laptop[0]["id"] == roster["sana-kulkarni"] and "product warranty" in str(laptop[0]["reasons"])
        assert directory(rental)[0]["id"] == roster["dev-patil"]
        assert roster["jaya-rao"] not in {item["id"] for item in laptop}
        assert roster["ravi-naik"] not in {item["id"] for item in laptop}
        assert all(set(item).isdisjoint({"email", "phone", "enrolment_number", "score"}) for item in laptop)
        assert advocate.get('/api/advocate-directory').status_code == 403
        assert outsider.post('/api/admin/advocates/' + roster["dev-patil"] + '/verify').status_code == 403
        route = '/api/cases/' + consumer['id']
        proof = b'Fictional manufacturer warranty terms. The warranty lasts 12 months. It excludes faults caused by accidental physical damage.'
        hidden = response(citizen.post(route + '/documents', params={"name": "withheld.txt"}, content=b'Fictional withheld note.'), 201)
        start = f"/api/advocate-directory/{roster['sana-kulkarni']}/requests/{consumer['id']}"
        selection = {"consent": True, "purpose": "Review the fictional warranty refusal", "messages": True,
                     "evidence_requests": True, "description": True, "evidence_analysis": True, "timeline": True}
        invitation = response(citizen.post(start, json=selection), 201)
        assert 'email' not in invitation and 'token' not in invitation
        response(citizen.post(start, json=selection), 409)
        thread = route + '/threads/' + invitation['id']
        inbox = response(advocate.get('/api/sharing/inbox'))[0]
        assert not inbox['case_id'] and not inbox['identity'] and 'document_ids' not in inbox['selection']
        assert advocate.get(route).status_code == 404
        decision = '/api/sharing/inbox/' + invitation['id'] + '/decision'
        response(outsider.post(decision, json={"decision":"accept"}), 404)
        response(advocate.post(decision, json={"decision":"accept"}))
        response(advocate.post(decision, json={"decision":"accept"}), 409)
        assert advocate.get(route + '/documents/' + hidden['id'] + '/download').status_code == 404
        assert outsider.get(thread + '/recent').status_code == 404
        text = {"client_id": str(uuid4()), "body": "<b>Literal message text</b>"}
        sent = response(citizen.post(thread + '/messages', json=text), 201)
        assert response(citizen.post(thread + '/messages', json=text), 201)['id'] == sent['id']
        assert response(advocate.get('/api/case-conversations'))[0]['unread'] == 1
        assert response(advocate.get(thread + '/recent'))['messages'][0]['body'] == text['body']
        response(advocate.put(thread + '/read', params={"through": sent['id']}))
        assert response(advocate.get('/api/case-conversations'))[0]['unread'] == 0
        checklist = response(advocate.post(thread + '/checklists', json={"items": ["Complete warranty", "Final refusal"],
                           "purpose": "Check the exclusion and reason for refusal"}), 201)
        response(citizen.post(thread + '/files', params={"client_id": str(uuid4()), "name": "../bad.txt"}, content=proof), 422)
        response(citizen.post(thread + '/files', params={"client_id": str(uuid4()), "name": "warranty.txt"}, content=proof), 201)
        attached = response(advocate.get(thread + '/recent'))['messages'][-1]['attachment']
        link = thread + '/files/' + attached['id']
        assert not attached['case_record'] and not response(advocate.get(route + '/documents'))
        assert advocate.get(link).content == proof and outsider.get(link).status_code == 404
        data = response(citizen.post(link + '/case-evidence', params={"share": "true"}))
        assert response(citizen.post(link + '/case-evidence', params={"share": "true"}))['document_id'] == data['document_id']
        assert len(response(citizen.get(route + '/documents'))) == 2
        assert len(response(advocate.get(route + '/documents'))) == 1
        assert 'physical damage' in advocate.get(route + '/documents/' + data['document_id']).text
        for index, status in ((0, 'partially_submitted'), (1, 'submitted_for_review')):
            item = checklist['items'][index]
            item_path = f"{thread}/checklists/{checklist['id']}/items/{item['id']}"
            payload = {"action": "submit", "document_id": data['document_id']} if index == 0 else {"action": "submit", "note": "The fictional manufacturer supplied written reasons."}
            assert response(citizen.post(item_path, json=payload))['status'] == status
            reviewed = response(advocate.post(item_path, json={"action": "accept"}))
            assert reviewed['status'] == ('completed' if index == 1 else 'partially_submitted')
        assert response(advocate.get('/api/case-conversations'))[0]['preview'] == 'Evidence request updated'
        assert counsel['id'] == roster['sana-kulkarni']
        response(citizen.delete(route + '/sharing/' + invitation['id']), 204)
        for path in (route, link, thread + '/recent', thread + '/checklists', route + '/documents/' + data['document_id'] + '/download'):
            assert advocate.get(path).status_code in (403, 404)
        assert response(advocate.get('/api/case-conversations')) == []
        for expected in ("declined", "cancelled", "expired"):
            second = response(citizen.post(start, json=selection), 201)
            action = '/api/sharing/inbox/' + second['id'] + '/decision'
            if expected == 'declined':
                response(advocate.post(action, json={"decision": "decline"}))
            elif expected == 'cancelled':
                response(citizen.delete(route + '/sharing/' + second['id']), 204)
            else:
                with Session(app.state.engine) as db:
                    db.get(Invitation, second['id']).expires_at = utc_now() - timedelta(seconds=1)
                    db.commit()
            assert next(item for item in response(citizen.get('/api/connections')) if item['id'] == second['id'])['status'] == expected
            response(advocate.post(action, json={"decision": "accept"}), 409)

        import pymupdf

        with pymupdf.open() as pdf:
            pdf.new_page().insert_text((72, 72), 'Synthetic professional verification record.')
            material = pdf.tobytes()
        material_path = '/api/account/professional-profile/verification-material'
        response(advocate.put(material_path, params={"name": "fictional-record.pdf"}, content=material))
        private = f"/api/admin/advocates/{counsel['id']}/verification-material"
        response(outsider.get(private), 403)
        admin = TestClient(app, headers=headers)
        sign_in(admin, 'admin', 'admin')
        assert admin.get(private).content == material
        action = f"/api/admin/advocates/{counsel['id']}"
        response(admin.post(action + '/verify'))
        response(admin.post(action + '/review', json={"action": "suspended", "reason": "Fictional suspension verification."}))
        assert counsel['id'] not in {row['id'] for row in directory(consumer)}
        response(citizen.post(start, json=selection), 404)

        production = settings.model_copy(update={"environment": "production", "cookie_secure": True})
        with TestClient(create_app(production), base_url="https://testserver", headers=headers) as live:
            from backend.app.config import COOKIE_NAME

            token = citizen.cookies.get(COOKIE_NAME)
            assert token
            blocked = live.get('/api/auth/me', headers={'Cookie': f'{COOKIE_NAME}={token}'})
            response(blocked, 401)
            response(live.post('/api/auth/login/citizen', json={"email": "academic-citizen@example.com", "password": PASSWORD}), 401)


def test_discovery_disabled_and_nonfixture_accounts_are_never_listed(client):
    from backend.tests.test_foundation import login, register

    register(client, 'citizen', 'real-qa-citizen')
    login(client, 'citizen', 'real-qa-citizen')
    assert response(client.get('/api/advocate-directory'))['mode'] == 'private'
    assert client.post(f'/api/advocate-directory/{uuid4()}/requests/{uuid4()}', json={"consent": True}).status_code == 404
    assert client.put('/api/account/professional-profile', json={"accepts_requests": False}).status_code == 403
