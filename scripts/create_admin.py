import argparse
from getpass import getpass

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.config import load_settings
from backend.app.db import Base, make_engine
from backend.app.models import Role, User
from backend.app.schemas import CitizenRegister
from backend.app.security import PASSWORDS, audit


def main() -> None:
    parser = argparse.ArgumentParser(description="Provision a LegalCase-AI administrator locally.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args()

    password = getpass("Password (at least 12 characters): ")
    if not password or password != getpass("Repeat password: "):
        parser.exit(1, "Passwords did not match.\n")
    try:
        account = CitizenRegister(name=args.name, email=args.email, password=password)
    except ValidationError:
        parser.exit(1, "Provide a valid name, email address and password of 12–128 characters.\n")

    engine = make_engine(load_settings())
    try:
        Base.metadata.create_all(engine)
        with Session(engine) as db:
            admin = User(
                name=account.name, email=account.email.lower(),
                role=Role.ADMIN, password_hash=PASSWORDS.hash(account.password),
            )
            db.add(admin)
            try:
                db.flush()
                audit(db, admin.id, "admin.provisioned", "user", admin.id)
                db.commit()
            except IntegrityError:
                parser.exit(1, "An account already uses this email address. No role was changed.\n")
    finally:
        engine.dispose()
    print("Administrator created. Sign in at /admin/login.")


if __name__ == "__main__":
    main()
