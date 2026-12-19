from flask import Blueprint, flash, redirect, render_template, url_for
from models import db
from models.quiz import Quiz, QuizAttempt
from models.user_course import Course
from controllers.auth_controller import login_required
from utils import now

grading_bp = Blueprint("grading", __name__)


def grade_attempt(attempt, auto=False):
    """Marks a submitted attempt (FR16).
    MCQ and True/False are compared with the answer key of the version the student saw.
    Short answers are left for the instructor, so the attempt becomes 'Pending Grading'."""
    total, max_score, needs_manual = 0.0, 0.0, False
    for answer in attempt.answers:
        content = answer.content
        max_score += content.points
        if content.qtype == "sa":
            answer.is_correct = None
            answer.points_awarded = 0
            if (answer.text_response or "").strip():
                needs_manual = True
            continue
        answer.is_correct = answer.selected_option is not None and answer.selected_option == content.correct_option
        answer.points_awarded = content.points if answer.is_correct else 0   # unanswered = 0
        total += answer.points_awarded

    attempt.score = total
    attempt.max_score = max_score
    attempt.status = "Pending Grading" if needs_manual else "Graded"
    attempt.submitted_at = now()
    attempt.auto_submitted = auto
    db.session.commit()
    return attempt


@grading_bp.route("/attempt/<int:attempt_id>/result")
@login_required()
def attempt_result(user, attempt_id):
    attempt = db.session.get(QuizAttempt, attempt_id)
    if not attempt:
        flash("Attempt not found.", "danger")
        return redirect(url_for("course.dashboard"))

    quiz = attempt.quiz
    is_owner_student = user.role == "student" and attempt.student_id == user.id
    is_course_instructor = user.role == "instructor" and quiz.course.instructor_id == user.id
    if not (is_owner_student or is_course_instructor):
        # a student must never see another student's private result (FR19)
        flash("You are not allowed to view this result.", "danger")
        return redirect(url_for("course.dashboard"))

    if attempt.in_progress:
        return redirect(url_for("attempt.take_attempt", attempt_id=attempt.id))

    visible = is_course_instructor or quiz.results_visible()
    rows = []
    if visible:
        for answer in attempt.answers:
            content = answer.content
            if content.qtype == "sa":
                given, correct = answer.text_response or "(no answer)", content.expected_answer or "-"
            else:
                given = content.option_text(answer.selected_option) if answer.selected_option else "(no answer)"
                correct = content.option_text(content.correct_option)
            rows.append({"text": content.question_text, "type": content.type_label, "given": given,
                         "correct": correct, "is_correct": answer.is_correct,
                         "points": answer.points_awarded, "max": content.points,
                         "manual": content.qtype == "sa"})
    return render_template("quiz_result.html", user=user, attempt=attempt, quiz=quiz,
                           visible=visible, rows=rows)


@grading_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/gradebook")
@login_required(role="instructor")
def gradebook(user, course_id, quiz_id):
    """FR19 - instructor sees every submitted attempt for a quiz of their own course."""
    course = db.session.get(Course, course_id)
    quiz = Quiz.query.filter_by(id=quiz_id, course_id=course_id).first()
    if not course or not quiz or course.instructor_id != user.id:
        flash("Quiz not found.", "danger")
        return redirect(url_for("course.dashboard"))

    attempts = QuizAttempt.query.filter_by(quiz_id=quiz.id).order_by(QuizAttempt.student_id,
                                                                    QuizAttempt.attempt_no).all()
    return render_template("quiz_gradebook.html", user=user, course=course, quiz=quiz, attempts=attempts)
