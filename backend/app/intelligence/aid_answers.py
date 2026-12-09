"""Plain-language responses based on the citizen's reported facts."""

import re

from .numbers import monetary_facts


def words(language, en, hi, mr, hinglish):
    return {"en": en, "hi": hi, "mr": mr, "hinglish": hinglish}[language]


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
