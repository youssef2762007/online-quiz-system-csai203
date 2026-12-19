"""Fills the database with sample data so the demo can start quickly.
Run from the project root:  python src/seed.py
"""
import os
import sys
from datetime import timedelta

import bcrypt

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from app import create_app
from models import db
from models.user_course import User, Course, Enrollment
from models.quiz import Question, QuestionBank, Quiz, QuizQuestion
from utils import now

PASSWORD = "Password123"


def make_user(name, email, role):
    hashed = bcrypt.hashpw(PASSWORD.encode("utf-8"), bcrypt.gensalt(rounds=10)).decode("utf-8")
    user = User(full_name=name, email=email, password_hash=hashed, role=role)
    db.session.add(user)
    return user


def seed():
    app = create_app()
    with app.app_context():
        if User.query.first():
            print("Database already has data - nothing was added.")
            return

        instructor = make_user("Dr. Mohamed Sami", "m.sami@zewailcity.edu.eg", "instructor")
        student1 = make_user("Youssef Khaled", "s-youssef.taha13@zewailcity.edu.eg", "student")
        student2 = make_user("Abdullah Amin", "s-abdullah.amin@zewailcity.edu.eg", "student")
        db.session.flush()

        course = Course(course_code="CSAI203", title="Introduction to Software Engineering",
                        description="MVC, UML and the course project", instructor_id=instructor.id)
        db.session.add(course)
        db.session.flush()
        db.session.add(Enrollment(student_id=student1.id, course_id=course.id))
        db.session.add(Enrollment(student_id=student2.id, course_id=course.id))

        bank = QuestionBank(course_id=course.id, name="Main bank")
        db.session.add(bank)
        db.session.flush()

        questions = [
            dict(qtype="mcq", topic="MVC", difficulty="Easy", question_text="Which MVC layer talks directly to the database?",
                 option_a="View", option_b="Model", option_c="Controller", correct_option="B", points=2,
                 explanation="The Model owns the data and the database access."),
            dict(qtype="mcq", topic="UML", difficulty="Medium", question_text="Which UML diagram shows messages between objects over time?",
                 option_a="Class diagram", option_b="Use case diagram", option_c="Sequence diagram",
                 option_d="ER diagram", correct_option="C", points=2,
                 explanation="Sequence diagrams show the order of the messages."),
            dict(qtype="tf", topic="MVC", difficulty="Easy", question_text="In MVC, the View should read the database directly.",
                 option_a="True", option_b="False", correct_option="B", points=1),
            dict(qtype="sa", topic="MVC", difficulty="Medium", question_text="Explain the job of the Controller in one or two sentences.",
                 expected_answer="Receives requests, validates them, calls the model and chooses the view", points=3),
            dict(qtype="mcq", topic="Git", difficulty="Hard", question_text="Which command creates a new branch and switches to it?",
                 option_a="git branch -d", option_b="git checkout -b", option_c="git merge", option_d="git stash",
                 correct_option="B", points=2),
            dict(qtype="tf", topic="Testing", difficulty="Medium", question_text="A unit test should call the real network on every run.",
                 option_a="True", option_b="False", correct_option="B", points=1),
        ]
        saved = []
        for data in questions:
            q = Question(course_id=course.id, bank_id=bank.id, version=1, **data)
            db.session.add(q)
            saved.append(q)
        db.session.flush()

        quiz = Quiz(title="Quiz 1: MVC and UML", instructions="Answer all questions. Good luck!",
                    time_limit_minutes=20, is_published=True, course_id=course.id,
                    open_time=now() - timedelta(days=1), close_time=now() + timedelta(days=30),
                    max_attempts=2, passing_score=50, result_release="immediate")
        quiz2 = Quiz(title="Quiz 2: Git and testing (shuffled)", instructions="Questions and options are in a different order for each student.",
                     time_limit_minutes=10, is_published=True, course_id=course.id, shuffle_on=True,
                     open_time=now() - timedelta(days=1), close_time=now() + timedelta(days=30),
                     max_attempts=1, passing_score=60, result_release="immediate")
        db.session.add_all([quiz, quiz2])
        db.session.flush()
        for position, q in enumerate(saved[:4], start=1):
            db.session.add(QuizQuestion(quiz_id=quiz.id, question_id=q.id, points=q.points, position=position))
        for position, q in enumerate([saved[4], saved[5], saved[2]], start=1):
            db.session.add(QuizQuestion(quiz_id=quiz2.id, question_id=q.id, points=q.points, position=position))

        db.session.commit()
        print("Sample data added. All accounts use the password:", PASSWORD)
        print("  Instructor:", instructor.email)
        print("  Student   :", student1.email)
        print("  Student   :", student2.email)


if __name__ == "__main__":
    seed()
