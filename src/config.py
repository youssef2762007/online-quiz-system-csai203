import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "csai203_team5_secret_key")
    SQLALCHEMY_DATABASE_URI = os.environ.get(
        "DATABASE_URL",
        f"sqlite:///{os.path.join(BASE_DIR, 'quiz_system.db')}"
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # FR02: session expires after 30 minutes without activity
    JWT_EXPIRATION_MINUTES = 30

    # FR01: only university emails are accepted
    UNIVERSITY_EMAIL_DOMAIN = "zewailcity.edu.eg"
    MIN_PASSWORD_LENGTH = 8

    # FR12/FR15: extra seconds we allow when the browser submits right at the end of the timer
    SUBMIT_GRACE_SECONDS = 15
