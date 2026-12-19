import random

from flask import Blueprint, current_app, flash, jsonify, redirect, render_template, request, url_for
from models import db
from models.quiz import Quiz, QuizAttempt, AttemptAnswer
from controllers.auth_controller import login_required
from controllers.grading_controller import grade_attempt
from utils import now

attempt_bp = Blueprint("attempt", __name__)


def auto_submit_if_expired(attempt):
    """FR15 - the time is counted from the start time saved on the server,
    so refreshing the page or changing the PC clock does not give extra time.
    The answers that were autosaved on the server are the ones that get graded."""
    if attempt.in_progress and attempt.remaining_seconds() == 0:
        grade_attempt(attempt, auto=True)
        return True
    return False


def get_own_attempt(user, attempt_id):
    attempt = db.session.get(QuizAttempt, attempt_id)
    if attempt and attempt.student_id == user.id:
        return attempt
    return None


def create_answers(attempt, quiz):
    """Pins the version and the points of every question for this attempt (FR07) and,
    when the quiz has shuffle on, saves a different order of questions and options (FR09)."""
    links = list(quiz.quiz_questions)
    if quiz.shuffle_on:
        random.shuffle(links)
    for position, link in enumerate(links, start=1):
        question = link.question
        order = None
        if quiz.shuffle_on and question.qtype == "mcq":
            letters = [letter for letter, _ in question.option_list()]
            random.shuffle(letters)
            order = "".join(letters)
        db.session.add(AttemptAnswer(attempt_id=attempt.id, question_id=question.id,
                                     question_version=question.version, max_points=link.points,
                                     position=position, option_order=order))


def apply_answers(attempt, answers, flags):
    """Saves draft answers and flags on the server (FR13, FR14).
    answers / flags are dictionaries with the question id as key."""
    stamp = now()
    for answer in attempt.answers:
        key = str(answer.question_id)
        if key in answers:
            value = answers[key]
            value = value.strip() if isinstance(value, str) else ""
            if answer.content.qtype == "sa":
                answer.text_response = value or None
            elif value == "":
                answer.selected_option = None
            elif value in dict(answer.content.option_list()):
                answer.selected_option = value
        if key in flags:
            answer.flagged = bool(flags[key])
        answer.last_saved = stamp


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
    create_answers(attempt, quiz)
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

    # only the question text, the options and the student's own draft are sent - never the answer key
    questions = [{"id": a.question_id, "content": a.content, "options": a.display_options(),
                  "selected": a.selected_option, "text": a.text_response or "", "flagged": a.flagged}
                 for a in attempt.answers]
    return render_template("quiz_attempt.html", user=user, attempt=attempt, quiz=attempt.quiz,
                           questions=questions, remaining=attempt.remaining_seconds(),
                           autosave_seconds=current_app.config["AUTOSAVE_SECONDS"])


@attempt_bp.route("/attempt/<int:attempt_id>/autosave", methods=["POST"])
@login_required(role="student")
def autosave(user, attempt_id):
    """FR13 - the browser sends the draft answers every 15 seconds.
    Only an answer that gets the 'saved' reply from here counts as saved."""
    attempt = get_own_attempt(user, attempt_id)
    if not attempt:
        return jsonify(status="error", message="Attempt not found."), 404
    if auto_submit_if_expired(attempt) or not attempt.in_progress:
        return jsonify(status="submitted", redirect=url_for("grading.attempt_result", attempt_id=attempt.id))

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(status="error", message="Bad request."), 400
    answers = data.get("answers") if isinstance(data.get("answers"), dict) else {}
    flags = data.get("flags") if isinstance(data.get("flags"), dict) else {}
    apply_answers(attempt, answers, flags)
    db.session.commit()
    return jsonify(status="saved", saved_at=now().strftime("%H:%M:%S"), remaining=attempt.remaining_seconds())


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
        # too late: nothing from this request is accepted, the autosaved answers are graded
        grade_attempt(attempt, auto=True)
        flash("Time was already over, so we graded the answers that were saved before the time ended.", "warning")
    else:
        answers, flags = {}, {}
        for answer in attempt.answers:
            key = f"q_{answer.question_id}"
            if key in request.form:
                answers[str(answer.question_id)] = request.form[key]
            if f"flag_{answer.question_id}" in request.form:
                flags[str(answer.question_id)] = request.form[f"flag_{answer.question_id}"] == "1"
        apply_answers(attempt, answers, flags)
        grade_attempt(attempt, auto=attempt.remaining_seconds() == 0)
        flash("Your attempt was submitted.", "success")
    return redirect(url_for("grading.attempt_result", attempt_id=attempt.id))
