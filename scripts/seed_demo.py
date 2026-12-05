from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.config import load_settings
from backend.app.db import Base, make_engine, utc_now
from backend.app.models import AdvocateProfile, Case, CaseStatus, Role, User, VerificationStatus
from backend.app.security import PASSWORDS, audit

DEMO_PASSWORD = "LCAI-Demo-2026!"
ADMIN_PASSWORD = "LCAI-Admin-Demo-2026!"

DEMO_USERS = [
    ("Ananya Rao", "citizen.demo@example.com", Role.CITIZEN, DEMO_PASSWORD),
    ("Arjun Mehta", "advocate.demo@example.com", Role.ADVOCATE, DEMO_PASSWORD),
    ("Mira Shah", "advocate.pending@example.com", Role.ADVOCATE, DEMO_PASSWORD),
    ("Demo Administrator", "admin.demo@example.com", Role.ADMIN, ADMIN_PASSWORD),
]


def seed_accounts(db: Session) -> dict[str, User]:
    users = {}
    for name, email, role, password in DEMO_USERS:
        user = db.scalar(select(User).where(User.email == email))
        if user:
            if user.role != role or not PASSWORDS.verify(password, user.password_hash):
                raise SystemExit(f"Demo account conflict for {email}. No seed changes committed.")
        else:
            user = User(name=name, email=email, role=role, password_hash=PASSWORDS.hash(password))
            if role == Role.ADVOCATE:
                enrolment = "DEMO/101/2026" if email.startswith("advocate.demo") else "DEMO/102/2026"
                user.advocate_profile = AdvocateProfile(
                    enrolment_number=enrolment, bar_council="Fictional Demo Bar Council"
                )
            db.add(user)
            db.flush()
            audit(db, user.id, "demo.account_created", "user", user.id)
        users[email] = user
    return users


def main() -> None:
    settings = load_settings()
    if settings.environment != "development":
        raise SystemExit("The demo seed requires APP_ENV=development.")

    engine = make_engine(settings)
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            users = seed_accounts(db)
            admin = users["admin.demo@example.com"]
            advocate = users["advocate.demo@example.com"]
            profile = advocate.advocate_profile
            if profile.verification_status == VerificationStatus.PENDING:
                profile.verification_status = VerificationStatus.VERIFIED
                profile.verified_by_id = admin.id
                profile.verified_at = utc_now()
                audit(db, admin.id, "advocate.verified", "user", advocate.id)

            records = [
                ("citizen.demo@example.com", "Rental deposit dispute", "Housing & property",
                 "Fictional scenario. Ananya says a deposit was withheld after she returned the keys to a rental flat.",
                 CaseStatus.IN_PROGRESS),
                ("citizen.demo@example.com", "Faulty appliance refund", "Consumer", "", CaseStatus.OPEN),
                ("advocate.demo@example.com", "Unpaid design services invoice", "Civil",
                 "Fictional scenario. A design studio alleges that an invoice for completed work remains unpaid.",
                 CaseStatus.IN_PROGRESS),
                ("advocate.demo@example.com", "Commercial lease review", "Housing & property", "", CaseStatus.OPEN),
                ("advocate.pending@example.com", "Freelance contract review", "Civil",
                 "Fictional independent matter for an advocate account awaiting verification.", CaseStatus.OPEN),
            ]
            for email, title, category, description, status in records:
                owner = users[email]
                exists = db.scalar(select(Case.id).where(Case.owner_id == owner.id, Case.title == title))
                if not exists:
                    case = Case(owner_id=owner.id, title=title, category=category, description=description, status=status)
                    db.add(case)
                    db.flush()
                    audit(db, owner.id, "demo.case_created", "case", case.id)
            db.commit()
    finally:
        engine.dispose()
    print("Fictional demo accounts and cases are ready. See README.md for sign-in details.")


if __name__ == "__main__":
    main()
