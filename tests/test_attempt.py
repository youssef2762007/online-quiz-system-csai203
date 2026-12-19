from datetime import datetime, timedelta

from helpers import (add_mcq, add_sa, add_tf, as_instructor, as_student, login, logout, publish_basic_quiz,
                     setup_quiz, student_start)
from models import db
from models.quiz import AttemptAnswer, QuizAttempt


def expire(client, minutes_ago=45, attempt_id=1):
    with client.application.app_context():
        attempt = db.session.get(QuizAttempt, attempt_id)
        attempt.started_at = datetime.now() - timedelta(minutes=minutes_ago)
        db.session.commit()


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


def test_fr12_starting_twice_continues_the_same_attempt(env):
    publish_basic_quiz(env, max_attempts=3)
    student_start(env)
    env.post("/course/1/quiz/1/start", follow_redirects=True)
    with env.application.app_context():
        assert QuizAttempt.query.count() == 1


def test_fr12_page_warns_about_unanswered_questions_before_submit(env):
    publish_basic_quiz(env)
    res = student_start(env)
    assert b"unanswered question(s). Submit anyway?" in res.data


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


def test_fr16_five_mcq_example_from_the_srs(env):
    for _ in range(5):
        add_mcq(env, points=2)
    setup_quiz(env)
    student_start(env)
    data = {f"q_{i}": "B" for i in range(1, 5)}
    data["q_5"] = "A"                               # four right, one wrong
    res = env.post("/attempt/1/submit", data=data, follow_redirects=True)
    assert b"Score: 8.0 / 10.0" in res.data


# ------------------------------------------------------------------ FR13
def test_fr13_autosave_stores_the_answers_on_the_server(env):
    publish_basic_quiz(env)
    student_start(env)
    res = env.post("/attempt/1/autosave", json={"answers": {"1": "B", "2": "A"}, "flags": {}})
    assert res.get_json()["status"] == "saved"
    with env.application.app_context():
        saved = {a.question_id: a.selected_option for a in db.session.get(QuizAttempt, 1).answers}
        assert saved == {1: "B", 2: "A"}
        assert db.session.get(QuizAttempt, 1).answers[0].last_saved is not None


def test_fr13_saved_answers_come_back_after_a_refresh(env):
    publish_basic_quiz(env)
    student_start(env)
    env.post("/attempt/1/autosave", json={"answers": {"1": "C"}, "flags": {}})
    page = env.get("/attempt/1").data
    assert b'value="C" checked' in page


def test_fr13_bad_requests_are_not_saved(env):
    publish_basic_quiz(env)
    student_start(env)
    res = env.post("/attempt/1/autosave", data="not json", content_type="application/json")
    assert res.status_code == 400 and res.get_json()["status"] == "error"
    env.post("/attempt/1/autosave", json={"answers": {"1": "Z"}, "flags": {}})   # option Z does not exist
    with env.application.app_context():
        assert db.session.get(QuizAttempt, 1).answers[0].selected_option is None


def test_fr13_autosave_needs_login_and_own_attempt(env):
    publish_basic_quiz(env)
    student_start(env)
    as_student(env, "daniel@zewailcity.edu.eg")
    res = env.post("/attempt/1/autosave", json={"answers": {"1": "B"}, "flags": {}})
    assert res.status_code == 404
    logout(env)
    res = env.post("/attempt/1/autosave", json={"answers": {}, "flags": {}})
    assert res.status_code == 401 and res.get_json()["status"] == "unauthorized"


def test_fr13_autosave_after_time_is_over_submits_the_attempt(env):
    publish_basic_quiz(env)
    student_start(env)
    expire(env)
    res = env.post("/attempt/1/autosave", json={"answers": {"1": "B"}, "flags": {}})
    assert res.get_json()["status"] == "submitted"
    with env.application.app_context():
        assert db.session.get(QuizAttempt, 1).status == "Graded"


# ------------------------------------------------------------------ FR14
def test_fr14_flag_is_saved_and_does_not_change_the_answer(env):
    publish_basic_quiz(env)
    student_start(env)
    env.post("/attempt/1/autosave", json={"answers": {"1": "B"}, "flags": {"1": True}})
    env.post("/attempt/1/autosave", json={"answers": {}, "flags": {"2": True}})
    with env.application.app_context():
        a1, a2 = db.session.get(QuizAttempt, 1).answers
        assert a1.flagged and a1.selected_option == "B"           # flag + answer both stay
        assert a2.flagged and a2.selected_option is None
    env.post("/attempt/1/autosave", json={"answers": {}, "flags": {"1": False}})
    with env.application.app_context():
        a1 = db.session.get(QuizAttempt, 1).answers[0]
        assert a1.flagged is False and a1.selected_option == "B"


def test_fr14_page_has_a_panel_with_one_button_per_question(env):
    publish_basic_quiz(env)
    res = student_start(env)
    assert res.data.count(b'class="btn btn-sm btn-outline-secondary panel-btn"') == 2
    assert b"Flagged" in res.data and b"Unanswered" in res.data


# ------------------------------------------------------------------ FR15
def test_fr15_expired_attempt_is_submitted_automatically(env):
    publish_basic_quiz(env)
    student_start(env)
    expire(env)
    res = env.get("/attempt/1", follow_redirects=True)
    assert b"submitted automatically" in res.data
    with env.application.app_context():
        attempt = db.session.get(QuizAttempt, 1)
        assert attempt.auto_submitted is True and attempt.status == "Graded"


def test_fr15_late_submit_does_not_accept_new_answers(env):
    publish_basic_quiz(env)
    student_start(env)
    expire(env, 31)
    env.post("/attempt/1/submit", data={"q_1": "B", "q_2": "A"}, follow_redirects=True)
    with env.application.app_context():
        assert db.session.get(QuizAttempt, 1).score == 0


def test_fr15_when_time_ends_the_autosaved_answers_are_graded(env):
    publish_basic_quiz(env)
    student_start(env)
    env.post("/attempt/1/autosave", json={"answers": {"1": "B"}, "flags": {}})
    expire(env)
    env.get("/attempt/1")
    with env.application.app_context():
        attempt = db.session.get(QuizAttempt, 1)
        assert attempt.score == 2 and attempt.auto_submitted is True


def test_fr15_remaining_time_comes_from_the_server_start_time(env):
    publish_basic_quiz(env)
    student_start(env)
    with env.application.app_context():
        attempt = db.session.get(QuizAttempt, 1)
        attempt.started_at = datetime.now() - timedelta(minutes=20)     # limit 30 -> about 10 minutes left
        db.session.commit()
        left = attempt.remaining_seconds()
        assert 590 <= left <= 600
    page = env.get("/attempt/1").data
    assert b"var remaining = 59" in page or b"var remaining = 60" in page
