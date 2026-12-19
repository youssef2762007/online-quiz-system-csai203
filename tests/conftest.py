import os
import sys

import pytest

SRC_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
for path in (SRC_DIR, os.path.dirname(__file__)):
    if path not in sys.path:
        sys.path.insert(0, path)

from app import create_app          # noqa: E402
from models import db               # noqa: E402
from helpers import make_course, make_user, register   # noqa: E402


@pytest.fixture
def client():
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "SECRET_KEY": "test-secret-key",
        "BCRYPT_ROUNDS": 4,       # fast hashing only for the unit tests
    })
    with app.test_client() as client:
        with app.app_context():
            db.create_all()
        yield client


@pytest.fixture
def env(client):
    """instructor with one course, a draft quiz, and two registered students (nobody is logged in
    except the instructor)."""
    make_user(client, "Dr Sara", "sara@zewailcity.edu.eg", "instructor")
    make_course(client)
    client.post("/course/1/quizzes/create", data={"title": "Quiz 1", "time_limit": 30})
    register(client, "Youssef", "youssef@zewailcity.edu.eg", "student")
    register(client, "Daniel", "daniel@zewailcity.edu.eg", "student")
    return client
