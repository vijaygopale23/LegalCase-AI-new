from types import SimpleNamespace
from uuid import uuid4

from backend.tests.test_foundation import login, register

AIR = ("I opened an Airtel Payments Bank account by paying ₹200. I am continuously facing issues creating a UPI ID, "
       "and customer care keeps suggesting the same troubleshooting steps that do not work. What should I do now?")
PAYMENT = "My UPI transfer was debited from my bank account, but the merchant didn't receive it. It says pending."
RENT = "My Pune landlord kept my rent deposit. I paid through UPI and returned the keys last week. What can I do?"
WAGES = "My employer in Surat still owes me two paycheques. Payroll says the salary is delayed. Who can help?"
FRAUD = "My bank statement shows a UPI debit I did not authorize. How do I report it?"
CONSUMER = "The seller promised delivery of a washing machine ten days ago, but the order never arrived. I asked for a refund. Where can I file a consumer complaint?"


def test_banking_wages_and_topic_switches_in_both_portals(client):
    def unexpected_provider_call(*args, **kwargs):
        raise AssertionError("Ordinary case facts may not leave the app")

    client.app.state.gemini = SimpleNamespace(available=True, generate=unexpected_provider_call)
    for role in ("citizen", "advocate"):
        alias = "service-chat-" + role
        register(client, role, alias)
        login(client, role, alias)
        root = "/api/legal-aid/conversations" if role == "citizen" else "/api/advocate/research/conversations"
        path = root + "/" + client.post(root, json={}).json()["id"] + "/turns"

        def ask(question):
            fields = {"fictional": True} if role == "citizen" else {"case_id": None, "mode": "general"}
            response = client.post(path, json={"question": question, "request_id": str(uuid4()), **fields})
            assert response.status_code in (200, 201), response.text
            result = response.json()["response"]
            text = result["text"] if role == "citizen" else "\n".join(row["text"] for row in result["sections"])
            assert result.get("mode", result.get("method")) in ("local", "Local source analysis")
            return result.get("topic", result.get("domain")), text, result["sources"]

        domain, text, sources = ask(AIR)
        assert domain == "banking" and all(term in text for term in ("Airtel Payments Bank", "UPI ID", "₹200", "opening deposit", "written"))
        assert all("nalsa" not in source["link"].lower() for source in sources)
        assert "1930" not in text and "transaction history" not in text
        domain, text, _ = ask("I already complained and the service request is still open. How do I escalate?")
        assert domain == "banking" and "Airtel Payments Bank" in text
        domain, text, sources = ask(PAYMENT + " This is not fraud.")
        assert domain == "banking" and "transaction history" in text and "1930" not in text
        assert "₹200" not in text and not any("airtel" in item["link"] for item in sources)
        domain, text, _ = ask(RENT)
        assert domain == "rental" and ("handover" in text or "keys were handed over" in text) and "Ombudsman" not in text
        domain, text, sources = ask(WAGES)
        assert domain == "employment" and "payroll" in text.lower() and "labour department" in text
        assert all("labour.gov.in" in source["link"] for source in sources)
        _, text, sources = ask(FRAUD)
        assert "bank" in text.lower() and "transaction reference" in text.lower()
        if sources:
            assert "1930" in text
        domain, text, _ = ask(CONSUMER)
        assert domain == "consumer" and ("delivery" in text.lower() or "dispatch" in text.lower())
        assert "₹200" not in text and "offer of credit" not in text
