"""Tests for the 5 functional requirements added in SRS v2.0 (FR21 - FR25)."""
import io
from datetime import datetime, timedelta

from helpers import (PASSWORD, add_mcq, add_sa, add_tf, as_instructor, as_student, login, logout, make_user,
                     publish_basic_quiz, register, setup_quiz, student_start)
from models import db
from models.quiz import Accommodation, Question, Quiz, QuizAttempt, QuizQuestion
from models.user_course import User


# ------------------------------------------------------------------ FR21 clone quiz
def test_fr21_clone_copies_settings_and_questions_as_a_draft(env):
    add_mcq(env, points=3)
    add_tf(env)
    setup_quiz(env, max_attempts=3, passing_score=70, passcode="abc", shuffle_on="yes", time_limit=45)
    res = env.post("/course/1/quiz/1/clone", follow_redirects=True)
    assert b"The quiz was copied" in res.data and b"Quiz 1 (copy)" in res.data
    with env.application.app_context():
        copy = db.session.get(Quiz, 2)
        assert copy.is_published is False and copy.title == "Quiz 1 (copy)"
        assert (copy.max_attempts, copy.passing_score, copy.passcode, copy.shuffle_on, copy.time_limit_minutes) == (3, 70, "abc", True, 45)
        assert [(l.question_id, l.points) for l in copy.quiz_questions] == [(1, 3), (2, 1)]
        assert Question.query.count() == 2                     # questions are shared, not duplicated
        assert db.session.get(Quiz, 1).is_published is True    # the original is not touched


def test_fr21_only_the_owner_can_clone(env):
    add_mcq(env)
    logout(env)
    make_user(env, "Dr Other", "other@zewailcity.edu.eg", "instructor")
    res = env.post("/course/1/quiz/1/clone", follow_redirects=True)
    assert b"Quiz not found" in res.data
    with env.application.app_context():
        assert Quiz.query.count() == 1


# ------------------------------------------------------------------ FR22 accommodations
def give(env, student_id=3, minutes=10, attempts=1):
    return env.post("/course/1/quiz/1/accommodations", data={"student_id": student_id, "extra_minutes": minutes,
                                                             "extra_attempts": attempts}, follow_redirects=True)


def enroll(env, email):
    as_student(env, email)
    env.post("/courses/1/enroll")
    as_instructor(env)


def test_fr22_extra_time_is_added_to_the_deadline(env):
    publish_basic_quiz(env)                      # 30 minutes limit
    enroll(env, "youssef@zewailcity.edu.eg")
    assert b"Accommodation saved" in give(env, student_id=2, minutes=15, attempts=0).data
    student_start(env)
    with env.application.app_context():
        attempt = db.session.get(QuizAttempt, 1)
        assert attempt.extra_minutes == 15
        assert 44 * 60 <= attempt.remaining_seconds() <= 45 * 60


def test_fr22_extra_attempt_allows_one_more_try_only_for_that_student(env):
    publish_basic_quiz(env)                      # 1 attempt for everybody
    enroll(env, "youssef@zewailcity.edu.eg")
    enroll(env, "daniel@zewailcity.edu.eg")
    give(env, student_id=2, minutes=0, attempts=1)
    student_start(env, "youssef@zewailcity.edu.eg")
    env.post("/attempt/1/submit", data={}, follow_redirects=True)
    res = env.post("/course/1/quiz/1/start", follow_redirects=True)
    assert b"Time left" in res.data                                  # second attempt allowed
    env.post("/attempt/2/submit", data={}, follow_redirects=True)
    assert b"used all your attempts" in env.post("/course/1/quiz/1/start", follow_redirects=True).data

    student_start(env, "daniel@zewailcity.edu.eg")
    env.post("/attempt/3/submit", data={}, follow_redirects=True)
    assert b"used all your attempts" in env.post("/course/1/quiz/1/start", follow_redirects=True).data


def test_fr22_invalid_values_and_not_enrolled_students_are_rejected(env):
    publish_basic_quiz(env)
    enroll(env, "youssef@zewailcity.edu.eg")
    assert b"enrolled in this course" in give(env, student_id=3).data           # daniel is not enrolled
    assert b"0-240 minutes" in give(env, student_id=2, minutes=999).data
    assert b"at least some extra time" in give(env, student_id=2, minutes=0, attempts=0).data
    with env.application.app_context():
        assert Accommodation.query.count() == 0


def test_fr22_saving_again_changes_the_values_and_it_can_be_removed(env):
    publish_basic_quiz(env)
    enroll(env, "youssef@zewailcity.edu.eg")
    give(env, student_id=2, minutes=5, attempts=0)
    give(env, student_id=2, minutes=20, attempts=1)
    with env.application.app_context():
        items = Accommodation.query.all()
        assert len(items) == 1 and (items[0].extra_minutes, items[0].extra_attempts) == (20, 1)
    assert b"youssef@zewailcity.edu.eg" in env.get("/course/1/quiz/1/accommodations").data
    res = env.post("/course/1/quiz/1/accommodations/1/delete", follow_redirects=True)
    assert b"Accommodation removed" in res.data


def test_fr22_students_cannot_open_the_accommodation_page(env):
    publish_basic_quiz(env)
    as_student(env)
    assert b"Access denied" in env.get("/course/1/quiz/1/accommodations", follow_redirects=True).data


# ------------------------------------------------------------------ FR23 change password
def test_fr23_change_password_then_login_with_the_new_one(env):
    as_student(env)
    res = env.post("/profile/password", data={"current_password": PASSWORD, "new_password": "NewPass456",
                                              "confirm_password": "NewPass456"}, follow_redirects=True)
    assert b"Your password was changed" in res.data
    logout(env)
    assert b"Invalid email or password" in login(env, "youssef@zewailcity.edu.eg", PASSWORD).data
    assert b"Youssef (Student)" in login(env, "youssef@zewailcity.edu.eg", "NewPass456").data


def test_fr23_wrong_current_weak_or_different_confirmation_is_rejected(env):
    as_student(env)
    post = lambda cur, new, conf: env.post("/profile/password", data={
        "current_password": cur, "new_password": new, "confirm_password": conf}, follow_redirects=True).data
    assert b"current password is not correct" in post("Wrong1234", "NewPass456", "NewPass456")
    assert b"at least 8 characters" in post(PASSWORD, "short1", "short1")
    assert b"not the same" in post(PASSWORD, "NewPass456", "Other12345")
    assert b"must be different" in post(PASSWORD, PASSWORD, PASSWORD)
    logout(env)
    assert b"Youssef (Student)" in login(env, "youssef@zewailcity.edu.eg", PASSWORD).data    # password did not change


def test_fr23_needs_login(env):
    logout(env)
    res = env.post("/profile/password", data={"current_password": "a"})
    assert res.status_code == 302 and "/login" in res.headers["Location"]


# ------------------------------------------------------------------ FR24 import from CSV
HEADER = "type,question,option_a,option_b,option_c,option_d,correct,expected_answer,points,topic,difficulty,explanation\n"


def upload(env, text, course_id=1, name="q.csv"):
    return env.post("/bank/import", data={"course_id": course_id, "bank_name": "Imported",
                                          "csv_file": (io.BytesIO(text.encode("utf-8")), name)},
                    content_type="multipart/form-data", follow_redirects=True)


def test_fr24_valid_rows_are_imported_into_the_bank(env):
    text = (HEADER +
            "mcq,What is a Model?,Data layer,View,Router,,A,,2,MVC,Easy,The data part\n"
            "tf,Flask is a Python framework.,,,,,true,,1,Flask,Easy,\n"
            "sa,Explain a Controller.,,,,,,Handles requests,3,MVC,Hard,\n")
    res = upload(env, text)
    assert b"3 question(s) imported" in res.data
    with env.application.app_context():
        types = sorted((q.qtype, q.topic, q.difficulty) for q in Question.query.all())
        assert types == [("mcq", "MVC", "Easy"), ("sa", "MVC", "Hard"), ("tf", "Flask", "Easy")]
        assert Question.query.filter_by(qtype="tf").first().correct_option == "A"


def test_fr24_bad_rows_are_skipped_and_listed_with_their_line(env):
    text = (HEADER +
            "mcq,Good question?,Yes,No,,,A,,1,MVC,Easy,\n"
            "mcq,No topic,Yes,No,,,A,,1,,Easy,\n"
            "mcq,Only one option,Yes,,,,A,,1,MVC,Easy,\n"
            "xyz,Unknown type,,,,,,,1,MVC,Easy,\n")
    res = upload(env, text)
    assert b"1 question(s) imported" in res.data and b"3 row(s) were skipped" in res.data
    assert b"line 3" in res.data and b"line 4" in res.data and b"line 5" in res.data
    with env.application.app_context():
        assert Question.query.count() == 1


def test_fr24_wrong_file_is_rejected_without_changes(env):
    assert b"needs these columns" in upload(env, "name,age\nAli,20\n").data
    assert b"The file has no questions" in upload(env, HEADER).data
    assert b"Please choose a CSV file" in env.post("/bank/import", data={"course_id": 1}, follow_redirects=True).data
    res = env.post("/bank/import", data={"course_id": 1, "csv_file": (io.BytesIO(b"\xff\xfe\x00bad"), "x.csv")},
                   content_type="multipart/form-data", follow_redirects=True)
    assert b"UTF-8" in res.data
    with env.application.app_context():
        assert Question.query.count() == 0


def test_fr24_cannot_import_into_a_course_of_another_instructor_and_template_downloads(env):
    logout(env)
    make_user(env, "Dr Other", "other@zewailcity.edu.eg", "instructor")
    assert b"choose one of your courses" in upload(env, HEADER + "tf,x?,,,,,true,,1,A,Easy,\n").data
    res = env.get("/bank/import/template.csv")
    assert res.mimetype == "text/csv" and res.data.startswith(b"type,question")


# ------------------------------------------------------------------ FR25 my results
def test_fr25_student_sees_all_own_results_with_average(env):
    add_mcq(env, points=5)
    add_mcq(env, points=5)
    setup_quiz(env, max_attempts=2)
    student_start(env)
    env.post("/attempt/1/submit", data={"q_1": "B", "q_2": "B"}, follow_redirects=True)      # 100%
    env.post("/course/1/quiz/1/start")
    env.post("/attempt/2/submit", data={"q_1": "B", "q_2": "A"}, follow_redirects=True)      # 50%
    res = env.get("/my-results")
    assert b"CSAI203" in res.data and b"75.0%" in res.data and b"Passed" in res.data
    assert res.data.count(b"Open</a>") == 2


def test_fr25_empty_list_and_other_students_results_are_not_shown(env):
    publish_basic_quiz(env)
    as_student(env, "daniel@zewailcity.edu.eg")
    assert b"not submitted any quiz yet" in env.get("/my-results").data
    student_start(env, "youssef@zewailcity.edu.eg")
    env.post("/attempt/1/submit", data={"q_1": "B"}, follow_redirects=True)
    as_student(env, "daniel@zewailcity.edu.eg")
    assert b"CSAI203" not in env.get("/my-results").data


def test_fr25_unreleased_score_is_hidden_and_instructors_have_no_page(env):
    add_mcq(env)
    close = (datetime.now() + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M")
    setup_quiz(env, close_time=close, result_release="after_close")
    student_start(env)
    env.post("/attempt/1/submit", data={"q_1": "B"})
    res = env.get("/my-results")
    assert b"Shown after the quiz closes" in res.data and b"100.0%" not in res.data
    as_instructor(env)
    assert b"Access denied" in env.get("/my-results", follow_redirects=True).data
