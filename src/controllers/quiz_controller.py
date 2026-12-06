from flask import Blueprint, flash, redirect, render_template, request, url_for
from models import db
from models.quiz import Quiz, Question, QuizAttempt
from models.user_course import Course, Enrollment
from controllers.auth_controller import login_required
from utils import now, parse_dt, to_int

quiz_bp = Blueprint("quiz", __name__)

RESULT_MODES = ("immediate", "after_close")


# ---------------------------------------------------------------- helpers
def get_owned_quiz(user, course_id, quiz_id):
    """Quiz must belong to the course AND the course must belong to this instructor."""
    course = db.session.get(Course, course_id)
    if not course or course.instructor_id != user.id:
        return None
    return Quiz.query.filter_by(id=quiz_id, course_id=course_id).first()


def read_question_form(form, qtype):
    """Validates the add/edit question form (FR04).
    Returns (data, None) when valid or (None, error_message)."""
    text = form.get("question_text", "").strip()
    points = to_int(form.get("points"), 1)
    if not text:
        return None, "Question text is required."
    if points is None or points < 1:
        return None, "Points must be a whole number of 1 or more."

    data = {
        "question_text": text, "qtype": qtype, "points": points,
        "explanation": form.get("explanation", "").strip() or None,
        "option_a": None, "option_b": None, "option_c": None, "option_d": None,
        "correct_option": None, "expected_answer": None,
    }

    if qtype == "mcq":
        options = {letter: form.get("option_" + letter.lower(), "").strip() for letter in "ABCD"}
        if not options["A"] or not options["B"]:
            return None, "A multiple-choice question needs at least options A and B."
        correct = form.get("correct_option", "").strip().upper()
        if correct not in ("A", "B", "C", "D") or not options[correct]:
            return None, "Please choose the correct option (it must not be empty)."
        data.update(option_a=options["A"], option_b=options["B"],
                    option_c=options["C"] or None, option_d=options["D"] or None,
                    correct_option=correct)
    elif qtype == "tf":
        value = form.get("tf_correct", "")
        if value not in ("True", "False"):
            return None, "Please choose whether the statement is True or False."
        data.update(option_a="True", option_b="False",
                    correct_option="A" if value == "True" else "B")
    elif qtype == "sa":
        data["expected_answer"] = form.get("expected_answer", "").strip() or None
    else:
        return None, "Unknown question type."
    return data, None


# ---------------------------------------------------------------- quiz list
@quiz_bp.route("/course/<int:course_id>/quizzes")
@login_required()
def course_quizzes(user, course_id):
    course = db.session.get(Course, course_id)
    if not course:
        flash("Course not found.", "danger")
        return redirect(url_for("course.dashboard"))

    if user.role == "instructor":
        if course.instructor_id != user.id:
            flash("You can only manage quizzes of your own courses.", "danger")
            return redirect(url_for("course.dashboard"))
        quizzes = Quiz.query.filter_by(course_id=course_id).order_by(Quiz.id.desc()).all()
        return render_template("course_quizzes.html", user=user, course=course, quizzes=quizzes, rows=None)

    # student: only enrolled students may see the quizzes of the course (FR03)
    if not Enrollment.query.filter_by(student_id=user.id, course_id=course_id).first():
        flash("You must be enrolled in this course to access its quizzes.", "warning")
        return redirect(url_for("course.dashboard"))

    rows = []
    quizzes = Quiz.query.filter_by(course_id=course_id, is_published=True).order_by(Quiz.id.desc()).all()
    for quiz in quizzes:
        attempts = QuizAttempt.query.filter_by(quiz_id=quiz.id, student_id=user.id) \
            .order_by(QuizAttempt.attempt_no).all()
        rows.append({
            "quiz": quiz,
            "state": quiz.availability(),
            "attempts": attempts,
            "used": len(attempts),
            "in_progress": next((a for a in attempts if a.in_progress), None),
            "results_visible": quiz.results_visible(),
        })
    return render_template("course_quizzes.html", user=user, course=course, quizzes=None, rows=rows)


# ---------------------------------------------------------------- instructor: quiz setup
@quiz_bp.route("/course/<int:course_id>/quizzes/create", methods=["POST"])
@login_required(role="instructor")
def create_quiz(user, course_id):
    course = db.session.get(Course, course_id)
    if not course or course.instructor_id != user.id:
        flash("Unauthorized or course not found.", "danger")
        return redirect(url_for("course.dashboard"))

    title = request.form.get("title", "").strip()
    instructions = request.form.get("instructions", "").strip()
    time_limit = to_int(request.form.get("time_limit"), 15)

    if not title:
        flash("Quiz title is required.", "danger")
        return redirect(url_for("quiz.course_quizzes", course_id=course_id))
    if time_limit is None or time_limit < 1:
        flash("Time limit must be at least 1 minute.", "danger")
        return redirect(url_for("quiz.course_quizzes", course_id=course_id))

    quiz = Quiz(title=title, instructions=instructions, time_limit_minutes=time_limit,
                is_published=False, course_id=course_id)
    db.session.add(quiz)
    db.session.commit()
    flash("Quiz created as a draft. Add questions and then publish it.", "success")
    return redirect(url_for("quiz.manage_quiz", course_id=course_id, quiz_id=quiz.id))


@quiz_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/manage")
@login_required(role="instructor")
def manage_quiz(user, course_id, quiz_id):
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        flash("Quiz not found.", "danger")
        return redirect(url_for("course.dashboard"))
    return render_template("quiz_manage.html", user=user, quiz=quiz, course=quiz.course)


@quiz_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/setup", methods=["POST"])
@login_required(role="instructor")
def setup_quiz(user, course_id, quiz_id):
    """FR08 / FR10 / FR11 - save the quiz settings and (optionally) publish."""
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        flash("Quiz not found.", "danger")
        return redirect(url_for("course.dashboard"))

    back = redirect(url_for("quiz.manage_quiz", course_id=course_id, quiz_id=quiz_id))
    form = request.form

    title = form.get("title", "").strip()
    time_limit = to_int(form.get("time_limit"), None)
    max_attempts = to_int(form.get("max_attempts"), None)
    passing = form.get("passing_score", "").strip()
    release = form.get("result_release", "immediate")
    try:
        open_time = parse_dt(form.get("open_time"))
        close_time = parse_dt(form.get("close_time"))
    except ValueError:
        flash("Opening / closing time is not a valid date.", "danger")
        return back
    try:
        passing_score = float(passing) if passing else 50.0
    except ValueError:
        flash("Passing score must be a number between 0 and 100.", "danger")
        return back

    if not title:
        flash("Quiz title is required.", "danger")
        return back
    if time_limit is None or time_limit < 1:
        flash("Time limit must be at least 1 minute.", "danger")
        return back
    if max_attempts is None or max_attempts < 1:
        flash("Maximum attempts must be at least 1.", "danger")
        return back
    if not 0 <= passing_score <= 100:
        flash("Passing score must be between 0 and 100.", "danger")
        return back
    if open_time and close_time and close_time <= open_time:
        flash("The closing time must be after the opening time.", "danger")
        return back
    if release not in RESULT_MODES:
        flash("Unknown result release option.", "danger")
        return back
    if release == "after_close" and not close_time:
        flash("To release results after the deadline, please set a closing time.", "danger")
        return back

    quiz.title = title
    quiz.instructions = form.get("instructions", "").strip()
    quiz.time_limit_minutes = time_limit
    quiz.open_time = open_time
    quiz.close_time = close_time
    quiz.passcode = form.get("passcode", "").strip() or None
    quiz.max_attempts = max_attempts
    quiz.passing_score = passing_score
    quiz.result_release = release

    if form.get("action") == "publish":
        if len(quiz.questions) == 0:
            quiz.is_published = False
            flash("Settings saved, but a quiz needs at least one question before it can be published.", "warning")
        else:
            quiz.is_published = True
            flash("Quiz published. Enrolled students can see it now.", "success")
    elif form.get("action") == "unpublish":
        quiz.is_published = False
        flash("Quiz moved back to draft.", "info")
    else:
        flash("Settings saved.", "success")

    db.session.commit()
    return back


# ---------------------------------------------------------------- instructor: questions
@quiz_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/question/add", methods=["POST"])
@login_required(role="instructor")
def add_question(user, course_id, quiz_id):
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        flash("Quiz not found.", "danger")
        return redirect(url_for("course.dashboard"))

    data, error = read_question_form(request.form, request.form.get("qtype", "mcq"))
    if error:
        flash(error, "danger")
    else:
        db.session.add(Question(quiz_id=quiz.id, version=1, **data))
        db.session.commit()
        flash("Question added.", "success")
    return redirect(url_for("quiz.manage_quiz", course_id=course_id, quiz_id=quiz_id))


@quiz_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/question/<int:question_id>/edit", methods=["POST"])
@login_required(role="instructor")
def edit_question(user, course_id, quiz_id, question_id):
    """FR07 - editing keeps the old text as a version, attempts keep the version they started with."""
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        flash("Quiz not found.", "danger")
        return redirect(url_for("course.dashboard"))
    q = Question.query.filter_by(id=question_id, quiz_id=quiz_id).first_or_404()

    data, error = read_question_form(request.form, q.qtype)
    back = redirect(url_for("quiz.manage_quiz", course_id=course_id, quiz_id=quiz_id))
    if error:
        flash(error, "danger")
        return back

    q.save_snapshot()
    for key, value in data.items():
        setattr(q, key, value)
    q.version += 1
    db.session.commit()
    flash(f"Question updated to v{q.version}; the previous version is kept for earlier attempts.", "success")
    return back
