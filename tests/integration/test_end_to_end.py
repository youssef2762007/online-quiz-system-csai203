"""End-to-end HTTP tests with Flask's app.test_client(): whole user journeys through the real routes,
templates, repositories and database (Bonus part 3)."""
import csv
import io

from helpers import login, logout, register
from models import db
from models.quiz import QuizAttempt
from models.user_course import Course, Enrollment


def post(client, url, **data):
    return client.post(url, data=data, follow_redirects=True)


def test_full_journey_instructor_builds_student_takes_instructor_grades(client):
    # instructor: register, course, quiz, questions, publish
    register(client, "Dr Sara", "sara@zewailcity.edu.eg", "instructor")
    login(client, "sara@zewailcity.edu.eg")
    post(client, "/courses/create", course_code="csai203", title="Software Engineering", description="MVC")
    post(client, "/course/1/quizzes/create", title="Midterm", time_limit=20)
    post(client, "/course/1/quiz/1/question/add", qtype="mcq", question_text="Who talks to the DB?",
         option_a="View", option_b="Model", option_c="Controller", correct_option="B", points=2, topic="MVC", difficulty="Easy")
    post(client, "/course/1/quiz/1/question/add", qtype="sa", question_text="Explain MVC.", points=4,
         topic="MVC", difficulty="Hard", expected_answer="3 layers")
    res = post(client, "/course/1/quiz/1/setup", title="Midterm", time_limit=20, max_attempts=1, passing_score=50,
               result_release="immediate", action="publish")
    assert b"Quiz published" in res.data

    # student: register, enroll, take, submit
    logout(client)
    register(client, "Youssef", "youssef@zewailcity.edu.eg", "student")
    login(client, "youssef@zewailcity.edu.eg")
    assert b"Software Engineering" in client.get("/dashboard").data
    post(client, "/courses/1/enroll")
    assert b"Midterm" in client.get("/course/1/quizzes").data
    assert b"Time left" in post(client, "/course/1/quiz/1/start").data
    saved = client.post("/attempt/1/autosave", json={"answers": {"1": "B"}, "flags": {"2": True}}).get_json()
    assert saved["status"] == "saved"
    res = post(client, "/attempt/1/submit", q_1="B", q_2="Model, View and Controller")
    assert b"Pending grading" in res.data

    # instructor: grade the short answer, look at stats and export
    logout(client)
    login(client, "sara@zewailcity.edu.eg")
    assert b"1 attempt(s) are waiting" in client.get("/course/1/quiz/1/gradebook").data
    post(client, "/attempt/1/grade", points_2="3", feedback_2="Good, mention the view")
    assert b"5" in client.get("/course/1/quiz/1/stats").data
    rows = list(csv.reader(io.StringIO(client.get("/course/1/export.csv").data.decode())))
    assert rows[1][1] == "youssef@zewailcity.edu.eg" and rows[1][5] == "5.0" and rows[1][8] == "Passed"

    # student: sees the final result with feedback
    logout(client)
    login(client, "youssef@zewailcity.edu.eg")
    result = client.get("/attempt/1/result").data
    assert b"Good, mention the view" in result and b"Score: 5.0 / 6.0" in result


def test_course_management_routes(client):
    register(client, "Dr Sara", "sara@zewailcity.edu.eg", "instructor")
    register(client, "Youssef", "youssef@zewailcity.edu.eg", "student")
    login(client, "sara@zewailcity.edu.eg")
    assert b"Course code and title are required" in post(client, "/courses/create", course_code="", title="").data
    post(client, "/courses/create", course_code="X1", title="First")
    assert b"Course code already exists" in post(client, "/courses/create", course_code="x1", title="Again").data

    logout(client)
    login(client, "youssef@zewailcity.edu.eg")
    assert b"Course not found" in post(client, "/courses/99/enroll").data
    post(client, "/courses/1/enroll")
    assert b"Unenrolled from First" in post(client, "/courses/1/unenroll").data
    assert b"not enrolled" in post(client, "/courses/1/unenroll").data
    post(client, "/courses/1/enroll")

    logout(client)
    login(client, "sara@zewailcity.edu.eg")
    assert b"Youssef" in client.get("/courses/1/students").data
    assert b"Unauthorized" in client.get("/courses/99/students", follow_redirects=True).data
    assert b"Course deleted" in post(client, "/courses/1/delete").data
    with client.application.app_context():
        assert Course.query.count() == 0 and Enrollment.query.count() == 0


def test_two_students_work_in_parallel_without_mixing_answers(client):
    register(client, "Dr Sara", "sara@zewailcity.edu.eg", "instructor")
    login(client, "sara@zewailcity.edu.eg")
    post(client, "/courses/create", course_code="C1", title="Course")
    post(client, "/course/1/quizzes/create", title="Q", time_limit=20)
    post(client, "/course/1/quiz/1/question/add", qtype="mcq", question_text="Pick B", option_a="a", option_b="b",
         correct_option="B", points=1, topic="T")
    post(client, "/course/1/quiz/1/setup", title="Q", time_limit=20, max_attempts=1, passing_score=50,
         result_release="immediate", action="publish")
    for name in ("ann", "ben"):
        logout(client)
        register(client, name, f"{name}@zewailcity.edu.eg", "student")
        login(client, f"{name}@zewailcity.edu.eg")
        post(client, "/courses/1/enroll")
        post(client, "/course/1/quiz/1/start")
    # ann answers right, ben answers wrong
    logout(client)
    login(client, "ann@zewailcity.edu.eg")
    post(client, "/attempt/1/submit", q_1="B")
    logout(client)
    login(client, "ben@zewailcity.edu.eg")
    post(client, "/attempt/2/submit", q_1="A")
    with client.application.app_context():
        assert [db.session.get(QuizAttempt, i).score for i in (1, 2)] == [1, 0]


def test_unknown_urls_and_methods_show_friendly_pages(client):
    assert client.get("/nothing-here").status_code == 404
    res = client.get("/login/extra/segment")
    assert res.status_code == 404 and b"Traceback" not in res.data
    res = client.delete("/login")
    assert res.status_code == 405 and b"not allowed" in res.data
