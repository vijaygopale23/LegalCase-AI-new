import hashlib
import re
from functools import lru_cache

from ..config import ROOT
from ..intelligence.provider import Gemini, GenerationUnavailable, fingerprint
from .schemas import DecoderFinding, DecoderOutput, DecoderResult, PassageView

FIXTURES = ROOT / "examples/pune-rental"
DECODER_VERSION = 1

AMOUNT = re.compile(r"(?:₹|Rs\.?\s*|INR\s*)\s*\d[\d,]*(?:\.\d{1,2})?", re.I)
DATE = re.compile(
    r"\b(?:\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}-\d{2}-\d{2}|"
    r"\d{1,2}\s+(?:Jan\w*|Feb\w*|Mar\w*|Apr\w*|May|Jun\w*|Jul\w*|Aug\w*|"
    r"Sep\w*|Oct\w*|Nov\w*|Dec\w*)\s+\d{4})\b", re.I,
)
KEYWORDS = {
    "obligation": (r"\b(shall|must|will return|is required to|agrees? to|payable)\b",
                   "This passage describes something a party is expected to do. Check who must act and when."),
    "issue": (r"\b(deduct\w*|withh[eo]ld\w*|disput\w*|penalt\w*|interest|damages)\b",
              "This passage may need follow-up. Ask for the underlying amounts, terms or records."),
    "clause": (r"\b(deposit|refund|notice|terminat\w*|handover|rent|renew\w*|repair\w*)\b",
               "This passage identifies a term worth checking against the other records in your case."),
}


@lru_cache(maxsize=1)
def demo_hashes() -> frozenset[str]:
    hashes = set()
    for name in ("rental-agreement.txt", "payment-receipt.txt", "citizen-statement.txt", "landlord-communication.txt", "landlord-counterstatement.txt", "key-log.txt"):
        path = FIXTURES / name
        if not path.is_file():
            continue
        original = path.read_bytes()
        normalized = original.replace(b"\r\n", b"\n")
        hashes.update(hashlib.sha256(content).hexdigest() for content in (normalized, normalized.replace(b"\n", b"\r\n")))
    return frozenset(hashes)


def is_demo_document(sha256: str) -> bool:
    return sha256 in demo_hashes()


def normalized_text(text: str) -> str:
    return " ".join(text.split())


def local_decode(passages: list[PassageView], notice: str = "") -> DecoderResult:
    findings = []
    seen = set()
    for passage in passages:
        for phrase in re.split(r"(?<=[.!?])\s+(?=[A-Z])|\n+", passage.text):
            quote = phrase.strip()[:240]
            if len(quote) < 5:
                continue
            candidates = []
            if AMOUNT.search(quote):
                candidates.append(("amount", "This passage names a monetary amount. Check its purpose and whether payment is recorded."))
            if DATE.search(quote):
                candidates.append(("date", "This passage names a date. Compare it with any payment, notice or handover record."))
            candidates.extend((kind, message) for kind, (pattern, message) in KEYWORDS.items() if re.search(pattern, quote, re.I))
            for kind, explanation in candidates:
                key = (kind, quote)
                if key in seen or sum(finding.kind == kind for finding in findings) >= 3:
                    continue
                seen.add(key)
                findings.append(DecoderFinding(kind=kind, reference_id=passage.id, quote=quote, explanation=explanation))
    summary = (
        "The local scan highlighted phrases to review in the original document." if findings
        else "The local scan found no matching clauses, amounts, dates or obligations in the extracted text."
    )
    if not passages:
        summary = "There is no extracted text to explain. Review the extraction status and the original document."
    return DecoderResult(mode="local", summary=summary, findings=findings[:14], notice=notice)


def decoder_key(sha256: str, model: str) -> str:
    return fingerprint(DECODER_VERSION, sha256, model)


def decode_demo(gemini: Gemini, passages: list[PassageView]) -> DecoderResult:
    subset = {item.id: item.text[:1400] for item in passages[:15]}
    output = gemini.generate(
        "Explain the fictional document in plain language. Every finding must cite its supplied passage ID and a verbatim "
        "quote. Flag possible issues as questions. Report amounts, dates, important clauses and obligations when present. "
        "Describe what the document says without legal conclusions. Never invent a reference or fact.",
        {"passages": subset}, DecoderOutput,
    )
    if not output.findings or any(
        item.reference_id not in subset or normalized_text(item.quote) not in normalized_text(subset[item.reference_id])
        for item in output.findings
    ):
        raise GenerationUnavailable("The Gemini explanation could not be checked against the document text.")
    return DecoderResult(mode="gemini", **output.model_dump())
