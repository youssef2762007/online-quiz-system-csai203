"""Small helpers shared by the controllers."""
from models import db
from models.quiz import Quiz
from models.user_course import Course


def get_owned_course(user, course_id):
    """The course, only if it belongs to this instructor."""
    course = db.session.get(Course, course_id)
    if not course or course.instructor_id != user.id:
        return None
    return course


def get_owned_quiz(user, course_id, quiz_id):
    """Quiz must belong to the course AND the course must belong to this instructor."""
    course = get_owned_course(user, course_id)
    if not course:
        return None
    return Quiz.query.filter_by(id=quiz_id, course_id=course_id).first()
