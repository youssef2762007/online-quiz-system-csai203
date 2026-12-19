from flask import Blueprint, flash, redirect, render_template, request, url_for
from models import db
from models.quiz import DIFFICULTIES, Question, Quiz, QuizAttempt, QuizQuestion
from models.user_course import Course, Enrollment
from controllers.auth_controller import login_required
from controllers.bank_controller import get_or_create_bank, search_questions
from controllers.common import get_owned_course, get_owned_quiz
from controllers.grading_controller import submit_expired
from controllers.question_form import create_question, read_question_form, read_question_meta
from utils import parse_dt, to_float, to_int

quiz_bp = Blueprint("quiz", __name__)

RESULT_MODES = ("immediate", "after_close")


def manage_url(course_id, quiz_id):
    return redirect(url_for("quiz.manage_quiz", course_id=course_id, quiz_id=quiz_id))


def attach_question(quiz, question, points=None):
    """Adds a bank question to the quiz (FR08). Returns False when it is already there."""
    if any(link.question_id == question.id for link in quiz.quiz_questions):
        return False
    position = max([link.position for link in quiz.quiz_questions] + [0]) + 1
    db.session.add(QuizQuestion(quiz_id=quiz.id, question_id=question.id,
                                points=points or question.points, position=position))
    db.session.flush()
    db.session.refresh(quiz)
    return True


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
        submit_expired(attempts)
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
    course = get_owned_course(user, course_id)
    if not course:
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
    return manage_url(course_id, quiz.id)


@quiz_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/manage")
@login_required(role="instructor")
def manage_quiz(user, course_id, quiz_id):
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        flash("Quiz not found.", "danger")
        return redirect(url_for("course.dashboard"))

    used_ids = {link.question_id for link in quiz.quiz_questions}
    f = {"q": request.args.get("q", "").strip(), "topic": request.args.get("topic", "").strip(),
         "difficulty": request.args.get("difficulty", "").strip()}
    candidates = search_questions([quiz.course], f["q"], quiz.course_id, f["topic"], f["difficulty"])
    available = [q for q in candidates if q.id not in used_ids]
    topics = sorted({q.topic for q in Question.query.filter_by(course_id=quiz.course_id).all()})
    return render_template("quiz_manage.html", user=user, quiz=quiz, course=quiz.course, available=available,
                           topics=topics, difficulties=DIFFICULTIES, f=f)


@quiz_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/setup", methods=["POST"])
@login_required(role="instructor")
def setup_quiz(user, course_id, quiz_id):
    """FR08 / FR09 / FR10 / FR11 - save the quiz settings and (optionally) publish."""
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        flash("Quiz not found.", "danger")
        return redirect(url_for("course.dashboard"))

    back = manage_url(course_id, quiz_id)
    form = request.form

    title = form.get("title", "").strip()
    time_limit = to_int(form.get("time_limit"), None)
    max_attempts = to_int(form.get("max_attempts"), None)
    passing = form.get("passing_score", "").strip()
    unanswered = form.get("unanswered_score", "").strip()
    release = form.get("result_release", "immediate")
    try:
        open_time = parse_dt(form.get("open_time"))
        close_time = parse_dt(form.get("close_time"))
    except ValueError:
        flash("Opening / closing time is not a valid date.", "danger")
        return back
    passing_score = to_float(passing, 50.0) if passing else 50.0
    unanswered_score = to_float(unanswered, None) if unanswered else 0.0

    if not title:
        flash("Quiz title is required.", "danger")
        return back
    if time_limit is None or time_limit < 1:
        flash("Time limit must be at least 1 minute.", "danger")
        return back
    if max_attempts is None or max_attempts < 1:
        flash("Maximum attempts must be at least 1.", "danger")
        return back
    if passing_score is None or not 0 <= passing_score <= 100:
        flash("Passing score must be between 0 and 100.", "danger")
        return back
    if unanswered_score is None or unanswered_score < 0:
        flash("The score of an unanswered question must be a number of 0 or more.", "danger")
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
    quiz.unanswered_score = unanswered_score
    quiz.result_release = release
    if "shuffle_on" in form:
        quiz.shuffle_on = form["shuffle_on"] == "yes"
    if "show_feedback" in form:
        quiz.show_feedback = form["show_feedback"] == "yes"

    if form.get("action") == "publish":
        if len(quiz.quiz_questions) == 0:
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


# ---------------------------------------------------------------- instructor: questions of the quiz
@quiz_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/question/add", methods=["POST"])
@login_required(role="instructor")
def add_question(user, course_id, quiz_id):
    """FR04 + FR08 - write a new question: it is saved in the course bank and added to this quiz."""
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        flash("Quiz not found.", "danger")
        return redirect(url_for("course.dashboard"))

    meta, error = read_question_meta(request.form)
    data, error2 = read_question_form(request.form, request.form.get("qtype", "mcq"))
    if error or error2:
        flash(error or error2, "danger")
    else:
        bank = get_or_create_bank(quiz.course, request.form.get("bank_name"))
        question = create_question(quiz.course, bank, data, meta)
        attach_question(quiz, question, data["points"])
        db.session.commit()
        flash("Question added to the bank and to this quiz.", "success")
    return manage_url(course_id, quiz_id)


@quiz_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/questions/attach", methods=["POST"])
@login_required(role="instructor")
def attach_questions(user, course_id, quiz_id):
    """FR08 - choose questions from the course bank and give each one its points."""
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        flash("Quiz not found.", "danger")
        return redirect(url_for("course.dashboard"))

    added = 0
    for raw_id in request.form.getlist("question_ids"):
        question = db.session.get(Question, to_int(raw_id, 0))
        if not question or question.course_id != quiz.course_id:
            continue
        points = to_int(request.form.get(f"points_{question.id}"), question.points)
        if points is None or points < 1:
            flash("Points must be a whole number of 1 or more.", "danger")
            return manage_url(course_id, quiz_id)
        if attach_question(quiz, question, points):
            added += 1
    db.session.commit()
    flash(f"{added} question(s) added to the quiz." if added else "No question was selected.",
          "success" if added else "warning")
    return manage_url(course_id, quiz_id)


@quiz_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/question/<int:question_id>/remove", methods=["POST"])
@login_required(role="instructor")
def remove_question(user, course_id, quiz_id, question_id):
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        flash("Quiz not found.", "danger")
        return redirect(url_for("course.dashboard"))
    link = QuizQuestion.query.filter_by(quiz_id=quiz.id, question_id=question_id).first_or_404()
    db.session.delete(link)
    db.session.flush()
    db.session.refresh(quiz)
    if quiz.is_published and not quiz.quiz_questions:
        quiz.is_published = False
        flash("The quiz has no questions now, so it was moved back to draft.", "warning")
    db.session.commit()
    flash("Question removed from the quiz (it stays in the bank).", "info")
    return manage_url(course_id, quiz_id)


@quiz_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/question/<int:question_id>/edit", methods=["POST"])
@login_required(role="instructor")
def edit_question(user, course_id, quiz_id, question_id):
    """FR07 - editing keeps the old text as a version, attempts keep the version they started with."""
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        flash("Quiz not found.", "danger")
        return redirect(url_for("course.dashboard"))
    link = QuizQuestion.query.filter_by(quiz_id=quiz.id, question_id=question_id).first_or_404()
    q = link.question

    data, error = read_question_form(request.form, q.qtype)
    back = manage_url(course_id, quiz_id)
    if error:
        flash(error, "danger")
        return back
    meta = {}
    if request.form.get("topic", "").strip():
        meta, error = read_question_meta(request.form)
        if error:
            flash(error, "danger")
            return back

    q.save_snapshot()
    for key, value in {**data, **meta}.items():
        setattr(q, key, value)
    q.version += 1
    link.points = data["points"]
    db.session.commit()
    flash(f"Question updated to v{q.version}; the previous version is kept for earlier attempts.", "success")
    return back
