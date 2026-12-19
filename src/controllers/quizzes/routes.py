from flask import abort, flash, redirect, render_template, request, url_for

import repositories as repo
from controllers.forms import read_question_form, read_question_meta
from controllers.helpers import get_owned_course, get_owned_quiz
from controllers.quizzes import quiz_bp
from controllers.security import login_required
from models.quiz import DIFFICULTIES, Accommodation, Quiz
from services.grading_service import grading_service
from utils import parse_dt, to_float, to_int

RESULT_MODES = ("immediate", "after_close")


def manage_url(course_id, quiz_id):
    return redirect(url_for("quiz.manage_quiz", course_id=course_id, quiz_id=quiz_id))


def dashboard_redirect(message):
    flash(message, "danger")
    return redirect(url_for("course.dashboard"))


# ---------------------------------------------------------------- quiz list
@quiz_bp.route("/course/<int:course_id>/quizzes")
@login_required()
def course_quizzes(user, course_id):
    course = repo.courses.get(course_id)
    if not course:
        return dashboard_redirect("Course not found.")

    if user.role == "instructor":
        if course.instructor_id != user.id:
            return dashboard_redirect("You can only manage quizzes of your own courses.")
        return render_template("course_quizzes.html", user=user, course=course,
                               quizzes=repo.quizzes.for_course(course_id), rows=None)

    # student: only enrolled students may see the quizzes of the course (FR03)
    if not repo.enrollments.find(user.id, course_id):
        flash("You must be enrolled in this course to access its quizzes.", "warning")
        return redirect(url_for("course.dashboard"))

    rows = []
    for quiz in repo.quizzes.for_course(course_id, published_only=True):
        attempts = repo.attempts.for_student_in_quiz(quiz.id, user.id)
        grading_service.submit_expired(attempts)
        rows.append({
            "quiz": quiz, "state": quiz.availability(), "attempts": attempts, "used": len(attempts),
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
        return dashboard_redirect("Unauthorized or course not found.")

    title = request.form.get("title", "").strip()
    time_limit = to_int(request.form.get("time_limit"), 15)
    back = redirect(url_for("quiz.course_quizzes", course_id=course_id))
    if not title:
        flash("Quiz title is required.", "danger")
        return back
    if time_limit is None or time_limit < 1:
        flash("Time limit must be at least 1 minute.", "danger")
        return back

    quiz = repo.quizzes.add(Quiz(title=title, instructions=request.form.get("instructions", "").strip(),
                                 time_limit_minutes=time_limit, is_published=False, course_id=course_id))
    repo.commit()
    flash("Quiz created as a draft. Add questions and then publish it.", "success")
    return manage_url(course_id, quiz.id)


@quiz_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/manage")
@login_required(role="instructor")
def manage_quiz(user, course_id, quiz_id):
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        return dashboard_redirect("Quiz not found.")

    used_ids = {link.question_id for link in quiz.quiz_questions}
    f = {"q": request.args.get("q", "").strip(), "topic": request.args.get("topic", "").strip(),
         "difficulty": request.args.get("difficulty", "").strip()}
    candidates = repo.questions.search([quiz.course_id], f["q"], quiz.course_id, f["topic"], f["difficulty"])
    return render_template("quiz_manage.html", user=user, quiz=quiz, course=quiz.course,
                           available=[q for q in candidates if q.id not in used_ids],
                           topics=repo.questions.topics([quiz.course_id]), difficulties=DIFFICULTIES, f=f)


@quiz_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/setup", methods=["POST"])
@login_required(role="instructor")
def setup_quiz(user, course_id, quiz_id):
    """FR08 / FR09 / FR10 / FR11 - save the quiz settings and (optionally) publish."""
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        return dashboard_redirect("Quiz not found.")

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

    problem = None
    if not title:
        problem = "Quiz title is required."
    elif time_limit is None or time_limit < 1:
        problem = "Time limit must be at least 1 minute."
    elif max_attempts is None or max_attempts < 1:
        problem = "Maximum attempts must be at least 1."
    elif passing_score is None or not 0 <= passing_score <= 100:
        problem = "Passing score must be between 0 and 100."
    elif unanswered_score is None or unanswered_score < 0:
        problem = "The score of an unanswered question must be a number of 0 or more."
    elif open_time and close_time and close_time <= open_time:
        problem = "The closing time must be after the opening time."
    elif release not in RESULT_MODES:
        problem = "Unknown result release option."
    elif release == "after_close" and not close_time:
        problem = "To release results after the deadline, please set a closing time."
    if problem:
        flash(problem, "danger")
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

    repo.commit()
    return back


# ---------------------------------------------------------------- instructor: questions of the quiz
@quiz_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/question/add", methods=["POST"])
@login_required(role="instructor")
def add_question(user, course_id, quiz_id):
    """FR04 + FR08 - write a new question: it is saved in the course bank and added to this quiz."""
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        return dashboard_redirect("Quiz not found.")

    meta, error = read_question_meta(request.form)
    data, error2 = read_question_form(request.form, request.form.get("qtype", "mcq"))
    if error or error2:
        flash(error or error2, "danger")
    else:
        bank = repo.banks.get_or_create(quiz.course, request.form.get("bank_name"))
        question = repo.questions.create(quiz.course, bank, data, meta)
        repo.quizzes.attach_question(quiz, question, data["points"])
        repo.commit()
        flash("Question added to the bank and to this quiz.", "success")
    return manage_url(course_id, quiz_id)


@quiz_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/questions/attach", methods=["POST"])
@login_required(role="instructor")
def attach_questions(user, course_id, quiz_id):
    """FR08 - choose questions from the course bank and give each one its points."""
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        return dashboard_redirect("Quiz not found.")

    added = 0
    for raw_id in request.form.getlist("question_ids"):
        question = repo.questions.get(to_int(raw_id, 0))
        if not question or question.course_id != quiz.course_id:
            continue
        points = to_int(request.form.get(f"points_{question.id}"), question.points)
        if points is None or points < 1:
            flash("Points must be a whole number of 1 or more.", "danger")
            return manage_url(course_id, quiz_id)
        if repo.quizzes.attach_question(quiz, question, points):
            added += 1
    repo.commit()
    flash(f"{added} question(s) added to the quiz." if added else "No question was selected.",
          "success" if added else "warning")
    return manage_url(course_id, quiz_id)


@quiz_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/question/<int:question_id>/remove", methods=["POST"])
@login_required(role="instructor")
def remove_question(user, course_id, quiz_id, question_id):
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        return dashboard_redirect("Quiz not found.")
    link = repo.quizzes.find_link(quiz.id, question_id)
    if not link:
        abort(404)
    repo.quizzes.remove_link(quiz, link)
    if quiz.is_published and not quiz.quiz_questions:
        quiz.is_published = False
        flash("The quiz has no questions now, so it was moved back to draft.", "warning")
    repo.commit()
    flash("Question removed from the quiz (it stays in the bank).", "info")
    return manage_url(course_id, quiz_id)


@quiz_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/question/<int:question_id>/edit", methods=["POST"])
@login_required(role="instructor")
def edit_question(user, course_id, quiz_id, question_id):
    """FR07 - editing keeps the old text as a version, attempts keep the version they started with."""
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        return dashboard_redirect("Quiz not found.")
    link = repo.quizzes.find_link(quiz.id, question_id)
    if not link:
        abort(404)
    question = link.question

    data, error = read_question_form(request.form, question.qtype)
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

    repo.questions.update_with_version(question, {**data, **meta})
    link.points = data["points"]
    repo.commit()
    flash(f"Question updated to v{question.version}; the previous version is kept for earlier attempts.", "success")
    return back


# ---------------------------------------------------------------- FR21 (new in SRS v2.0): clone a quiz
@quiz_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/clone", methods=["POST"])
@login_required(role="instructor")
def clone_quiz(user, course_id, quiz_id):
    """FR21 - copies the settings and the questions of a quiz into a new draft."""
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        return dashboard_redirect("Quiz not found.")

    copy = repo.quizzes.add(Quiz(
        title=f"{quiz.title[:140]} (copy)", instructions=quiz.instructions, course_id=quiz.course_id,
        time_limit_minutes=quiz.time_limit_minutes, is_published=False,
        open_time=quiz.open_time, close_time=quiz.close_time, passcode=quiz.passcode,
        max_attempts=quiz.max_attempts, passing_score=quiz.passing_score, result_release=quiz.result_release,
        unanswered_score=quiz.unanswered_score, shuffle_on=quiz.shuffle_on, show_feedback=quiz.show_feedback))
    repo.quizzes.flush()
    repo.quizzes.refresh(copy)
    for link in quiz.quiz_questions:
        repo.quizzes.attach_question(copy, link.question, link.points)
    repo.commit()
    flash("The quiz was copied. The copy is a draft: check the dates and publish it when you are ready.", "success")
    return manage_url(course_id, copy.id)


# ---------------------------------------------------------------- FR22 (new in SRS v2.0): accommodations
@quiz_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/accommodations", methods=["GET"])
@login_required(role="instructor")
def accommodations_page(user, course_id, quiz_id):
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        return dashboard_redirect("Quiz not found.")
    return render_template("quiz_accommodations.html", user=user, course=quiz.course, quiz=quiz,
                           accommodations=repo.accommodations.for_quiz(quiz.id),
                           enrollments=quiz.course.enrollments)


@quiz_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/accommodations", methods=["POST"])
@login_required(role="instructor")
def save_accommodation(user, course_id, quiz_id):
    """FR22 - extra minutes and/or extra attempts for one enrolled student. Saving again changes the old values."""
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        return dashboard_redirect("Quiz not found.")
    back = redirect(url_for("quiz.accommodations_page", course_id=course_id, quiz_id=quiz_id))

    student_id = to_int(request.form.get("student_id"), 0)
    extra_minutes = to_int(request.form.get("extra_minutes"), 0)
    extra_attempts = to_int(request.form.get("extra_attempts"), 0)
    if not repo.enrollments.find(student_id, quiz.course_id):
        flash("Please choose a student who is enrolled in this course.", "danger")
        return back
    if extra_minutes is None or extra_attempts is None or not 0 <= extra_minutes <= 240 or not 0 <= extra_attempts <= 5:
        flash("Extra time must be 0-240 minutes and extra attempts 0-5.", "danger")
        return back
    if extra_minutes == 0 and extra_attempts == 0:
        flash("Give at least some extra time or one extra attempt.", "warning")
        return back

    item = repo.accommodations.find(quiz.id, student_id)
    if item:
        item.extra_minutes, item.extra_attempts = extra_minutes, extra_attempts
    else:
        repo.accommodations.add(Accommodation(quiz_id=quiz.id, student_id=student_id,
                                              extra_minutes=extra_minutes, extra_attempts=extra_attempts))
    repo.commit()
    flash("Accommodation saved. It is used when the student starts the next attempt.", "success")
    return back


@quiz_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/accommodations/<int:item_id>/delete", methods=["POST"])
@login_required(role="instructor")
def delete_accommodation(user, course_id, quiz_id, item_id):
    quiz = get_owned_quiz(user, course_id, quiz_id)
    item = repo.accommodations.get(item_id)
    if not quiz or not item or item.quiz_id != quiz.id:
        return dashboard_redirect("Accommodation not found.")
    repo.accommodations.delete(item)
    repo.commit()
    flash("Accommodation removed.", "info")
    return redirect(url_for("quiz.accommodations_page", course_id=course_id, quiz_id=quiz_id))
