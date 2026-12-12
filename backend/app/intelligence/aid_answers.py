"""Plain-language responses based on the citizen's reported facts."""

import re

from .numbers import monetary_facts


def words(language, en, hi, mr, hinglish):
    return {"en": en, "hi": hi, "mr": mr, "hinglish": hinglish}[language]


# Each description represents an evidence task, never a legal conclusion. Only fixed descriptions are cached.
EVIDENCE_TASKS = {
    "credit": "Did the supplier offer store credit or another service instead of returning the money I paid? How do I verify an actual refund?",
    "repair_payment": "Which records distinguish the amount quoted for a repair, the final bill and the money actually paid?",
    "decision": "Does a letter confirming registration or acknowledgement of my complaint mean that my request was granted?",
    "redaction": "How should I redact personal identifiers before sharing a copy of evidence?",
    "boundary": "How can I compare a survey plan with a title deed and a disputed boundary marker?",
    "estimates": "Can conflicting quotes or two different repair estimates both be genuine?",
    "unsigned": "What does an unsigned receipt prove and how can I verify its issuer?",
    "shared_payment": "Does an invoice addressed to one person show each participant's actual contribution to a shared payment?",
}


def evidence_question(question, language, task=None):
    """Practical record handling when the requested legal rule is unavailable."""
    if task == "credit" or (
        re.search(r"\b(?:credit|voucher|offer\w*|screenshot|pending adjustment)\b|\bpromis\w*\s+(?:(?:a|the|me|us|an)\s+)?(?:refund|reversal|cash|money back)\b", question, re.I)
        and re.search(r"refund|reversal|cash|repaid|money back|paid me|settled", question, re.I)
    ) or re.search(r"(?:परतावा|धनवापसी).{0,110}(?:बँक|बैंक|खात)", question):
        return words(language, "Record an offer of credit separately from a refund received. Check whether you accepted it, what restrictions apply and whether money reached your account. Keep the offer and the payment statement when calculating the outstanding balance.",
                     "क्रेडिट के प्रस्ताव और मिली धनवापसी को अलग दर्ज करें। स्वीकृति, शर्तें और बैंक में जमा राशि जाँचें।",
                     "क्रेडिटची ऑफर आणि मिळालेला परतावा वेगवेगळा नोंदवा. स्वीकृती, अटी आणि खात्यात जमा रक्कम तपासा.",
                     "Credit offer aur received refund alag record karein. Acceptance, terms aur bank credit check karein.")
    if task == "repair_payment" or re.search(r"estimat\w*|quotation|\bquote\b", question, re.I) and re.search(r"paid|payment|actual|invoice|bill|nahi ki", question, re.I) or (
        re.search(r"दुरुस्ती|मरम्मत", question) and re.search(r"बिल", question) and re.search(r"पावती|रसीद|भुगतान", question)
    ):
        return words(language, "An estimate records proposed work and price. A final invoice records the amount billed. To establish payment, match the receipt or bank entry to the invoice. Keep all versions and check changes in work, parts and taxes before inferring an error or fabrication.",
                     "अनुमान में प्रस्तावित काम और कीमत होती है। अंतिम बिल माँगी गई राशि दिखाता है। भुगतान के लिए बिल को रसीद या बैंक प्रविष्टि से मिलाएँ। सभी प्रतियाँ रखें।",
                     "अंदाजपत्रकात प्रस्तावित काम व किंमत असते. अंतिम बिलात आकारलेली रक्कम दिसते. पैसे दिल्याची खात्री करण्यासाठी बिलाशी पावती किंवा बँक नोंद जुळवा. सर्व प्रती जपा.",
                     "Estimate proposed repair aur price dikhata hai. Final bill charged amount dikhata hai. Payment ke liye receipt ya bank entry bill se match karein. Estimate, job sheet aur bill sambhal kar rakhein.")
    if task == "decision" or (
        re.search(r"grievance|complaint|application|claim|form submitted", question, re.I)
        and re.search(r"registered|acknowledged|filed|receipt|numbered slip|ticket (?:id|number)", question, re.I)
        and re.search(r"relief|granted|approved|decision|order|prove|establish|confirm", question, re.I)
    ):
        return words(language, "Check who issued the slip and match its date and reference to the complaint or claim. A verified acknowledgement can establish receipt. A decision granting relief should identify the outcome, the authority and the date. Keep the slip and use its reference to ask for the status or decision.",
                     "पंजीकरण से आवेदन मिलने का पता चलता है। राहत के लिए निर्णय, अधिकारी और तारीख वाला अलग आदेश देखें। पावती के संदर्भ से आदेश माँगें।",
                     "नोंदणी म्हणजे विनंतीची पोच. दिलासा मंजूर झाल्याची खात्री करण्यासाठी निकाल, प्राधिकारी व तारीख असलेला स्वतंत्र निर्णय पहा. पोच क्रमांकावर निर्णय मागा.",
                     "Registration request ki receipt dikhata hai. Relief ke liye authority, date aur outcome wala order dekhein. Reference se decision maangein.")
    if task == "shared_payment" or (
        re.search(r"invoice|receipt|bill|bank statement", question, re.I)
        and re.search(r"joint\w* (?:paid|pay)|contribut\w*|shared payment|each person paid|who paid what|split.{0,30}deposit", question, re.I)
    ):
        return words(language, "The named record can help identify the transaction. To establish each person's contribution, match their own transfer or receipt to the total and reconcile any reimbursements. Ask the person who received each payment for written confirmation and record any unconfirmed shares separately.",
                     "बिल में विक्रेता की राशि और ग्राहक का नाम होता है। हर व्यक्ति का हिस्सा जानने के लिए उसका भुगतान या रसीद कुल राशि से मिलाएँ।",
                     "बिलात विक्रेत्याची आकारणी व ग्राहकाचे नाव असते. प्रत्येकाचा वाटा ठरवण्यासाठी त्याचे हस्तांतरण किंवा पावती एकूण रकमेबरोबर जुळवा.",
                     "Invoice mein seller ka charge aur customer ka naam hota hai. Har person ka transfer ya receipt total ke saath match karein.")
    if re.search(r"acknowledg\w*|पावती|रसीद", question, re.I) and re.search(r"prove|establish|which copy|जपून|कौन.{0,12}प्रति", question, re.I):
        return words(language, "Keep the original acknowledgement and a copy of what you submitted. Its reference and date can help establish receipt. Acknowledgement alone leaves the underlying issue, payment and final decision open. If details differ, keep both versions and ask the issuer for a written correction.", "मूल पावती और जमा की हुई प्रति रखें। तारीख और संदर्भ से प्राप्ति की पुष्टि हो सकती है। विवरण अलग हों तो दोनों प्रतियाँ रखें और लिखित सुधार माँगें।", "मूळ पावती आणि सादर केलेली प्रत दोन्ही जपा. तारीख व संदर्भ क्रमांकातून पावती कधी मिळाली हे तपासता येते. नावात किंवा इतर तपशिलात फरक असल्यास मूळ न बदलता जारीकर्त्याकडून लेखी दुरुस्ती मागा.", "Original acknowledgement aur submitted copy rakhein. Date aur reference receipt dikhate hain. Details alag hon to dono copies rakhein aur written correction maangein.")
    if task == "redaction" or re.search(r"\bredact|hide.{0,20}(?:name|identity)|anonymi[sz]", question, re.I):
        return words(language, "Keep the original privately. On a separate copy, remove unrelated names, account or patient identifiers, contact details and machine-readable codes. Check that the redacted text cannot be selected or recovered before sharing.", "मूल प्रति निजी रखें। साझा करने वाली प्रति से असंबंधित नाम, पहचान संख्या, संपर्क और कोड हटाएँ। जाँचें कि छिपा पाठ वापस पढ़ा नहीं जा सकता।", "मूळ प्रत खाजगी ठेवा. शेअर करायच्या प्रतीतून असंबंधित नावे, ओळख क्रमांक, संपर्क व कोड काढा. लपवलेला मजकूर परत वाचता येत नाही याची खात्री करा.", "Original private rakhein. Share karne wali copy se unrelated names, IDs, contact aur codes hata kar check karein ki hidden text recover na ho.")
    if task == "boundary" or re.search(r"\b(?:boundar\w*|plot|land parcel)\b", question, re.I) and re.search(r"survey|marker|deed|map", question, re.I):
        return words(language, "Compare the parcel and survey numbers, area and four boundaries in the deed with the dated survey plan. If the plan is missing, record where the marker now stands and request the official plan for that parcel. A moved marker alone cannot establish title.", "विलेख की भूखंड संख्या, क्षेत्रफल और चार सीमाएँ दिनांकित सर्वे नक्शे से मिलाएँ। नक्शा नहीं है तो वर्तमान निशान दर्ज करें और आधिकारिक नक्शा माँगें।", "दस्तऐवजातील गट क्रमांक, क्षेत्रफळ व चतुःसीमा दिनांकित मोजणी नकाशाशी जुळवा. नकाशा नसल्यास सध्याची खूण नोंदवा व अधिकृत नकाशा मागवा.", "Deed ka survey number, area aur boundaries dated survey map se compare karein. Map missing ho to current marker record karke official plan maangein.")
    if task == "estimates" or re.search(r"\b(?:estimates?|quotations?|quotes?)\b", question, re.I) and re.search(r"compar|contradict|differ|false|fabricat|cheaper|conflict", question, re.I):
        return words(language, "Different estimates can both be genuine. Compare the inspection date, item, work proposed, parts, labour and taxes line by line. Ask each issuer to explain any remaining difference. Price alone cannot establish falsity or the amount actually spent.", "अलग अनुमान दोनों सही हो सकते हैं। निरीक्षण की तारीख, काम, पुर्जे, श्रम और कर मिलाएँ। केवल कीमत से जालसाजी या वास्तविक खर्च साबित नहीं होता।", "दोन्ही अंदाज खरे असू शकतात. तारीख, काम, सुटे भाग, मजुरी व कर जुळवा. केवळ किमतीवरून बनावटपणा किंवा प्रत्यक्ष खर्च ठरत नाही.", "Dono estimates genuine ho sakte hain. Date, work, parts, labour aur tax compare karein. Price akela falsity ya actual expense prove nahi karta.")
    if task == "unsigned" or re.search(r"receipt|invoice|acknowledg", question, re.I) and re.search(r"no signature|unsigned|not signed", question, re.I):
        return words(language, "An unsigned record shows the details printed on it. On its own it leaves the issuer, acceptance and payment open to verification. Match the date, reference and amount to the bank entry, order and correspondence, and ask the issuer to confirm its copy.", "बिना हस्ताक्षर के रिकॉर्ड में लिखे विवरण दिखते हैं। जारीकर्ता, स्वीकृति और भुगतान की पुष्टि के लिए बैंक प्रविष्टि, ऑर्डर और पत्राचार मिलाएँ।", "स्वाक्षरी नसलेल्या नोंदीत छापलेले तपशील दिसतात. जारीकर्ता, स्वीकृती व रक्कम तपासण्यासाठी बँक नोंद, ऑर्डर व पत्रव्यवहार जुळवा.", "Unsigned record par printed details milti hain. Issuer, acceptance aur payment verify karne ke liye bank entry, order aur messages compare karein.")
    return ""


def limited_account_answer(question, language):
    """Answer evidence and reconciliation questions using only the current speaker's statements."""
    sentences = re.split(r"(?<=[.!?।])\s+|\n+", question.strip())
    statements = [text.strip() for text in sentences if text.strip()
                  and not text.endswith("?") and not re.match(r"(?:what|which|why|how|can|could|explain|does|should)\b", text, re.I)]
    if not statements or re.match(r"\s*(?:suppose|assume|imagine|what if|hypothetically)\b", question, re.I):
        return ""
    # Preserve the original wording, including uncertainty and the identity of the speaker.
    account = " ".join(statements)[:450]
    caption = words(language, "Reported account", "आपका विवरण", "तुमचे म्हणणे", "Aapka bataya hua account")
    if re.search(r"record|receip|register|bill|statement|agreement|signed|proof|contradict|evidence|establish|नोंद|रसीद", question, re.I):
        step = words(language, "For each record, identify its author, date and exactly what it records. Match the transaction reference, quantity and time before treating two entries as inconsistent. Ask the issuer to explain any difference. A missing entry alone leaves what happened unresolved.", "हर रिकॉर्ड का लेखक, तारीख और उसमें दर्ज बात पहचानें। विरोध मानने से पहले संदर्भ, मात्रा और समय मिलाएँ। अंतर पर जारीकर्ता से स्पष्टीकरण माँगें।", "प्रत्येक नोंद कोणी, कधी व कशासाठी केली ते पहा. विसंगती ठरवण्यापूर्वी संदर्भ, प्रमाण व वेळ जुळवा. उरलेला फरक जारीकर्त्याकडून स्पष्ट करून घ्या.", "Har record ka issuer, date aur entry ka meaning dekhein. References, quantity aur time match karein. Difference rahe to issuer se clarification maangein.")
    elif re.search(r"refund|paid|payment|deduct|credit|शुल्क|परत|भुगतान|पैसे|रकम|वेतन", question, re.I):
        step = words(language, "Start with the dated payment entry. Identify the payer, recipient, amount and reference. Compare it with the amount agreed and any work or service actually supplied. Ask for an itemized calculation of the difference before claiming a balance.", "तारीख वाली भुगतान प्रविष्टि से शुरू करें। भुगतानकर्ता, प्राप्तकर्ता, राशि और संदर्भ पहचानें। तय राशि और मिली सेवा से मिलाएँ। बाकी का मदवार हिसाब माँगें।", "दिनांकित व्यवहारापासून सुरुवात करा. देणारा, घेणारा, रक्कम व संदर्भ ओळखा. ठरलेले शुल्क व प्रत्यक्ष मिळालेली सेवा यांची तुलना करा. परतावा मागण्यापूर्वी फरकाचा लेखी हिशेब मागा.", "Dated transaction se shuru karein. Payer, recipient, amount aur reference dekhein. Agreed amount aur actual service se compare karke itemized hisaab maangein.")
    else:
        return ""
    return step + "\n\n" + caption + " — “" + account + "”"


def technical_answer(memory, language):
    independent = memory["documents"].get("independent_report", {})
    if independent.get("state") != "reported":
        return ""
    fault = independent.get("fault", "")
    label = {"hi": "चार्जिंग कंट्रोलर", "mr": "चार्जिंग नियंत्रक"}.get(language, fault) if fault.lower() == "charging controller" else fault
    result = words(language,
        f"You report that an independent examination found {'a faulty ' + label if label else 'a fault'}.",
        f"आपके अनुसार स्वतंत्र जाँच में {label or 'उपकरण'} में खराबी मिली।",
        f"तुमच्या म्हणण्यानुसार स्वतंत्र तपासणीत {label + ' या भागात' if label else 'उपकरणात'} दोष सापडला.",
        f"Aapke mutabik independent examination mein {label or 'device'} mein fault mila.")
    if independent.get("no_damage"):
        result += " " + words(language,
            "The examiner found no physical damage within the scope of the inspection. That weakens the company's stated reason if both examinations cover the same parts and tests. It leaves other kinds of damage or untested areas unresolved.",
            "जाँच के दायरे में भौतिक नुकसान नहीं मिला। दोनों जाँचों में वही हिस्से और परीक्षण शामिल हों तो यह कंपनी के कारण को कमज़ोर करता है। दूसरे हिस्सों या तरह के नुकसान पर निष्कर्ष बाकी है।",
            "तपासलेल्या भागांत बाहेरून झालेले किंवा इतर भौतिक नुकसान दिसले नाही, असे अहवालात नमूद आहे. कंपनीने ज्या भागाबद्दल आक्षेप घेतला, तोच भाग तपासला असेल तर हा निष्कर्ष तुमच्या बाजूला मदत करतो. न तपासलेल्या भागांबद्दल अजून खात्री नाही.",
            "Inspection ke scope mein physical damage nahi mila. Agar dono inspections ke tests aur parts same the, to company ka reason kamzor ho sakta hai. Baaki parts ya damage ke types par sawaal abhi khula hai.")
    provider_missing = memory["documents"].get("provider_report", {}).get("state") == "missing"
    request = words(language,
        "You said the manufacturer's diagnostic report was still missing. Ask for it separately, including its photos and the warranty clause used. Share the independent findings and ask for written reconsideration.",
        "आपने बताया कि निर्माता की रिपोर्ट अब भी नहीं मिली। उससे रिपोर्ट, तस्वीरें और लागू वारंटी शर्त अलग से माँगें। स्वतंत्र निष्कर्ष भेजकर लिखित पुनर्विचार माँगें।",
        "कंपनीचा तपासणी अहवाल अजून मिळालेला नाही, असे तुम्ही सांगितले. तो अहवाल, फोटो आणि कंपनीने वापरलेली वॉरंटीची अट वेगळी मागा. स्वतंत्र अहवाल पाठवून निर्णयाचा लेखी फेरविचार मागा.",
        "Aapne kaha company ki report abhi nahi mili. Report, photos aur warranty clause alag se maangein. Independent findings bhejkar written reconsideration maangein.") if provider_missing else words(language,
        "Keep the signed report and ask the warranty provider in writing how its tests and exclusion compare with the independent findings.",
        "हस्ताक्षरित रिपोर्ट रखें और कंपनी से दोनों जाँचों की तुलना लिखकर माँगें।",
        "स्वाक्षरी केलेला अहवाल जतन करा आणि कंपनीने केलेली चाचणी व वापरलेली वॉरंटीची अट लेखी मागा.",
        "Signed report save karein aur company se apne tests aur warranty clause ka written jawab maangein.")
    return result + "\n\n" + request


def missing_answer(memory, language):
    visits = memory["visits"]
    visit_text = f"You already visited the service centre {visits}. " if visits else ""
    photos = memory["documents"].get("provider_photos", {}).get("state") == "missing"
    return words(language,
        f"{visit_text}The company has yet to provide its diagnostic report{' or photographs' if photos else ''}, according to your account. The physical-damage explanation is still the company's position. Put both dates and job numbers in one written follow-up if you have them. Ask for the dated report, supporting photos, the exact warranty exclusion and a final written decision.",
        "आपके अनुसार कंपनी की जाँच रिपोर्ट अभी नहीं मिली। अपनी सर्विस विज़िट की तारीख और जॉब नंबर के साथ रिपोर्ट, तस्वीरें, वारंटी की शर्त और अंतिम लिखित निर्णय माँगें।",
        "तुमच्या म्हणण्यानुसार कंपनीचा तपासणी अहवाल अजून मिळालेला नाही. सर्व्हिसला गेल्याच्या तारखा व जॉब क्रमांक लिहून अहवाल, फोटो, वॉरंटीची नेमकी अट आणि अंतिम लेखी निर्णय मागा.",
        "Aapke mutabik company ki diagnostic report abhi nahi mili. Service visits ki dates aur job numbers ke saath report, photos, exact warranty clause aur final written decision maangein.")


def opening_answer(memory, language):
    purchase = memory["amounts"].get("purchase", {})
    timing = memory["elapsed"]
    if not (purchase or timing):
        return ""
    parts = []
    if purchase and not purchase.get("alternative"):
        parts.append(f"You report paying {purchase['text']}.")
    if timing:
        parts.append(f"You say the fault appeared {timing}; that makes the first dated record of the fault useful to preserve.")
    if language != "en":
        return words(language, "", "बिल और खराबी की पहली तारीख वाला प्रमाण रखें। कंपनी का कारण उसकी वारंटी शर्त और जाँच से मिलाएँ।",
                     "बिल आणि दोष प्रथम दिसल्याची दिनांकित नोंद जतन करा. कंपनीचे कारण वॉरंटीच्या अटी आणि तपासणीशी जुळते का ते पाहा.",
                     "Invoice aur fault ki pehli dated record save karein. Company ka reason warranty clause aur test se compare karein.")
    return " ".join(parts)


PURCHASE = re.compile(r"\b(?:bought|purchased|ordered)\s+(?:an?\s+|the\s+)?([\w-]+(?:\s+(?!for\b|in\b|on\b|from\b|at\b|and\b)[\w-]+){0,3})", re.I)
REMEDY = re.compile(r"\b(?:replacement|refund|repair)\b", re.I)


def complaint(question, memory, topic, language):
    """Draft correspondence. Amounts sought remain distinct from amounts paid."""
    if topic not in ("consumer", "rental", "contract"):
        return ""
    remedies = list(dict.fromkeys(REMEDY.findall(question.lower())))
    amount = memory["amounts"].get("purchase" if topic == "consumer" else "deposit", {})
    refund = next((raw for raw, _, purpose in monetary_facts(question) if purpose == "refund"), "")
    has_amount = amount and not amount.get("alternative")
    alternative = refund or (amount["text"] if has_amount else "[amount being requested]")
    facts = memory["facts"]
    if topic == "consumer" and facts:
        from .matter import identify_matter
        statements = (sentence.strip() for row in facts[-3:] for sentence in re.split(r"(?<=[.!?])\s+", row["account"]))
        account = "\n".join(dict.fromkeys(sentence for sentence in statements if sentence and not sentence.endswith("?")))
        matter = identify_matter(account)
        if matter.key == "consumer":
            request = words(language, "Please review these records and confirm your proposed resolution in writing.", "कृपया इन तथ्यों की जाँच करके लिखित उत्तर दें।", "कृपया या नोंदी तपासून आपला निर्णय लेखी कळवा.", "Kripya records dekh kar apna faisla likhit mein dein.")
            if "refund" in remedies:
                request = words(language, "I request a refund. Please confirm the amount, basis and payment date in writing.", "मैं धनवापसी का अनुरोध करता हूँ। कृपया राशि, आधार और तारीख लिखकर भेजें।", "मला परतावा हवा आहे. कृपया रक्कम, आधार आणि तारीख लेखी कळवा.", "Mujhe refund chahiye. Amount, basis aur payment date likh kar dein.")
            return "\n\n".join((words(language, "Subject — " + matter.title, "विषय — शिकायत और समाधान का अनुरोध", "विषय — तक्रार आणि निराकरणाची विनंती", "Subject — Complaint aur resolution request"), account, request))
    product = next((match[1] for row in facts if (match := PURCHASE.search(row["account"]))), "[product and model]")
    timing = memory["elapsed"] or "[when the fault first appeared]"
    mention_damage = any(re.search(r"\b(?:suspect\w*|alleg\w*|claims?)\b.{0,32}\b(?:physical )?damage\b", row["account"], re.I) for row in facts)
    visits = memory["visits"]
    documents = memory["documents"]
    independent = documents.get("independent_report", {})
    if topic == "rental":
        subject = "Request for return of security deposit"
        greeting = "Dear [landlord or property manager],"
        paragraphs = [f"I am writing about the security deposit for [property address]. The amount paid was {amount['text'] if has_amount else '[deposit paid]'}. Please return the amount due and confirm the payment date.",
                      "If you propose any deductions, please send a written itemized breakdown, the clause relied on and the relevant dated inspection records or invoices."]
    elif topic == "contract":
        subject = "Request to resolve a contractual dispute"
        greeting = "Dear [other party],"
        paragraphs = ["I am writing about [agreement and date]. I understand that [obligation in the agreement] applies. My concern is [what happened, when, and how it differs from the agreement].",
                      "Please confirm your position in writing and propose how you will address [requested outcome]."]
    else:
        subject = f"Warranty complaint about {product}"
        greeting = "Dear [manufacturer or customer support team],"
        product_entry = '[product and model]' if product.startswith('[') else f'{"an" if product[0].lower() in "aeiou" else "a"} {product} [model]'
        paragraphs = [f"I purchased {product_entry} on [purchase date] under invoice [invoice number]{' for ' + amount['text'] if has_amount else ''}. The fault began {timing}. [Brief description of the symptoms.]"]
        if visits:
            paragraphs.append(f"I visited your service centre {visits} [dates and job numbers].")
        if mention_damage:
            paragraphs.append("I was informed that warranty service was being refused because physical damage was suspected.")
        if documents.get("provider_report", {}).get("state") == "missing":
            paragraphs.append("I have yet to receive the company's diagnostic report" + (" or photographs." if documents.get("provider_photos", {}).get("state") == "missing" else "."))
        if independent.get("state") == "reported":
            detail = f" identified a faulty {independent['fault']}" if independent.get("fault") else " reported a fault"
            paragraphs.append("An independent examination" + detail + (" and found no physical damage within the scope of its inspection." if independent.get("no_damage") else "."))
        main = {"replacement": "Please replace the product under the warranty", "refund": f"Please refund {alternative}",
                "repair": "Please repair the product under the warranty"}
        relief = main[remedies[0]] if remedies else "Please confirm how you will resolve the warranty claim"
        if len(remedies) > 1:
            second = {"replacement": "offer a replacement", "refund": f"provide {'a full ' if 'full refund' in question.lower() else 'a '}refund of {alternative}", "repair": "carry out a warranty repair"}
            relief += f". If that remedy is unavailable, please {second[remedies[1]]}"
        paragraphs.append(relief + ". If you maintain the refusal, please send the dated findings, supporting photographs and the exact warranty exclusion relied upon.")
    sign_off = "Please reply in writing to [email or phone].\n\nRegards,\n[Your name]"
    if language != "en":
        if topic == "consumer":
            return words(language, "",
                f"विषय — वारंटी की शिकायत\n\nप्रिय ग्राहक सेवा दल,\n\nमैंने [खरीद की तारीख] को {product} खरीदा। बिल संख्या [संख्या] है। [खराबी और पहली बार दिखने की तारीख लिखें।]\n\nकृपया [माँगा गया समाधान] दें। यदि आप वारंटी सेवा अस्वीकार करते हैं, तो जाँच रिपोर्ट, तस्वीरें और वारंटी की लागू शर्त लिखकर भेजें।\n\nधन्यवाद,\n[नाम और संपर्क]",
                f"विषय — वॉरंटीबद्दल तक्रार\n\nप्रिय ग्राहक सेवा पथक,\n\nमी [खरेदीची तारीख] रोजी {product} विकत घेतले. बिल क्रमांक [क्रमांक] आहे. [दोष आणि तो प्रथम कधी दिसला ते लिहा.]\n\nकृपया [अपेक्षित उपाय] द्या. वॉरंटी सेवा नाकारल्यास तपासणी अहवाल, फोटो आणि लागू असलेली वॉरंटीची अट लेखी पाठवा.\n\nधन्यवाद,\n[नाव आणि संपर्क]",
                f"Subject — Warranty complaint\n\nDear Customer Support,\n\nMaine [purchase date] ko {product} kharida. Invoice [number] hai. [Fault aur uski pehli date likhein.]\n\nKripya [requested remedy] dein. Agar warranty reject karte hain to diagnostic report, photos aur warranty clause likhkar bhejein.\n\nRegards,\n[Naam aur contact]")
    if re.search(r"\b(?:formal letter|legal notice)\b", question, re.I):
        return "**Working correspondence for review**\n\n[Sender name and address]\n[Date]\n[Recipient name and address]\n\n" + "\n\n".join([f"**Subject — {subject}**", greeting, *paragraphs, sign_off])
    return "\n\n".join([f"**Subject — {subject}**", greeting, *paragraphs, sign_off])
