"""Checks that the bonus architecture is really used: blueprints, application factory, repositories,
strategies and adapters (the report points to these tests)."""
import ast
import os
from types import SimpleNamespace

import pytest

from app import create_app
from config import CONFIG_MAP, DevelopmentConfig, ProductionConfig, TestingConfig
from services.adapters import CsvAdapter, PasswordHasher, TokenError, TokenExpired, TokenService
from services.grading_strategies import ManualReviewStrategy, ObjectiveStrategy, strategy_for

SRC = os.path.join(os.path.dirname(__file__), "..", "src")


# ------------------------------------------------------------------ 1A blueprints
def test_every_domain_has_its_own_blueprint_package():
    app = create_app("testing")
    assert sorted(app.blueprints) == ["attempt", "auth", "bank", "course", "grading", "quiz"]
    for package in ("auth", "courses", "banks", "quizzes", "attempts", "grading"):
        assert os.path.isfile(os.path.join(SRC, "controllers", package, "routes.py"))
    assert not [f for f in os.listdir(os.path.join(SRC, "controllers")) if f.endswith("_controller.py")]


# ------------------------------------------------------------------ 1B application factory
def test_factory_gives_independent_apps_with_their_own_config():
    a, b = create_app("testing"), create_app("testing", {"AUTOSAVE_SECONDS": 99})
    assert a is not b and a.config["AUTOSAVE_SECONDS"] == 15 and b.config["AUTOSAVE_SECONDS"] == 99
    assert a.config["TESTING"] and a.config["SQLALCHEMY_DATABASE_URI"] == "sqlite:///:memory:"
    assert CONFIG_MAP == {"development": DevelopmentConfig, "testing": TestingConfig, "production": ProductionConfig}
    assert create_app("development").config["DEBUG"] is True and create_app("production").config["DEBUG"] is False


def test_factory_rejects_an_unknown_configuration_name():
    with pytest.raises(ValueError):
        create_app("staging")


def test_apps_from_the_factory_do_not_share_data():
    from extensions import db
    one, two = create_app("testing"), create_app("testing")
    for application in (one, two):
        with application.app_context():
            db.create_all()
    from models.user_course import User
    with one.app_context():
        db.session.add(User(full_name="A", email="a@zewailcity.edu.eg", password_hash="x", role="student"))
        db.session.commit()
    with two.app_context():
        assert User.query.count() == 0


# ------------------------------------------------------------------ 1C repository pattern
def python_files(folder):
    for root, _, files in os.walk(os.path.join(SRC, folder)):
        for name in files:
            if name.endswith(".py"):
                yield os.path.join(root, name)


def test_controllers_never_touch_the_database_directly():
    """No controller imports db or calls .query / session / SQLAlchemy: everything goes through repositories."""
    for path in python_files("controllers"):
        source = open(path).read()
        assert ".query" not in source, path
        assert "db.session" not in source and "from extensions import db" not in source and "from models import db" not in source, path
        tree = ast.parse(source)
        imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
        assert not any(m and m.startswith("sqlalchemy") for m in imported), path


def test_models_contain_no_queries():
    for name in ("quiz.py", "user_course.py"):
        source = open(os.path.join(SRC, "models", name)).read()
        assert ".query" not in source and "session" not in source, name


# ------------------------------------------------------------------ 1D strategy + adapter
def test_grading_strategies_are_chosen_by_question_type():
    assert isinstance(strategy_for("mcq"), ObjectiveStrategy) and isinstance(strategy_for("tf"), ObjectiveStrategy)
    assert isinstance(strategy_for("sa"), ManualReviewStrategy)


class FakeQuiz:
    unanswered_score = 0.5


def make_answer(selected, text=None, qtype="mcq"):
    """A small stand-in for AttemptAnswer: the strategies only read these fields."""
    content = SimpleNamespace(qtype=qtype, correct_option="B")
    return SimpleNamespace(content=content, max_points=4, selected_option=selected, text_response=text,
                           is_correct=None, points_awarded=0, graded=False)


def test_objective_strategy_rules():
    strategy = ObjectiveStrategy()
    right, wrong, empty = make_answer("B"), make_answer("A"), make_answer(None)
    for answer in (right, wrong, empty):
        strategy.grade(answer, FakeQuiz())
    assert (right.points_awarded, right.is_correct) == (4, True)
    assert (wrong.points_awarded, wrong.is_correct) == (0, False)
    assert (empty.points_awarded, empty.is_correct, empty.graded) == (0.5, False, True)


def test_manual_strategy_leaves_text_answers_pending():
    strategy = ManualReviewStrategy()
    text, blank = make_answer(None, "my answer", "sa"), make_answer(None, "  ", "sa")
    strategy.grade(text, FakeQuiz())
    strategy.grade(blank, FakeQuiz())
    assert text.graded is False and text.points_awarded == 0
    assert blank.graded is True


def test_password_hasher_adapter():
    hasher = PasswordHasher(rounds=4)
    stored = hasher.hash("Secret123")
    assert stored.startswith("$2") and hasher.verify("Secret123", stored)
    assert not hasher.verify("secret123", stored) and not hasher.verify("x", "not-a-hash")


def test_token_service_adapter():
    class U:
        id, role = 7, "student"
    service = TokenService("k", minutes=30)
    data = service.read(service.issue(U(), "abc"))
    assert data["user_id"] == 7 and data["jti"] == "abc" and data["exp"] - data["iat"] == 1800
    with pytest.raises(TokenError):
        TokenService("other-key").read(service.issue(U()))
    with pytest.raises(TokenExpired):
        TokenService("k", minutes=-1).read(TokenService("k", minutes=-1).issue(U()))


def test_csv_adapter_round_trip():
    text = CsvAdapter.dump(["a", "b"], [["1", "x,y"], ["2", "z"]])
    rows, columns = CsvAdapter.load(text)
    assert columns == ["a", "b"] and rows[0] == {"a": "1", "b": "x,y"}
