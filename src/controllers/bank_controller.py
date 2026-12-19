from flask import Blueprint, flash, redirect, render_template, request, url_for
from sqlalchemy import or_

from models import db
from models.quiz import DIFFICULTIES, Question, QuestionBank
from models.user_course import Course
from controllers.auth_controller import login_required
from controllers.common import get_owned_course
from controllers.question_form import create_question, read_question_form, read_question_meta

bank_bp = Blueprint("bank", __name__)


def get_or_create_bank(course, name):
    name = (name or "").strip() or "Main bank"
    bank = QuestionBank.query.filter_by(course_id=course.id, name=name).first()
    if not bank:
        bank = QuestionBank(course_id=course.id, name=name)
        db.session.add(bank)
        db.session.flush()
    return bank


def search_questions(courses, keyword="", course_id=None, topic="", difficulty=""):
    """FR06 - keyword + course + topic + difficulty filters, all of them can be used together."""
    ids = [c.id for c in courses]
    query = Question.query.filter(Question.course_id.in_(ids)) if ids else Question.query.filter(False)
    if course_id:
        query = query.filter(Question.course_id == course_id)
    if topic:
        query = query.filter(Question.topic == topic)
    if difficulty in DIFFICULTIES:
        query = query.filter(Question.difficulty == difficulty)
    if keyword:
        like = f"%{keyword}%"
        query = query.filter(or_(Question.question_text.ilike(like), Question.topic.ilike(like),
                                 Question.explanation.ilike(like)))
    return query.order_by(Question.course_id, Question.id.desc()).all()


@bank_bp.route("/bank")
@login_required(role="instructor")
def bank_page(user):
    courses = Course.query.filter_by(instructor_id=user.id).order_by(Course.course_code).all()
    keyword = request.args.get("q", "").strip()
    topic = request.args.get("topic", "").strip()
    difficulty = request.args.get("difficulty", "").strip()
    course_id = request.args.get("course", type=int)
    if course_id and course_id not in [c.id for c in courses]:
        course_id = None

    questions = search_questions(courses, keyword, course_id, topic, difficulty)
    all_topics = sorted({q.topic for q in Question.query.filter(
        Question.course_id.in_([c.id for c in courses] or [0])).all()})
    filtered = bool(keyword or topic or difficulty or course_id)
    return render_template("question_bank.html", user=user, courses=courses, questions=questions,
                           topics=all_topics, difficulties=DIFFICULTIES, filtered=filtered,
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
    bank = get_or_create_bank(course, request.form.get("bank_name"))
    create_question(course, bank, data, meta)
    db.session.commit()
    flash("Question saved in the bank.", "success")
    return redirect(url_for("bank.bank_page", course=course.id))


@bank_bp.route("/bank/questions/<int:question_id>/edit", methods=["POST"])
@login_required(role="instructor")
def edit_bank_question(user, question_id):
    """FR07 - editing keeps the old text as a version, attempts keep the version they started with."""
    question = db.session.get(Question, question_id)
    if not question or not get_owned_course(user, question.course_id):
        flash("Question not found.", "danger")
        return redirect(url_for("bank.bank_page"))
    back = redirect(url_for("bank.bank_page", course=question.course_id))
    meta, error = read_question_meta(request.form)
    data, error2 = read_question_form(request.form, question.qtype)
    if error or error2:
        flash(error or error2, "danger")
        return back
    question.save_snapshot()
    for key, value in {**data, **meta}.items():
        setattr(question, key, value)
    question.version += 1
    db.session.commit()
    flash(f"Question updated to v{question.version}; the previous version is kept for earlier attempts.", "success")
    return back


@bank_bp.route("/bank/questions/<int:question_id>/delete", methods=["POST"])
@login_required(role="instructor")
def delete_bank_question(user, question_id):
    question = db.session.get(Question, question_id)
    if not question or not get_owned_course(user, question.course_id):
        flash("Question not found.", "danger")
        return redirect(url_for("bank.bank_page"))
    back = redirect(url_for("bank.bank_page", course=question.course_id))
    if question.quiz_links:
        flash("This question is used in a quiz, so it cannot be deleted. Remove it from the quiz first.", "warning")
        return back
    db.session.delete(question)
    db.session.commit()
    flash("Question deleted.", "info")
    return back
