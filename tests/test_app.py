import os
import sys
from datetime import datetime, timedelta

import jwt
import pytest

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from app import create_app
from models import db
from models.quiz import Quiz, Question, QuestionVersion, QuizAttempt
from models.user_course import User

PASSWORD = "Password123"
DT = "%Y-%m-%dT%H:%M"


# ------------------------------------------------------------------ helpers
@pytest.fixture
def client():
    app = create_app({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "SECRET_KEY": "test-secret-key",
    })
    with app.test_client() as client:
        with app.app_context():
            db.create_all()
        yield client


def register(client, name, email, role, password=PASSWORD):
    return client.post("/register", data={"full_name": name, "email": email,
                                          "password": password, "role": role}, follow_redirects=True)


def login(client, email, password=PASSWORD):
    return client.post("/login", data={"email": email, "password": password}, follow_redirects=True)


def logout(client):
    client.get("/logout")


def make_user(client, name, email, role):
    register(client, name, email, role)
    return login(client, email)


def make_course(client, code="CSAI203"):
    client.post("/courses/create", data={"course_code": code, "title": "Software Engineering"})


def add_mcq(client, quiz_id=1, correct="B", points=2, course_id=1):
    return client.post(f"/course/{course_id}/quiz/{quiz_id}/question/add", data={
        "qtype": "mcq", "question_text": "Which layer talks to the database?",
        "option_a": "View", "option_b": "Model", "option_c": "Controller", "option_d": "",
        "correct_option": correct, "points": points}, follow_redirects=True)


def add_tf(client, value="True", quiz_id=1, course_id=1):
    return client.post(f"/course/{course_id}/quiz/{quiz_id}/question/add", data={
        "qtype": "tf", "question_text": "Flask is a Python framework.",
        "tf_correct": value, "points": 1}, follow_redirects=True)


def add_sa(client, quiz_id=1, course_id=1):
    return client.post(f"/course/{course_id}/quiz/{quiz_id}/question/add", data={
        "qtype": "sa", "question_text": "Explain MVC in one sentence.",
        "expected_answer": "Separates model, view and controller", "points": 3}, follow_redirects=True)


def setup_quiz(client, course_id=1, quiz_id=1, action="publish", **overrides):
    data = {"title": "Quiz 1", "instructions": "Read carefully", "time_limit": 30,
            "max_attempts": 1, "passing_score": 50, "result_release": "immediate",
            "open_time": "", "close_time": "", "passcode": "", "action": action}
    data.update(overrides)
    return client.post(f"/course/{course_id}/quiz/{quiz_id}/setup", data=data, follow_redirects=True)


@pytest.fixture
def env(client):
    """instructor with one course, a draft quiz, and a registered student (not logged in)."""
    make_user(client, "Dr Sara", "sara@zewailcity.edu.eg", "instructor")
    make_course(client)
    client.post("/course/1/quizzes/create", data={"title": "Quiz 1", "time_limit": 30})
    register(client, "Youssef", "youssef@zewailcity.edu.eg", "student")
    register(client, "Daniel", "daniel@zewailcity.edu.eg", "student")
    return client


def publish_basic_quiz(client, **overrides):
    """instructor is logged in: MCQ (2pt) + TF (1pt) added, quiz published."""
    add_mcq(client)
    add_tf(client)
    return setup_quiz(client, **overrides)


def student_start(client, email="youssef@zewailcity.edu.eg", passcode=""):
    logout(client)
    login(client, email)
    client.post("/courses/1/enroll")
    return client.post("/course/1/quiz/1/start", data={"passcode": passcode}, follow_redirects=True)


# ------------------------------------------------------------------ FR01
def test_fr01_register_and_login_flow(client):
    res = register(client, "Dr. Ahmed", "ahmed@zewailcity.edu.eg", "instructor")
    assert b"Account created successfully" in res.data
    res = login(client, "ahmed@zewailcity.edu.eg")
    assert b"Dr. Ahmed (Instructor)" in res.data


def test_fr01_rejects_non_university_email_weak_password_and_duplicates(client):
    res = register(client, "Bad Mail", "bad@gmail.com", "student")
    assert b"university email" in res.data

    res = register(client, "Weak", "weak@zewailcity.edu.eg", "student", password="abc")
    assert b"Password must be at least 8 characters" in res.data

    res = register(client, "Digits", "digits@zewailcity.edu.eg", "student", password="12345678")
    assert b"Password must be at least 8 characters" in res.data

    register(client, "First", "same@zewailcity.edu.eg", "student")
    res = register(client, "Second", "same@zewailcity.edu.eg", "student")
    assert b"Email is already registered" in res.data


def test_fr01_password_is_stored_as_bcrypt_hash(client):
    register(client, "Hash", "hash@zewailcity.edu.eg", "student")
    with client.application.app_context():
        user = User.query.filter_by(email="hash@zewailcity.edu.eg").first()
        assert user.password_hash.startswith("$2") and user.password_hash != PASSWORD


# ------------------------------------------------------------------ FR02
def test_fr02_token_lasts_30_minutes_and_cookie_is_httponly(client):
    register(client, "Tok", "tok@zewailcity.edu.eg", "student")
    res = client.post("/login", data={"email": "tok@zewailcity.edu.eg", "password": PASSWORD})
    cookie = res.headers.get("Set-Cookie")
    assert "HttpOnly" in cookie
    token = cookie.split("access_token=")[1].split(";")[0]
    data = jwt.decode(token, "test-secret-key", algorithms=["HS256"])
    assert data["exp"] - data["iat"] == 30 * 60


def test_fr02_expired_token_is_rejected_and_wrong_password_fails(client):
    register(client, "Old", "old@zewailcity.edu.eg", "student")
    res = login(client, "old@zewailcity.edu.eg", password="WrongPass1")
    assert b"Invalid email or password" in res.data

    expired = jwt.encode({"user_id": 1, "role": "student",
                          "exp": datetime.utcnow() - timedelta(minutes=1)},
                         "test-secret-key", algorithm="HS256")
    client.set_cookie("access_token", expired)
    res = client.get("/dashboard", follow_redirects=True)
    assert b"session expired" in res.data


# ------------------------------------------------------------------ FR03
def test_fr03_enroll_is_not_duplicated_and_instructor_sees_roster(env):
    logout(env)
    login(env, "youssef@zewailcity.edu.eg")
    env.post("/courses/1/enroll")
    res = env.post("/courses/1/enroll", follow_redirects=True)
    assert b"already enrolled" in res.data

    logout(env)
    login(env, "sara@zewailcity.edu.eg")
    res = env.get("/courses/1/students")
    assert b"youssef@zewailcity.edu.eg" in res.data and b"daniel@zewailcity.edu.eg" not in res.data


def test_fr03_not_enrolled_student_cannot_open_course_quizzes(env):
    publish_basic_quiz(env)
    logout(env)
    login(env, "youssef@zewailcity.edu.eg")
    res = env.get("/course/1/quizzes", follow_redirects=True)
    assert b"must be enrolled" in res.data
    res = env.post("/course/1/quiz/1/start", follow_redirects=True)
    assert b"must be enrolled" in res.data


def test_fr03_student_cannot_use_instructor_functions(env):
    logout(env)
    login(env, "youssef@zewailcity.edu.eg")
    res = env.post("/courses/create", data={"course_code": "HACK1", "title": "x"}, follow_redirects=True)
    assert b"Access denied for your role" in res.data
    res = env.post("/course/1/quizzes/create", data={"title": "x", "time_limit": 5}, follow_redirects=True)
    assert b"Access denied for your role" in res.data


# ------------------------------------------------------------------ FR04
def test_fr04_three_question_types_can_be_added(env):
    add_mcq(env)
    add_tf(env, "False")
    add_sa(env)
    with env.application.app_context():
        types = [q.qtype for q in Question.query.order_by(Question.id)]
        assert types == ["mcq", "tf", "sa"]
        tf = Question.query.filter_by(qtype="tf").first()
        assert tf.correct_option == "B"          # "False" is option B


def test_fr04_invalid_question_is_not_saved(env):
    res = env.post("/course/1/quiz/1/question/add", data={
        "qtype": "mcq", "question_text": "Only one option", "option_a": "Yes",
        "correct_option": "A", "points": 1}, follow_redirects=True)
    assert b"at least options A and B" in res.data

    res = env.post("/course/1/quiz/1/question/add", data={
        "qtype": "mcq", "question_text": "Correct points to empty option", "option_a": "x", "option_b": "y",
        "correct_option": "D", "points": 1}, follow_redirects=True)
    assert b"choose the correct option" in res.data

    res = env.post("/course/1/quiz/1/question/add", data={
        "qtype": "tf", "question_text": "No value chosen", "points": 1}, follow_redirects=True)
    assert b"True or False" in res.data
    with env.application.app_context():
        assert Question.query.count() == 0


# ------------------------------------------------------------------ FR07
def test_fr07_edit_keeps_old_version_and_running_attempt_uses_old_key(env):
    add_mcq(env, correct="B")                 # v1: correct answer is B (Model)
    setup_quiz(env)
    student_start(env)                         # attempt pinned to v1

    logout(env)
    login(env, "sara@zewailcity.edu.eg")
    env.post("/course/1/quiz/1/question/1/edit", data={
        "question_text": "Edited question", "option_a": "View", "option_b": "Model",
        "option_c": "Controller", "correct_option": "C", "points": 2}, follow_redirects=True)
    with env.application.app_context():
        q = db.session.get(Question, 1)
        assert q.version == 2 and q.correct_option == "C"
        old = QuestionVersion.query.filter_by(question_id=1, version_number=1).first()
        assert old.correct_option == "B" and old.question_text.startswith("Which layer")

    logout(env)
    login(env, "youssef@zewailcity.edu.eg")
    env.post("/attempt/1/submit", data={"q_1": "B"}, follow_redirects=True)   # B was right in v1
    with env.application.app_context():
        attempt = db.session.get(QuizAttempt, 1)
        assert attempt.score == 2


# ------------------------------------------------------------------ FR08
def test_fr08_quiz_cannot_be_published_without_questions(env):
    res = setup_quiz(env, action="publish")
    assert b"needs at least one question" in res.data
    with env.application.app_context():
        assert db.session.get(Quiz, 1).is_published is False


def test_fr08_draft_then_publish_with_questions(env):
    add_mcq(env)
    res = setup_quiz(env, action="save", title="Renamed quiz")
    assert b"Settings saved" in res.data
    with env.application.app_context():
        quiz = db.session.get(Quiz, 1)
        assert quiz.title == "Renamed quiz" and quiz.is_published is False
    setup_quiz(env, action="publish")
    with env.application.app_context():
        assert db.session.get(Quiz, 1).is_published is True


def test_fr08_other_instructor_cannot_change_my_quiz(env):
    logout(env)
    make_user(env, "Dr Other", "other@zewailcity.edu.eg", "instructor")
    res = env.post("/course/1/quiz/1/question/add", data={"qtype": "tf", "question_text": "x",
                                                         "tf_correct": "True"}, follow_redirects=True)
    assert b"Quiz not found" in res.data
    with env.application.app_context():
        assert Question.query.count() == 0


# ------------------------------------------------------------------ FR10
def test_fr10_quiz_is_blocked_before_open_and_after_close(env):
    add_mcq(env)
    future = (datetime.now() + timedelta(hours=2)).strftime(DT)
    setup_quiz(env, open_time=future)
    res = student_start(env)
    assert b"This quiz opens on" in res.data

    logout(env)
    login(env, "sara@zewailcity.edu.eg")
    past_open = (datetime.now() - timedelta(hours=3)).strftime(DT)
    past_close = (datetime.now() - timedelta(hours=1)).strftime(DT)
    setup_quiz(env, open_time=past_open, close_time=past_close)
    res = student_start(env)
    assert b"This quiz is closed" in res.data


def test_fr10_passcode_is_checked(env):
    add_mcq(env)
    setup_quiz(env, passcode="secret7")
    res = student_start(env, passcode="wrong")
    assert b"Incorrect passcode" in res.data
    res = env.post("/course/1/quiz/1/start", data={"passcode": "secret7"}, follow_redirects=True)
    assert b"Time left" in res.data


def test_fr10_closing_time_must_be_after_opening_time(env):
    add_mcq(env)
    res = setup_quiz(env, open_time="2030-01-02T10:00", close_time="2030-01-01T10:00")
    assert b"closing time must be after the opening time" in res.data


# ------------------------------------------------------------------ FR11
def test_fr11_attempt_limit_is_enforced(env):
    publish_basic_quiz(env, max_attempts=2)
    student_start(env)
    env.post("/attempt/1/submit", data={}, follow_redirects=True)
    env.post("/course/1/quiz/1/start")
    env.post("/attempt/2/submit", data={}, follow_redirects=True)
    res = env.post("/course/1/quiz/1/start", follow_redirects=True)
    assert b"used all your attempts" in res.data
    with env.application.app_context():
        assert QuizAttempt.query.count() == 2


def test_fr11_invalid_settings_are_rejected(env):
    add_mcq(env)
    assert b"Maximum attempts must be at least 1" in setup_quiz(env, max_attempts=0).data
    assert b"Passing score must be between 0 and 100" in setup_quiz(env, passing_score=150).data
    assert b"set a closing time" in setup_quiz(env, result_release="after_close").data


# ------------------------------------------------------------------ FR12 + FR16
def test_fr12_fr16_student_takes_quiz_and_is_graded_automatically(env):
    publish_basic_quiz(env)                       # MCQ correct=B (2pt), TF correct=True (1pt)
    res = student_start(env)
    assert b"Which layer talks to the database?" in res.data
    res = env.post("/attempt/1/submit", data={"q_1": "B", "q_2": "B"}, follow_redirects=True)   # TF wrong
    assert b"Score: 2.0 / 3.0" in res.data
    with env.application.app_context():
        attempt = db.session.get(QuizAttempt, 1)
        assert attempt.status == "Graded" and attempt.submitted_at is not None


def test_fr16_unanswered_questions_get_zero_and_short_answer_is_pending(env):
    add_mcq(env)
    add_sa(env)
    setup_quiz(env)
    student_start(env)
    res = env.post("/attempt/1/submit", data={"q_2": "MVC splits the app in three parts"}, follow_redirects=True)
    assert b"Pending grading" in res.data
    with env.application.app_context():
        attempt = db.session.get(QuizAttempt, 1)
        assert attempt.score == 0 and attempt.status == "Pending Grading"


def test_nfr02_answer_key_is_not_sent_to_the_student_during_the_attempt(env):
    publish_basic_quiz(env)
    res = student_start(env)
    assert b"(correct)" not in res.data
    assert b"correct_option" not in res.data


# ------------------------------------------------------------------ FR15 (partial)
def test_fr15_expired_attempt_is_submitted_automatically(env):
    publish_basic_quiz(env)
    student_start(env)
    with env.application.app_context():
        attempt = db.session.get(QuizAttempt, 1)
        attempt.started_at = datetime.now() - timedelta(minutes=45)     # limit is 30 minutes
        db.session.commit()
    res = env.get("/attempt/1", follow_redirects=True)
    assert b"submitted automatically" in res.data
    with env.application.app_context():
        attempt = db.session.get(QuizAttempt, 1)
        assert attempt.auto_submitted is True and attempt.status == "Graded"


def test_fr15_late_submit_does_not_accept_new_answers(env):
    publish_basic_quiz(env)
    student_start(env)
    with env.application.app_context():
        attempt = db.session.get(QuizAttempt, 1)
        attempt.started_at = datetime.now() - timedelta(minutes=31)
        db.session.commit()
    env.post("/attempt/1/submit", data={"q_1": "B", "q_2": "A"}, follow_redirects=True)
    with env.application.app_context():
        assert db.session.get(QuizAttempt, 1).score == 0


# ------------------------------------------------------------------ FR19
def test_fr19_results_hidden_until_close_time(env):
    add_mcq(env)
    close = (datetime.now() + timedelta(hours=2)).strftime(DT)
    setup_quiz(env, close_time=close, result_release="after_close")
    student_start(env)
    res = env.post("/attempt/1/submit", data={"q_1": "B"}, follow_redirects=True)
    assert b"Results will be shown after" in res.data
    assert b"Score:" not in res.data


def test_fr19_student_cannot_open_another_students_result(env):
    publish_basic_quiz(env)
    student_start(env)
    env.post("/attempt/1/submit", data={"q_1": "B"}, follow_redirects=True)
    logout(env)
    login(env, "daniel@zewailcity.edu.eg")
    res = env.get("/attempt/1/result", follow_redirects=True)
    assert b"not allowed to view this result" in res.data


def test_fr19_gradebook_is_instructor_only_and_lists_scores(env):
    publish_basic_quiz(env)
    student_start(env)
    env.post("/attempt/1/submit", data={"q_1": "B", "q_2": "A"}, follow_redirects=True)

    res = env.get("/course/1/quiz/1/gradebook", follow_redirects=True)
    assert b"Access denied for your role" in res.data

    logout(env)
    login(env, "sara@zewailcity.edu.eg")
    res = env.get("/course/1/quiz/1/gradebook")
    assert b"youssef@zewailcity.edu.eg" in res.data and b"3.0 / 3.0" in res.data

    logout(env)
    make_user(env, "Dr Other", "other@zewailcity.edu.eg", "instructor")
    res = env.get("/course/1/quiz/1/gradebook", follow_redirects=True)
    assert b"Quiz not found" in res.data
