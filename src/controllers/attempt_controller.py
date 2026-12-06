from flask import Blueprint, current_app, flash, redirect, render_template, request, url_for
from models import db
from models.quiz import Quiz, QuizAttempt, AttemptAnswer
from controllers.auth_controller import login_required
from controllers.grading_controller import grade_attempt
from utils import now

attempt_bp = Blueprint("attempt", __name__)


def auto_submit_if_expired(attempt):
    """FR15 - the time is counted from the start time saved on the server,
    so refreshing the page or changing the PC clock does not give extra time."""
    if attempt.in_progress and attempt.remaining_seconds() == 0:
        grade_attempt(attempt, auto=True)
        return True
    return False


def get_own_attempt(user, attempt_id):
    attempt = db.session.get(QuizAttempt, attempt_id)
    if attempt and attempt.student_id == user.id:
        return attempt
    return None


@attempt_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/start", methods=["POST"])
@login_required(role="student")
def start_attempt(user, course_id, quiz_id):
    quiz = Quiz.query.filter_by(id=quiz_id, course_id=course_id).first()
    back_to_list = redirect(url_for("quiz.course_quizzes", course_id=course_id))
    if not quiz:
        flash("Quiz not found.", "danger")
        return back_to_list

    # continue an unfinished attempt instead of creating a second one
    unfinished = QuizAttempt.query.filter_by(quiz_id=quiz.id, student_id=user.id, status="In Progress").first()
    if unfinished and not auto_submit_if_expired(unfinished):
        return redirect(url_for("attempt.take_attempt", attempt_id=unfinished.id))

    error = quiz.check_can_start(user.id, request.form.get("passcode", ""))
    if error:
        flash(error, "danger")
        return back_to_list

    attempt = QuizAttempt(quiz_id=quiz.id, student_id=user.id, attempt_no=quiz.attempts_used(user.id) + 1,
                          started_at=now(), status="In Progress")
    db.session.add(attempt)
    db.session.flush()
    # pin the version of every question now, so later edits do not change this attempt (FR07)
    for q in quiz.questions:
        db.session.add(AttemptAnswer(attempt_id=attempt.id, question_id=q.id, question_version=q.version))
    db.session.commit()
    return redirect(url_for("attempt.take_attempt", attempt_id=attempt.id))


@attempt_bp.route("/attempt/<int:attempt_id>")
@login_required(role="student")
def take_attempt(user, attempt_id):
    attempt = get_own_attempt(user, attempt_id)
    if not attempt:
        flash("Attempt not found.", "danger")
        return redirect(url_for("course.dashboard"))
    if auto_submit_if_expired(attempt):
        flash("Time is over, your attempt was submitted automatically.", "warning")
    if not attempt.in_progress:
        return redirect(url_for("grading.attempt_result", attempt_id=attempt.id))

    # only the question text and options are sent - never the answer key
    questions = [{"id": a.question_id, "content": a.content} for a in attempt.answers]
    return render_template("quiz_attempt.html", user=user, attempt=attempt, quiz=attempt.quiz,
                           questions=questions, remaining=attempt.remaining_seconds())


@attempt_bp.route("/attempt/<int:attempt_id>/submit", methods=["POST"])
@login_required(role="student")
def submit_attempt(user, attempt_id):
    attempt = get_own_attempt(user, attempt_id)
    if not attempt:
        flash("Attempt not found.", "danger")
        return redirect(url_for("course.dashboard"))
    if not attempt.in_progress:
        return redirect(url_for("grading.attempt_result", attempt_id=attempt.id))

    grace = current_app.config["SUBMIT_GRACE_SECONDS"]
    late = (now() - attempt.deadline()).total_seconds() > grace
    if late:
        # too late: nothing from this request is accepted
        grade_attempt(attempt, auto=True)
        flash("Time was already over, so your answers could not be accepted.", "warning")
    else:
        for answer in attempt.answers:
            value = request.form.get(f"q_{answer.question_id}", "").strip()
            content = answer.content
            if content.qtype == "sa":
                answer.text_response = value or None
            elif value in dict(content.option_list()):
                answer.selected_option = value
        grade_attempt(attempt, auto=remaining_is_zero(attempt))
        flash("Your attempt was submitted.", "success")
    return redirect(url_for("grading.attempt_result", attempt_id=attempt.id))


def remaining_is_zero(attempt):
    return attempt.remaining_seconds() == 0
