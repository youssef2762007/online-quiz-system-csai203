import csv
import io

from flask import Blueprint, Response, flash, redirect, render_template, request, url_for
from models import db
from models.quiz import Quiz, QuizAttempt
from controllers.auth_controller import login_required
from controllers.common import get_owned_course, get_owned_quiz
from utils import csv_safe, fmt_dt, now, to_float

grading_bp = Blueprint("grading", __name__)

CSV_HEADER = ["Student", "Email", "Quiz", "Attempt", "Status", "Score", "Max score", "Percent", "Result", "Submitted at"]


# ---------------------------------------------------------------- grading logic
def refresh_totals(attempt):
    """Adds up the points and decides the status (used after auto grading and after manual grading)."""
    attempt.score = sum(a.points_awarded for a in attempt.answers)
    attempt.max_score = sum(a.max_points for a in attempt.answers)
    waiting = any(a.content.qtype == "sa" and not a.graded for a in attempt.answers)
    attempt.status = "Pending Grading" if waiting else "Graded"
    db.session.commit()
    return attempt


def grade_attempt(attempt, auto=False):
    """FR16 - marks a submitted attempt.
    MCQ and True/False are compared with the answer key of the version the student saw.
    Short answers are left for the instructor, so the attempt becomes 'Pending Grading'."""
    quiz = attempt.quiz
    for answer in attempt.answers:
        content = answer.content
        if content.qtype == "sa":
            answer.is_correct = None
            answer.points_awarded = 0
            answer.graded = not (answer.text_response or "").strip()   # an empty answer has nothing to grade
            continue
        if answer.selected_option is None:
            answer.is_correct = False
            answer.points_awarded = min(quiz.unanswered_score, answer.max_points)
        else:
            answer.is_correct = answer.selected_option == content.correct_option
            answer.points_awarded = answer.max_points if answer.is_correct else 0
        answer.graded = True
    attempt.submitted_at = now()
    attempt.auto_submitted = auto
    return refresh_totals(attempt)


def submit_expired(attempts):
    """FR15 - an attempt whose time is over is submitted with the answers saved on the server.
    We do not have a background job, so we do this whenever someone looks at the attempts."""
    changed = False
    for attempt in attempts:
        if attempt.in_progress and attempt.remaining_seconds() == 0:
            grade_attempt(attempt, auto=True)
            changed = True
    return changed


def get_instructor_attempt(user, attempt_id):
    attempt = db.session.get(QuizAttempt, attempt_id)
    if attempt and attempt.quiz.course.instructor_id == user.id:
        return attempt
    return None


# ---------------------------------------------------------------- results (FR19, FR18)
def build_rows(attempt, show_key):
    rows = []
    for answer in attempt.answers:
        content = answer.content
        if content.qtype == "sa":
            given = answer.text_response or "(no answer)"
            correct = (content.expected_answer or "-") if show_key else None
        else:
            given = content.option_text(answer.selected_option) if answer.selected_option else "(no answer)"
            correct = content.option_text(content.correct_option) if show_key else None
        rows.append({
            "text": content.question_text, "type": content.type_label, "given": given, "correct": correct,
            "is_correct": answer.is_correct, "points": answer.points_awarded, "max": answer.max_points,
            "manual": content.qtype == "sa", "graded": answer.graded,
            "explanation": content.explanation if show_key else None,
            "feedback": answer.feedback,
        })
    return rows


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
        if is_owner_student:
            return redirect(url_for("attempt.take_attempt", attempt_id=attempt.id))
        flash("This attempt is still in progress.", "info")
        return redirect(url_for("grading.gradebook", course_id=quiz.course_id, quiz_id=quiz.id))

    visible = is_course_instructor or quiz.results_visible()
    rows = []
    if visible:
        # FR18 - the answer key and explanations are only built when the quiz settings allow it
        rows = build_rows(attempt, show_key=is_course_instructor or quiz.show_feedback)
    return render_template("quiz_result.html", user=user, attempt=attempt, quiz=quiz,
                           visible=visible, rows=rows, is_instructor=is_course_instructor)


@grading_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/gradebook")
@login_required(role="instructor")
def gradebook(user, course_id, quiz_id):
    """FR19 - instructor sees every attempt for a quiz of their own course."""
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        flash("Quiz not found.", "danger")
        return redirect(url_for("course.dashboard"))

    if submit_expired(quiz.attempts):
        db.session.expire_all()
    attempts = QuizAttempt.query.filter_by(quiz_id=quiz.id).order_by(QuizAttempt.student_id,
                                                                    QuizAttempt.attempt_no).all()
    pending = sum(1 for a in attempts if a.status == "Pending Grading")
    return render_template("quiz_gradebook.html", user=user, course=quiz.course, quiz=quiz,
                           attempts=attempts, pending=pending)


# ---------------------------------------------------------------- manual grading (FR17)
@grading_bp.route("/attempt/<int:attempt_id>/grade", methods=["GET"])
@login_required(role="instructor")
def grade_page(user, attempt_id):
    attempt = get_instructor_attempt(user, attempt_id)
    if not attempt:
        flash("Attempt not found.", "danger")
        return redirect(url_for("course.dashboard"))
    if attempt.in_progress:
        flash("This attempt has not been submitted yet.", "warning")
        return redirect(url_for("grading.gradebook", course_id=attempt.quiz.course_id, quiz_id=attempt.quiz_id))
    return render_template("attempt_grade.html", user=user, attempt=attempt, quiz=attempt.quiz)


@grading_bp.route("/attempt/<int:attempt_id>/grade", methods=["POST"])
@login_required(role="instructor")
def save_grades(user, attempt_id):
    """FR17 / FR18 - points and feedback for the short answers (feedback for any answer)."""
    attempt = get_instructor_attempt(user, attempt_id)
    if not attempt:
        flash("Attempt not found.", "danger")
        return redirect(url_for("course.dashboard"))
    back = redirect(url_for("grading.grade_page", attempt_id=attempt.id))
    if attempt.in_progress:
        flash("This attempt has not been submitted yet.", "warning")
        return back

    # check every value first, so a wrong value does not save half of the form
    new_points = {}
    for answer in attempt.answers:
        if answer.content.qtype != "sa" or not (answer.text_response or "").strip():
            continue
        raw = request.form.get(f"points_{answer.id}", "").strip()
        if raw == "":
            continue                              # not graded yet, stays pending
        points = to_float(raw)
        if points is None or points < 0 or points > answer.max_points:
            flash(f"Points must be a number between 0 and {answer.max_points:g}.", "danger")
            return back
        new_points[answer.id] = points

    for answer in attempt.answers:
        if answer.id in new_points:
            answer.points_awarded = new_points[answer.id]
            answer.graded = True
        feedback = request.form.get(f"feedback_{answer.id}", "").strip()
        answer.feedback = feedback or None
    refresh_totals(attempt)
    flash("Grades saved." if attempt.status == "Graded" else "Saved. Some short answers are still waiting for a grade.",
          "success")
    return back


# ---------------------------------------------------------------- statistics and CSV (FR20)
@grading_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/stats")
@login_required(role="instructor")
def quiz_stats(user, course_id, quiz_id):
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        flash("Quiz not found.", "danger")
        return redirect(url_for("course.dashboard"))
    if submit_expired(quiz.attempts):
        db.session.expire_all()
    return render_template("quiz_stats.html", user=user, course=quiz.course, quiz=quiz, stats=quiz.statistics())


def attempt_row(attempt):
    return [csv_safe(attempt.student.full_name), csv_safe(attempt.student.email), csv_safe(attempt.quiz.title),
            attempt.attempt_no, attempt.status,
            attempt.score if attempt.score is not None else "",
            attempt.max_score if attempt.max_score is not None else "",
            attempt.percent if attempt.status != "In Progress" else "",
            attempt.result_label if attempt.status != "In Progress" else "In Progress",
            fmt_dt(attempt.submitted_at)]


def csv_response(filename, quizzes):
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(CSV_HEADER)
    for quiz in quizzes:
        submit_expired(quiz.attempts)
        for attempt in sorted(quiz.attempts, key=lambda a: (a.student_id, a.attempt_no)):
            writer.writerow(attempt_row(attempt))
    return Response(buffer.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})


@grading_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/export.csv")
@login_required(role="instructor")
def export_quiz(user, course_id, quiz_id):
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        flash("Quiz not found.", "danger")
        return redirect(url_for("course.dashboard"))
    return csv_response(f"quiz_{quiz.id}_grades.csv", [quiz])


@grading_bp.route("/course/<int:course_id>/export.csv")
@login_required(role="instructor")
def export_course(user, course_id):
    course = get_owned_course(user, course_id)
    if not course:
        flash("Course not found.", "danger")
        return redirect(url_for("course.dashboard"))
    quizzes = Quiz.query.filter_by(course_id=course.id).order_by(Quiz.id).all()
    return csv_response(f"course_{course.course_code}_grades.csv", quizzes)
