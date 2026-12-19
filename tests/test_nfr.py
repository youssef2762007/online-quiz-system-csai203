"""Automated checks for the non-functional requirements of the SRS (NFR02, NFR03, NFR04, NFR05).
NFR01 (performance) is measured with tests/nfr/load_test.py against a running server."""
import re

from helpers import (add_mcq, as_instructor, as_student, login, logout, publish_basic_quiz, register,
                     setup_quiz, student_start)
from models import db
from models.quiz import QuizAttempt
from models.user_course import User


# ------------------------------------------------------------------ NFR02 security
def test_nfr02_all_stored_passwords_are_bcrypt_hashes(env):
    with env.application.app_context():
        hashes = [u.password_hash for u in User.query.all()]
    assert len(hashes) == 3 and all(re.match(r"^\$2[aby]\$\d\d\$", h) for h in hashes)


def test_nfr02_visitor_without_login_is_rejected_everywhere(env):
    publish_basic_quiz(env)
    logout(env)
    for url in ("/dashboard", "/bank", "/course/1/quizzes", "/course/1/quiz/1/gradebook",
                "/course/1/quiz/1/export.csv", "/attempt/1", "/attempt/1/result", "/attempt/1/grade"):
        res = env.get(url)
        assert res.status_code == 302 and "/login" in res.headers["Location"], url


def test_nfr02_student_is_rejected_on_every_instructor_page(env):
    publish_basic_quiz(env)
    as_student(env)
    for url in ("/bank", "/course/1/quiz/1/manage", "/course/1/quiz/1/gradebook", "/course/1/quiz/1/stats",
                "/course/1/quiz/1/export.csv", "/course/1/export.csv", "/attempt/1/grade", "/courses/1/students"):
        res = env.get(url, follow_redirects=True)
        assert b"Access denied for your role" in res.data, url


def test_nfr02_answer_key_is_not_sent_to_the_student_during_the_attempt(env):
    publish_basic_quiz(env)
    res = student_start(env)
    assert b"(correct)" not in res.data
    assert b"correct_option" not in res.data
    env.post("/attempt/1/autosave", json={"answers": {"1": "B"}, "flags": {}})
    assert b"correct" not in env.post("/attempt/1/autosave", json={"answers": {}, "flags": {}}).data


def test_nfr02_security_headers_and_no_secret_in_pages(env):
    res = env.get("/login")
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"
    login_page = login(env, "sara@zewailcity.edu.eg").data
    assert b"$2b$" not in login_page and b"access_token" not in login_page


def test_nfr02_html_in_user_text_is_escaped(env):
    add_mcq(env, text="<script>alert(1)</script> question?")
    res = env.get("/course/1/quiz/1/manage")
    assert b"<script>alert(1)</script>" not in res.data and b"&lt;script&gt;" in res.data


# ------------------------------------------------------------------ NFR03 usability / NFR05 compatibility (automatic part)
def test_nfr05_pages_are_responsive_and_do_not_need_the_internet(env):
    publish_basic_quiz(env)
    pages = [env.get("/dashboard").data, env.get("/bank").data, env.get("/course/1/quiz/1/manage").data]
    pages.append(student_start(env).data)
    for page in pages:
        assert b'name="viewport"' in page and b"width=device-width" in page
        assert b"cdn.jsdelivr" not in page and b"http://" not in page.replace(b"http://www.w3.org", b"")
        assert b"/static/bootstrap.min.css" in page


def test_nfr03_form_fields_have_labels_for_screen_readers(env):
    logout(env)
    for url in ("/login", "/register"):
        page = env.get(url).data.decode()
        inputs = re.findall(r"<input[^>]*>", page)
        assert inputs and all(("id=" in i or "aria-label" in i or "hidden" in i) for i in inputs), url


def test_nfr03_error_pages_are_friendly(env):
    res = env.get("/this/page/does/not/exist")
    assert res.status_code == 404 and b"could not find that page" in res.data and b"Traceback" not in res.data


# ------------------------------------------------------------------ NFR04 reliability
def test_nfr04_saved_answers_survive_refresh_and_reconnect(env):
    publish_basic_quiz(env)
    student_start(env)
    env.post("/attempt/1/autosave", json={"answers": {"1": "B", "2": "A"}, "flags": {"2": True}})
    for _ in range(3):                                   # refresh a few times
        page = env.get("/attempt/1").data
        assert b'value="B" checked' in page
    logout(env)
    login(env, "youssef@zewailcity.edu.eg")              # connection lost -> log in again
    page = env.get("/attempt/1").data
    assert b'value="B" checked' in page
    with env.application.app_context():
        assert QuizAttempt.query.count() == 1


def test_nfr04_double_submit_does_not_change_the_result(env):
    publish_basic_quiz(env)
    student_start(env)
    env.post("/attempt/1/submit", data={"q_1": "B", "q_2": "True"})
    env.post("/attempt/1/submit", data={"q_1": "A", "q_2": "B"})          # second click / replay
    with env.application.app_context():
        attempt = db.session.get(QuizAttempt, 1)
        assert attempt.score == 2 and QuizAttempt.query.count() == 1


def test_nfr04_repeated_start_clicks_create_one_attempt(env):
    publish_basic_quiz(env, max_attempts=5)
    student_start(env)
    for _ in range(4):
        env.post("/course/1/quiz/1/start")
    with env.application.app_context():
        assert QuizAttempt.query.count() == 1
