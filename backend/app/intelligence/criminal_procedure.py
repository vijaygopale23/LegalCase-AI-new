"""The small, versioned criminal-procedure coverage shared by both portals."""

import re

from .aid_answers import words
from .resolution.legal import citation
from ..legal.sources import checked_passage


PROVISIONS = {
    "173": ("information relating to the commission of a cognizable offence", r"Every information relating to the commission of a cognizable offence"),
    "174": ("non cognizable Magistrate order investigate refer informant", r"No police officer shall investigate a non-cognizable case without the order of a Magistrate"),
    "531": ("Code Criminal Procedure pending appeal inquiry investigation savings commencement", r"appeal, application, trial, inquiry or investigation pending"),
}


def complaint_comparison(retrieval, question, language="en"):
    if not re.search(r"\b(?:fir|nc complaint|cogni[sz]able|173|174|531|crpc)\b|एफआईआर|एफआयआर|अदखलपात्र", question, re.I):
        return "The registered criminal-procedure coverage is limited to recording cognizable and non-cognizable information and the relevant transitional provision.", []
    historical = bool(re.search(r"\b(?:crpc|1973|historical|before (?:july|1 july) 2024|(?:19\d\d|20(?:0\d|1\d|2[0-3])))\b", question, re.I))
    foreign_provision = any(number not in PROVISIONS for number in re.findall(r"\b(?:section|sec\.)\s*(\d+)\b", question, re.I))
    if foreign_provision and not historical:
        return "The collection does not verify the requested criminal procedure provision. It supports selected BNSS provisions only.", []
    required = ("531",) if historical else tuple(PROVISIONS)
    passages = {}
    for number in required:
        query, anchor = PROVISIONS[number]
        result = retrieval.search(query, source_keys=("bnss",), sections=(number,))
        matched = next((item for item in result.passages if item.source_key == "bnss" and item.section == number
                        and item.retrieved_on and item.checksum and checked_passage(item) and re.search(anchor, item.text, re.I)), None)
        if matched:
            passages[number] = citation(matched, anchor).model_dump(mode="json")
    if len(passages) != len(required):
        return words(language, "I couldn’t verify the requested criminal procedure from the registered sources. The date and stage of any existing proceeding matter for selecting the applicable law.",
                     "पंजीकृत स्रोतों से इस प्रक्रिया की पुष्टि नहीं हुई। मामले की तारीख और उसकी स्थिति जाँचें।",
                     "नोंदणीकृत स्रोतांतून या प्रक्रियेची खात्री झाली नाही. प्रकरणाची तारीख आणि टप्पा तपासा.",
                     "Registered sources se is procedure ki pushti nahi hui. Case ki date aur stage confirm karein."), []
    if historical:
        return ("Section 531 of the BNSS preserves the Code of Criminal Procedure, 1973 for specified proceedings and investigations already pending at commencement on 1 July 2024. This collection does not verify the old Code’s FIR and non-cognizable recording provisions. Confirm which framework applies before using either procedure.", list(passages.values()))
    body = words(language,
        "Under the Bharatiya Nagarik Suraksha Sanhita (BNSS), in force for these provisions from 1 July 2024:\n\n| Record | What happens |\n| --- | --- |\n| FIR (First Information Report), section 173 | Police record information about a cognizable offence. The information may be given irrespective of where the offence occurred. |\n| NC (non-cognizable) entry, section 174 | Police record the substance of the information and refer the informant to the Magistrate. Police need a Magistrate’s order to investigate a non-cognizable case. |\n\nWhich entry applies depends on the alleged offence. Section 531 preserves the earlier Code for specified proceedings and investigations already pending at commencement.",
        "BNSS की धारा 173 के तहत संज्ञेय अपराध की सूचना पुलिस दर्ज करती है। ऐसी सूचना घटना के इलाके से अलग थाने में भी दी जा सकती है। धारा 174 के तहत असंज्ञेय शिकायत में पुलिस जानकारी दर्ज करती है और मजिस्ट्रेट के पास भेजती है। जाँच के लिए मजिस्ट्रेट का आदेश चाहिए। ये प्रावधान 1 जुलाई 2024 से लागू हैं। उस दिन पहले से लंबित कुछ मामलों में धारा 531 के तहत पुरानी संहिता लागू रह सकती है।",
        "BNSS कलम 173 नुसार दखलपात्र गुन्ह्याची माहिती पोलिस नोंदवतात. घटना दुसऱ्या भागात झाली असली तरी माहिती देता येते. कलम 174 नुसार अदखलपात्र तक्रारीची माहिती नोंदवून पोलिस तक्रारदाराला दंडाधिकाऱ्याकडे पाठवतात. अशा प्रकरणाच्या तपासासाठी दंडाधिकाऱ्याचा आदेश लागतो. ही कलमे 1 जुलै 2024 पासून लागू आहेत. त्या दिवशी आधीपासून प्रलंबित असलेल्या काही प्रकरणांना कलम 531 नुसार जुनी संहिता लागू राहू शकते.",
        "BNSS section 173 mein police cognizable offence ki information record karti hai, chahe incident kisi doosre area mein hua ho. Section 174 mein NC complaint record karke informant ko Magistrate ke paas bheja jata hai. Investigation ke liye Magistrate ka order chahiye. Yeh provisions 1 July 2024 se lagu hain. Us date par pending kuch cases mein section 531 ke tahat purana Code lagu reh sakta hai.")
    return body, list(passages.values())
