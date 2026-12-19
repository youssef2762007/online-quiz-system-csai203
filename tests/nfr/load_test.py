"""NFR01 (performance): 50 students use the system at the same time.

How to run (from the project root):
    python tests/nfr/load_test.py            # starts its own gunicorn server on port 5055

Every virtual student does: login -> open quiz list -> start quiz -> open the attempt page ->
autosave 3 times -> submit -> open the result page. The students start in a ramp-up of 10 seconds
and wait 1-3 seconds between actions (think time), like real people.
Success criteria from the SRS: at least 95% of the requests finish in under 2 seconds and no request fails.
"""
import json
import os
import random
import statistics
import subprocess
import sys
import threading
import time

import bcrypt
import requests

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC = os.path.join(ROOT, "src")
PORT = 5055
BASE = f"http://127.0.0.1:{PORT}"
USERS = int(os.environ.get("LOAD_USERS", 50))
RAMP_UP = 10
DB_FILE = os.path.join(ROOT, "load_test.db")
PASSWORD = "Password123"

samples = []          # (action, seconds, ok)
lock = threading.Lock()


def prepare_database():
    """Creates the course, a published quiz with 10 questions and 50 enrolled students (not measured)."""
    if os.path.exists(DB_FILE):
        os.remove(DB_FILE)
    os.environ["DATABASE_URL"] = f"sqlite:///{DB_FILE}"
    sys.path.insert(0, SRC)
    from app import create_app
    from models import db
    from models.quiz import Question, QuestionBank, Quiz, QuizQuestion
    from models.user_course import Course, Enrollment, User
    app = create_app()
    with app.app_context():
        db.create_all()
        hashed = bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt(rounds=10)).decode()
        teacher = User(full_name="Load Teacher", email="teacher@zewailcity.edu.eg", password_hash=hashed, role="instructor")
        db.session.add(teacher)
        db.session.flush()
        course = Course(course_code="LOAD101", title="Load test course", instructor_id=teacher.id)
        db.session.add(course)
        db.session.flush()
        bank = QuestionBank(course_id=course.id, name="Main bank")
        db.session.add(bank)
        db.session.flush()
        quiz = Quiz(title="Load quiz", time_limit_minutes=30, is_published=True, course_id=course.id,
                    max_attempts=1, shuffle_on=True)
        db.session.add(quiz)
        db.session.flush()
        for i in range(10):
            q = Question(course_id=course.id, bank_id=bank.id, topic="Load", difficulty="Easy", qtype="mcq",
                         question_text=f"Question {i + 1}?", option_a="A1", option_b="B1", option_c="C1",
                         correct_option="B", points=1)
            db.session.add(q)
            db.session.flush()
            db.session.add(QuizQuestion(quiz_id=quiz.id, question_id=q.id, points=1, position=i + 1))
        for i in range(USERS):
            s = User(full_name=f"Student {i}", email=f"student{i}@zewailcity.edu.eg", password_hash=hashed, role="student")
            db.session.add(s)
            db.session.flush()
            db.session.add(Enrollment(student_id=s.id, course_id=course.id))
        db.session.commit()
        return course.id, quiz.id


def timed(session, action, method, url, **kwargs):
    start = time.perf_counter()
    try:
        response = session.request(method, BASE + url, timeout=30, allow_redirects=True, **kwargs)
        ok = response.status_code == 200
        if not ok:
            print(f"FAILED {method} {url} -> {response.status_code}", flush=True)
    except requests.RequestException as error:
        ok = False
        response = None
        print(f"FAILED {method} {url} -> {error}", flush=True)
    elapsed = time.perf_counter() - start
    with lock:
        samples.append((action, elapsed, ok))
    return response


def think():
    time.sleep(random.uniform(1, 3))


def student(index, course_id, quiz_id):
    time.sleep(random.uniform(0, RAMP_UP))
    s = requests.Session()
    timed(s, "login", "POST", "/login", data={"email": f"student{index}@zewailcity.edu.eg", "password": PASSWORD})
    think()
    timed(s, "quiz list", "GET", f"/course/{course_id}/quizzes")
    think()
    start = timed(s, "start quiz", "POST", f"/course/{course_id}/quiz/{quiz_id}/start", data={})
    if not start:
        return
    attempt_id = start.url.rstrip("/").split("/")[-1]
    for round_no in range(3):
        think()
        answers = {str(q): random.choice("ABC") for q in range(1, 4 + round_no * 3)}
        timed(s, "autosave", "POST", f"/attempt/{attempt_id}/autosave", json={"answers": answers, "flags": {}})
    think()
    timed(s, "attempt page", "GET", f"/attempt/{attempt_id}")
    think()
    timed(s, "submit", "POST", f"/attempt/{attempt_id}/submit", data={"q_1": "B"})
    timed(s, "result page", "GET", f"/attempt/{attempt_id}/result")


def percentile(values, p):
    values = sorted(values)
    return values[min(len(values) - 1, int(round(p / 100 * (len(values) - 1))))]


def main():
    course_id, quiz_id = prepare_database()
    env = dict(os.environ, DATABASE_URL=f"sqlite:///{DB_FILE}", SECRET_KEY="load-test-secret")
    server = subprocess.Popen([sys.executable, "-m", "gunicorn", "--chdir", SRC, "--workers", "2", "--threads", "2", "--keep-alive", "10",
                               "--bind", f"127.0.0.1:{PORT}", "--log-level", "warning", "app:create_app()"], env=env)
    try:
        for _ in range(40):
            try:
                requests.get(BASE + "/login", timeout=2)
                break
            except requests.RequestException:
                time.sleep(0.5)
        threads = [threading.Thread(target=student, args=(i, course_id, quiz_id)) for i in range(USERS)]
        started = time.time()
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        duration = time.time() - started
    finally:
        server.terminate()
        server.wait(timeout=10)
        if os.path.exists(DB_FILE):
            os.remove(DB_FILE)

    times = [t for _, t, _ in samples]
    failed = sum(1 for _, _, ok in samples if not ok)
    under2 = sum(1 for t in times if t < 2) / len(times) * 100
    result = {"virtual_users": USERS, "requests": len(times), "failed_requests": failed,
              "duration_seconds": round(duration, 1), "average_s": round(statistics.mean(times), 3),
              "median_s": round(statistics.median(times), 3), "p95_s": round(percentile(times, 95), 3),
              "max_s": round(max(times), 3), "percent_under_2s": round(under2, 1), "per_action": {}}
    for action in dict.fromkeys(a for a, _, _ in samples):
        values = [t for a, t, _ in samples if a == action]
        result["per_action"][action] = {"count": len(values), "avg_s": round(statistics.mean(values), 3),
                                        "p95_s": round(percentile(values, 95), 3), "max_s": round(max(values), 3)}
    result["passed"] = under2 >= 95 and failed == 0
    print(json.dumps(result, indent=2))
    with open(os.path.join(ROOT, "docs", "load_test_result.json"), "w") as f:
        json.dump(result, f, indent=2)
    sys.exit(0 if result["passed"] else 1)


if __name__ == "__main__":
    main()
