"""Adapter pattern: the application talks to small interfaces that we own (PasswordHasher, TokenService, CsvAdapter).
Each class adapts a third-party library (bcrypt, PyJWT, csv) to that interface, so a library can be replaced
by changing only this file, and the controllers never import bcrypt / jwt / csv directly."""
import csv
import io
import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt


class TokenError(Exception):
    """The token cannot be used (bad signature, damaged, ...)."""


class TokenExpired(TokenError):
    """The token is correct but its time is over."""


class PasswordHasher:
    """Interface used by the app: hash(password) and verify(password, stored_hash). Adaptee: bcrypt."""

    def __init__(self, rounds=10):
        self.rounds = rounds

    def hash(self, password):
        return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=self.rounds)).decode("utf-8")

    def verify(self, password, stored_hash):
        try:
            return bcrypt.checkpw(password.encode("utf-8"), stored_hash.encode("utf-8"))
        except ValueError:
            return False


class TokenService:
    """Interface used by the app: issue(user, jti) and read(token). Adaptee: PyJWT."""

    def __init__(self, secret, minutes=30):
        self.secret = secret
        self.minutes = minutes

    def issue(self, user, jti=None):
        now = datetime.now(timezone.utc)
        payload = {"user_id": user.id, "role": user.role,
                   "jti": jti or uuid.uuid4().hex,        # one id for the whole session, so logout revokes all renewals
                   "iat": now, "exp": now + timedelta(minutes=self.minutes)}
        return jwt.encode(payload, self.secret, algorithm="HS256")

    def read(self, token):
        try:
            return jwt.decode(token, self.secret, algorithms=["HS256"])
        except jwt.ExpiredSignatureError as error:
            raise TokenExpired() from error
        except jwt.InvalidTokenError as error:
            raise TokenError() from error


class CsvAdapter:
    """Interface used by the app: dump(header, rows) -> text and load(text) -> list of dicts. Adaptee: csv module."""

    @staticmethod
    def dump(header, rows):
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(header)
        writer.writerows(rows)
        return buffer.getvalue()

    @staticmethod
    def load(text):
        reader = csv.DictReader(io.StringIO(text))
        return [{(key or "").strip().lower(): (value or "").strip() for key, value in row.items()} for row in reader], \
            [name.strip().lower() for name in (reader.fieldnames or [])]
