from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api.documents import accept_upload
from backend.app.api.intelligence import start_case
from backend.app.config import ROOT, load_settings
from backend.app.db import make_engine
from backend.app.intelligence.schemas import StartIntake
from backend.app.migrations import migrate
from backend.app.models import Case, Document
from scripts.seed_demo import seed_accounts

DEMO_DIR = ROOT / "examples/pune-rental"
FILES = {
    "rental-agreement.txt": "agreement",
    "payment-receipt.txt": "payment",
    "citizen-statement.txt": "statement",
    "landlord-communication.txt": "communication",
}
REQUEST_ID = UUID("5d0c7411-9173-410a-957a-d52d83a64843")


def main() -> None:
    settings = load_settings()
    if settings.environment != "development":
        raise SystemExit("This seed requires APP_ENV=development.")
    engine = make_engine(settings)
    try:
        migrate(engine)
        with Session(engine, expire_on_commit=False) as db:
            citizen = seed_accounts(db)["citizen.demo@example.com"]
            db.commit()
            statement = (DEMO_DIR / "citizen-statement.txt").read_text(encoding="utf-8").strip()
            result = start_case(StartIntake(description=statement, request_id=REQUEST_ID), citizen, db)
            case = db.get(Case, result.case_id)
            if case.title == "Rental deposit enquiry":
                case.title = "Fictional Pune rental deposit"
                db.commit()
            existing = set(db.scalars(select(Document.original_name).where(Document.case_id == case.id)))
            for name, kind in FILES.items():
                if name not in existing:
                    accept_upload(settings, citizen, db, UUID(case.id), name, kind, (DEMO_DIR / name).read_bytes())
    finally:
        engine.dispose()
    print("Fictional Pune case and four documents are available in the citizen demo account.")


if __name__ == "__main__":
    main()
