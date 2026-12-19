import csv
import io
from datetime import datetime, timedelta

from helpers import (DT, add_mcq, add_sa, add_tf, as_instructor, as_student, login, logout, make_user,
                     publish_basic_quiz, setup_quiz, student_start)
from models import db
from models.quiz import Quiz, QuizAttempt


def submit_sa_quiz(env, answer="MVC splits the app into three parts", max_attempts=1):
    """Instructor has an MCQ (2pt) + short answer (3pt). The student answers both and submits."""
    add_mcq(env)
    add_sa(env)
    setup_quiz(env, max_attempts=max_attempts)
    student_start(env)
    env.post("/attempt/1/submit", data={"q_1": "B", "q_2": answer}, follow_redirects=True)
    as_instructor(env)


# ------------------------------------------------------------------ FR17
def test_fr17_instructor_grades_short_answer_and_status_changes(env):
    submit_sa_quiz(env)
    page = env.get("/attempt/1/grade")
    assert b"MVC splits the app into three parts" in page.data
    res = env.post("/attempt/1/grade", data={"points_2": "3", "feedback_2": "Good answer"}, follow_redirects=True)
    assert b"Grades saved" in res.data
    with env.application.app_context():
        attempt = db.session.get(QuizAttempt, 1)
        assert attempt.status == "Graded" and attempt.score == 5 and attempt.max_score == 5


def test_fr17_partial_points_three_out_of_five(env):
    add_sa(env, points=5)
    setup_quiz(env)
    student_start(env)
    env.post("/attempt/1/submit", data={"q_1": "some answer"}, follow_redirects=True)
    as_instructor(env)
    env.post("/attempt/1/grade", data={"points_1": "3"}, follow_redirects=True)
    with env.application.app_context():
        attempt = db.session.get(QuizAttempt, 1)
        assert attempt.score == 3 and attempt.status == "Graded"


def test_fr17_points_outside_the_range_are_rejected(env):
    submit_sa_quiz(env)
    res = env.post("/attempt/1/grade", data={"points_2": "4"}, follow_redirects=True)
    assert b"between 0 and 3" in res.data
    res = env.post("/attempt/1/grade", data={"points_2": "-1"}, follow_redirects=True)
    assert b"between 0 and 3" in res.data
    res = env.post("/attempt/1/grade", data={"points_2": "abc"}, follow_redirects=True)
    assert b"between 0 and 3" in res.data
    with env.application.app_context():
        assert db.session.get(QuizAttempt, 1).status == "Pending Grading"


def test_fr17_grade_can_be_changed_later_and_gradebook_follows(env):
    submit_sa_quiz(env)
    env.post("/attempt/1/grade", data={"points_2": "1"})
    env.post("/attempt/1/grade", data={"points_2": "3"})
    res = env.get("/course/1/quiz/1/gradebook")
    assert b"5.0 / 5.0" in res.data


def test_fr17_only_the_course_instructor_can_grade(env):
    submit_sa_quiz(env)
    as_student(env)
    res = env.post("/attempt/1/grade", data={"points_2": "3"}, follow_redirects=True)
    assert b"Access denied" in res.data
    logout(env)
    make_user(env, "Dr Other", "other@zewailcity.edu.eg", "instructor")
    res = env.post("/attempt/1/grade", data={"points_2": "3"}, follow_redirects=True)
    assert b"Attempt not found" in res.data
    with env.application.app_context():
        assert db.session.get(QuizAttempt, 1).status == "Pending Grading"


# ------------------------------------------------------------------ FR18
def test_fr18_answer_key_and_explanations_are_not_sent_before_release(env):
    add_mcq(env, text="Secret question text?")
    env.post("/course/1/quiz/1/question/1/edit", data={
        "question_text": "Secret question text?", "option_a": "View", "option_b": "Model", "option_c": "Controller",
        "correct_option": "B", "points": 2, "explanation": "EXPLAIN-TEXT-123"})
    close = (datetime.now() + timedelta(hours=2)).strftime(DT)
    setup_quiz(env, close_time=close, result_release="after_close")
    student_start(env)
    res = env.post("/attempt/1/submit", data={"q_1": "B"}, follow_redirects=True)
    assert b"EXPLAIN-TEXT-123" not in res.data and b"Correct answer" not in res.data
    assert b"Secret question text?" not in res.data


def test_fr18_after_release_student_sees_explanation_and_instructor_feedback(env):
    add_mcq(env)
    env.post("/course/1/quiz/1/question/1/edit", data={
        "question_text": "Which layer talks to the database?", "option_a": "View", "option_b": "Model",
        "option_c": "Controller", "correct_option": "B", "points": 2, "explanation": "The model owns the data"})
    setup_quiz(env)
    student_start(env)
    env.post("/attempt/1/submit", data={"q_1": "A"}, follow_redirects=True)
    as_instructor(env)
    env.post("/attempt/1/grade", data={"feedback_1": "Read chapter 4 again"})
    as_student(env)
    res = env.get("/attempt/1/result")
    assert b"The model owns the data" in res.data and b"Read chapter 4 again" in res.data


def test_fr18_quiz_can_hide_the_answer_key_but_still_show_feedback(env):
    add_mcq(env)
    setup_quiz(env, show_feedback="no")
    student_start(env)
    env.post("/attempt/1/submit", data={"q_1": "A"}, follow_redirects=True)
    as_instructor(env)
    env.post("/attempt/1/grade", data={"feedback_1": "Try again next time"})
    as_student(env)
    res = env.get("/attempt/1/result")
    assert b"Correct answer" not in res.data and b"Try again next time" in res.data
    assert b"Score: 0.0 / 2.0" in res.data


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

    as_instructor(env)
    res = env.get("/course/1/quiz/1/gradebook")
    assert b"youssef@zewailcity.edu.eg" in res.data and b"3.0 / 3.0" in res.data

    logout(env)
    make_user(env, "Dr Other", "other@zewailcity.edu.eg", "instructor")
    res = env.get("/course/1/quiz/1/gradebook", follow_redirects=True)
    assert b"Quiz not found" in res.data


def test_fr19_passed_or_failed_follows_the_passing_score(env):
    add_mcq(env, points=5)
    add_mcq(env, points=5)
    setup_quiz(env, passing_score=50)
    student_start(env)
    env.post("/attempt/1/submit", data={"q_1": "B", "q_2": "A"}, follow_redirects=True)   # 5 of 10
    as_instructor(env)
    assert b"Passed" in env.get("/course/1/quiz/1/gradebook").data
    setup_quiz(env, passing_score=60)
    assert b"Failed" in env.get("/course/1/quiz/1/gradebook").data


# ------------------------------------------------------------------ FR20
def three_attempts(env):
    """three students-attempts with scores 100%, 50% and 0%"""
    add_mcq(env)
    add_mcq(env)
    setup_quiz(env, max_attempts=3)
    student_start(env)
    env.post("/attempt/1/submit", data={"q_1": "B", "q_2": "B"}, follow_redirects=True)
    env.post("/course/1/quiz/1/start")
    env.post("/attempt/2/submit", data={"q_1": "B", "q_2": "A"}, follow_redirects=True)
    env.post("/course/1/quiz/1/start")
    env.post("/attempt/3/submit", data={"q_1": "A", "q_2": "A"}, follow_redirects=True)
    as_instructor(env)


def test_fr20_statistics_show_average_and_distribution(env):
    three_attempts(env)
    res = env.get("/course/1/quiz/1/stats")
    assert b"50.0%" in res.data                      # average of 100, 50, 0
    with env.application.app_context():
        stats = db.session.get(Quiz, 1).statistics()
        assert stats["count"] == 3 and stats["average"] == 50.0
        assert dict(stats["distribution"]) == {"0-20": 1, "20-40": 0, "40-60": 1, "60-80": 0, "80-100": 1}
        assert stats["pass_rate"] == 66.7


def test_fr20_quiz_without_graded_attempts_shows_an_empty_message(env):
    add_mcq(env)
    setup_quiz(env)
    res = env.get("/course/1/quiz/1/stats")
    assert b"no graded attempts" in res.data and res.status_code == 200


def test_fr20_csv_export_matches_the_selected_quiz(env):
    three_attempts(env)
    res = env.get("/course/1/quiz/1/export.csv")
    assert res.mimetype == "text/csv" and b"attachment" in res.headers["Content-Disposition"].encode()
    rows = list(csv.reader(io.StringIO(res.data.decode())))
    assert rows[0][:3] == ["Student", "Email", "Quiz"]
    assert len(rows) == 4 and all(r[2] == "Quiz 1" for r in rows[1:])
    assert [r[5] for r in rows[1:]] == ["4.0", "2.0", "0.0"]


def test_fr20_csv_is_protected_against_formula_injection(env):
    add_mcq(env)
    setup_quiz(env)
    with env.application.app_context():
        from models.user_course import User
        db.session.get(User, 2).full_name = "=HYPERLINK(\"http://evil\")"
        db.session.commit()
    student_start(env)
    env.post("/attempt/1/submit", data={"q_1": "B"})
    as_instructor(env)
    text = env.get("/course/1/quiz/1/export.csv").data.decode()
    assert "'=HYPERLINK" in text and ",=HYPERLINK" not in text


def test_fr20_export_is_only_for_the_course_instructor(env):
    three_attempts(env)
    as_student(env)
    assert b"Access denied" in env.get("/course/1/quiz/1/export.csv", follow_redirects=True).data
    logout(env)
    make_user(env, "Dr Other", "other@zewailcity.edu.eg", "instructor")
    assert b"Quiz not found" in env.get("/course/1/quiz/1/export.csv", follow_redirects=True).data
    assert b"Course not found" in env.get("/course/1/export.csv", follow_redirects=True).data


def test_fr20_course_export_has_the_attempts_of_all_quizzes(env):
    three_attempts(env)
    env.post("/course/1/quizzes/create", data={"title": "Quiz 2", "time_limit": 10})
    rows = list(csv.reader(io.StringIO(env.get("/course/1/export.csv").data.decode())))
    assert len(rows) == 4
