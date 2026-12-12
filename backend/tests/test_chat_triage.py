from types import SimpleNamespace

import pytest

from backend.app.intelligence.chat_triage import detect_safety
from backend.app.intelligence.legal_aid import respond as citizen
from backend.app.legal.advocate_research import respond as advocate


@pytest.mark.parametrize(("question", "domain", "expected"), [
    ("Unknown telegram user says she'll send those private videos to my boss if I don't pay Rs 6500.",
     "coercion", ("6500", "cybercrime.gov.in", "1930")),
    ("Mere ex ne watsapp par dhamki di, pics viral karega unless I send paise.", "coercion", ("cybercrime.gov.in", "paise")),
    ("कोई मेरी निजी तस्वीरें ऑनलाइन डालने की धमकी देकर पैसे मांग रहा है।", "coercion", ("cybercrime.gov.in", "पैसे")),
    ("माझे खासगी फोटो व्हायरल करण्याची धमकी देऊन तो पैसे मागतो आहे.", "coercion", ("cybercrime.gov.in", "पैसे")),
    ("My spouse punched me last night and is outside my door now. He has my phone.", "domestic-violence", ("112", "181")),
    ("My ex posted my private photos to a group chat without permission.", "online-abuse", ("cybercrime.gov.in",)),
    ("A stranger uploaded personal pictures to a group chat without permission. I need help.", "online-abuse", ("cybercrime.gov.in",)),
    ("A man from my bus stop keeps following me home and won't stop calling.", "harassment", ("112",)),
])
def test_shared_triage_survives_missing_index(question, domain, expected):
    def offline(*args, **kwargs):
        raise OSError("index offline")

    def external(*args, **kwargs):
        pytest.fail("Sensitive reports must stay local")

    retrieval = SimpleNamespace(search=offline)
    settings = SimpleNamespace(environment="test")
    gemini = SimpleNamespace(available=True, generate=external)
    result = citizen(retrieval, gemini, settings, [{"question": question, "fictional": True}], "auto")
    assert (result["topic"], result["priority"], result["mode"]) == (domain, "urgent", "local")
    assert all(value in result["text"] for value in expected)
    assert "Who is the dispute with" not in result["text"]
    if "my ex posted" in question.lower():
        assert "has anything already been posted" not in result["text"]
    research = advocate(question, "general", [], None, SimpleNamespace(retrieval=retrieval, settings=settings))
    assert research["domain"] == domain
    assert research["sections"][0]["id"] == "urgent"
    assert all(value in research["sections"][0]["text"] for value in expected if value.isascii() and value != "paise")


def test_safety_context_and_ordinary_lookalikes():
    assert detect_safety("What is the difference between criminal intimidation and blackmail?") is None
    assert detect_safety("My bank says no fraud was found in the failed transfer.") is None
    assert detect_safety("My seller threatened to cancel the order unless I pay the advertised price.") is None
    question = "My ex is threatening to publish my intimate pictures unless I pay ₹8000."
    history = [{"question": question, "fictional": False, "response": {"topic": "coercion"}}]
    retrieval = SimpleNamespace(search=lambda *args, **kwargs: SimpleNamespace(passages=[]))
    settings = SimpleNamespace(environment="test")
    gemini = SimpleNamespace(available=False)
    result = citizen(retrieval, gemini, settings, [*history, {"question": "I already paid.", "fictional": False}], "en")
    assert result["topic"] == "coercion" and "Since you report sending money" in result["text"]
    switch = citizen(retrieval, gemini, settings, [*history, {"question": "My Pune landlord kept the deposit.", "fictional": False}], "en")
    assert switch["topic"] == "rental" and switch["priority"] == "ordinary"


def test_explicit_bank_fraud_supersedes_wage_context():
    retrieval = SimpleNamespace(search=lambda *args, **kwargs: SimpleNamespace(passages=[]))
    history = [{"question": "My employer owes unpaid wages.", "fictional": False, "response": {"topic": "employment"}},
               {"question": "I found an unauthorized card debit after a fake support call.", "fictional": False}]
    reply = citizen(retrieval, SimpleNamespace(available=False), SimpleNamespace(environment="test"), history, "en")
    assert (reply["topic"], reply["priority"]) == ("banking", "urgent") and "1930" in reply["text"]
    assert "payroll" not in reply["text"]
