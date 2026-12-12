"""Practical complaint steps based on locally reported facts and registered guidance."""

import re

from ..legal.grievances import grievance_sources
from .aid_answers import words
from .numbers import AMOUNT

FRAUD = re.compile(
    r"unauthori[sz]ed (?:bank |account |card |upi )?(?:transfer|transaction|payment|debit)|(?:upi|bank|online|money).{0,45}(?:fraud|scam)"
    r"|(?:fraud|scam).{0,40}(?:upi|bank|online|money)|(?:ऑनलाइन|यूपीआई|बैंक).{0,25}(?:धोखाधड़ी|फसवणूक)"
    r"|\b(?:payment|debit|transfer|transaction)\b[^.!?]{0,60}\bi (?:did not|didn['’]t|never) (?:make|authori[sz]e|approve|recognize|recognise)",
    re.I,
)
FRAUD_DENIAL = re.compile(r"\b(?:no (?:suspected )?(?:fraud|scam|unauthori[sz]ed (?:debit|payment|transaction))|(?:it is|it.s|this is) not (?:a )?(?:fraud|scam))\b", re.I)
UPI = re.compile(r"\bupi\b|यूपीआई|यूपीआय", re.I)
SETUP = re.compile(r"\b(?:register\w*|creat\w*|set(?:ting)? up|link\w*|activat\w*|verif\w*|fetch\w*|upi (?:id|pin)|account not found|"
                   r"add (?:my |the |a )?(?:bank )?account|(?:new|changed) sim|otp|kyc)\b", re.I)
TRANSACTION = re.compile(
    r"\b(?:debited|duplicate debit|(?:payment|transfer|transaction)\s+(?:(?:is|was|has been)\s+)?(?:failed|pending|stuck|declined|reversed)|"
    r"(?:failed|pending|stuck|duplicate)\s+(?:upi\s+)?(?:payment|transaction|transfer)|"
    r"(?:payment|transfer|transaction)\b[^.!?]{0,50}\b(?:pending|stuck|declined|failed)\b|"
    r"(?:merchant|recipient|beneficiary)\b[^.!?]{0,35}\b(?:didn.t|not|never|hasn.t)\b|utr|rrn)\b", re.I)
AIRTEL = re.compile(r"\bairtel (?:payments? bank|bank)\b", re.I)
REPEATED = re.compile(r"\b(?:same (?:steps|troubleshooting)|keeps? (?:suggesting|telling|saying)|already (?:tried|complained|contacted)|"
                      r"complaint (?:number|reference|ticket)|service request|no (?:reply|response)|closed.{0,20}ticket)\b", re.I)
OPENING = re.compile(r"\b(?:open(?:ed|ing)?|activat(?:ed|ing)|set up)\b.{0,55}\baccount\b|\baccount.opening\b", re.I)
ESCALATION = re.compile(r"\b(?:already complained|service request|complaint (?:ticket|number|reference)|escalat\w*|no (?:reply|response))\b", re.I)


def financial_fraud(text):
    return bool(FRAUD.search(FRAUD_DENIAL.sub("", text)))


def current_bank_context(question, history):
    """Retain only the current banking exchange after the most recent topic switch."""
    from .conversation import explicit_topic

    if OPENING.search(question) or TRANSACTION.search(question) and UPI.search(question):
        return question
    context = [question]
    for turn in reversed(history[-5:]):
        domain = turn.get("domain") or turn.get("response", {}).get("topic") or explicit_topic(turn["question"])
        if domain != "banking":
            break
        context.append(turn["question"])
        if OPENING.search(turn["question"]):
            break
    return "\n".join(reversed(context))


def opening_payment(text):
    amounts = {match[0] for clause in re.split(r"[.!?\n]", text)
               if OPENING.search(clause) and re.search(r"\b(?:paid|paying|charged|collected)\b", clause, re.I)
               for match in AMOUNT.finditer(clause)}
    return next(iter(amounts)) if len(amounts) == 1 else ""


def banking_steps(retrieval, latest, context, language="en"):
    upi = bool(UPI.search(context))
    transaction = upi and bool(TRANSACTION.search(latest) or not SETUP.search(latest) and TRANSACTION.search(context))
    setup = upi and not transaction and bool(SETUP.search(context))
    bank_sources = grievance_sources(retrieval, "banking")
    provider = grievance_sources(retrieval, "airtel") if AIRTEL.search(context) else []
    upi_sources = grievance_sources(retrieval, "upi_transaction" if transaction else "upi_setup") if (setup or transaction) else []
    bank = "Airtel Payments Bank" if AIRTEL.search(context) else words(language, "your bank", "अपने बैंक", "तुमच्या बँके", "apne bank")
    parts = []
    followup = latest != context and not (SETUP.search(latest) or TRANSACTION.search(latest)) and ESCALATION.search(latest)
    if followup:
        parts.append(words(language,
            f"Follow up on the existing complaint with {bank}. Forward the reference, date, last reply and unresolved error to its grievance or nodal officer. Ask for a written decision and a date for resolution.",
            f"{bank} में पुरानी शिकायत आगे बढ़ाएँ। शिकायत संख्या, तारीख, पिछला जवाब और बाकी समस्या शिकायत या नोडल अधिकारी को भेजें। लिखित निर्णय और समाधान की तारीख माँगें।",
            f"{bank}कडे आधीची तक्रार पुढे न्या. क्रमांक, तारीख, शेवटचे उत्तर आणि न सुटलेली समस्या तक्रार किंवा नोडल अधिकाऱ्याला पाठवा. लेखी निर्णय आणि निराकरणाची तारीख मागा.",
            f"{bank} mein existing complaint ko follow up karein. Reference, date, last reply aur unresolved error grievance ya nodal officer ko bhejein. Written decision aur resolution date maangein."))
    elif transaction:
        parts.append(words(language,
            "Open the UPI app’s transaction history, choose the affected payment and raise a complaint there. Give your bank the transaction reference, date, amount and status. Check the statement for a reversal before making the payment again.",
            "UPI ऐप के लेनदेन इतिहास में संबंधित भुगतान चुनकर शिकायत दर्ज करें। बैंक को संदर्भ संख्या, तारीख, राशि और स्थिति दें। दोबारा भुगतान करने से पहले स्टेटमेंट में वापसी जाँचें।",
            "UPI ॲपच्या व्यवहार इतिहासात संबंधित पेमेंट निवडून तक्रार नोंदवा. बँकेला व्यवहार क्रमांक, तारीख, रक्कम आणि स्थिती द्या. पुन्हा पैसे देण्यापूर्वी खात्यात परतावा तपासा.",
            "UPI app ki history mein payment chun kar complaint karein. Bank ko transaction reference, date, amount aur status dein. Dobara payment se pehle statement mein reversal check karein."))
    elif setup:
        parts.append(words(language,
            f"Ask {bank} for a written service complaint about UPI ID creation. Include the app, the failing step, the exact error and the troubleshooting already tried. Ask the bank to check account activation, UPI eligibility and the registered mobile number. If it is a third-party app, raise the setup issue with that app as well.",
            f"UPI ID बनाने में आ रही समस्या की लिखित शिकायत {bank} में दर्ज करें। ऐप, अटका हुआ चरण, त्रुटि और पहले आज़माए उपाय लिखें। खाता सक्रिय है या नहीं, UPI पात्रता और पंजीकृत मोबाइल नंबर जाँचने को कहें। दूसरे ऐप का इस्तेमाल किया है तो वहाँ भी शिकायत दें।",
            f"UPI ID तयार होत नसल्याची लेखी तक्रार {bank}कडे नोंदवा. ॲप, अडलेली पायरी, त्रुटी आणि आधी केलेले उपाय नमूद करा. खाते सक्रिय आहे का, UPI पात्रता आणि नोंदणीकृत मोबाइल क्रमांक तपासण्यास सांगा. दुसरे ॲप असल्यास तिथेही तक्रार नोंदवा.",
            f"UPI ID setup ki written complaint {bank} mein dein. App, failing step, exact error aur pehle try kiye steps likhein. Account activation, UPI eligibility aur registered mobile check karwayein. Agar third-party app hai to wahan bhi setup issue report karein."))
    else:
        parts.append(words(language,
            f"File a written complaint with {bank} and ask for a complaint reference and a written decision. Describe the service or charge in dispute, when it happened and the correction you want.",
            f"{bank} में लिखित शिकायत दें और शिकायत संख्या तथा लिखित जवाब माँगें। विवादित सेवा या शुल्क, तारीख और अपेक्षित सुधार बताएं।",
            f"{bank}कडे लेखी तक्रार करून तक्रार क्रमांक आणि लेखी उत्तर मागा. सेवेचा किंवा शुल्काचा तपशील, तारीख आणि अपेक्षित सुधारणा सांगा.",
            f"{bank} mein written complaint dein. Complaint number, written decision, disputed service ya charge, date aur chahiye woh correction likhein."))
    if not followup and (setup or REPEATED.search(context)):
        parts.append(words(language,
            "Keep the service request number. If support repeats the same steps without resolving the issue, forward the existing ticket to the bank’s grievance or nodal officer and request a written resolution.",
            "सेवा अनुरोध संख्या रखें। वही उपाय दोहराए जाएँ और समस्या बनी रहे तो पुरानी शिकायत बैंक के शिकायत या नोडल अधिकारी को भेजकर लिखित जवाब माँगें।",
            "सेवा विनंती क्रमांक जतन करा. तेच उपाय पुन्हा सांगितले तरी प्रश्न सुटला नाही, तर जुनी तक्रार बँकेच्या तक्रार किंवा नोडल अधिकाऱ्याकडे पाठवून लेखी उत्तर मागा.",
            "Service request number rakhein. Wahi steps repeat ho rahe hain to existing ticket bank ke grievance ya nodal officer ko escalate karke written resolution maangein."))
    if provider and language == "en" and re.search(r"principal nodal officer", provider[0]["excerpt"], re.I):
        parts[-1] += " The bank lists a Nodal Officer and a Principal Nodal Officer for successive escalations."
    if (not followup or re.search(r"\b(?:fee|deposit|charge|paid)\b", latest, re.I)) and (amount := opening_payment(context)):
        parts.append(words(language,
            f"Ask for the receipt and statement entry for the reported {amount}. Check whether it was credited as an opening deposit or collected as a fee. If the bank treats it as a fee, ask for the applicable charge schedule and a correction if the charge was wrong.",
            f"बताए गए {amount} की रसीद और स्टेटमेंट एंट्री माँगें। जाँचें कि रकम जमा के रूप में खाते में आई या शुल्क लिया गया। शुल्क हो तो लागू शुल्क सूची और गलत वसूली के सुधार की माँग करें।",
            f"सांगितलेल्या {amount} ची पावती आणि स्टेटमेंटमधील नोंद मागा. रक्कम खात्यात जमा झाली की शुल्क आकारले, हे तपासा. शुल्क असल्यास लागू शुल्कपत्रक आणि चुकीच्या आकारणीची दुरुस्ती मागा.",
            f"Bataye gaye {amount} ki receipt aur statement entry maangein. Dekhein opening deposit credit hua ya fee li gayi. Fee ho to charge schedule aur galat charge ki correction maangein."))
    if bank_sources:
        parts.append(words(language,
            "If the bank’s written reply is unsatisfactory, or it has not replied within 30 days of receiving the complaint (or a longer applicable RBI, NPCI or card-network period), check eligibility and file through RBI’s Complaint Management System (cms.rbi.org.in).",
            "बैंक का लिखित जवाब असंतोषजनक हो, या शिकायत मिलने के 30 दिन के भीतर जवाब न आए (या लागू RBI, NPCI या कार्ड नेटवर्क की लंबी अवधि बीत जाए), तो पात्रता जाँचकर RBI CMS (cms.rbi.org.in) में शिकायत करें।",
            "बँकेचे लेखी उत्तर समाधानकारक नसल्यास, किंवा तक्रार मिळाल्यापासून 30 दिवसांत उत्तर न आल्यास (लागू RBI, NPCI किंवा कार्ड नेटवर्कची मुदत जास्त असल्यास ती पूर्ण झाल्यावर), पात्रता तपासून RBI CMS (cms.rbi.org.in) वर तक्रार करा.",
            "Bank ka written reply unsatisfactory ho ya complaint receive hone ke 30 din tak reply na aaye (applicable RBI, NPCI ya card-network period bada ho to uske baad), eligibility check karke RBI CMS (cms.rbi.org.in) par complaint karein."))
    if setup and not followup and not re.search(r"\b(?:error code|says|shows|message:)\b", latest, re.I):
        parts.append(words(language,
            "Which app are you using, and does it fail at mobile verification, account linking or UPI ID creation? Share only the error text, with private details removed.",
            "कौन-सा ऐप है और समस्या मोबाइल सत्यापन, खाता जोड़ने या UPI ID बनाने के समय आती है? निजी जानकारी हटाकर केवल त्रुटि का संदेश बताएं।",
            "कोणते ॲप वापरता आणि मोबाइल पडताळणी, खाते जोडणी की UPI ID तयार करताना अडते? वैयक्तिक माहिती काढून फक्त त्रुटीचा संदेश सांगा.",
            "Kaunsa app hai aur failure mobile verification, account linking ya UPI ID banate waqt aata hai? Private details hata kar sirf error text batayein."))
    return "\n\n".join(parts), [*provider, *upi_sources, *bank_sources]


def wages_steps(retrieval, text, language="en"):
    if not re.search(r"\b(?:salary|wages?|payroll|paycheques?|paychecks?)\b|वेतन|पगार", text, re.I):
        return "", []
    sources = grievance_sources(retrieval, "employment")
    body = words(language,
        "List each unpaid pay period, the agreed payday, wages due and actual bank credits. Send payroll or HR a written request for an itemized reconciliation and a payment date. Keep the appointment letter, payslips and attendance records.",
        "हर बकाया वेतन अवधि, तय भुगतान तारीख, देय राशि और बैंक में आई रकम लिखें। HR या पेरोल से लिखित हिसाब और भुगतान तारीख माँगें। नियुक्ति पत्र, वेतन पर्ची और हाज़िरी रखें।",
        "प्रत्येक थकीत वेतन कालावधी, ठरलेली देय तारीख, देय रक्कम आणि खात्यात जमा झालेली रक्कम लिहा. HR किंवा पेरोलकडे लेखी हिशेब आणि देय तारीख मागा. नियुक्तीपत्र, वेतन पावत्या आणि हजेरी जतन करा.",
        "Har unpaid pay period, agreed payday, due salary aur actual bank credit likhein. HR ya payroll se written reconciliation aur payment date maangein. Appointment letter, payslips aur attendance records save karein.")
    if sources:
        body += "\n\n" + words(language,
            "If it remains unpaid, check the appropriate labour department and the Ministry’s SAMADHAN directory for delayed-wage complaints. The correct authority depends on your work location, employer and employment arrangement.",
            "भुगतान नहीं हो तो श्रम विभाग और SAMADHAN निर्देशिका में वेतन देरी की शिकायत का रास्ता देखें। सही प्राधिकरण कार्यस्थल, नियोक्ता और नौकरी की व्यवस्था पर निर्भर है।",
            "वेतन न मिळाल्यास कामगार विभाग आणि SAMADHAN निर्देशिकेत विलंबित वेतनाची तक्रार कुठे करावी ते तपासा. योग्य प्राधिकरण कामाचे ठिकाण, नियोक्ता आणि रोजगाराच्या स्वरूपावर अवलंबून आहे.",
            "Payment na mile to labour department aur SAMADHAN directory mein delayed wages ki complaint ka route dekhein. Sahi authority work location, employer aur employment arrangement par depend karti hai.")
    else:
        body += "\n\n" + words(language,
            "If it remains unpaid, ask the labour department for your place of work which authority covers your employment arrangement.",
            "भुगतान न हो तो कार्यस्थल के श्रम विभाग से पूछें कि आपकी नौकरी के लिए कौन-सा प्राधिकरण सही है।",
            "वेतन न मिळाल्यास कामाच्या ठिकाणच्या कामगार विभागाकडे तुमच्या रोजगारासाठी योग्य प्राधिकरण विचारा.",
            "Payment na mile to work location ke labour department se apni employment arrangement ke liye sahi authority poochhein.")
    return body + "\n\n" + words(language, "Where do you work, and which pay periods are still unpaid?",
        "आप कहाँ काम करते हैं और किन अवधियों का वेतन बाकी है?", "कामाचे ठिकाण कुठे आहे आणि कोणत्या कालावधीचे वेतन बाकी आहे?",
        "Kaam kahan hai aur kaun se pay periods abhi unpaid hain?"), sources
