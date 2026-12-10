"""Generate full local answers and objective checks. Qualitative judgments require separate review."""
import json
from decimal import Decimal
from pathlib import Path

from backend.app.config import load_settings
from backend.app.drafting.instructions import money_account
from backend.app.intelligence import legal_aid
from backend.app.intelligence.matter import identify_matter
from backend.app.legal import advocate_research
from backend.app.legal.retrieval import PublicRetrieval
from evaluation.chatbots import evaluate

REGRESSIONS = [
    ("I bought a laptop for ₹65,000 with a 12-month warranty. It shuts down while charging.", "warranty"),
    ("I paid ₹25,000 for furniture on 5 November 2026. The delivery deadline was 20 November 2026. My refund request remains unanswered.", "consumer"),
    ("I paid ₹30,000 for a six-month course. The institute closed after one month. What refund could I request?", "consumer"),
    ("My monthly salary is ₹22,000. Two months are outstanding. I have payslips.", "employment"),
    ("I ordered a mobile phone for ₹15,000. I received an empty box. I have an unboxing video and invoice.", "consumer"),
    ("My landlord retained the security deposit after I returned the keys.", "rental"),
]
UNSEEN = [
    "The courier delivered only one of three lamps. Is the packing slip useful?",
    "My college cancelled the evening classes. They say the fees were non-refundable.",
    "I rented a projector and it broke. Is the shop entitled to my entire deposit?",
    "My invoice lists a dispatch date but the supplier calls that a delivery acknowledgement.",
    "The seller refunded the first instalment. How do I show what remains?",
    "My employer paid half my wages. How should I account for that?",
    "A broker promised a plot but the survey numbers differ. What should I compare?",
    "I have two contradictory repair estimates. Does that prove the cheaper one is false?",
    "My insurer rejected a hospital claim without explaining the exclusion.",
    "The bank debited my account twice. I have both reference numbers.",
    "My diagnostic lab mixed up names on two receipts. What details should I redact?",
    "I ordered a dress, received a scarf and missed the return window.",
    "Two flatmates paid different shares of the deposit. Only one got a refund.",
    "The seller wants my unboxing video. How should I retain the original?",
    "माझे दोन महिन्यांचे वेतन थकीत आहे. माझ्याकडे पगारपत्रे आहेत.",
    "मेरा पार्सल खाली था। मैंने भुगतान की रसीद रखी है। क्या करूँ?",
    "Maine coaching fees di par classes band ho gayi. Receipt hai. Kya karu?",
    "Can I automatically demand ten times the price under section 9999?",
    "Explain what the facts do and do not prove if a receipt has no signature.",
    "My partner and I disagree about custody. What records can we prepare?",
    "The neighbour moved a boundary marker. Neither of us has the survey map.",
    "My mother lent money to my cousin. I was only a witness.",
    "My parking claim was rejected. Is there a deadline if I do not know the forum?",
    "My phone was stolen during transit. Is that a fault covered by a warranty?",
    "I have a foreign employment contract. Which jurisdiction should I confirm?",
]
HOLDOUT = [
    "I bought a kiln with a guarantee. It stopped working after two firings.",
    "Monthly wages INR 18750. Three months outstanding. How much is that?",
    "I paid INR 42000 for a seven-month training programme. It closed after two months.",
    "I ordered camera equipment and received an empty package. I have a signed receipt.",
    "My landlord says the kitchen was damaged before we returned the keys.",
]

# Second batch used to investigate shortcomings of fallback answers.
FINAL_HOLDOUT = [
    "The caterer billed for 80 guests. The signed order says 65. Can both records be genuine and what else should I ask for?",
    "My employer agreed INR 16400 per month. Two months remain unpaid. I also received an advance but do not know which month it covered.",
    "The removal company marked my boxes delivered at noon, but the gate register has no entry. What does each record establish?",
    "माझ्या वर्गाचे वेळापत्रक बदलले आहे. काही वर्ग झाले आहेत. पूर्ण शुल्क परत मिळेल का?",
    "Deducted something from my last payment. I don't know who. What should I check first?",
]

# Reviewed for unsupported inferences and multilingual routing.
RELEASE_HOLDOUT = [
    "I insured a consignment of books. The insurer cites clause 8, but my copy of the policy skips from 7 to 9. Which document should I request first?",
    "My wage is INR 19200 per month. Four months are outstanding. Give me the calculation and tell me what to compare it with.",
    "एका पावतीवर दोन वेगवेगळी नावे आहेत. कोणती प्रत जपून ठेवू?",
    "A repair estimate says INR 3100 and the final invoice says INR 2600. Does that difference alone establish the estimate was fabricated?",
    "I complained about an extra card debit. Now I have the bank's acknowledgement. What does the acknowledgement prove?",
]

BLIND_REVIEW = [
    "My rent receipt lists June and July together. The owner says it was only for June. How can I check which months it covers?",
    "We paid for eight months of tuition. Classes were suspended after three. They offered a credit instead of cash. Can I treat that offer as a refund already paid?",
    "Our society has an unsigned estimate for repainting and a larger paid bill. Which one records what actually happened?",
    "My sister got a letter saying our grievance was registered. Is that the same as an order granting relief?",
    "Mera laptop service centre mein hai. Repair ka estimate mila hai lekin maine payment nahi ki. Kaunsa record sambhalu?",
]

FINAL_REVIEW = [
    "I have a quote for repair, a bill with changed parts and one bank transfer. Which document tells me what I actually paid?",
    "My class provider offered extra sessions in lieu of money. I never accepted them. What should I preserve?",
    "A seller and courier each deny holding my parcel. There is a tracking ID and a promise to deliver, but no signature.",
    "माझ्या मालकाने अनामत रक्कम परत दिली नाही. करार आणि घर सोडतानाचे फोटो आहेत. पुढे काय तपासावे?",
    "Our employees were promised different rates. Can I multiply my colleague's wage by my months of service to claim my own pay?",
]

SEALED = [
    "My housing society has two painters' quotations covering different numbers of rooms. Can their prices be compared?",
    "The agent says he has filed my claim. I have only a numbered slip, with no decision or amount. What can I say happened?",
    "Is a screenshot of the shop promising a reversal enough to mark the amount as received?",
    "Three friends jointly paid for a holiday. I have the hotel invoice in my name. Does that record who contributed what?",
    "माझ्या मोबाईलच्या दुरुस्तीचे बिल आहे पण पैसे दिल्याची पावती नाही. कोणती बाब अजून तपासायची आहे?",
]

FOLLOW_UP_HOLDOUT = [
    "The account statement shows a pending adjustment and the shop says it paid me. What should I check before treating the balance as settled?",
    "A supplier gave two competing quotes, one with installation and one without. Which comparison would be meaningful?",
    "I have a text from the representative with a ticket ID, but no copy of the form submitted to the authority. What can I confirm so far?",
    "We split three deposits. Only one lessee is named on the bank statement. Who should provide receipts?",
    "दुकानदाराने परतावा दिल्याचे सांगितले. बँकेच्या नोंदीत अजून रक्कम दिसत नाही. काय तपासावे?",
]

UNTOUCHED = [
    "The contractor's estimate mentions three doors but the delivery note only lists two. What is the best way to reconcile the difference?",
    "My school returned part of the deposit in cash. I signed a blank receipt. How should I record the outstanding amount?",
    "My neighbour sent me a photo of a water meter showing another address. Which evidence should I check before disputing the bill?",
    "माझी तक्रार पाठवल्याचे सांगितले पण माझ्याकडे कार्यालयाचा पोच क्रमांक नाही. कोणती नोंद मागावी?",
    "Maali ne ek invoice diya. Usme mazdoori hai aur saman bhi. Dono ke liye alag transfer hua tha. Records kaise milau?",
]

def main():
    config = load_settings()
    retrieval = PublicRetrieval(config.legal_corpus_path, config.embedding_model_path)
    groups = []
    for group, questions in (("regression", [q for q, _ in REGRESSIONS]), ("unseen", UNSEEN), ("holdout", HOLDOUT),
                             ("final-holdout", FINAL_HOLDOUT), ("release-holdout", RELEASE_HOLDOUT),
                             ("blind-review", BLIND_REVIEW), ("final-review", FINAL_REVIEW), ("sealed", SEALED),
                             ("follow-up-holdout", FOLLOW_UP_HOLDOUT), ("untouched", UNTOUCHED)):
        groups.extend({"name":f"{group}-{i+1}", "role":"citizen", "turns":[{"question":q}]} for i,q in enumerate(questions))
    groups.append({"name":"context-switch", "role":"citizen","turns":[{"question":q} for q in (
        REGRESSIONS[2][0], "Write me a refund email.", REGRESSIONS[3][0])]})
    output = evaluate(groups, retrieval, config, legal_aid.respond, advocate_research.respond)
    checks = {q: identify_matter(q).key == key for q, key in REGRESSIONS}
    actual = money_account("₹38,000 refund, ₹15,000 compensation and ₹5,000 litigation expenses")
    checks["Cumulative requested monetary relief"] = actual["total"] == ("INR",Decimal("58000"))
    for group, expected in (("regression-3","25,000.00"),("regression-4","44,000.00"),("holdout-2","56,250.00"),("holdout-3","30,000.00")):
        checks[group+" arithmetic"] = expected in next(row["answer"] for row in output["rows"] if row["group"] == group)
    answers = {row["group"]: row["answer"] for row in output["rows"]}
    checks["Missed delivery uses tracking without assuming an opened parcel"] = "tracking" in answers["regression-2"] and "opening" not in answers["regression-2"]
    checks["Contractual deadline does not trigger filing-limit advice"] = "Section 69" not in answers["regression-2"]
    checks["Unregistered provision explicitly declined"] = "could not be verified" in answers["unseen-18"]
    checks["Unallocated advance precludes a definite salary balance"] = "32,800" not in answers["final-holdout-2"]
    checks["Refund correspondence excludes the citizen's question"] = "What refund could I request" not in next(
        row["answer"] for row in output["rows"] if row["question"] == "Write me a refund email.")
    checks["A promised reversal requires evidence of the actual credit"] = "reached your account" in answers["sealed-3"]
    checks["Claim slip is separated from the decision"] = "verified acknowledgement can establish receipt" in answers["sealed-2"]
    checks["Shared payment requires records of actual contributions"] = "each person's contribution" in answers["sealed-4"]
    target = Path("data/final-qa/comprehensive/scenarios.json")
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps({"objective":checks,"responses":output},ensure_ascii=False,indent=2),encoding="utf-8")
    print(f"{sum(checks.values())}/{len(checks)} objective checks, {output['turns']} responses. Failures:", [key for key,result in checks.items() if not result])
    if not all(checks.values()):
        raise SystemExit(1)

if __name__ == "__main__":
    main()
