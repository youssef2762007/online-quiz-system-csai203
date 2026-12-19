import os
import secrets

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


def load_secret_key():
    """The secret key must come from the environment (SECRET_KEY).
    If it is not set we create a random one once and keep it in instance/secret_key,
    so every worker uses the same key and nothing secret is written inside the code."""
    key = os.environ.get("SECRET_KEY")
    if key:
        return key
    folder = os.path.join(BASE_DIR, "instance")
    path = os.path.join(folder, "secret_key")
    try:
        os.makedirs(folder, exist_ok=True)
        if os.path.exists(path):
            with open(path) as f:
                saved = f.read().strip()
            if saved:
                return saved
        key = secrets.token_hex(32)
        with open(path, "w") as f:
            f.write(key)
        return key
    except OSError:
        # read-only disk: fall back to a key that lives only while the process runs
        return secrets.token_hex(32)


class Config:
    SECRET_KEY = load_secret_key()
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL",
        f"sqlite:///{os.path.join(BASE_DIR, 'quiz_system.db')}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # SQLite: wait up to 30 seconds when another request is writing, instead of failing with "database is locked"
    SQLALCHEMY_ENGINE_OPTIONS = {"connect_args": {"timeout": 30}} if SQLALCHEMY_DATABASE_URI.startswith("sqlite") else {}

    # FR02: session expires after 30 minutes without activity
    JWT_EXPIRATION_MINUTES = 30

    # FR01: only university emails are accepted
    UNIVERSITY_EMAIL_DOMAIN = "zewailcity.edu.eg"
    MIN_PASSWORD_LENGTH = 8

    # bcrypt work factor. 10 is the usual minimum and keeps login fast (NFR01); each +1 doubles the time
    BCRYPT_ROUNDS = int(os.environ.get("BCRYPT_ROUNDS", 10))

    # FR12/FR15: extra seconds we allow when the browser submits right at the end of the timer
    SUBMIT_GRACE_SECONDS = 15

    # FR13: the browser sends the draft answers every 15 seconds
    AUTOSAVE_SECONDS = 15
