"""Shared local understanding and safety guidance for conversational entry points."""

import logging
import re
import unicodedata
from dataclasses import dataclass

from ..legal.grievances import grievance_sources
from .aid_answers import words
from .interview import URGENT
from .numbers import AMOUNT

logger = logging.getLogger("uvicorn.error.legalcase.chat")

THREAT = re.compile(r"threaten|threten|blackmail|blackm[ae]il|blakmail|sextort|extort|dhamk|धमक|धमकी|ब्लॅकमेल|ब्लैकमेल|खंडणी|जबरन")
DEMAND = re.compile(r"unless|if i don.t|demand|want.{0,13}(?:money|payment)|(?:send|pay).{0,22}(?:money|₹|inr|rs\.?|lakh|lakhs|[0-9])|paise|paisa|पैसे|रुपये|रक्कम|खंडणी")
DISCLOSURE = re.compile(r"leak|post|publish|spread|share|upload|send\b[^.!?]{0,55}\bto\b|pass\b[^.!?]{0,55}\baround\b|circulat|expos|viral|लीक|व्हायरल|वायरल|प्रसारित|टाकणार|फैला")
MEDIA = re.compile(r"images?|photos?|pics?|videos?|recordings?|nudes?|चित्र|तस्वीर|फोटो|व्हिडिओ|वीडियो|चित्रफीत")
PRIVATE = re.compile(r"private|personal|intimate|explicit|nudes?|निजी|खासगी|वैयक्तिक|अश्लील")
ONLINE = re.compile(r"whats\s?app|watsapp|instagram|telegram|online|internet|social media|e-?mail|account|profile|group chat|cyber|ऑनलाइन|व्हॉट्सॲप|व्हाट्सऐप|इंस्टाग्राम")
FAMILY = re.compile(r"\b(?:partner|spouse|husband|wife|boyfriend|girlfriend|father|mother|family member|pati|navra)\b|पति|पत्नी|नवरा|बायको|जोडीदार|घरच[ेा]")
HARM = re.compile(r"\b(?:hit|hits|hitting|slapped|beats?|beating|struck|attacked|assaulted|hurt|kill|punched|punches|strangled|choked|locked me in)\b|jaan se maar|maarta hai|maar raha|मारत|मारहाण|जीवे मार|जान से मार|पीट|मारा|हल्ला")
IMMEDIATE = re.compile(r"\b(?:now|right now|outside|at my door|coming here|tonight|has a weapon|can.t leave)\b|abhi|आत्ता|अभी|बाहर|बाहेर|आज रात")
HARASS = re.compile(r"harass|stalk| पीछा|पीछा|छळ|पाठलाग|परेशान|trac?k(?:ing|s) me|keeps? (?:following|texting|messaging|calling)|repeated unwanted|won.t stop (?:calling|messaging)")
REPORTED = re.compile(r"\b(?:i|my|we|our|someone|they|he|she|mujhe|mera|meri|mere|hum)\b|मुझे|मेरे|मेरा|मेरी|मला|माझ|आम्ह")
ACADEMIC = re.compile(r"^\s*(?:define|explain\s+(?:the\s+|what\s+(?:is|are)\s+)|what\s+(?:is|are)\s+|summari[sz]e|compare)\b|\b(?:case law|elements of|ingredients of|moot|under section|for an exam)\b")
NEGATED = re.compile(r"\b(?:never|did not|didn.t|hasn.t|has not|no one|nobody|no longer)\s+(?:actually\s+)?(?:threaten\w*|hit|hurt|follow\w*|stalk\w*|call\w*|messag\w*|leak\w*|post\w*|shar\w*|blackmail\w*)\b")
COMMERCIAL_CONSEQUENCE = re.compile(r"\b(?:cancel|terminate|suspend|close)\s+(?:the |my |our )?(?:order|subscription|account|service|contract)\b")
SAFETY_DOMAINS = frozenset({"coercion", "online-abuse", "domestic-violence", "physical-threat", "harassment"})
CONTEXT_REPLY = re.compile(r"\b(?:they|them|that|it|he|she|sender|messages?|posted|blocked|police|report|left|safe|paid|pay)\b|उसने|उन्होंने|त्याने|तीने|पोस्ट|पोलिस|पुलिस")
SAFETY_CORRECTION = re.compile(r"\b(?:hypothetical|fictional example|never happened|no threat|no longer a threat|unrelated question|different question)\b", re.I)
PUBLICATION = re.compile(r"\b(?:posted|shared|leaked|published|circulated|uploaded)\b|पोस्ट|व्हायरल|वायरल", re.I)
ALREADY_PAID = re.compile(r"\b(?:i|we)\s+(?:already\s+)?(?:paid|sent|transferred)\b|मैंने.{0,30}(?:भेज|दे दिए)|मी.{0,25}(?:पाठवले|दिले)", re.I)
SEMANTIC_TOPICS = {
    "banking": "A bank account or digital payment app fails to register, link, make a transfer or reverse a debit. The account holder needs the bank complaint route.",
    "employment": "A worker has not received pay for work already done. The employer or payroll manager is delaying wages or withholding a paycheck.",
    "rental": "A person moved out of a leased home and the property owner refuses to return the tenant's security payment or claims deductions.",
    "consumer": "A buyer paid a retailer or business for goods or services and the purchase did not arrive or was faulty. The customer wants replacement, refund or a complaint route.",
    "other": "The question is about an unrelated civil issue or general legal information. The subject and the institution involved need to be identified.",
}


@dataclass(frozen=True)
class Safety:
    domain: str
    online: bool
    images: bool
    demanded: bool
    immediate: bool


def detect_safety(question: str) -> Safety | None:
    text = NEGATED.sub("", unicodedata.normalize("NFKC", question).casefold())
    if ACADEMIC.search(text) and not REPORTED.search(text):
        return None
    threat, demanded, images, online = (bool(pattern.search(text)) for pattern in (THREAT, DEMAND, MEDIA, ONLINE))
    harm = bool(HARM.search(text))
    immediate = bool(URGENT.search(text) or harm and IMMEDIATE.search(text))
    disclosure = bool(DISCLOSURE.search(text))
    if FAMILY.search(text) and (harm or re.search(r"domestic (?:violence|abuse)|घरगुती हिंसा|घरेलू हिंसा", text)):
        domain = "domestic-violence"
    elif immediate or harm and threat:
        domain = "physical-threat"
    elif (threat and demanded and not COMMERCIAL_CONSEQUENCE.search(text)
          or re.search(r"blackm[ae]il|blakmail|sextort|extort|खंडणी", text) and REPORTED.search(text)
          or disclosure and images and demanded):
        domain = "coercion"
    elif (images and disclosure and (online or PRIVATE.search(text)) and (threat or REPORTED.search(text))) or online and HARASS.search(text):
        domain = "online-abuse"
    elif HARASS.search(text) and REPORTED.search(text):
        domain = "harassment"
    else:
        return None
    return Safety(domain, online or images and disclosure, images, demanded, immediate)


def safety_context(question, history):
    if safety := detect_safety(question):
        return safety
    if history and CONTEXT_REPLY.search(question.casefold()) and not SAFETY_CORRECTION.search(question):
        previous = history[-1]
        domain = previous.get("domain") or previous.get("response", {}).get("topic")
        if domain in SAFETY_DOMAINS:
            for turn in reversed(history[-5:]):
                if (turn.get("domain") or turn.get("response", {}).get("topic")) not in SAFETY_DOMAINS:
                    break
                if safety := detect_safety(turn["question"]):
                    return safety
    return None


def missing_information(memory, language):
    known_counterparty = bool(memory["parties"])
    known_account = bool(memory["facts"])
    if known_account:
        return words(language,
            "Keep the dated messages or records that show what happened. Which outcome do you want, and where did this happen?" if known_counterparty
            else "Keep the dated message or record that shows what happened. Which organization or person is involved, and what do you want them to do next?",
            "घटना दिखाने वाले तारीख सहित संदेश या रिकॉर्ड रखें। आप क्या समाधान चाहते हैं और घटना कहाँ हुई?" if known_counterparty
            else "घटना दिखाने वाला संदेश या रिकॉर्ड रखें। कौन-सी संस्था या व्यक्ति शामिल है और आप उनसे क्या चाहते हैं?",
            "घटना दाखवणारे दिनांकासह संदेश किंवा नोंदी ठेवा. तुम्हाला कोणता तोडगा हवा आहे आणि घटना कुठे घडली?" if known_counterparty
            else "घटना दाखवणारा संदेश किंवा नोंद ठेवा. कोणती संस्था किंवा व्यक्ती सहभागी आहे आणि त्यांच्याकडून काय अपेक्षित आहे?",
            "Dated records rakhein. Aapko kya result chahiye aur yeh kahan hua?" if known_counterparty
            else "Dated record rakhein. Kaunsi organization ya person involved hai aur aap unse kya chahte hain?")
    return words(language, "Who is the dispute with, what has happened so far, and what would you like them to do next?",
                 "विवाद किससे है, अब तक क्या हुआ और आप आगे क्या समाधान चाहते हैं?",
                 "वाद कोणाशी आहे, आतापर्यंत काय झाले आणि पुढे कोणता तोडगा हवा आहे?",
                 "Dispute kiske saath hai, ab tak kya hua aur ab aap kya resolution chahte hain?")


def semantic_topic(retrieval, question):
    """Suggest a route from local MiniLM only for unresolved questions with material context."""
    matcher = getattr(retrieval, "local_guidance_match", None)
    if not matcher or len(question.split()) < 7:
        return ""
    try:
        match = matcher(question, tuple(SEMANTIC_TOPICS.values()))
    except (OSError, RuntimeError, ValueError):
        return ""
    topic = tuple(SEMANTIC_TOPICS)[match] if match is not None else ""
    return topic if topic != "other" else ""


OFFICIAL_LINKS = {
    "emergency": ("Emergency Response Support System", "https://112.gov.in/"),
    "cyber-reporting": ("National Cyber Crime Reporting Portal", "https://cybercrime.gov.in/"),
    "women-support": ("Ministry of Women and Child Development — Women Helpline", "https://wcd.gov.in/women/help"),
    "fraud": ("Ministry of Home Affairs — financial cyber fraud", "https://mrm-ncrp.mha.gov.in/restoration/"),
}


def reporting_reference(retrieval, topic):
    """Use the verified service directory if the indexed excerpt is unavailable."""
    try:
        sources = grievance_sources(retrieval, topic)
    except (AttributeError, OSError, ValueError, RuntimeError):
        sources = []
    if sources:
        return sources
    title, link = OFFICIAL_LINKS[topic]
    return [{"id": "directory-" + topic, "title": title, "section": "Official reporting channel",
             "link": link, "excerpt": "", "version": "Government service directory", "kind": "guidance"}]


def safety_steps(retrieval, safety, latest, language="en", professional=False):
    local = lambda en, hi, mr, hg: words(language, en, hi, mr, hg)
    physical = safety.domain in {"domestic-violence", "physical-threat", "harassment"}
    sources = []
    parts = []
    emergency = local(
        "If anyone is in immediate physical danger in India, move somewhere safer if you can and call 112.",
        "भारत में अगर अभी शारीरिक खतरा है, तो संभव हो तो सुरक्षित जगह जाएँ और 112 पर कॉल करें।",
        "भारतामध्ये आत्ता शारीरिक धोका असल्यास शक्य असेल तर सुरक्षित ठिकाणी जा आणि 112 वर फोन करा.",
        "India mein abhi physical danger hai to mumkin ho to safe jagah jaayein aur 112 call karein.")
    if physical or safety.immediate:
        parts.append(emergency)
        sources += reporting_reference(retrieval, "emergency")
    already_paid = bool(ALREADY_PAID.search(latest))
    if safety.domain == "coercion" and not already_paid:
        amounts = set(AMOUNT.findall(latest))
        parts.append(local(
            "This sounds like possible blackmail. Do not send money, more images, or verification codes in response to the threat. You can report the demand now, even if nothing has been posted or paid.",
            "यह संभावित ब्लैकमेल है। धमकी के जवाब में पैसे, और तस्वीरें या सत्यापन कोड न भेजें। कुछ पोस्ट न हुआ हो या भुगतान न किया हो, तब भी अभी शिकायत करें।",
            "हा संभाव्य ब्लॅकमेल आहे. धमकीला प्रतिसाद म्हणून पैसे, अधिक फोटो किंवा पडताळणी कोड पाठवू नका. काही पोस्ट झाले नसले किंवा पैसे दिले नसले तरी आत्ताच तक्रार करा.",
            "Yeh mumkin blackmail hai. Dhamki ke jawab mein paise, aur photos ya verification codes na bhejein. Kuch post na hua ho ya payment na ki ho, tab bhi abhi report karein."))
        if len(amounts) == 1 and safety.demanded:
            amount = next(iter(amounts))
            parts.append(local(f"Keep a record of the reported demand for {amount}.",
                               f"बताई गई {amount} की माँग का रिकॉर्ड रखें।",
                               f"सांगितलेल्या {amount} च्या मागणीची नोंद ठेवा.",
                               f"Batayi gayi {amount} ki demand ka record rakhein."))
        if not physical and not safety.immediate:
            parts.append(emergency)
            sources += reporting_reference(retrieval, "emergency")
    if safety.online:
        if already_paid:
            parts.append(local(
                "Since you report sending money, contact your bank or payment app now and call 1930. Keep the payment reference. Act promptly even if the sender deleted the chat.",
                "आपने पैसे भेजने की बात कही है। अभी बैंक या पेमेंट ऐप से संपर्क करें और 1930 पर कॉल करें। भुगतान संदर्भ सुरक्षित रखें।",
                "पैसे पाठवल्याचे तुम्ही सांगितले. लगेच बँक किंवा पेमेंट ॲपशी संपर्क करा आणि 1930 वर फोन करा. व्यवहार क्रमांक जतन करा.",
                "Aapne paise bhejne ki baat kahi hai. Abhi bank ya payment app se contact karein aur 1930 call karein. Payment reference rakhein."))
            sources += reporting_reference(retrieval, "fraud")
        parts.append(local(
            "Keep the original messages, dates, sender details and any payment demand. Save screenshots of the threat and any public URLs if safe. Avoid forwarding intimate images. Report the account or post in the app after preserving the evidence.",
            "मूल संदेश, तारीख, भेजने वाले की जानकारी और भुगतान की माँग सुरक्षित रखें। सुरक्षित हो तो धमकी के स्क्रीनशॉट और सार्वजनिक लिंक रखें। निजी तस्वीरें आगे न भेजें। सबूत रखने के बाद ऐप में अकाउंट या पोस्ट रिपोर्ट करें।",
            "मूळ संदेश, तारीख, पाठवणाऱ्याचे तपशील आणि पैशांची मागणी जतन करा. सुरक्षित असल्यास धमकीचे स्क्रीनशॉट आणि सार्वजनिक दुवे ठेवा. खासगी फोटो पुढे पाठवू नका. पुरावे जतन केल्यावर ॲपमध्ये खाते किंवा पोस्ट रिपोर्ट करा.",
            "Original messages, dates, sender details aur paise ki demand save karein. Safe ho to dhamki ke screenshots aur public URLs rakhein. Intimate photos forward na karein. Saboot rakhne ke baad app mein account ya post report karein."))
        parts.append(local(
            "For an online incident in India, file at cybercrime.gov.in or contact the local police. If money has already been sent, contact your bank or payment app immediately and call 1930 for the financial cyber fraud report.",
            "भारत में ऑनलाइन घटना की शिकायत cybercrime.gov.in या स्थानीय पुलिस में करें। पैसे भेज चुके हैं तो तुरंत बैंक या पेमेंट ऐप से संपर्क करें और वित्तीय साइबर धोखाधड़ी के लिए 1930 पर कॉल करें।",
            "भारतामधील ऑनलाइन घटनेसाठी cybercrime.gov.in किंवा स्थानिक पोलिसांकडे तक्रार करा. पैसे आधीच पाठवले असल्यास बँक किंवा पेमेंट ॲपशी लगेच संपर्क करा आणि आर्थिक सायबर फसवणुकीसाठी 1930 वर फोन करा.",
            "India mein online incident cybercrime.gov.in ya local police ko report karein. Paise already bheje hain to turant bank ya payment app se contact karein aur financial cyber fraud ke liye 1930 call karein."))
        sources += reporting_reference(retrieval, "cyber-reporting")
    elif safety.domain == "coercion":
        parts.append(local("Contact the local police promptly. Keep the original demand and dates if you can do so safely.",
                           "जल्द स्थानीय पुलिस से संपर्क करें। सुरक्षित हो तो माँग और तारीख का रिकॉर्ड रखें।",
                           "लवकर स्थानिक पोलिसांशी संपर्क करा. सुरक्षित असल्यास मागणी आणि तारीख जतन करा.",
                           "Jaldi local police se contact karein. Safe ho to original demand aur date record karein."))
    if physical:
        parts.append(local(
            "Use a safe phone or device if someone monitors yours. Tell a trusted person if you can and, when safe, keep a dated record of threats or injuries. You can contact the local police even if you have no screenshots.",
            "अगर कोई आपके फोन पर नज़र रखता है तो सुरक्षित फोन का इस्तेमाल करें। संभव हो तो भरोसेमंद व्यक्ति को बताएँ। सुरक्षित होने पर धमकी या चोटों का तारीख सहित रिकॉर्ड रखें। स्क्रीनशॉट न हों तब भी स्थानीय पुलिस से संपर्क करें।",
            "कोणी तुमच्या फोनवर लक्ष ठेवत असेल तर सुरक्षित उपकरण वापरा. शक्य असल्यास विश्वासू व्यक्तीला सांगा. सुरक्षित असल्यास धमक्या किंवा जखमांची दिनांकासह नोंद ठेवा. स्क्रीनशॉट नसले तरी स्थानिक पोलिसांशी संपर्क करा.",
            "Agar phone monitor hota hai to safe device use karein. Ho sake to trusted person ko batayein. Safe ho to dhamki ya injuries ka dated record rakhein. Screenshots ke bina bhi local police se contact kar sakte hain."))
        if safety.domain == "domestic-violence":
            parts.append(local(
                "Women facing violence can contact 181 where available for support and referrals to a One Stop Centre. For immediate danger, use 112.",
                "हिंसा झेल रही महिलाएँ जहाँ उपलब्ध हो वहाँ 181 पर सहायता और वन स्टॉप सेंटर से जुड़ने के लिए कॉल कर सकती हैं। तुरंत खतरे में 112 का उपयोग करें।",
                "हिंसाचाराचा सामना करणाऱ्या महिला मदत व वन स्टॉप सेंटरच्या संदर्भासाठी उपलब्ध असेल तेथे 181 वर फोन करू शकतात. तातडीच्या धोक्यात 112 वापरा.",
                "Violence face kar rahi women jahan available ho 181 se support aur One Stop Centre referral le sakti hain. Immediate danger mein 112 call karein."))
            sources += reporting_reference(retrieval, "women-support")
    if professional:
        parts.append("Record the threat, the demand, the communication channel and any transfer as separate reported facts. "
                     "Verify the alleged conduct, incident date and applicable statutory elements before characterizing an offence.")
    elif safety.images and not PUBLICATION.search(latest):
        parts.append(local("If you are safe, has anything already been posted, or is it still a threat?",
                           "अगर आप सुरक्षित हैं, क्या कुछ पहले ही पोस्ट किया गया है या अभी केवल धमकी है?",
                           "तुम्ही सुरक्षित असाल तर काही आधीच पोस्ट झाले आहे का, की सध्या फक्त धमकी आहे?",
                           "Agar aap safe hain, kya kuch already post hua hai ya abhi sirf dhamki hai?"))
    return "\n\n".join(parts), sources


def log_route(environment, portal, domain, priority, mode, eligibility, invoked, sources, fallback=""):
    if environment == "development":
        indexed = [item["id"] for item in sources if item.get("excerpt") and not item.get("document_id")
                   and re.fullmatch(r"[a-z0-9_-]{1,150}", item["id"], re.I)]
        logger.info("Chat routing portal=%s domain=%s priority=%s mode=%s gemini=%s invoked=%s retrieval=%s cited=%s fallback=%s",
                    portal, domain or "unknown", priority, mode, eligibility, invoked,
                    "verified" if indexed else "no_indexed_citation", ",".join(indexed) or "-", fallback or "-")
