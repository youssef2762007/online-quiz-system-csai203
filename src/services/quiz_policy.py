from repositories import accommodations, attempts, enrollments
from utils import fmt_dt, now


def allowed_attempts(quiz, student_id):
    """Attempts of the quiz plus the extra attempts the instructor gave this student (FR22)."""
    extra = accommodations.find(quiz.id, student_id)
    return quiz.max_attempts + (extra.extra_attempts if extra else 0)


def extra_minutes_for(quiz, student_id):
    extra = accommodations.find(quiz.id, student_id)
    return extra.extra_minutes if extra else 0


def check_can_start(quiz, student_id, passcode, at=None):
    """Returns None if the student may start, otherwise the error message to show (FR10, FR11, FR12)."""
    at = at or now()
    if not quiz.is_published:
        return "This quiz is not available yet."
    if not enrollments.find(student_id, quiz.course_id):
        return "You must be enrolled in this course to take its quizzes."
    state = quiz.availability(at)
    if state == "not_open":
        return f"This quiz opens on {fmt_dt(quiz.open_time)}."
    if state == "closed":
        return "This quiz is closed."
    if quiz.passcode and (passcode or "").strip() != quiz.passcode:
        return "Incorrect passcode."
    if attempts.count_used(quiz.id, student_id) >= allowed_attempts(quiz, student_id):
        return "You have used all your attempts for this quiz."
    return None
