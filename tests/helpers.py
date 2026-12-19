"""Small helper functions that every test file uses (registering, logging in, building a quiz)."""
PASSWORD = "Password123"
DT = "%Y-%m-%dT%H:%M"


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


def mcq_data(correct="B", points=2, topic="MVC", difficulty="Medium", text="Which layer talks to the database?"):
    return {"qtype": "mcq", "question_text": text, "option_a": "View", "option_b": "Model",
            "option_c": "Controller", "option_d": "", "correct_option": correct, "points": points,
            "topic": topic, "difficulty": difficulty}


def add_mcq(client, quiz_id=1, correct="B", points=2, course_id=1, topic="MVC", difficulty="Medium",
            text="Which layer talks to the database?"):
    data = mcq_data(correct, points, topic, difficulty, text)
    return client.post(f"/course/{course_id}/quiz/{quiz_id}/question/add", data=data, follow_redirects=True)


def add_tf(client, value="True", quiz_id=1, course_id=1):
    return client.post(f"/course/{course_id}/quiz/{quiz_id}/question/add", data={
        "qtype": "tf", "question_text": "Flask is a Python framework.",
        "tf_correct": value, "points": 1, "topic": "Flask", "difficulty": "Easy"}, follow_redirects=True)


def add_sa(client, quiz_id=1, course_id=1, points=3):
    return client.post(f"/course/{course_id}/quiz/{quiz_id}/question/add", data={
        "qtype": "sa", "question_text": "Explain MVC in one sentence.",
        "expected_answer": "Separates model, view and controller", "points": points,
        "topic": "MVC", "difficulty": "Hard"}, follow_redirects=True)


def setup_quiz(client, course_id=1, quiz_id=1, action="publish", **overrides):
    data = {"title": "Quiz 1", "instructions": "Read carefully", "time_limit": 30,
            "max_attempts": 1, "passing_score": 50, "result_release": "immediate",
            "open_time": "", "close_time": "", "passcode": "", "action": action}
    data.update(overrides)
    return client.post(f"/course/{course_id}/quiz/{quiz_id}/setup", data=data, follow_redirects=True)


def publish_basic_quiz(client, **overrides):
    """instructor is logged in: MCQ (2pt, answer B) + TF (1pt, answer True) added, quiz published."""
    add_mcq(client)
    add_tf(client)
    return setup_quiz(client, **overrides)


def student_start(client, email="youssef@zewailcity.edu.eg", passcode=""):
    logout(client)
    login(client, email)
    client.post("/courses/1/enroll")
    return client.post("/course/1/quiz/1/start", data={"passcode": passcode}, follow_redirects=True)


def as_instructor(client, email="sara@zewailcity.edu.eg"):
    logout(client)
    login(client, email)


def as_student(client, email="youssef@zewailcity.edu.eg"):
    logout(client)
    login(client, email)
