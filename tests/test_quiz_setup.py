from datetime import datetime, timedelta

from helpers import (DT, add_mcq, add_sa, add_tf, as_instructor, as_student, login, logout, make_user,
                     publish_basic_quiz, setup_quiz, student_start)
from models import db
from models.quiz import AttemptAnswer, Question, Quiz, QuizAttempt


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
                                                         "tf_correct": "True", "topic": "x"}, follow_redirects=True)
    assert b"Quiz not found" in res.data
    with env.application.app_context():
        assert Question.query.count() == 0


def test_fr08_points_are_set_per_question_and_total_is_calculated(env):
    add_mcq(env, points=2)
    add_tf(env)
    add_sa(env, points=5)
    with env.application.app_context():
        assert db.session.get(Quiz, 1).total_points() == 8


def test_fr08_removing_the_last_question_unpublishes_the_quiz(env):
    add_mcq(env)
    setup_quiz(env)
    res = env.post("/course/1/quiz/1/question/1/remove", follow_redirects=True)
    assert b"moved back to draft" in res.data
    with env.application.app_context():
        assert db.session.get(Quiz, 1).is_published is False


# ------------------------------------------------------------------ FR09
def make_shuffle_quiz(env, questions=8):
    for i in range(questions):
        add_mcq(env, text=f"Question number {i + 1}?")
    setup_quiz(env, shuffle_on="yes")


def test_fr09_order_is_saved_with_the_attempt_and_stays_after_refresh(env):
    make_shuffle_quiz(env)
    student_start(env)
    first = env.get("/attempt/1").data
    second = env.get("/attempt/1").data
    with env.application.app_context():
        answers = db.session.get(QuizAttempt, 1).answers
        assert sorted(a.position for a in answers) == list(range(1, 9))
        assert all(a.option_order and sorted(a.option_order) == ["A", "B", "C"] for a in answers)
    # a refresh shows exactly the same page body for the questions
    cut = lambda page: page[page.index(b"quizForm"):page.index(b"var remaining")]
    assert cut(first) == cut(second)


def test_fr09_two_students_get_different_orders(env):
    make_shuffle_quiz(env, questions=10)
    student_start(env, "youssef@zewailcity.edu.eg")
    student_start(env, "daniel@zewailcity.edu.eg")
    with env.application.app_context():
        order = lambda attempt_id: [a.question_id for a in db.session.get(QuizAttempt, attempt_id).answers]
        options = lambda attempt_id: [a.option_order for a in db.session.get(QuizAttempt, attempt_id).answers]
        assert order(1) != order(2) or options(1) != options(2)


def test_fr09_answers_stay_linked_to_the_right_option_when_shuffled(env):
    add_mcq(env, correct="B")                       # B = "Model"
    setup_quiz(env, shuffle_on="yes")
    student_start(env)
    env.post("/attempt/1/submit", data={"q_1": "B"}, follow_redirects=True)   # the value is the original letter
    with env.application.app_context():
        assert db.session.get(QuizAttempt, 1).score == 2


def test_fr09_shuffle_off_keeps_the_instructor_order(env):
    publish_basic_quiz(env)
    student_start(env)
    with env.application.app_context():
        answers = db.session.get(QuizAttempt, 1).answers
        assert [a.question_id for a in answers] == [1, 2]
        assert all(a.option_order is None for a in answers)


# ------------------------------------------------------------------ FR10
def test_fr10_quiz_is_blocked_before_open_and_after_close(env):
    add_mcq(env)
    future = (datetime.now() + timedelta(hours=2)).strftime(DT)
    setup_quiz(env, open_time=future)
    res = student_start(env)
    assert b"This quiz opens on" in res.data

    as_instructor(env)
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
    with env.application.app_context():
        assert QuizAttempt.query.count() == 0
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
    assert b"unanswered question must be a number" in setup_quiz(env, unanswered_score=-1).data


def test_fr11_unanswered_objective_questions_get_the_quiz_score(env):
    add_mcq(env, points=2)
    add_tf(env)
    setup_quiz(env, unanswered_score="0.5")
    student_start(env)
    res = env.post("/attempt/1/submit", data={}, follow_redirects=True)
    assert b"Score: 1.0 / 3.0" in res.data          # 0.5 + 0.5
