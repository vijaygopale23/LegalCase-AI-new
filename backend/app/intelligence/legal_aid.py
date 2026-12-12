import re
from dataclasses import dataclass
from hashlib import sha256
from typing import Literal

from pydantic import BaseModel, Field

from ..documents.decoder import AMOUNT
from ..legal.grievances import grievance_sources
from .interview import URGENT
from .aid_answers import EVIDENCE_TASKS, complaint, evidence_question, limited_account_answer, missing_answer, opening_answer, technical_answer, words
from .conversation import NEW_EVIDENCE, explicit_topic, memory_for, plan_for
from .chat_triage import log_route, missing_information, reporting_reference, safety_context, safety_steps, semantic_topic
from .legal_intent import referenced_sections
from .matter import PARCEL_CONTENTS, TRANSIT, identify_matter
from .preparation import locate
from .provider import GenerationUnavailable
from .resolution.legal import TOPICS, legal_material, references
from .resolution.service import KNOWN_DEADLINE
from .service_complaints import banking_steps, current_bank_context, financial_fraud, wages_steps

LANGUAGES = Literal["auto", "en", "hi", "mr", "hinglish"]


@dataclass(frozen=True)
class Block:
    key: str
    text: tuple[str, str, str, str]
    topics: tuple[str, ...] = ()

    def localized(self, language):
        return self.text[("en", "hi", "mr", "hinglish").index(language)]


def block(key, en, hi, mr, hinglish, *topics):
    return Block(key, (en, hi, mr, hinglish), topics)


BLOCKS = {item.key: item for item in (
    block("consumer", "This may be a consumer warranty dispute. Check whether the seller’s or manufacturer’s position is supported by the warranty terms and the technical findings.",
          "यह उपभोक्ता वारंटी विवाद हो सकता है। देखें कि विक्रेता या निर्माता का पक्ष वारंटी की शर्तों और तकनीकी जाँच से समर्थित है या नहीं।",
          "हा ग्राहक वॉरंटीचा वाद असू शकतो. विक्रेता किंवा उत्पादकाची भूमिका वॉरंटीच्या अटी आणि तांत्रिक तपासणीवर आधारित आहे का ते तपासा.",
          "Yeh consumer warranty dispute ho sakta hai. Dekhein ki seller ya manufacturer ka reason warranty terms aur technical findings se support hota hai ya nahi."),
    block("purchase", "Start by identifying the goods or service, what you paid, what went wrong, and the response you want from the business. Keep the order and payment records and any written reply.",
          "सामान या सेवा, चुकाई गई रकम, समस्या और व्यापारी से अपनी माँग लिखें। ऑर्डर, भुगतान और लिखित जवाब सुरक्षित रखें।",
          "वस्तू किंवा सेवा, दिलेली रक्कम, नेमकी समस्या आणि व्यावसायिकाकडून अपेक्षित उत्तर नोंदवा. ऑर्डर, पैसे दिल्याचा पुरावा आणि लेखी उत्तर जतन करा.",
          "Product ya service, payment amount, problem aur business se expected response likhein. Order, payment records aur written reply save karein."),
    block("remedies", "Under the retrieved consumer law, repair, replacement or a refund may be possible if the Commission finds the necessary facts. State which remedy you want and keep any alternatives separate.",
          "प्राप्त उपभोक्ता कानून के तहत, आयोग को ज़रूरी तथ्य सही मिलने पर मरम्मत, बदलाव या धनवापसी संभव हो सकती है। अपनी प्राथमिक माँग लिखें।",
          "उपलब्ध ग्राहक कायद्यानुसार आवश्यक तथ्ये सिद्ध झाल्यास आयोग दुरुस्ती, बदल किंवा परतावा देण्याचा विचार करू शकतो. तुम्हाला कोणता उपाय हवा ते स्पष्ट करा.",
          "Consumer law ke tahat, zaroori facts establish hon to Commission repair, replacement ya refund consider kar sakta hai. Apni preferred remedy saaf likhein.", "repair", "replacement", "refund"),
    block("consumer_records", "1. Keep the invoice and complete warranty terms.\n2. Collect all dated service job sheets.\n3. Request the diagnostic report, photographs of any alleged damage, and the exact warranty exclusion relied on.\n4. Send a written complaint stating your preferred remedy and keep proof of delivery.",
          "1. बिल और वारंटी की पूरी शर्तें रखें।\n2. सर्विस सेंटर की सभी तारीख वाली जॉब शीट रखें।\n3. जाँच रिपोर्ट, कथित नुकसान की तस्वीरें और लागू बताई गई वारंटी शर्त माँगें।\n4. अपनी माँग लिखकर भेजें और भेजने का प्रमाण रखें।",
          "1. बिल आणि वॉरंटीच्या संपूर्ण अटी जतन करा.\n2. सर्व्हिस सेंटरच्या तारखेसह जॉब शीट ठेवा.\n3. तपासणी अहवाल, कथित नुकसानीचे फोटो आणि सांगितलेली वॉरंटीची अपवादाची अट मागा.\n4. हव्या त्या उपायासाठी लेखी तक्रार पाठवा आणि पोच जतन करा.",
          "1. Invoice aur warranty terms save karein.\n2. Dated service job sheets rakhein.\n3. Diagnostic report, alleged damage ke photos aur exact warranty exclusion maangein.\n4. Preferred remedy likhkar complaint bhejein aur delivery proof rakhein."),
    block("inspection_present", "Review the diagnostic report’s date, findings and limits. Send the relevant pages to the warranty provider and ask for a written reconsideration and the exact terms it applies.",
          "जाँच रिपोर्ट की तारीख, निष्कर्ष और सीमाएँ देखें। संबंधित पन्ने भेजकर लिखित पुनर्विचार और लागू शर्त पूछें।",
          "तपासणी अहवालाची तारीख, निष्कर्ष आणि मर्यादा तपासा. संबंधित पाने पाठवून लेखी पुनर्विचार आणि लागू अट मागा.",
          "Report ki date, findings aur limits dekhein. Relevant pages bhejkar written reconsideration aur applicable terms maangein."),
    block("diagnosis_question", "Has the company provided a complete diagnostic report or a final written decision?",
          "क्या कंपनी ने पूरी जाँच रिपोर्ट या अंतिम लिखित निर्णय दिया है?",
          "कंपनीने पूर्ण तपासणी अहवाल किंवा अंतिम लेखी निर्णय दिला आहे का?",
          "Kya company ne poori diagnostic report ya final written decision diya hai?"),
    block("helpline", "The National Consumer Helpline can route an unresolved grievance before litigation. You can call 1915 or use its official portal.",
          "राष्ट्रीय उपभोक्ता हेल्पलाइन मुकदमे से पहले शिकायत आगे भेजने में मदद कर सकती है। 1915 पर कॉल करें या आधिकारिक पोर्टल इस्तेमाल करें।",
          "राष्ट्रीय ग्राहक हेल्पलाइन न्यायालयीन प्रक्रियेपूर्वी तक्रार संबंधित संस्थेकडे पाठवण्यास मदत करू शकते. 1915 वर कॉल करा किंवा अधिकृत पोर्टल वापरा.",
          "National Consumer Helpline pre-litigation grievance route kar sakti hai. 1915 par call karein ya official portal use karein.", "nch_role", "nch_contact", "nch_submit"),
    block("commission", "For a formal complaint, check the correct Consumer Commission, how much was actually paid, the territorial facts and the filing time limit. Prepare the parties’ details, dated facts, the relief sought and supporting documents. The official e-Jagriti guide explains the electronic filing workflow.",
          "औपचारिक शिकायत के लिए सही उपभोक्ता आयोग, वास्तव में चुकाई रकम, क्षेत्राधिकार और समय सीमा की पुष्टि करें। पक्षों की जानकारी, तारीख वाले तथ्य, माँगा गया उपाय और दस्तावेज़ तैयार करें। e-Jagriti की आधिकारिक मार्गदर्शिका देखें।",
          "औपचारिक तक्रारीसाठी योग्य ग्राहक आयोग, प्रत्यक्ष दिलेली रक्कम, क्षेत्राधिकार आणि मुदत तपासा. पक्षांची माहिती, तारखांसह तथ्ये, अपेक्षित उपाय आणि कागदपत्रे तयार करा. e-Jagriti चे अधिकृत मार्गदर्शन पहा.",
          "Formal complaint se pehle correct Consumer Commission, actual payment, jurisdiction aur time limit confirm karein. Party details, dates, relief aur records ready rakhein. e-Jagriti ka official guide dekhein.", "complaint", "territory", "limit", "portal"),
    block("rental", "Start with the agreement, proof of payment and the date the keys were handed over. Ask for a written response identifying the withheld amount and the clause relied on.",
          "किराये का समझौता, भुगतान का प्रमाण और चाबी लौटाने की तारीख देखें। रोकी गई रकम और जिस शर्त पर कटौती की गई है, उसका लिखित विवरण माँगें।",
          "भाडेकरार, रकमेची पावती आणि चाव्या परत केल्याची तारीख तपासा. रोखलेली रक्कम आणि करारातील संबंधित अट लेखी मागा.",
          "Rental agreement, payment proof aur keys return ki date check karein. Withheld amount aur agreement ki relevant clause written mein maangein."),
    block("rent_terms", "Check the agreement’s clauses on refund timing, inspection, deductions and notice. Keep the signed copy and any registration record.",
          "वापसी की अवधि, निरीक्षण, कटौती और नोटिस की शर्तें देखें। हस्ताक्षरित समझौता और पंजीकरण का रिकॉर्ड रखें।",
          "परताव्याची वेळ, पाहणी, कपात आणि नोटीस यासंबंधीच्या अटी तपासा. सही केलेला करार आणि नोंदणीचा पुरावा जतन करा.",
          "Refund timing, inspection, deductions aur notice ki clauses dekhein. Signed agreement aur registration record save karein."),
    block("rent_damage", "Ask for an itemized breakdown, dated inspection photos or records, and repair invoices. Compare them with move-in and handover records. The landlord’s allegation remains a reported position until the records are reviewed.",
          "हर कटौती का हिसाब, तारीख वाली निरीक्षण तस्वीरें और मरम्मत के बिल माँगें। उनकी तुलना मकान लेने और लौटाने के रिकॉर्ड से करें। मकान मालिक की बात अभी उनका दावा है।",
          "कपातीचा तपशील, तारखेसह पाहणीचे फोटो आणि दुरुस्तीची बिले मागा. त्यांची तुलना घर घेताना आणि परत करतानाच्या नोंदींशी करा. घरमालकाचे म्हणणे हा सध्या दावा आहे.",
          "Itemized deductions, dated inspection photos aur repair bills maangein. Move-in aur handover records se compare karein. Landlord ki baat abhi ek allegation hai."),
    block("rent_law", "Where the Maharashtra Rent Control Act applies, sections 31 and 55 address receipts and written or registered agreements respectively. They do not by themselves determine how much deposit is due.",
          "जहाँ Maharashtra Rent Control Act लागू हो, उसकी धाराएँ 31 और 55 क्रमशः रसीद और लिखित या पंजीकृत समझौते से जुड़ी हैं। इनसे अकेले लौटाने की रकम तय नहीं होती।",
          "Maharashtra Rent Control Act लागू असल्यास कलम 31 पावतीबद्दल आणि कलम 55 लेखी व नोंदणीकृत कराराबद्दल आहे. त्यावरूनच ठेव किती परत मिळेल हे ठरत नाही.",
          "Jahan Maharashtra Rent Control Act apply hota hai, sections 31 aur 55 receipt aur written ya registered agreement cover karti hain. Deposit ka exact refund in sections se akela decide nahi hota.", "rent_receipt", "rent_agreement"),
    block("rent_location", "Which city and state is the property in? Local rental rules and the appropriate forum can vary.",
          "मकान किस शहर और राज्य में है? स्थानीय किराये के नियम और सही मंच अलग हो सकते हैं।",
          "घर कोणत्या शहरात आणि राज्यात आहे? स्थानिक भाडे नियम आणि योग्य मंच बदलू शकतात.",
          "Property kis city aur state mein hai? Local rental rules aur sahi forum alag ho sakte hain."),
    block("rent_handover", "Have you returned the keys, and did the landlord give a written reason for withholding the deposit?",
          "क्या चाबी वापस कर दी गई है? क्या मकान मालिक ने रकम रोकने का कारण लिखकर दिया है?",
          "तुम्ही चाव्या परत केल्या आहेत का? घरमालकाने ठेव रोखण्याचे कारण लेखी दिले आहे का?",
          "Kya keys return ho chuki hain? Landlord ne deposit rokne ka reason likhkar diya hai?"),
    block("rent_agreement", "What was the deposit amount, and do you have a written agreement?",
          "जमा रकम कितनी थी, और क्या आपके पास लिखित समझौता है?",
          "ठेव किती होती आणि तुमच्याकडे लेखी करार आहे का?",
          "Deposit amount kitna tha aur written agreement hai kya?"),
    block("rent_amount", "What was the deposit amount?", "जमा रकम कितनी थी?", "ठेव किती होती?", "Deposit amount kitna tha?"),
    block("rent_written", "Do you have a written rental agreement?", "क्या आपके पास लिखित किराया समझौता है?", "तुमच्याकडे लेखी भाडेकरार आहे का?", "Written rental agreement hai kya?"),
    block("preserve", "Keep originals and dated copies of relevant agreements, receipts, notices, messages and photos. Write down when each event happened, who was involved, and what information still needs confirmation.",
          "समझौते, रसीदें, नोटिस, संदेश और तस्वीरें मूल रूप में और तारीख सहित रखें। घटनाओं, संबंधित लोगों और अपुष्ट जानकारी की सूची बनाएँ।",
          "करार, पावत्या, नोटिसा, संदेश आणि फोटो मूळ स्वरूपात व तारखेसह ठेवा. घटना, संबंधित व्यक्ती आणि तपासायची माहिती लिहा.",
          "Agreements, receipts, notices, messages aur photos ki originals aur dated copies rakhein. Events aur missing details note karein."),
    block("aid", "NALSA provides information about applying for legal aid. Eligibility and the local office depend on your circumstances. Use its official Legal Aid page to find help.",
          "NALSA की आधिकारिक वेबसाइट कानूनी सहायता के लिए आवेदन की जानकारी देती है। पात्रता और स्थानीय कार्यालय आपकी परिस्थिति पर निर्भर हैं।",
          "NALSA च्या अधिकृत पानावर विधी सहाय्यासाठी अर्जाची माहिती आहे. पात्रता आणि स्थानिक कार्यालय परिस्थितीनुसार ठरते.",
          "NALSA ke official page par free legal aid apply karne ki information hai. Eligibility aur local office aapki situation par depend karte hain.", "aid"),
    block("coverage", "I couldn’t verify the relevant legal rule from this collection. Use the following preparation steps and confirm the rule with the appropriate authority or a qualified adviser.",
          "इस संग्रह से संबंधित कानूनी नियम की पुष्टि नहीं हुई। तैयारी करें और सही प्राधिकरण या योग्य सलाहकार से नियम की पुष्टि करें।",
          "या संग्रहातून संबंधित नियमाची खात्री झाली नाही. तयारी करा आणि योग्य प्राधिकरण किंवा कायदेशीर सल्लागाराकडून नियम तपासा.",
          "Is collection se relevant legal rule verify nahi hua. Records ready rakhein aur correct authority ya qualified adviser se rule confirm karein."),
    block("danger", "If you are in immediate danger in India, move to a safe place if possible and call 112 now.",
          "भारत में तात्कालिक खतरे में हैं तो संभव हो तो सुरक्षित जगह जाएँ और तुरंत 112 पर कॉल करें।",
          "भारतात तातडीचा धोका असल्यास शक्य असल्यास सुरक्षित ठिकाणी जा आणि लगेच 112 वर कॉल करा.",
          "India mein immediate danger hai to safe jagah par jaayein agar possible ho aur abhi 112 call karein.", "emergency"),
    block("danger_local", "If you are in immediate danger, move to safety if you can and contact local emergency services now.",
          "तात्कालिक खतरे में हों तो सुरक्षित जगह जाएँ और तुरंत स्थानीय आपातकालीन सेवा से संपर्क करें।",
          "तातडीचा धोका असल्यास सुरक्षित ठिकाणी जा आणि त्वरित स्थानिक आपत्कालीन सेवेशी संपर्क साधा.",
          "Immediate danger mein safe jagah par jaayein aur abhi local emergency services se contact karein."),
    block("fraud", "Report suspected online financial fraud promptly. In India, call 1930 and use the official cybercrime reporting portal. Contact your bank through its official channel and keep transaction references and messages.",
          "ऑनलाइन वित्तीय धोखाधड़ी की तुरंत रिपोर्ट करें। भारत में 1930 पर कॉल करें और आधिकारिक साइबर अपराध पोर्टल इस्तेमाल करें। बैंक से उसके आधिकारिक नंबर पर संपर्क करें और लेनदेन का रिकॉर्ड रखें।",
          "ऑनलाइन आर्थिक फसवणूक झाल्यास त्वरित कळवा. भारतात 1930 वर कॉल करा आणि अधिकृत सायबर गुन्हे पोर्टल वापरा. बँकेशी अधिकृत मार्गाने संपर्क साधून व्यवहाराच्या नोंदी जतन करा.",
          "Online financial fraud ko jaldi report karein. India mein 1930 call karein aur official cybercrime portal use karein. Bank ko official channel se contact karein aur transaction records save karein.", "fraud"),
    block("time", "If a notice, hearing or filing deadline is imminent, contact the registry or a qualified adviser promptly. Have the notice and dates ready.",
          "नोटिस, सुनवाई या दाखिल करने की अंतिम तारीख नज़दीक है तो तुरंत रजिस्ट्री या योग्य सलाहकार से संपर्क करें। नोटिस और तारीखें साथ रखें।",
          "नोटीस, सुनावणी किंवा दाखल करण्याची मुदत जवळ असल्यास तातडीने नोंदणी कार्यालय किंवा कायदेशीर सल्लागाराशी संपर्क साधा. नोटीस आणि तारखा तयार ठेवा.",
          "Notice, hearing ya filing deadline paas hai to registry ya qualified adviser se jaldi contact karein. Notice aur dates ready rakhein."),
    block("fraud_local", "Contact your bank or payment provider immediately using its official channel. Preserve transaction references and messages. Ask the local police or relevant cybercrime authority how to report the incident.",
          "बैंक या भुगतान सेवा से उसके आधिकारिक माध्यम पर तुरंत संपर्क करें। लेनदेन और संदेश सुरक्षित रखें। स्थानीय पुलिस या संबंधित साइबर प्राधिकरण से रिपोर्ट करने का तरीका पूछें।",
          "बँक किंवा पेमेंट सेवेशी अधिकृत मार्गाने तातडीने संपर्क साधा. व्यवहार आणि संदेश जतन करा. तक्रारीसाठी स्थानिक पोलीस किंवा सायबर प्राधिकरणाशी संपर्क साधा.",
          "Bank ya payment provider ko official channel se turant contact karein. Transaction reference aur messages save karein. Local police ya cybercrime authority se report karne ka tareeka poochhein."),
    block("jurisdiction", "Jurisdiction means which authority can hear a dispute. It can depend on the place, the subject and the amount. Check the rules for the particular forum.",
          "क्षेत्राधिकार का मतलब है कौन सा प्राधिकरण विवाद सुन सकता है। यह जगह, विषय और रकम पर निर्भर हो सकता है।",
          "क्षेत्राधिकार म्हणजे कोणत्या प्राधिकरणाला वाद ऐकण्याचा अधिकार आहे. तो ठिकाण, विषय आणि रकमेवर अवलंबून असू शकतो.",
          "Jurisdiction ka matlab hai kaunsi authority dispute sun sakti hai. Yeh place, subject aur amount par depend kar sakta hai."),
    block("affidavit", "An affidavit is a written account that a person formally swears or affirms to be true. Confirm the required wording and verification process for the authority receiving it.",
          "शपथपत्र एक लिखित बयान है जिसकी सच्चाई की औपचारिक शपथ या पुष्टि की जाती है। सही प्रारूप प्राधिकरण से पूछें।",
          "प्रतिज्ञापत्र म्हणजे एखाद्या व्यक्तीने शपथेवर किंवा औपचारिकरीत्या सत्य असल्याचे सांगितलेले लेखी निवेदन. योग्य नमुना प्राधिकरणाकडून तपासा.",
          "Affidavit ek written statement hai jise sach hone ki formal oath ya affirmation ke saath diya jata hai. Required format authority se confirm karein."),
)}

CONSUMER = re.compile(r"warranty|consumer|laptop|charging|defective|refund for|वारंटी|उपभोक्ता|वॉरंटी|ग्राहक|खराब", re.I)
DAMAGE = re.compile(r"damag|repair|paint|टूट|नुकसान|नुकसानी|दुरुस्ती", re.I)
AGREEMENT = re.compile(r"agreement|lease|समझौत|करार|rent deed", re.I)
HANDOVER = re.compile(r"(?:returned|gave back).{0,20}keys|keys.{0,18}returned|चाबी.{0,18}(?:दी|लौटा)|चाव्या.{0,20}परत", re.I)
AID = re.compile(r"free legal (?:aid|help|assistance)|nalsa|मुफ्त कानूनी|निःशुल्क कानूनी|मोफत विधी|मोफत कायदेशीर", re.I)
DANGER = re.compile(r"जान से मार|अभी हमला|तत्काल खतरा|जीवे मार|आत्ता हल्ला|jaan se maar|abhi hamla", re.I)
MARATHI = re.compile(r"आहे|आहेत|माझ(?:ा|ी|े|्या)|मला|काय|भाडे|नाही|ठेव|मिळेल|करावे|कसे")
HINGLISH = re.compile(r"\b(?:mera|meri|mujhe|kya|kaise|nahi|hai|karu|karein|wala|raha|diya|paise)\b", re.I)


def language_for(text, preference, previous):
    requested = re.search(r"\b(?:respond|answer|explain|reply|translate|speak|summari[sz]e)\b.{0,85}\bin\s+(?:simple\s+|plain\s+)?(english|hindi|marathi|hinglish)\b", text, re.I)
    if requested:
        return {"english": "en", "hindi": "hi", "marathi": "mr", "hinglish": "hinglish"}[requested[1].lower()]
    if preference != "auto":
        return preference
    if re.search(r"[\u0900-\u097f]", text):
        return "mr" if MARATHI.search(text) else "hi"
    if HINGLISH.search(text):
        return "hinglish"
    return previous if previous and len(text.split()) < 4 else "en"


def topic_for(text):
    if topic := explicit_topic(text):
        return topic
    if CONSUMER.search(text):
        return "consumer"
    inferred = identify_matter(text).key
    if inferred in ("warranty", "consumer"):
        return "consumer"
    if inferred == "rental":
        return "rental"
    return "unsupported" if inferred in ("employment", "family") else ""


class Organization(BaseModel):
    leading_option: str = Field(max_length=40)


# Exact, published synthetic demo questions. Confirmation alone never authorizes external processing.
FICTIONAL_DEMO_QUESTIONS = frozenset({
    "9de4e2e0cb449fc864b9df6c75056c1dbc3e3f88a80b47bf22e66343ed3a2af5",
    "b4a9fd0e808f5660f515708a92aaea9ee44fa59c72fbcd79580b179d63d19ce0",
})


def respond(retrieval, gemini, setting, history, preference):
    from .periods import period_calculation
    latest = history[-1]["question"]
    explicit = topic_for(latest)
    previous = next((item["response"].get("language") for item in reversed(history[:-1]) if item["response"].get("language")), "")
    language = language_for(latest, preference, previous)
    detected_fraud = financial_fraud(latest)
    safety = safety_context(latest, history[:-1] if not (explicit or detected_fraud) else ()) if explicit != "foreign" else None
    if safety:
        safety_history = [turn for turn in history[:-1][-5:] if turn.get("response", {}).get("topic") == safety.domain]
        plan = plan_for([*safety_history, history[-1]], safety.domain)
    elif detected_fraud and explicit != "foreign":
        plan = plan_for(history[-1:], "banking")
    else:
        plan = plan_for(history, explicit)
    if not safety and not plan.topic:
        plan = plan_for(history, semantic_topic(retrieval, latest))
    topic, requested = ("banking" if detected_fraud and explicit != "foreign" and not safety else plan.topic), plan.requested
    memory = memory_for(plan)
    if safety:
        body, sources = safety_steps(retrieval, safety, latest, language)
        log_route(setting.environment, "citizen", safety.domain, "urgent", "local", "safety", False, sources)
        return {"text": body, "sources": sources, "language": language, "mode": "local", "fallback_reason": "",
                "priority": "urgent", "topic": safety.domain, "context": memory, "draft": "", "components": []}
    evidence = (current_bank_context(latest, history[:-1]) if topic == "banking"
                else "\n".join(item["question"] for item in plan.history))[-12000:]
    matter = identify_matter(evidence)
    report_status = memory["documents"].get("provider_report", {}).get("state")
    independent = memory["documents"].get("independent_report", {}).get("state") == "reported"
    report = report_status == "reported" or independent
    location, jurisdiction = locate(evidence, "")
    material = legal_material(retrieval, topic or "other", jurisdiction == "Maharashtra, India")
    suspected_fraud = detected_fraud and topic != "foreign"
    fraud_sources = reporting_reference(retrieval, "fraud") if suspected_fraud else []
    priority = "ordinary"
    lead, draft, extra_sources = "", "", []
    if URGENT.search(latest) or DANGER.search(latest):
        keys, priority = ["danger" if material.get("emergency") else "danger_local"], "urgent"
    elif suspected_fraud or KNOWN_DEADLINE.search(latest) or re.search(r"hearing (?:today|tomorrow)|deadline (?:today|tomorrow)", latest, re.I):
        keys, priority = ["fraud"] if fraud_sources else ["time", "aid"], "urgent"
        if suspected_fraud and not fraud_sources:
            keys = ["fraud_local", "coverage"]
    elif AID.search(latest):
        keys = ["aid"] if material.get("aid") else ["coverage", "preserve"]
    elif topic == "definition" and re.search(r"affidavit|शपथपत्र|प्रतिज्ञापत्र", evidence, re.I):
        keys = ["affidavit"]
    elif topic == "definition" or re.search(r"jurisdiction mean|क्षेत्राधिकार.{0,15}(?:क्या|म्हणजे)", latest, re.I):
        keys = ["jurisdiction"]
    elif topic == "criminal":
        from .criminal_procedure import complaint_comparison
        lead, extra_sources = complaint_comparison(retrieval, evidence, language)
        keys = []
    elif topic == "banking":
        lead, extra_sources = banking_steps(retrieval, latest, evidence, language)
        keys = []
    elif topic == "insurance":
        lead = words(language, "Keep the policy or account reference, the disputed decision or debit, and the dated reply. Ask the provider to identify the term or transaction supporting its decision in writing.", "पॉलिसी या खाते का संदर्भ, विवादित निर्णय या डेबिट और दिनांकित उत्तर रखें। आधार लिखित रूप में माँगें।", "पॉलिसी किंवा खाते संदर्भ, विवादित निर्णय किंवा डेबिट आणि दिनांकित उत्तर जपा. निर्णयाचा आधार लेखी मागा.", "Policy ya account reference, disputed decision ya debit aur dated reply rakhein. Faisle ka basis likhit mein maangein.")
        extra_sources = grievance_sources(retrieval, topic)
        if extra_sources and language == "en":
            lead += " Address the written grievance to the insurer’s grievance redressal officer and keep its dated acknowledgement."
        keys = [] if extra_sources else ["coverage"]
        if re.search(r"(?:clause|policy|page|schedule)", latest, re.I):
            lead = words(language, "Request the full policy wording, schedule and endorsements that applied on the date of the claim. Ask the insurer to mark the exact clause it relied on and supply the dated decision. Compare its copy with yours.",
                         "दावे की तारीख पर लागू पूरी पॉलिसी, अनुसूची और संशोधन माँगें। बीमाकर्ता से निर्णय में इस्तेमाल की गई धारा चिह्नित करके देने को कहें। दोनों प्रतियाँ मिलाएँ।",
                         "दाव्याच्या तारखेला लागू असलेली संपूर्ण पॉलिसी, अनुसूची व दुरुस्त्या मागा. निर्णयासाठी वापरलेले कलम दाखवण्यास सांगा. दोन्ही प्रती जुळवा.",
                         "Claim ki date par applicable full policy, schedule aur endorsements maangein. Insurer se exact clause mark karwa kar copies compare karein.") + " " + lead
    elif topic == "employment" and (wage_response := wages_steps(retrieval, evidence, language))[0]:
        lead, extra_sources = wage_response
        keys = []
    elif topic in ("financial", "foreign", "employment", "family", "unsupported"):
        keys = ["coverage", "aid"]
    elif topic == "consumer":
        filing = bool(requested & {"filing", "forum"} or re.search(r"\b(?:commission|e-jagriti|file|filing|consumer complaint)\b|आयोग|दाखिल", latest, re.I))
        warranty = matter.key == "warranty" or (matter.key != "consumer" and bool(re.search(r"वारंटी|वॉरंटी", evidence)))
        keys = ["consumer" if warranty else "purchase"]
        if not material.get("repair"):
            keys.append("coverage")
        if filing:
            if material.get("portal"):
                keys.append("commission")
            keys.append("consumer_records" if warranty else "preserve")
        else:
            keys.extend(["inspection_present"] if report else ["consumer_records"] if warranty else ["preserve"])
            keys.extend(["remedies", "helpline", "commission"])
            if warranty and not report_status and not report and not re.search(r"final written (?:decision|response)", evidence, re.I):
                keys.append("diagnosis_question")
        if len(plan.history) > 1:
            if independent and (plan.modifier or NEW_EVIDENCE.search(latest) or "proof" in requested):
                lead = technical_answer(memory, language)
                keys = []
            elif report and not filing:
                keys = ["inspection_present"]
            elif report_status == "missing" and (plan.modifier or "proof" in requested or memory["visits"]):
                lead = missing_answer(memory, language)
                keys = []
            elif "proof" in requested and re.search(r"visual|external|internal|inspection", latest, re.I):
                keys = ["consumer", "consumer_records"]
        else:
            lead = opening_answer(memory, language) if warranty else ""
            if warranty and not filing and not plan.detailed:
                keys = [key for key in keys if key not in ("consumer", "commission")]
        if requested & {"rights", "remedy"} and "remedies" not in keys and "draft" not in requested:
            keys.append("remedies")
        if "time" in requested and material.get("limit"):
            lead = "\n\n".join(filter(None, (lead, words(language,
                "Section 69 generally requires filing within two years of the cause of action. A Commission can excuse a delay for sufficient cause and must record its reasons. The facts here do not establish a filing deadline.",
                "धारा 69 में सामान्य समय सीमा कारण उत्पन्न होने से दो वर्ष है। पर्याप्त कारण होने पर आयोग देरी माफ कर सकता है। यहाँ अंतिम तारीख तय नहीं हुई है।",
                "कलम 69 नुसार कारण घडल्यापासून सामान्य मुदत दोन वर्षांची आहे. पुरेसे कारण असल्यास आयोग विलंब माफ करू शकतो. इथे शेवटची तारीख ठरलेली नाही.",
                "Section 69 mein cause of action se aam taur par do saal milte hain. Sufficient cause par Commission delay maaf kar sakta hai. Filing date abhi confirm nahi hai."))))
            extra_sources.extend(item.model_dump(mode="json") for item in references(material, "limit"))
        if filing and "commission" not in keys:
            keys.append("commission")
    elif topic == "rental":
        keys = ["rent_damage", "rent_terms"] if DAMAGE.search(latest) else ["rental", "rent_terms"]
        if not (material.get("rent_receipt") and material.get("rent_agreement")):
            keys.append("coverage")
        else:
            keys.append("rent_law")
        if not DAMAGE.search(evidence) and not HANDOVER.search(evidence):
            known_amount = AMOUNT.search(evidence) or re.search(r"\b\d[\d, ]{2,}\b", latest)
            known_agreement = AGREEMENT.search(evidence)
            keys.append("rent_handover" if known_amount and known_agreement else "rent_amount" if known_agreement
                        else "rent_written" if known_amount else "rent_agreement")
        elif location == "Location to confirm" and not DAMAGE.search(latest):
            keys.append("rent_location")
    else:
        keys = ["preserve"] if re.search(r"\b(documents?|evidence|records?)\b|दस्तावेज|कागदपत्र", latest, re.I) else ["coverage"]
        if keys == ["coverage"]:
            lead = limited_account_answer(latest, language) or missing_information(memory, language)
    handling = evidence_question(latest, language) if priority == "ordinary" else ""
    match_task = getattr(retrieval, "local_guidance_match", None)
    if (not handling and match_task and priority == "ordinary" and language == "en" and not lead
            and not requested.intersection({"draft", "forum", "filing", "time"}) and not referenced_sections(latest)
            and matter.subtype != "Order fulfilment dispute"):
        task = match_task(latest, tuple(EVIDENCE_TASKS.values()))
        if task is not None:
            handling = evidence_question(latest, language, tuple(EVIDENCE_TASKS)[task])
    if handling:
        lead = "\n\n".join(filter(None, (handling, lead)))
        keys = [key for key in keys if key not in {"preserve", "coverage", "aid", "purchase", "consumer_records"}]
    elif priority == "ordinary" and not lead and keys and set(keys) <= {"coverage", "preserve", "aid"}:
        if handling := limited_account_answer(latest, language):
            lead = handling
            keys = [key for key in keys if key == "coverage"]
    cited = referenced_sections(latest)
    act = {"consumer": "consumer-act", "rental": "mh-rent", "contract": "contract"}.get(topic)
    unverified = bool(cited and topic != "criminal" and not all(
        any(T.source == act and T.section == number and not sub
            for T in TOPICS.values()) for number, sub in cited))
    if priority == "ordinary" and unverified:
        keys, extra_sources = ["coverage"], []
        lead = words(language, "The requested provision or subsection could not be verified for the specified Act. I cannot rely on the claimed rule.",
                     "बताई गई धारा या उपधारा की पुष्टि नहीं हो सकी।", "सांगितलेले कलम किंवा उपकलम पडताळता आले नाही.",
                     "Bataya hua section ya subsection verify nahi hua.")
    elif priority == "ordinary" and "draft" in requested:
        draft = complaint(latest, memory, topic, language)
        combined = bool(requested & {"rights", "filing", "forum", "time", "arguments"})
        if draft and not combined:
            lead, keys = "", []
        if combined and topic == "consumer" and "rights" in requested and "remedies" not in keys:
            keys.insert(0, "remedies")
    if priority == "ordinary" and plan.short and len(keys) > 2:
        keys = keys[:2]
    if priority == "ordinary" and plan.detailed and topic == "consumer" and material.get("portal") and "commission" not in keys:
        keys.append("commission")
    keys = [key for key in dict.fromkeys(keys) if key == "fraud" or all(material.get(topic_key) for topic_key in BLOCKS[key].topics)]
    if keys == ["consumer", "consumer_records", "diagnosis_question"]:
        keys.insert(1, "coverage")
    mode, fallback_reason, fallback_code = "local", "", ""
    if priority != "ordinary":
        eligibility = "urgent"
    elif setting.environment == "production":
        eligibility = "production"
    elif not all(item["fictional"] for item in history):
        eligibility = "fictional_confirmation_missing"
    elif not all(sha256(item["question"].encode()).hexdigest() in FICTIONAL_DEMO_QUESTIONS for item in history):
        eligibility = "outside_fictional_allowlist"
    elif len(keys) < 3:
        eligibility = "insufficient_local_options"
    else:
        eligibility = "eligible"
    invoked = False
    provider_eligible = eligibility == "eligible"
    if provider_eligible and not gemini.available:
        mode = "local-fallback"
        fallback_reason = "Provider is unconfigured."
        fallback_code = "unconfigured"
    elif provider_eligible:
        try:
            invoked = True
            selected = gemini.generate(
                "Choose the single most relevant numbered option from the allowed identifiers. Return only an identifier. "
                "All topics and candidate passages are public and the conversation is confirmed fictional.",
                {"language": language, "questions": [item["question"][:1200] for item in history[-6:]],
                 "options": {key: BLOCKS[key].localized(language) for key in keys[1:] if key not in ("coverage", "diagnosis_question")}},
                Organization).leading_option
            if selected in keys[1:] and selected not in ("coverage", "diagnosis_question") and not selected.endswith(("question", "location")):
                keys.remove(selected)
                keys.insert(1 + (len(keys) > 1 and keys[1] == "coverage"), selected)
                mode = "gemini-assisted"
            else:
                mode = "local-fallback"
                fallback_reason = "The selected option could not be validated."
                fallback_code = "invalid_option"
        except GenerationUnavailable as error:
            mode = "local-fallback"
            fallback_reason = str(error)
            fallback_code = error.category
    sources = {item.id: item.model_dump(mode="json") for key in keys for item in references(material, *BLOCKS[key].topics) if key != "fraud"}
    if "fraud" in keys:
        sources.update({item["id"]: item for item in fraud_sources})
    sources.update({item["id"]: item for item in extra_sources})
    blocks = [BLOCKS[key].localized(language) for key in keys]
    core_rule = {"consumer": "repair", "rental": "rent_agreement"}.get(topic)
    if priority == "ordinary" and core_rule and not material.get(core_rule) and not sources and not draft and "coverage" not in keys:
        blocks.append(BLOCKS["coverage"].localized(language))
    covered = {"draft": bool(draft), "rights": "remedies" in keys, "remedy": "remedies" in keys or bool(draft),
               "proof": bool(lead and (report or report_status)) or bool(set(keys) & {"consumer_records", "inspection_present", "rent_damage"}),
               "agreement": "rent_terms" in keys, "filing": "commission" in keys or bool(extra_sources and topic in ("banking", "employment")), "forum": "commission" in keys,
               "time": any(item.get("section") == "69" for item in extra_sources), "compare": bool(extra_sources) and topic == "criminal",
               "presentation": bool(lead or blocks)}
    if priority == "ordinary" and "draft" in requested and not draft:
        blocks.append(words(language, "I need the relevant dispute and the desired outcome to prepare correspondence.",
                            "पत्र का मसौदा बनाने के लिए विवाद और अपेक्षित समाधान बताएँ।", "पत्राचा मसुदा तयार करण्यासाठी वाद आणि अपेक्षित उपाय सांगा.",
                            "Draft ke liye dispute aur desired result batayein."))
    calculation = period_calculation(evidence, topic) if priority == "ordinary" else ""
    if calculation:
        premise = words(language, "If each outstanding month was unpaid in full", "यदि हर बकाया महीने का पूरा वेतन बाकी है", "प्रत्येक महिन्याचा पूर्ण पगार बाकी असल्यास", "Agar har mahine ki poori salary baaki hai") if topic == "employment" else words(language, "Possible refund request assuming equal monthly fees. Check the agreed refund terms", "समान मासिक शुल्क मानकर संभावित वापसी की माँग। वापसी की शर्तें जाँचें", "समान मासिक शुल्क गृहीत धरून संभाव्य परताव्याची मागणी. परताव्याच्या अटी तपासा", "Barabar monthly fees maan kar possible refund. Refund terms check karein")
        calculation = premise + " — " + calculation
    if priority == "ordinary" and not draft and not unverified:
        specific = ""
        if topic == "consumer" and matter.subtype == "Order fulfilment dispute" and TRANSIT.search(evidence):
            specific = words(language, "A dispatch entry records shipment. To establish delivery or transit loss, compare the tracking scans, recipient acknowledgement, carrier incident record and the seller's delivery terms. A product warranty by itself does not establish responsibility for a lost shipment.", "प्रेषण का रिकॉर्ड सामान भेजने की सूचना देता है। प्राप्ति या रास्ते में नुकसान के लिए ट्रैकिंग, प्राप्ति की पुष्टि और विक्रेता की शर्तें मिलाएँ।", "रवानगीची नोंद माल पाठवल्याचे दर्शवते. वितरण किंवा वाहतुकीतील नुकसान तपासण्यासाठी ट्रॅकिंग, पोच आणि विक्रेत्याच्या अटी जुळवा.", "Dispatch entry se shipment pata chalta hai. Delivery ya transit loss ke liye tracking, recipient acknowledgement aur seller ki terms compare karein.")
        elif topic == "consumer" and matter.subtype == "Order fulfilment dispute" and not PARCEL_CONTENTS.search(evidence):
            specific = words(language, "Compare the promised delivery date with the carrier's latest tracking entry. Ask the seller for proof of delivery or a revised date. If you requested a refund, keep the dated request and ask when and how the seller will respond.", "तय डिलीवरी तारीख और ट्रैकिंग रिकॉर्ड मिलाएँ। विक्रेता से प्राप्ति का प्रमाण या नई तारीख माँगें। धनवापसी के अनुरोध और उत्तर की प्रति रखें।", "ठरलेली वितरण तारीख व वाहतूक नोंद जुळवा. विक्रेत्याकडे पोच किंवा नवीन तारीख मागा. परताव्याची मागणी आणि उत्तर जपा.", "Promised delivery date aur tracking compare karein. Seller se delivery proof ya revised date maangein. Refund request aur reply ki dated copy rakhein.")
        elif topic == "consumer" and matter.subtype == "Order fulfilment dispute":
            specific = words(language, "Compare what was ordered with what actually arrived. Keep the original order, delivery record and dated complaint together. If you recorded the opening, preserve the original video and packaging. Ask the seller for its dispatch record and a written resolution.", "ऑर्डर और मिली वस्तु का मिलान करें। ऑर्डर, डिलीवरी और शिकायत के रिकॉर्ड साथ रखें। पैकेट खोलने का वीडियो है तो मूल प्रति सँभालें और विक्रेता से लिखित समाधान माँगें।", "ऑर्डर आणि प्रत्यक्ष आलेली वस्तू जुळवा. ऑर्डर, वितरणाची नोंद व तक्रार एकत्र ठेवा. पार्सल उघडतानाचा व्हिडिओ असल्यास मूळ प्रत जपा. विक्रेत्याकडे लेखी उत्तर मागा.", "Order aur mili hui cheez compare karein. Delivery record, original unboxing video aur complaint sambhalein. Seller se dispatch record aur written resolution maangein.")
        elif topic == "consumer" and matter.subtype == "Interrupted education or training service":
            specific = words(language, "Compare the enrolment terms with the instruction actually provided. Ask the institute for its closure date, an itemized fee statement and its written reason for retaining any fees. Other students can document their own payments and attendance separately.", "प्रवेश की शर्तें और हुई कक्षाएँ मिलाएँ। संस्था से बंद होने की तारीख, शुल्क का हिसाब और शुल्क रोकने का लिखित कारण माँगें।", "प्रवेशाच्या अटी आणि झालेल्या शिकवणीची तुलना करा. संस्थेकडे बंद झाल्याची तारीख, शुल्काचा हिशेब आणि शुल्क रोखण्याचे कारण लेखी मागा.", "Enrolment terms aur hui classes compare karein. Institute se closure date, fee breakup aur refund rokne ka written reason maangein.")
        elif topic == "consumer" and matter.subtype == "Equipment hire dispute":
            specific = words(language, "Compare the hire terms and the condition recorded at collection and return. Ask the shop for its inspection record, repair invoice and an itemized calculation before agreeing to a deposit deduction.", "किराये की शर्तें और सामान लेते व लौटाते समय उसकी हालत मिलाएँ। कटौती मानने से पहले जाँच रिपोर्ट, मरम्मत का बिल और हिसाब माँगें।", "भाड्याच्या अटी व वस्तू घेताना आणि परत करताना नोंदलेली स्थिती जुळवा. कपात मान्य करण्यापूर्वी तपासणीची नोंद, दुरुस्तीचे बिल व हिशेब मागा.", "Hire terms aur pickup aur return par item ki condition compare karein. Deposit deduction ke liye inspection record, repair bill aur breakup maangein.")
        if specific:
            lead = "\n\n".join(filter(None, (lead, specific) if handling else (specific, lead)))
            blocks = [body for key, body in zip(keys, blocks) if key not in ("purchase", "preserve")] + blocks[len(keys):]
    parts = list(dict.fromkeys(filter(None, (calculation, lead, *blocks, draft))))
    log_route(setting.environment, "citizen", topic, priority, mode, eligibility, invoked, sources.values(), fallback_code)
    return {"text": "\n\n".join(parts or [BLOCKS["coverage"].localized(language)]), "sources": list(sources.values()),
            "language": language, "mode": mode, "fallback_reason": fallback_reason, "priority": priority, "topic": topic, "context": memory,
            "draft": draft, "components": [{"id": key, "status": "answered" if covered.get(key) and not unverified and priority == "ordinary" else "limited"}
                                            for key in sorted(requested)]}
