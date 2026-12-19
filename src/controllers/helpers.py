import repositories as repo


def get_owned_course(user, course_id):
    """The course, only if it belongs to this instructor."""
    return repo.courses.owned_by(user.id, course_id)


def get_owned_quiz(user, course_id, quiz_id):
    """Quiz must belong to the course AND the course must belong to this instructor."""
    course = get_owned_course(user, course_id)
    return repo.quizzes.get_in_course(quiz_id, course_id) if course else None
