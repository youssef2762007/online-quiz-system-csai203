"""Reading and checking the question forms (FR04, FR05). Used by the bank and the quiz controllers."""
from models import db
from models.quiz import DIFFICULTIES, Question
from utils import to_int


def read_question_meta(form):
    """Topic and difficulty of a bank question (FR05). Returns (data, error)."""
    topic = form.get("topic", "").strip()
    difficulty = form.get("difficulty", "Medium").strip().capitalize()
    if not topic:
        return None, "Topic is required, so the question can be found later in the bank."
    if len(topic) > 60:
        return None, "Topic is too long (60 characters at most)."
    if difficulty not in DIFFICULTIES:
        return None, "Difficulty must be Easy, Medium or Hard."
    return {"topic": topic, "difficulty": difficulty}, None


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


def create_question(course, bank, data, meta):
    question = Question(course_id=course.id, bank_id=bank.id, version=1, **data, **meta)
    db.session.add(question)
    db.session.flush()
    return question
