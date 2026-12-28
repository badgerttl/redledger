"""Established-library encryption and local key persistence; no secrets in logs."""
import os
import secrets
from pathlib import Path
from cryptography.fernet import Fernet
from backend.data_paths import DATA_DIR

PREFIX = "fernet:v1:"


def key_material(name, environment, factory):
    configured = os.environ.get(environment)
    if configured:
        return configured.encode()
    directory = DATA_DIR / ".secrets"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = directory / name
    if not path.exists():
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "wb") as output:
                output.write(factory())
    return path.read_bytes().strip()


def session_signing_key():
    return key_material("sessions.key", "REDLEDGER_SESSION_KEY", lambda: secrets.token_urlsafe(48).encode()).decode()


def cipher():
    return Fernet(key_material("credentials.key", "REDLEDGER_ENCRYPTION_KEY", Fernet.generate_key))


def protect(value):
    if not value:
        return ""
    return PREFIX + cipher().encrypt(value.encode()).decode()


def reveal(value):
    if not value or not value.startswith(PREFIX):
        return value or ""
    return cipher().decrypt(value[len(PREFIX):].encode()).decode()


def migrate_credentials(engine):
    from sqlalchemy import text
    with engine.begin() as connection:
        rows = connection.execute(text("SELECT id, secret FROM credentials")).fetchall()
        encrypted = any(value and value.startswith(PREFIX) for _, value in rows)
        if encrypted and not os.environ.get("REDLEDGER_ENCRYPTION_KEY") and not (DATA_DIR / ".secrets" / "credentials.key").is_file():
            raise RuntimeError("Credential key missing. Restore the original key before starting.")
        for identifier, value in rows:
            if value and value.startswith(PREFIX):
                reveal(value)  # Fail closed if the configured key cannot read existing data.
            elif value:
                connection.execute(text("UPDATE credentials SET secret=:secret WHERE id=:id"),
                                   {"secret": protect(value), "id": identifier})
