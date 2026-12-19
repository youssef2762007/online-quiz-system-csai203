from flask import Response, flash, redirect, render_template, request, url_for

import repositories as repo
from controllers.banks import bank_bp
from controllers.forms import read_question_form, read_question_meta
from controllers.helpers import get_owned_course
from controllers.security import login_required
from models.quiz import DIFFICULTIES
from services.adapters import CsvAdapter

IMPORT_COLUMNS = ["type", "question", "option_a", "option_b", "option_c", "option_d", "correct",
                  "expected_answer", "points", "topic", "difficulty", "explanation"]
MAX_IMPORT_ROWS = 200
MAX_IMPORT_BYTES = 1024 * 1024


@bank_bp.route("/bank")
@login_required(role="instructor")
def bank_page(user):
    courses = repo.courses.for_instructor(user.id)
    courses.sort(key=lambda c: c.course_code)
    ids = [c.id for c in courses]
    keyword = request.args.get("q", "").strip()
    topic = request.args.get("topic", "").strip()
    difficulty = request.args.get("difficulty", "").strip()
    course_id = request.args.get("course", type=int)
    if course_id and course_id not in ids:
        course_id = None

    questions = repo.questions.search(ids, keyword, course_id, topic, difficulty)
    return render_template("question_bank.html", user=user, courses=courses, questions=questions,
                           topics=repo.questions.topics(ids), difficulties=DIFFICULTIES,
                           filtered=bool(keyword or topic or difficulty or course_id),
                           f={"q": keyword, "topic": topic, "difficulty": difficulty, "course": course_id})


@bank_bp.route("/bank/questions/add", methods=["POST"])
@login_required(role="instructor")
def add_bank_question(user):
    """FR05 - a question is saved in the bank of its course with a topic and a difficulty."""
    back = redirect(url_for("bank.bank_page"))
    course = get_owned_course(user, request.form.get("course_id", type=int))
    if not course:
        flash("Please choose one of your courses.", "danger")
        return back
    meta, error = read_question_meta(request.form)
    data, error2 = read_question_form(request.form, request.form.get("qtype", "mcq"))
    if error or error2:
        flash(error or error2, "danger")
        return back
    bank = repo.banks.get_or_create(course, request.form.get("bank_name"))
    repo.questions.create(course, bank, data, meta)
    repo.commit()
    flash("Question saved in the bank.", "success")
    return redirect(url_for("bank.bank_page", course=course.id))


@bank_bp.route("/bank/questions/<int:question_id>/edit", methods=["POST"])
@login_required(role="instructor")
def edit_bank_question(user, question_id):
    """FR07 - editing keeps the old text as a version, attempts keep the version they started with."""
    question = repo.questions.get(question_id)
    if not question or not get_owned_course(user, question.course_id):
        flash("Question not found.", "danger")
        return redirect(url_for("bank.bank_page"))
    back = redirect(url_for("bank.bank_page", course=question.course_id))
    meta, error = read_question_meta(request.form)
    data, error2 = read_question_form(request.form, question.qtype)
    if error or error2:
        flash(error or error2, "danger")
        return back
    repo.questions.update_with_version(question, {**data, **meta})
    repo.commit()
    flash(f"Question updated to v{question.version}; the previous version is kept for earlier attempts.", "success")
    return back


@bank_bp.route("/bank/questions/<int:question_id>/delete", methods=["POST"])
@login_required(role="instructor")
def delete_bank_question(user, question_id):
    question = repo.questions.get(question_id)
    if not question or not get_owned_course(user, question.course_id):
        flash("Question not found.", "danger")
        return redirect(url_for("bank.bank_page"))
    back = redirect(url_for("bank.bank_page", course=question.course_id))
    if question.quiz_links:
        flash("This question is used in a quiz, so it cannot be deleted. Remove it from the quiz first.", "warning")
        return back
    repo.questions.delete(question)
    repo.commit()
    flash("Question deleted.", "info")
    return back


# ------------------------------------------------------------------ FR24 (new in SRS v2.0)
@bank_bp.route("/bank/import/template.csv")
@login_required(role="instructor")
def import_template(user):
    example = [["mcq", "Which layer talks to the database?", "View", "Model", "Controller", "", "B", "", "2", "MVC", "Easy", "The model owns the data"],
               ["tf", "Flask is a Python framework.", "", "", "", "", "True", "", "1", "Flask", "Easy", ""],
               ["sa", "Explain MVC in one sentence.", "", "", "", "", "", "Splits the app in three parts", "3", "MVC", "Medium", ""]]
    return Response(CsvAdapter.dump(IMPORT_COLUMNS, example), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=question_import_template.csv"})


def row_to_form(row):
    """Turns one CSV row into the same dictionary the web form would send, so the same checks are used."""
    qtype = row.get("type", "").lower()
    return {"qtype": qtype, "question_text": row.get("question", ""), "points": row.get("points") or "1",
            "option_a": row.get("option_a", ""), "option_b": row.get("option_b", ""),
            "option_c": row.get("option_c", ""), "option_d": row.get("option_d", ""),
            "correct_option": row.get("correct", ""), "tf_correct": row.get("correct", "").capitalize(),
            "expected_answer": row.get("expected_answer", ""), "explanation": row.get("explanation", ""),
            "topic": row.get("topic", ""), "difficulty": row.get("difficulty") or "Medium"}


@bank_bp.route("/bank/import", methods=["POST"])
@login_required(role="instructor")
def import_questions(user):
    """FR24 - an instructor loads many questions from a CSV file. Valid rows are saved, wrong rows are listed."""
    back = redirect(url_for("bank.bank_page"))
    course = get_owned_course(user, request.form.get("course_id", type=int))
    if not course:
        flash("Please choose one of your courses.", "danger")
        return back
    upload = request.files.get("csv_file")
    if not upload or not upload.filename:
        flash("Please choose a CSV file.", "danger")
        return back
    raw = upload.read(MAX_IMPORT_BYTES + 1)
    if len(raw) > MAX_IMPORT_BYTES:
        flash("The file is too big (1 MB at most).", "danger")
        return back
    try:
        rows, columns = CsvAdapter.load(raw.decode("utf-8-sig"))
    except UnicodeDecodeError:
        flash("The file must be saved as UTF-8 text (CSV).", "danger")
        return back
    missing = [name for name in ("type", "question", "topic") if name not in columns]
    if missing:
        flash("The CSV file needs these columns: " + ", ".join(missing) + ". Download the template to see the format.", "danger")
        return back
    if not rows:
        flash("The file has no questions.", "warning")
        return back
    if len(rows) > MAX_IMPORT_ROWS:
        flash(f"Too many rows ({MAX_IMPORT_ROWS} at most in one file).", "danger")
        return back

    bank = repo.banks.get_or_create(course, request.form.get("bank_name"))
    imported, problems = 0, []
    for line, row in enumerate(rows, start=2):          # line 1 is the header
        form = row_to_form(row)
        meta, error = read_question_meta(form)
        data, error2 = read_question_form(form, form["qtype"])
        if error or error2:
            problems.append(f"line {line}: {error or error2}")
            continue
        repo.questions.create(course, bank, data, meta)
        imported += 1
    repo.commit()

    if imported:
        flash(f"{imported} question(s) imported into the bank.", "success")
    if problems:
        shown = "; ".join(problems[:5]) + (f"; and {len(problems) - 5} more" if len(problems) > 5 else "")
        flash(f"{len(problems)} row(s) were skipped - {shown}", "warning")
    return redirect(url_for("bank.bank_page", course=course.id))
