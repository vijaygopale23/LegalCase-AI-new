from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.api.documents import accept_upload
from backend.app.config import load_settings
from backend.app.db import make_engine
from backend.app.migrations import migrate
from backend.app.models import Case, CaseStatus, Document
from scripts.seed_demo import seed_accounts
from scripts.seed_pune_demo import DEMO_DIR, FILES, REQUEST_ID, main as seed_citizen
from backend.app.api.intelligence import INTAKE_NAMESPACE
from uuid import uuid5

EXTRA = {"landlord-counterstatement.txt": "communication", "key-log.txt": "handover"}
TITLE = "Fictional Pune deposit evidence review"


def load_files(settings, db, user, case, files):
    present = set(db.scalars(select(Document.original_name).where(Document.case_id == case.id)))
    for name, kind in files.items():
        if name not in present:
            accept_upload(settings, user, db, UUID(case.id), name, kind, (DEMO_DIR / name).read_bytes())


def main():
    settings = load_settings()
    if settings.environment != "development":
        raise SystemExit("Use APP_ENV=development for fictional samples.")
    seed_citizen()
    engine = make_engine(settings)
    try:
        migrate(engine)
        with Session(engine, expire_on_commit=False) as db:
            accounts = seed_accounts(db)
            citizen, advocate = accounts["citizen.demo@example.com"], accounts["advocate.demo@example.com"]
            citizen_id = str(uuid5(INTAKE_NAMESPACE, f"{citizen.id}:{REQUEST_ID}"))
            independent = db.scalar(select(Case).where(Case.owner_id == advocate.id, Case.title == TITLE))
            if not independent:
                independent = Case(
                    owner_id=advocate.id, title=TITLE, category="Housing & property", status=CaseStatus.IN_PROGRESS,
                    description=(DEMO_DIR / "citizen-statement.txt").read_text(encoding="utf-8").strip(),
                )
                db.add(independent)
            db.commit()
            load_files(settings, db, citizen, db.get(Case, citizen_id), EXTRA)
            load_files(settings, db, advocate, independent, FILES | EXTRA)
    finally:
        engine.dispose()
    print("Fictional Pune workspaces are ready for the citizen and verified advocate demo accounts.")


if __name__ == "__main__":
    main()
