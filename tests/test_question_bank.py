from helpers import (add_mcq, add_sa, add_tf, as_instructor, as_student, make_user, mcq_data,
                     publish_basic_quiz, setup_quiz, student_start, logout, login)
from models import db
from models.quiz import Question, QuestionBank, QuestionVersion, QuizAttempt, QuizQuestion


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
        "correct_option": "A", "points": 1, "topic": "MVC"}, follow_redirects=True)
    assert b"at least options A and B" in res.data

    res = env.post("/course/1/quiz/1/question/add", data={
        "qtype": "mcq", "question_text": "Correct points to empty option", "option_a": "x", "option_b": "y",
        "correct_option": "D", "points": 1, "topic": "MVC"}, follow_redirects=True)
    assert b"choose the correct option" in res.data

    res = env.post("/course/1/quiz/1/question/add", data={
        "qtype": "tf", "question_text": "No value chosen", "points": 1, "topic": "MVC"}, follow_redirects=True)
    assert b"True or False" in res.data
    with env.application.app_context():
        assert Question.query.count() == 0


def test_fr04_short_answer_can_be_saved_without_an_answer_key(env):
    res = env.post("/course/1/quiz/1/question/add", data={
        "qtype": "sa", "question_text": "Describe the Model.", "points": 2, "topic": "MVC"}, follow_redirects=True)
    assert b"Question added" in res.data
    with env.application.app_context():
        assert Question.query.first().expected_answer is None


# ------------------------------------------------------------------ FR05
def test_fr05_question_is_saved_in_the_course_bank_with_topic_and_difficulty(env):
    data = mcq_data(topic="Design Patterns", difficulty="Hard")
    data["course_id"] = 1
    data["bank_name"] = "Midterm bank"
    res = env.post("/bank/questions/add", data=data, follow_redirects=True)
    assert b"Question saved in the bank" in res.data
    with env.application.app_context():
        q = Question.query.first()
        assert q.topic == "Design Patterns" and q.difficulty == "Hard"
        assert db.session.get(QuestionBank, q.bank_id).name == "Midterm bank"


def test_fr05_question_without_topic_is_blocked(env):
    data = mcq_data(topic="")
    data["course_id"] = 1
    res = env.post("/bank/questions/add", data=data, follow_redirects=True)
    assert b"Topic is required" in res.data
    with env.application.app_context():
        assert Question.query.count() == 0


def test_fr05_bank_question_is_reused_in_a_new_quiz(env):
    add_mcq(env)                                                  # saved in the bank and added to quiz 1
    env.post("/course/1/quizzes/create", data={"title": "Quiz 2", "time_limit": 10})
    res = env.post("/course/1/quiz/2/questions/attach", data={"question_ids": ["1"], "points_1": "5"},
                   follow_redirects=True)
    assert b"1 question(s) added" in res.data
    with env.application.app_context():
        assert Question.query.count() == 1                        # still one question, used twice
        points = {l.quiz_id: l.points for l in QuizQuestion.query.all()}
        assert points == {1: 2, 2: 5}


def test_fr05_used_question_cannot_be_deleted_but_unused_can(env):
    add_mcq(env)
    res = env.post("/bank/questions/1/delete", follow_redirects=True)
    assert b"used in a quiz" in res.data
    env.post("/course/1/quiz/1/question/1/remove")
    res = env.post("/bank/questions/1/delete", follow_redirects=True)
    assert b"Question deleted" in res.data


def test_fr05_other_instructor_cannot_touch_my_bank(env):
    add_mcq(env)
    logout(env)
    make_user(env, "Dr Other", "other@zewailcity.edu.eg", "instructor")
    res = env.post("/bank/questions/1/delete", follow_redirects=True)
    assert b"Question not found" in res.data
    res = env.get("/bank")
    assert b"Which layer talks to the database?" not in res.data


# ------------------------------------------------------------------ FR06
def test_fr06_keyword_and_difficulty_filters_work_together(env):
    add_mcq(env, text="What does the Model do?", difficulty="Hard")
    add_mcq(env, text="What does the View do?", difficulty="Easy")
    add_mcq(env, text="Name a Git command", difficulty="Hard")
    res = env.get("/bank?q=does&difficulty=Hard")
    assert b"What does the Model do?" in res.data
    assert b"What does the View do?" not in res.data
    assert b"Name a Git command" not in res.data


def test_fr06_topic_filter_and_empty_state(env):
    add_mcq(env, topic="UML")
    res = env.get("/bank?topic=UML")
    assert b"Which layer talks to the database?" in res.data
    res = env.get("/bank?q=nothingmatchesthis")
    assert b"No questions match your search" in res.data
    assert res.status_code == 200


# ------------------------------------------------------------------ FR07
def test_fr07_edit_keeps_old_version_and_running_attempt_uses_old_key(env):
    add_mcq(env, correct="B")                 # v1: correct answer is B (Model)
    setup_quiz(env)
    student_start(env)                         # attempt pinned to v1

    as_instructor(env)
    env.post("/course/1/quiz/1/question/1/edit", data={
        "question_text": "Edited question", "option_a": "View", "option_b": "Model",
        "option_c": "Controller", "correct_option": "C", "points": 2}, follow_redirects=True)
    with env.application.app_context():
        q = db.session.get(Question, 1)
        assert q.version == 2 and q.correct_option == "C"
        old = QuestionVersion.query.filter_by(question_id=1, version_number=1).first()
        assert old.correct_option == "B" and old.question_text.startswith("Which layer")

    as_student(env)
    env.post("/attempt/1/submit", data={"q_1": "B"}, follow_redirects=True)   # B was right in v1
    with env.application.app_context():
        attempt = db.session.get(QuizAttempt, 1)
        assert attempt.score == 2


def test_fr07_old_attempt_still_shows_the_old_text_after_an_edit(env):
    add_mcq(env, correct="B")
    setup_quiz(env)
    student_start(env)
    env.post("/attempt/1/submit", data={"q_1": "B"}, follow_redirects=True)
    as_instructor(env)
    env.post("/bank/questions/1/edit", data={
        "question_text": "A brand new text", "option_a": "x", "option_b": "y", "correct_option": "A",
        "points": 2, "topic": "MVC", "difficulty": "Easy"}, follow_redirects=True)
    as_student(env)
    res = env.get("/attempt/1/result")
    assert b"Which layer talks to the database?" in res.data and b"A brand new text" not in res.data
