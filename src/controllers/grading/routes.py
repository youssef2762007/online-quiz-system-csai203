from flask import Response, flash, redirect, render_template, request, url_for

import repositories as repo
from controllers.grading import grading_bp
from controllers.helpers import get_owned_course, get_owned_quiz
from controllers.security import login_required
from services.adapters import CsvAdapter
from services.grading_service import grading_service
from utils import csv_safe, fmt_dt, to_float

CSV_HEADER = ["Student", "Email", "Quiz", "Attempt", "Status", "Score", "Max score", "Percent", "Result", "Submitted at"]


def quiz_not_found():
    flash("Quiz not found.", "danger")
    return redirect(url_for("course.dashboard"))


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
    attempt = repo.attempts.get(attempt_id)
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
    rows = build_rows(attempt, show_key=is_course_instructor or quiz.show_feedback) if visible else []
    return render_template("quiz_result.html", user=user, attempt=attempt, quiz=quiz,
                           visible=visible, rows=rows, is_instructor=is_course_instructor)


@grading_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/gradebook")
@login_required(role="instructor")
def gradebook(user, course_id, quiz_id):
    """FR19 - instructor sees every attempt for a quiz of their own course."""
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        return quiz_not_found()
    if grading_service.submit_expired(quiz.attempts):
        repo.attempts.expire_all()
    attempts = repo.attempts.for_quiz(quiz.id)
    pending = sum(1 for a in attempts if a.status == "Pending Grading")
    return render_template("quiz_gradebook.html", user=user, course=quiz.course, quiz=quiz,
                           attempts=attempts, pending=pending)


# ---------------------------------------------------------------- manual grading (FR17)
@grading_bp.route("/attempt/<int:attempt_id>/grade", methods=["GET"])
@login_required(role="instructor")
def grade_page(user, attempt_id):
    attempt = repo.attempts.for_instructor(user.id, attempt_id)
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
    attempt = repo.attempts.for_instructor(user.id, attempt_id)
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
    grading_service.refresh_totals(attempt)
    flash("Grades saved." if attempt.status == "Graded" else "Saved. Some short answers are still waiting for a grade.",
          "success")
    return back


# ---------------------------------------------------------------- statistics and CSV (FR20)
@grading_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/stats")
@login_required(role="instructor")
def quiz_stats(user, course_id, quiz_id):
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        return quiz_not_found()
    if grading_service.submit_expired(quiz.attempts):
        repo.attempts.expire_all()
    return render_template("quiz_stats.html", user=user, course=quiz.course, quiz=quiz, stats=quiz.statistics())


def attempt_row(attempt):
    done = attempt.status != "In Progress"
    return [csv_safe(attempt.student.full_name), csv_safe(attempt.student.email), csv_safe(attempt.quiz.title),
            attempt.attempt_no, attempt.status,
            attempt.score if attempt.score is not None else "",
            attempt.max_score if attempt.max_score is not None else "",
            attempt.percent if done else "", attempt.result_label if done else "In Progress",
            fmt_dt(attempt.submitted_at)]


def csv_response(filename, quizzes):
    rows = []
    for quiz in quizzes:
        grading_service.submit_expired(quiz.attempts)
        rows += [attempt_row(a) for a in sorted(quiz.attempts, key=lambda a: (a.student_id, a.attempt_no))]
    return Response(CsvAdapter.dump(CSV_HEADER, rows), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={filename}"})


@grading_bp.route("/course/<int:course_id>/quiz/<int:quiz_id>/export.csv")
@login_required(role="instructor")
def export_quiz(user, course_id, quiz_id):
    quiz = get_owned_quiz(user, course_id, quiz_id)
    if not quiz:
        return quiz_not_found()
    return csv_response(f"quiz_{quiz.id}_grades.csv", [quiz])


@grading_bp.route("/course/<int:course_id>/export.csv")
@login_required(role="instructor")
def export_course(user, course_id):
    course = get_owned_course(user, course_id)
    if not course:
        flash("Course not found.", "danger")
        return redirect(url_for("course.dashboard"))
    return csv_response(f"course_{course.course_code}_grades.csv", repo.quizzes.all_in_course_by_id(course.id))


# ---------------------------------------------------------------- FR25 (new in SRS v2.0): my results
@grading_bp.route("/my-results")
@login_required(role="student")
def my_results(user):
    """FR25 - a student sees all own submitted attempts of all courses in one list with a summary.
    Attempts whose result is not released yet are listed without the score."""
    items = []
    for attempt in repo.attempts.finished_for_student(user.id):
        released = attempt.quiz.results_visible()
        items.append({"attempt": attempt, "released": released})
    graded = [i["attempt"] for i in items if i["released"] and i["attempt"].status == "Graded"]
    summary = None
    if graded:
        summary = {"count": len(graded), "average": round(sum(a.percent for a in graded) / len(graded), 1),
                   "passed": sum(1 for a in graded if a.passed)}
    return render_template("my_results.html", user=user, items=items, summary=summary)
