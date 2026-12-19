from models.quiz import AttemptAnswer, QuizAttempt
from repositories.base import BaseRepository


class AttemptRepository(BaseRepository):
    model = QuizAttempt

    def owned_by(self, student_id, attempt_id):
        attempt = self.get(attempt_id)
        return attempt if attempt and attempt.student_id == student_id else None

    def for_instructor(self, instructor_id, attempt_id):
        attempt = self.get(attempt_id)
        return attempt if attempt and attempt.quiz.course.instructor_id == instructor_id else None

    def unfinished(self, quiz_id, student_id):
        return QuizAttempt.query.filter_by(quiz_id=quiz_id, student_id=student_id, status="In Progress").first()

    def count_used(self, quiz_id, student_id):
        return QuizAttempt.query.filter_by(quiz_id=quiz_id, student_id=student_id).count()

    def for_student_in_quiz(self, quiz_id, student_id):
        return QuizAttempt.query.filter_by(quiz_id=quiz_id, student_id=student_id).order_by(QuizAttempt.attempt_no).all()

    def for_quiz(self, quiz_id):
        return QuizAttempt.query.filter_by(quiz_id=quiz_id).order_by(QuizAttempt.student_id,
                                                                    QuizAttempt.attempt_no).all()

    def finished_for_student(self, student_id):
        """FR25 - all submitted attempts of a student, newest first."""
        return (QuizAttempt.query.filter(QuizAttempt.student_id == student_id, QuizAttempt.status != "In Progress")
                .order_by(QuizAttempt.submitted_at.desc()).all())

    def add_answer(self, **fields):
        return self.add(AttemptAnswer(**fields))
