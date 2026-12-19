from models.user_course import Course, Enrollment
from repositories.base import BaseRepository


class CourseRepository(BaseRepository):
    model = Course

    def by_code(self, code):
        return Course.query.filter_by(course_code=code).first()

    def owned_by(self, instructor_id, course_id):
        """The course, only if it belongs to this instructor (used for every instructor page)."""
        course = self.get(course_id)
        return course if course and course.instructor_id == instructor_id else None

    def for_instructor(self, instructor_id):
        return Course.query.filter_by(instructor_id=instructor_id).order_by(Course.created_at.desc()).all()

    def all_except(self, course_ids):
        query = Course.query
        if course_ids:
            query = query.filter(~Course.id.in_(course_ids))
        return query.all()


class EnrollmentRepository(BaseRepository):
    model = Enrollment

    def find(self, student_id, course_id):
        return Enrollment.query.filter_by(student_id=student_id, course_id=course_id).first()

    def for_student(self, student_id):
        return Enrollment.query.filter_by(student_id=student_id).all()
