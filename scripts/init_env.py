import re
import secrets
from pathlib import Path


def main() -> None:
    env_path = Path(__file__).resolve().parent.parent / ".env"

    content = env_path.read_text(encoding="utf-8") if env_path.exists() else ""
    original = content
    legacy_url = re.search(r"(?m)^MATCHMATE_DOCKER_DATABASE_URL=(.*)$", content)
    if legacy_url:
        value = legacy_url.group(1)
        content = re.sub(r"(?m)^DATABASE_URL=.*$", lambda _: f"DATABASE_URL={value}", content)
    aliases = {
        "MEMBER2_POSTGRES_DB": "POSTGRES_DB",
        "MEMBER2_POSTGRES_PASSWORD": "POSTGRES_PASSWORD",
    }
    for old, new in aliases.items():
        if re.search(rf"(?m)^{new}=", content):
            content = re.sub(rf"(?m)^{old}=.*\n?", "", content)
        else:
            content = re.sub(rf"(?m)^{old}=", f"{new}=", content)
        content = content.replace("${" + old + "}", "${" + new + "}")
    content = re.sub(
        r"(?m)^(?:MATCHMATE_DOCKER_DATABASE_URL|MEMBER2_POSTGRES_PORT|COMPOSE_FILE)=.*\n?",
        "",
        content,
    )
    defaults = {
        "COMPOSE_PROJECT_NAME": "matchmate",
        "JWT_SECRET_KEY": secrets.token_urlsafe(32),
        "JWT_ALGORITHM": "HS256",
        "ACCESS_TOKEN_EXPIRE_MINUTES": "60",
        "POSTGRES_DB": "matchmate",
        "POSTGRES_USER": "matchmate",
        "POSTGRES_PASSWORD": secrets.token_urlsafe(32),
        "DATABASE_URL": (
            "postgresql+psycopg://${POSTGRES_USER}:${POSTGRES_PASSWORD}"
            "@postgres:5432/${POSTGRES_DB}"
        ),
        "POSTGRES_LOCK_TIMEOUT_MS": "5000",
        "POSTGRES_STATEMENT_TIMEOUT_MS": "15000",
        "MATCHMATE_API_IMAGE": "matchmate-api:local",
        "MATCHMATE_BIND_HOST": "127.0.0.1",
        "MATCHMATE_HTTP_PORT": "8080",
        "MATCHMATE_HTTPS_PORT": "8443",
        "MATCHMATE_TLS_DIR": "./artifacts/ingress-tls",
        "MATCHMATE_BACKEND_SUBNET": "10.253.20.0/24",
        "MATCHMATE_PROXY_IP": "10.253.20.2",
        "MATCHMATE_API_IP": "10.253.20.3",
    }
    changed = content != original
    for key, value in defaults.items():
        pattern = rf"(?m)^[ \t]*(?:export[ \t]+)?{key}[ \t]*=(.*)$"
        assignment = re.search(pattern, content)
        if assignment and assignment.group(1).strip().strip("\"'"):
            continue
        content, replacements = re.subn(pattern, lambda _: f"{key}={value}", content)
        if not replacements:
            content = content.rstrip("\n") + f"\n{key}={value}\n"
        changed = True

    if not changed:
        print(".env already contains the required settings.")
        return

    # Khai báo thông tin DB trước URL để dotenv mở rộng biến theo đúng thứ tự.
    url_line = re.search(r"(?m)^DATABASE_URL=.*$", content)
    if url_line:
        content = re.sub(r"(?m)^DATABASE_URL=.*\n?", "", content)
        content = content.rstrip("\n") + "\n" + url_line.group(0) + "\n"
    env_path.write_text(content.lstrip("\n"), encoding="utf-8")
    print("Configured .env for PostgreSQL and JWT authentication.")


if __name__ == "__main__":
    main()
