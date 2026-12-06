from dataclasses import dataclass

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


OFFICIAL_SOURCES = (
    OfficialSource(
        "mh-rent", "rent.pdf", "The Maharashtra Rent Control Act, 1999", "Maharashtra",
        "Department text as on 7 March 2025",
        "https://lj.maharashtra.gov.in/en/document/the-maharashtra-rent-control-act-1999-text-as-on-7th-march-2025-2/",
        "https://cdnbbsr.s3waas.gov.in/s36a4cbdaedcbda0fa8ddc7ea32073c475/uploads/2025/09/202509291118283885.pdf",
        ("29", "31", "33", "55", "56"),
    ),
    OfficialSource(
        "contract", "contract.pdf", "The Indian Contract Act, 1872", "India (Central Act)",
        "India Code consolidated PDF; publication revision not stated",
        "https://www.indiacode.nic.in/handle/123456789/2187",
        "https://www.indiacode.nic.in/bitstream/123456789/2187/2/A187209.pdf",
        ("73", "74", "75"),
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
    page: int
    text: str
    act: str
    jurisdiction: str
    version: str
    source_url: HttpUrl
    pdf_url: HttpUrl


class Corpus(BaseModel):
    version: int = 1
    checksums: dict[str, str]
    passages: list[Passage]
