"""Seed a local fictional discovery roster. Never run against production."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.config import load_settings
from backend.app.db import make_engine, utc_now
from backend.app.migrations import migrate
from backend.app.models import AccountSettings, AdvocateProfile, DiscoveryFixtureAccount, ProfessionalProfile, Role, User, VerificationStatus
from backend.app.security import PASSWORDS, audit

PASSWORD = "LCAI-Academic-2026!"
EMAIL_DOMAIN = "@example.com"
FIXTURES = (
    ("sana-kulkarni", "Sana Kulkarni", "Pune", ("consumer",), ("product warranty", "warranty exclusion", "replacement or refund"), ("English", "Marathi", "Hindi")),
    ("dev-patil", "Dev Patil", "Pune", ("rental", "property"), ("rental deposit", "tenancy agreement", "key handover"), ("Marathi", "English")),
    ("arif-desai", "Arif Desai", "Mumbai", ("contract", "financial"), ("breach of contract", "outstanding invoice", "payment recovery"), ("English", "Hindi", "Gujarati")),
    ("nisha-iyer", "Nisha Iyer", "Pune", ("employment", "contract"), ("unpaid wages", "employment termination", "workplace rights"), ("English", "Hindi", "Tamil")),
    ("isha-kamat", "Isha Kamat", "Nashik", ("property", "civil"), ("property title", "possession", "boundary dispute"), ("Marathi", "English")),
    ("neel-kadam", "Neel Kadam", "Pune", ("family",), ("family arrangements", "custody", "maintenance"), ("Marathi", "Hindi")),
    ("meera-sen", "Meera Sen", "Mumbai", ("consumer", "contract"), ("consumer grievance", "defective goods", "contractual performance"), ("English", "Bengali")),
    ("jaya-rao", "Jaya Rao", "Pune", ("consumer", "civil"), ("product warranty", "replacement or refund"), ("English",),),
    ("ravi-naik", "Ravi Naik", "Pune", ("rental",), ("rental deposit", "tenancy agreement"), ("English", "Marathi")),
)


def seed(db):
    def account(key, name, role):
        email = "academic-" + key + EMAIL_DOMAIN
        user = db.scalar(select(User).where(User.email == email))
        if user is not None:
            if user.role != role or db.get(DiscoveryFixtureAccount, user.id) is None:
                raise ValueError("A non-fixture account already uses " + email)
            return user, False
        user = User(name=name, email=email, role=role, password_hash=PASSWORDS.hash(PASSWORD))
        db.add(user)
        db.flush()
        db.add(DiscoveryFixtureAccount(user_id=user.id))
        return user, True

    admin, _ = account("admin", "Academic Fixture Administrator", Role.ADMIN)
    citizen, _ = account("citizen", "Anaya Academic Demo", Role.CITIZEN)
    accounts = {"citizen": citizen.id}
    for index, (key, name, city, areas, expertise, languages) in enumerate(FIXTURES, 1):
        user, created = account(key, name + " · Demo", Role.ADVOCATE)
        accounts[key] = user.id
        if not created:
            continue
        verified = key != "ravi-naik"
        user.advocate_profile = AdvocateProfile(enrolment_number=f"ACADEMIC-{index:03}", bar_council="Fictional academic fixture",
            verification_status=VerificationStatus.VERIFIED if verified else VerificationStatus.PENDING,
            verified_by_id=admin.id if verified else None, verified_at=utc_now() if verified else None)
        db.add(AccountSettings(user_id=user.id, location=city, experience=3 + index,
                               introduction="Fictional academic profile for preparing and discussing legal matters."))
        db.add(ProfessionalProfile(user_id=user.id, accepts_requests=key != "jaya-rao", details={"jurisdiction": "Maharashtra",
            "practice_areas": list(areas), "expertise": list(expertise), "languages": list(languages), "qualifications": ["LL.B. · fictional fixture"]}))
        audit(db, admin.id, "advocate.academic_fixture_created", "user", user.id)
    db.commit()
    return accounts


def main():
    settings = load_settings()
    if settings.environment != "development" or not settings.academic_discovery:
        raise SystemExit("Set APP_ENV=development and ACADEMIC_DISCOVERY=true for an isolated academic database.")
    engine = make_engine(settings)
    try:
        migrate(engine)
        with Session(engine) as db:
            seed(db)
    finally:
        engine.dispose()
    print("Fictional advocate and citizen accounts are ready. See README.md for the local sign-in details.")


if __name__ == "__main__":
    main()
