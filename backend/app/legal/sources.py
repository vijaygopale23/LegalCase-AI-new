from dataclasses import dataclass
from datetime import date
from typing import Literal

from pydantic import BaseModel, HttpUrl


@dataclass(frozen=True)
class OfficialSource:
    key: str
    filename: str
    act: str
    jurisdiction: str
    version: str
    source_url: str
    pdf_url: str
    sections: tuple[str, ...]
    publisher: str = ""
    kind: Literal["legislation", "rules", "guidance", "judgment"] = "legislation"
    format: Literal["pdf", "html"] = "pdf"
    effective_on: date | None = None


OFFICIAL_SOURCES = (
    OfficialSource(
        "cyber-reporting", "cyber-response.html", "National Cybercrime Response Mechanism", "India",
        "Ministry of Home Affairs statement of 22 July 2026",
        "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2287674&lang=1&reg=1",
        "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2287674&lang=1&reg=1", ("reporting",),
        "Ministry of Home Affairs via Press Information Bureau", "guidance", "html",
    ),
    OfficialSource(
        "bns-safety", "bns-safety.html", "The Bharatiya Nyaya Sanhita, 2023", "India (Central Act)",
        "Act No. 45 of 2023, selected provisions effective 1 July 2024",
        "https://www.indiacode.nic.in/handle/123456789/20062",
        "https://www.ncrb.mha.gov.in/uploads/SankalanPortal/ChaptersBNS.html", ("308", "351"),
        "National Crime Records Bureau, Ministry of Home Affairs", "legislation", "html", date(2024, 7, 1),
    ),
    OfficialSource(
        "women-support", "women-helpline.html", "Women Helpline and One Stop Centre referrals", "India",
        "Official Women Helpline guidance", "https://wcd.gov.in/women/help",
        "https://wcd.gov.in/women/help", ("support",),
        "Ministry of Women and Child Development", "guidance", "html",
    ),
    OfficialSource(
        "insurance-grievance", "bima-bharosa-faq.html", "Bima Bharosa grievance FAQ", "India",
        "Official policyholder guidance, FAQ snapshot", "https://bimabharosa.irdai.gov.in/Home/FAQ",
        "https://bimabharosa.irdai.gov.in/Home/FAQ", ("insurer", "tracking"),
        "Insurance Regulatory and Development Authority of India", "guidance", "html",
    ),
    OfficialSource(
        "bank-grievance", "rbi-ombudsman-2026.html", "Reserve Bank Integrated Ombudsman Scheme announcement", "India",
        "RBI publication on the 2026 Scheme", "https://www.rbi.org.in/CommonPerson/english/Scripts/PressReleases.aspx?Id=3407",
        "https://www.rbi.org.in/CommonPerson/english/Scripts/PressReleases.aspx?Id=3407", ("complaint",),
        "Reserve Bank of India", "guidance", "html",
    ),
    OfficialSource(
        "upi-setup", "bhim-upi-setup.html", "BHIM UPI setup and transaction guidance", "India",
        "Official BHIM setup guide", "https://www.bhimupi.org.in/what-we-do",
        "https://www.bhimupi.org.in/what-we-do", ("registration", "transactions"),
        "NPCI BHIM Services Limited", "guidance", "html",
    ),
    OfficialSource(
        "airtel-bank-complaints", "airtel-bank-complaints.html", "Airtel Payments Bank complaint escalation", "India",
        "Official bank contact and escalation page", "https://www.airtelpayments.bank.in/static/contact-us",
        "https://www.airtelpayments.bank.in/static/contact-us", ("levels",),
        "Airtel Payments Bank", "guidance", "html",
    ),
    OfficialSource(
        "wage-grievance", "labour-samadhan.html", "Ministry of Labour and Employment – SAMADHAN States", "India",
        "Official grievance portal directory", "https://apps.labour.gov.in/state-samadhan/",
        "https://apps.labour.gov.in/state-samadhan/", ("wages",),
        "Ministry of Labour and Employment", "guidance", "html",
    ),
    OfficialSource(
        "mh-rent", "rent.pdf", "The Maharashtra Rent Control Act, 1999", "Maharashtra",
        "Department text as on 7 March 2025",
        "https://lj.maharashtra.gov.in/en/document/the-maharashtra-rent-control-act-1999-text-as-on-7th-march-2025-2/",
        "https://cdnbbsr.s3waas.gov.in/s36a4cbdaedcbda0fa8ddc7ea32073c475/uploads/2025/09/202509291118283885.pdf",
        ("29", "31", "33", "55", "56"), "Maharashtra Law and Judiciary Department",
    ),
    OfficialSource(
        "contract", "contract.pdf", "The Indian Contract Act, 1872", "India (Central Act)",
        "India Code consolidated PDF; publication revision not stated",
        "https://www.indiacode.nic.in/handle/123456789/2187",
        "https://www.indiacode.nic.in/bitstream/123456789/2187/2/A187209.pdf",
        ("73", "74", "75"), "India Code",
    ),
    OfficialSource(
        "contract-court", "contract-court.pdf", "The Indian Contract Act, 1872", "India (Central Act)",
        "High Court of Tripura scan, section 73 excerpt transcribed from page 47",
        "https://thc.nic.in/Central%20Governmental%20Acts/Contract%20Act%2C%201872.pdf",
        "https://thc.nic.in/Central%20Governmental%20Acts/Contract%20Act%2C%201872.pdf", ("73",),
        "High Court of Tripura",
    ),
    OfficialSource(
        "consumer-act", "consumer-act.pdf", "The Consumer Protection Act, 2019", "India (Central Act)",
        "Act No. 35 of 2019, selected provisions in the Gazette text",
        "https://consumeraffairs.gov.in/pages/consumer-protection-acts",
        "https://consumeraffairs.gov.in/public/upload/files/CP%20Act%202019_1732700731.pdf",
        ("2", "34", "35", "37", "39", "69"), "Department of Consumer Affairs", effective_on=date(2020, 7, 20),
    ),
    OfficialSource(
        "consumer-1986", "consumer-1986-delhi.html", "The Consumer Protection Act, 1986", "India (historical Central Act)",
        "Historical Act 68 of 1986, text published by the Delhi State Commission",
        "https://scdrc.delhi.gov.in/scdrc/consumer-protection-act-1986",
        "https://scdrc.delhi.gov.in/scdrc/consumer-protection-act-1986",
        ("2", "11", "12", "14", "24A"), "Delhi State Consumer Disputes Redressal Commission", "legislation", "html",
    ),
    OfficialSource(
        "consumer-jurisdiction", "consumer-jurisdiction.pdf", "Consumer Protection (Jurisdiction of Consumer Commissions) Rules, 2021",
        "India", "Gazette notification G.S.R. 912(E), 30 December 2021",
        "https://consumeraffairs.gov.in/pages/consumer-protection-acts",
        "https://consumeraffairs.gov.in/public/upload/files/232278_1732705181.pdf", ("3", "4", "5"),
        "Department of Consumer Affairs", "rules", effective_on=date(2021, 12, 30),
    ),
    OfficialSource(
        "consumer-fees", "consumer-fees.pdf", "Consumer Protection (Consumer Disputes Redressal Commissions) (Amendment) Rules, 2023",
        "India", "Gazette notification G.S.R. 606(E), 17 August 2023",
        "https://consumeraffairs.gov.in/pages/consumer-protection-acts",
        "https://consumeraffairs.gov.in/public/upload/files/CDRC%20Amendment%20Rules%202023-1_1732707073.pdf",
        ("7(2)",), "Department of Consumer Affairs", "rules", effective_on=date(2023, 8, 17),
    ),
    OfficialSource(
        "consumer-filing", "consumer-filing.pdf", "e-Jagriti consumer complaint filing guide", "India",
        "Official portal help document", "https://e-jagriti.gov.in/help-docs",
        "https://e-jagriti.gov.in/static/media/CC_Filing.34e0fc5dd03b1d864cab.pdf", ("filing",),
        "e-Jagriti and National Informatics Centre", "guidance",
    ),
    OfficialSource(
        "nch", "nch.html", "National Consumer Helpline", "India", "Official portal FAQ snapshot",
        "https://www.consumerhelpline.gov.in/public/about", "https://www.consumerhelpline.gov.in/public/about",
        ("contact", "submission", "role"), "Department of Consumer Affairs", "guidance", "html",
    ),
    OfficialSource(
        "consumer-unit", "consumer-unit.html", "Consumer Protection Unit", "India", "Official Department website snapshot",
        "https://consumeraffairs.gov.in/pages/consumer-protection-unit", "https://consumeraffairs.gov.in/pages/consumer-protection-unit",
        ("commission",), "Department of Consumer Affairs", "guidance", "html",
    ),
    OfficialSource(
        "mh-consumer-preparation", "mh-consumer-preparation.html", "Maharashtra Consumer Commission complaint preparation",
        "Maharashtra", "State Commission guidance dated 15 October 2025, selected preparation instructions",
        "https://grahak.maharashtra.gov.in/en/grievance-redressal-2/", "https://grahak.maharashtra.gov.in/en/grievance-redressal-2/",
        ("paper", "complaint-details", "verification"), "Maharashtra State Consumer Disputes Redressal Commission", "guidance", "html",
    ),
    OfficialSource(
        "nalsa", "nalsa.html", "National Legal Services Authority — Legal Aid", "India", "Official legal aid page snapshot",
        "https://nalsa.gov.in/legal-aid/", "https://nalsa.gov.in/legal-aid/",
        ("application",), "National Legal Services Authority", "guidance", "html",
    ),
    OfficialSource(
        "emergency", "emergency.html", "Emergency Response Support System", "India", "Official emergency services page snapshot",
        "https://www.mha.gov.in/emergency-response-support-system-erss",
        "https://www.mha.gov.in/emergency-response-support-system-erss", ("contact",),
        "Ministry of Home Affairs", "guidance", "html",
    ),
    OfficialSource(
        "sci-maruti", "sci-maruti.pdf", "Maruti Udyog Ltd. v. Susheel Kumar Gabgotra & Anr.", "India",
        "Civil Appeal 3734 of 2000, judgment dated 29 March 2006",
        "https://api.sci.gov.in/jonew/judis/27602.pdf",
        "https://api.sci.gov.in/jonew/judis/27602.pdf", ("background", "reasoning", "decision"),
        "Supreme Court of India", "judgment",
    ),
    OfficialSource(
        "sci-yash-raj", "sci-yash-raj.pdf", "Yash Raj Films Pvt. Ltd. v. Afreen Fatima Zaidi & Anr.", "India",
        "2024 INSC 328, judgment dated 22 April 2024",
        "https://api.sci.gov.in/supremecourt/2021/21136/21136_2021_4_1501_52425_Judgement_22-Apr-2024.pdf",
        "https://api.sci.gov.in/supremecourt/2021/21136/21136_2021_4_1501_52425_Judgement_22-Apr-2024.pdf",
        ("background", "reasoning", "decision"), "Supreme Court of India", "judgment",
    ),
    OfficialSource(
        "financial-fraud", "financial-fraud.html", "National Cybercrime Reporting Portal financial fraud reporting", "India",
        "Official Ministry website snapshot", "https://mrm-ncrp.mha.gov.in/restoration/", "https://mrm-ncrp.mha.gov.in/restoration/",
        ("reporting",), "Ministry of Home Affairs", "guidance", "html",
    ),
    OfficialSource(
        "bnss", "bnss.html", "The Bharatiya Nagarik Suraksha Sanhita, 2023", "India (Central Act)",
        "Act No. 46 of 2023, effective 1 July 2024 under S.O. 848(E) for these provisions",
        "https://www.indiacode.nic.in/indiacode/handle/123456789/20099?view_type=browse",
        "https://www.ncrb.mha.gov.in/uploads/SankalanPortal/ChaptersBNSS.html",
        ("173", "174", "531"), "National Crime Records Bureau, Ministry of Home Affairs", "legislation", "html",
        effective_on=date(2024, 7, 1),
    ),
)
SOURCE_BY_KEY = {source.key: source for source in OFFICIAL_SOURCES}

MODEL_BASE = "https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/5641a7880f40ebf4035d05e60c5f9b7a9c272c84/"
MODEL_FILES = {
    "tokenizer.json": "tokenizer.json",
    "model_quint8_avx2.onnx": "onnx/model_quint8_avx2.onnx",
}


class Passage(BaseModel):
    id: str
    source_key: str
    section: str
    page: int | None = None
    text: str
    act: str
    jurisdiction: str
    version: str
    source_url: HttpUrl
    pdf_url: HttpUrl
    publisher: str = ""
    retrieved_on: date | None = None
    effective_on: date | None = None
    kind: Literal["legislation", "rules", "guidance", "judgment"] = "legislation"
    checksum: str = ""


class Corpus(BaseModel):
    version: int = 1
    checksums: dict[str, str]
    passages: list[Passage]


def checked_passage(passage: Passage) -> bool:
    source = SOURCE_BY_KEY.get(passage.source_key)
    return bool(source and passage.section in source.sections and passage.text.strip()
                and ((passage.page is None and source.format == "html") or
                     (passage.page is not None and passage.page > 0 and source.format == "pdf"))
                and str(passage.pdf_url) == source.pdf_url and str(passage.source_url) == source.source_url
                and passage.act == source.act and passage.jurisdiction == source.jurisdiction
                and passage.version == source.version and passage.kind == source.kind
                and (not source.publisher or passage.publisher in ("", source.publisher))
                and passage.effective_on == source.effective_on)
