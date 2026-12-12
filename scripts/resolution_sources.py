import re
from collections import defaultdict
from html.parser import HTMLParser

import pymupdf

from backend.app.documents.extraction import Extraction, OCR, locate_tesseract
from backend.app.legal.sources import OfficialSource


def clean(text: str) -> str:
    return " ".join(text.split())


class VisibleText(HTMLParser):
    BLOCKS = {"article", "section", "h1", "h2", "h3", "h4", "p", "br", "li", "td", "div"}
    HIDDEN = {"script", "style", "template", "noscript", "svg"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.HIDDEN:
            self.hidden += 1
        elif tag in self.BLOCKS and not self.hidden:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.HIDDEN and self.hidden:
            self.hidden -= 1
        elif tag in self.BLOCKS and not self.hidden:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


HTML_MARKERS = {
    "cyber-reporting": {"reporting": (r"public to report incidents pertaining to all types of cyber crimes",)},
    "women-support": {"support": (r"Women Helpline can be contacted.{0,140}\b181\b", r"Women Helpline provides.{0,260}One Stop Centres")},
    "bns-safety": {"308": (r"^308\.\s*\(1\) Whoever intentionally puts", r"^\(3\) Whoever, in order to the committing of extortion"),
                   "351": (r"^351\.+\s*\(1\) Whoever threatens another",)},
    "insurance-grievance": {"insurer": (r"approach the Grievance Redressal Officer", r"written acknowledgement of your complaint"),
                           "tracking": (r"registration of complaint in Bima Bharosa", r"status of the complaint.*insurer system")},
    "bank-grievance": {"complaint": (r"complaint can be filed before the RBI Ombudsman if",)},
    "upi-setup": {"registration": (r"SIM card which has the mobile number registered",),
                  "transactions": (r"raise disputes in case of failed/pending transactions",)},
    "airtel-bank-complaints": {"levels": (r"submit the online complaint form", r"you are not satisfied.{0,35}resolution provided at level\s*[12]")},
    "wage-grievance": {"wages": (r"Delay in Payments|unauthori[sz]ed deduction|SAMADHAN Portal is a digital initiative",)},
    "financial-fraud": {"reporting": (r"financial fraud.{0,45}1930|report a cybercrime",)},
    "mh-consumer-preparation": {
        "paper": (r"A4/laser paper", r"Begin the complaint halfway down"),
        "complaint-details": (r"Name and address of the complainant", r"Name and address of the opposite party", r"Details of facts or circumstances", r"numbered paragraphs and prayer for relief"),
        "verification": (r"Supporting documents and affidavits must accompany", r"authorized representative must sign"),
    },
    "nch": {
        "contact": (r"toll.free.{0,130}\b1915\b|1800-11-4000\s+or\s+1915",),
        "role": (r"pre.litigation|cannot guarantee|no guarantee|does registering.{0,60}guarantee",),
        "submission": (r"step [12].{0,130}(?:registration|user id)|(?:register|grievance).{0,95}(?:attaching|documents)",),
    },
    "consumer-unit": {"commission": (r"three.tier quasi.judicial|administers.{0,90}jagriti|division for e.jagriti",)},
    "nalsa": {"application": (r"apply online for (?:getting )?(?:free )?legal aid|making an application|approach the concerned authority|15100",)},
    "emergency": {"contact": (r"emergency number.{0,45}\b112\b|number.{0,15}\b112\b",)},
}


def read_html(data: bytes, source: OfficialSource) -> dict:
    parser = VisibleText()
    parser.feed(data.decode("utf-8"))
    cleaned = [clean(line) for line in "".join(parser.parts).splitlines() if line.strip()]
    if source.key == "bnss":
        # Precise body anchors exclude the table of contents and cross-references.
        if not any(re.search(r"bharatiya nagarik suraksha sanhita,? 2023", line, re.I) for line in cleaned):
            raise ValueError("BNSS identity could not be confirmed.")
        sections = {
            "173": (r"^173\.\s*\(1\) Every information relating", r"^Information as to non-?\s*cognizable"),
            "174": (r"^174\.\s*\(1\) When information is given", r"^Police officer.s power to investigate"),
            "531": (r"^531\.\s*\(1\) The Code of Criminal Procedure", r"^Note: For Reference"),
        }
        buckets = {}
        for number, (start, end) in sections.items():
            first = next((i for i, line in enumerate(cleaned) if re.search(start, line, re.I)), None)
            stop = next((i for i in range(first + 1, len(cleaned)) if re.search(end, cleaned[i], re.I)), None) if first is not None else None
            if first is not None and stop is not None and stop - first < 24:
                buckets[number, None] = cleaned[first:stop]
        return buckets
    if source.key == "consumer-1986":
        if not any(re.search(r"(?:consumer protection act,? 1986|68 of 1986)", line, re.I) for line in cleaned):
            raise ValueError("Historical Act identity could not be confirmed.")
        active = ""
        buckets = defaultdict(list)
        for line in cleaned:
            heading = re.match(r"^(\d{1,2}[A-Z]?)\s*\.\s+(?=[A-Z])", line)
            if heading:
                active = heading[1]
            if active in source.sections:
                buckets[active, None].append(line)
        return buckets
    blocks = list(dict.fromkeys(line for line in cleaned if len(line) >= (15 if source.key == "wage-grievance" else 20)))
    return {(section, None): [line[:1500] for line in blocks
                               if any(re.search(pattern, line, re.I) for pattern in patterns)][:8]
            for section, patterns in HTML_MARKERS[source.key].items()}


HEADING = re.compile(r"^(\d{1,3})\.\s*(?=[A-Za-z(])")


def numbered_pdf(pages: list[list[str]], source: OfficialSource):
    buckets = defaultdict(list)
    active = None
    for index, lines in enumerate(pages, 1):
        for raw in lines:
            line = clean(raw)
            if not line or line.isnumeric() or "GAZETTE OF INDIA" in line or re.match(r"^(?:SEC\. 1|\[PART II)", line):
                continue
            heading = HEADING.match(line)
            if heading:
                active = heading[1]
            if active in source.sections:
                buckets[active, index].append(line)
    return buckets


def read_registered_pdf(data: bytes, source: OfficialSource):
    if not data.startswith(b"%PDF-"):
        raise ValueError("Expected an official PDF.")
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        if source.key == "contract-court":
            if pdf.is_repaired or len(pdf) < 47:
                raise ValueError("The scanned contract source is incomplete.")
            extraction = Extraction()
            scan = pdf[46].get_pixmap(dpi=220).tobytes("png")
            text = clean(OCR(locate_tesseract("")).text(scan, "Page 47", extraction))
            matched = re.search(r"73\.\s*Compensation for loss or damage caused by breach of contract[.— ]+"
                                r"(When a contract has been broken,.+?remote and indirect loss or damage sustained by reason of the breach\.)",
                                text, re.I)
            if not matched or "naturally arose in the usual course" not in matched[1]:
                raise ValueError("The scanned Section 73 excerpt could not be verified.")
            return {("73", 47): [matched[1]]}
        pages = [page.get_text(sort=source.key == "consumer-fees").splitlines() for page in pdf]
    first = clean(" ".join(line for page in pages[:2] for line in page))
    if source.key == "consumer-act" and re.search(r"35\s+OF\s+2019", first, re.I):
        return numbered_pdf(pages, source)
    if source.key == "consumer-jurisdiction" and re.search(r"912\s*\(E\)", first, re.I):
        return numbered_pdf(pages, source)
    if source.key == "consumer-fees" and re.search(r"606\s*\(E\)", first, re.I):
        return {("7(2)", index): [line.strip() for line in page
                if re.match(r"^\s*\(\d+\)\s+(?:Upto|Above)\s+Rupees", line, re.I) or
                ("Table shall be substituted" in line) or ("Amount of fee payable" in line)]
                for index, page in enumerate(pages, 1) if index >= 2}
    if source.key == "consumer-filing" and "Consumer Complaint (CC)" in first:
        return {("filing", index): [line.strip() for line in page if line.strip() and not line.startswith("e-Jagriti Help Document")]
                for index, page in enumerate(pages, 1) if index in (2, 3, 9, 10, 12, 13)}
    raise ValueError("The registered document identity could not be confirmed.")
