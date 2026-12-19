from datetime import datetime, timedelta, timezone

import jwt

from helpers import PASSWORD, login, logout, register
from models.user_course import RevokedToken, User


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
                          "exp": datetime.now(timezone.utc) - timedelta(minutes=1)},
                         "test-secret-key", algorithm="HS256")
    client.set_cookie("access_token", expired)
    res = client.get("/dashboard", follow_redirects=True)
    assert b"session expired" in res.data


def test_fr02_logout_revokes_the_token_on_the_server(client):
    register(client, "Out", "out@zewailcity.edu.eg", "student")
    res = client.post("/login", data={"email": "out@zewailcity.edu.eg", "password": PASSWORD})
    token = res.headers.get("Set-Cookie").split("access_token=")[1].split(";")[0]
    client.get("/logout")
    with client.application.app_context():
        assert RevokedToken.query.count() == 1
    client.set_cookie("access_token", token)          # an old copy of the cookie
    res = client.get("/dashboard", follow_redirects=True)
    assert b"Please log in" in res.data


def test_fr02_activity_renews_the_session_cookie(client):
    register(client, "Act", "act@zewailcity.edu.eg", "student")
    login(client, "act@zewailcity.edu.eg")
    res = client.get("/dashboard")
    assert "access_token=" in res.headers.get("Set-Cookie", "")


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
    from helpers import publish_basic_quiz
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
