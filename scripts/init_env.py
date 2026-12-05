from secrets import token_urlsafe

from backend.app.config import ROOT

SECRET_PLACEHOLDER = "replace-with-a-random-secret-of-at-least-32-bytes"


def main() -> None:
    env_file = ROOT / ".env"
    template = (ROOT / ".env.example").read_text(encoding="utf-8")
    try:
        with env_file.open("x", encoding="utf-8") as handle:
            handle.write(template.replace(SECRET_PLACEHOLDER, token_urlsafe(48)))
    except FileExistsError:
        print(".env already exists.")
    else:
        print("Created .env with a generated JWT secret.")


if __name__ == "__main__":
    main()
