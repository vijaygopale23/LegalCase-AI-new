from io import BytesIO
from zipfile import ZipFile

import pymupdf
import pytest
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.config import ROOT
from backend.app.documents.extraction import extract_file, locate_tesseract
from backend.app.models import CaseMembership, Document, FileDeletion
from backend.tests.test_foundation import create_case, login, provision_admin, register

DEMOS = ROOT / "examples/pune-rental"


def signed_in_case(client):
    register(client, "citizen", "citizen")
    login(client, "citizen", "citizen")
    return "/api/cases/" + create_case(client)["id"]


def upload(client, path, name, content, kind="other"):
    return client.post(path + "/documents", params={"name": name, "kind": kind}, content=content)


def native_pdf() -> bytes:
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((55, 60), "Fictional deposit payment on 1 April 2025: INR 30,000.")
        pdf.new_page().insert_text((55, 60), "Fictional second page confirms key handover.")
        return pdf.tobytes()


def word_file() -> bytes:
    body = b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Fictional deposit is INR 30,000.</w:t></w:r></w:p></w:body></w:document>'
    relationships = b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>'
    content_types = b'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'
    out = BytesIO()
    with ZipFile(out, "w") as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", relationships)
        archive.writestr("word/document.xml", body)
    return out.getvalue()


def image(format: str) -> bytes:
    picture = Image.new("RGB", (900, 230), "white")
    ImageDraw.Draw(picture).text(
        (35, 75), "FICTIONAL RECEIPT INR 30,000", font=ImageFont.load_default(size=42), fill="black",
    )
    output = BytesIO()
    picture.save(output, format)
    return output.getvalue()


@pytest.mark.parametrize(("name", "content", "location"), [
    ("draft.pdf", native_pdf, ("page", 2)),
    ("draft.docx", word_file, ("paragraph", 1)),
    ("receipt.txt", lambda: b"Fictional\nPaid INR 30,000", ("line", 2)),
])
def test_native_formats_preserve_source_and_bytes(client, name, content, location):
    path = signed_in_case(client)
    payload = content()
    response = upload(client, path, name, payload, "payment")
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "complete"
    url = path + "/documents/" + response.json()["id"]
    detail = client.get(url).json()
    expected_kind, expected_position = location
    assert any(item["kind"] == expected_kind and item["position"] == expected_position and item["text"]
               for item in detail["passages"])
    download = client.get(url + "/download")
    assert download.content == payload
    assert download.headers["content-disposition"].startswith("attachment;")
    assert client.get(path + "/documents").json()[0]["original_name"] == name
    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404
    assert list(client.app.state.settings.private_storage_path.iterdir()) == []


@pytest.mark.parametrize(("name", "format"), [("scan.jpg", "JPEG"), ("scan.png", "PNG")])
def test_ocr_unavailable_and_live_when_installed(name, format, tmp_path):
    media, result = extract_file(name, image(format), str(tmp_path / "no-ocr"))
    assert media.startswith("image/")
    assert result.status == "unavailable"
    assert "Tesseract is unavailable" in result.warnings[0]

    if locate_tesseract(""):
        _, live = extract_file(name, image(format), "")
        assert live.status == "complete", live.warnings
        assert live.passages[0].method == "ocr"
        assert "FICTIONAL RECEIPT" in live.passages[0].text


def test_scanned_pdf_uses_page_level_ocr(tmp_path):
    with pymupdf.open() as pdf:
        page = pdf.new_page(width=900, height=230)
        page.insert_image(page.rect, stream=image("PNG"))
        data = pdf.tobytes()
    _, missing = extract_file("scan.pdf", data, str(tmp_path / "no-ocr"))
    assert missing.status == "unavailable"
    if locate_tesseract(""):
        _, result = extract_file("scan.pdf", data, "")
        assert [(p.kind, p.position, p.method) for p in result.passages] == [("page", 1, "ocr")]
        assert "30,000" in result.passages[0].text


def test_upload_validation_limits_and_case_cleanup(client):
    path = signed_in_case(client)
    settings = client.app.state.settings
    settings.max_upload_bytes = 1024
    for name, body, status in [
        ("../escape.txt", b"fictional", 422), ("image.exe", b"fictional", 422),
        ("fake.pdf", b"fictional", 422), ("wrong.jpg", image("PNG")[:500], 422),
        ("empty.txt", b"", 422), ("binary.txt", b"\x00", 422),
        ("large.txt", b"a" * 1025, 413),
    ]:
        result = upload(client, path, name, body)
        assert result.status_code == status, (name, result.text)
    response = upload(client, path, "notice.txt", b"Fictional refund request")
    assert response.status_code == 201
    assert len(list(settings.private_storage_path.iterdir())) == 1
    assert client.delete(path).status_code == 204
    assert list(settings.private_storage_path.iterdir()) == []
    with Session(client.app.state.engine) as db:
        assert not db.scalars(select(Document)).all()
        assert not db.scalars(select(FileDeletion)).all()


def test_corrupt_and_long_uploads_and_duplicate_record_lifecycle(client):
    path = signed_in_case(client)
    original = b"Fictional receipt. INR 900."
    first = upload(client, path, "receipt.txt", original)
    second = upload(client, path, "copy.txt", original)
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] != second.json()["id"]
    assert upload(client, path, "damaged.docx", b"PK\x03\x04" + b"fictional broken archive").status_code == 422
    oversized = b"Fictional report entry.\n" * 1501
    rejected = upload(client, path, "long.txt", oversized)
    assert rejected.status_code == 422
    assert "1,500 lines" in rejected.json()["detail"]
    assert len(client.get(path + "/documents").json()) == 2
    assert client.delete(path + "/documents/" + first.json()["id"]).status_code == 204
    assert client.get(path + "/documents/" + second.json()["id"] + "/download").content == original


def test_document_permission_inherits_case_and_checks_document_case(client):
    path = signed_in_case(client)
    own_other = "/api/cases/" + create_case(client)["id"]
    document = upload(client, path, "receipt.txt", b"Fictional receipt INR 30,000", "payment").json()
    url = path + "/documents/" + document["id"]
    assert client.get(own_other + "/documents/" + document["id"]).status_code == 404
    client.post("/api/auth/logout")
    assert client.get(url + "/download").status_code == 401
    register(client, "citizen", "other")
    login(client, "citizen", "other")
    for method, target in [("GET", path + "/documents"), ("GET", url + "/download"), ("DELETE", url)]:
        assert client.request(method, target).status_code == 404
    assert upload(client, path, "file.txt", b"text").status_code == 404

    advocate = register(client, "advocate", "advocate")
    provision_admin(client)
    login(client, "admin", "admin")
    assert client.post(f"/api/admin/advocates/{advocate['id']}/verify").status_code == 200
    with Session(client.app.state.engine) as db:
        db.add(CaseMembership(case_id=path.rsplit("/", 1)[-1], user_id=advocate["id"]))
        db.commit()
    login(client, "advocate", "advocate")
    assert client.get(url + "/download").status_code == 200
    assert client.get(url).json()["passages"]
    assert client.delete(url).status_code == 403
    assert upload(client, path, "file.txt", b"text").status_code == 403
    assert client.post(url + "/decode", json={}).status_code == 403


def test_decoder_never_sends_arbitrary_uploads_to_gemini(client):
    path = signed_in_case(client)

    class Sentinel:
        def generate(self, *args):
            raise AssertionError("An arbitrary upload must never enter Gemini.")

    client.app.state.gemini = Sentinel()
    document = upload(client, path, "receipt.txt", b"Fictional but unbundled INR 30,000 receipt.", "payment").json()
    url = path + "/documents/" + document["id"]
    assert not client.get(url).json()["can_use_gemini"]
    response = client.post(url + "/decode", json={"use_gemini": True})
    assert response.status_code == 200, response.text
    assert response.json()["mode"] == "local"
    assert response.json()["findings"][0]["kind"] == "amount"
    member = upload(client, path, "renamed.txt", (DEMOS / "payment-receipt.txt").read_bytes()).json()
    assert client.get(path + "/documents/" + member["id"]).json()["can_use_gemini"]
