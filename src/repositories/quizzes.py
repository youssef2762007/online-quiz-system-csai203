from models.quiz import Accommodation, Quiz, QuizQuestion
from repositories.base import BaseRepository


class QuizRepository(BaseRepository):
    model = Quiz

    def get_in_course(self, quiz_id, course_id):
        return Quiz.query.filter_by(id=quiz_id, course_id=course_id).first()

    def for_course(self, course_id, published_only=False):
        query = Quiz.query.filter_by(course_id=course_id)
        if published_only:
            query = query.filter_by(is_published=True)
        return query.order_by(Quiz.id.desc()).all()

    def all_in_course_by_id(self, course_id):
        return Quiz.query.filter_by(course_id=course_id).order_by(Quiz.id).all()

    # ---- the questions of a quiz (FR08)
    def find_link(self, quiz_id, question_id):
        return QuizQuestion.query.filter_by(quiz_id=quiz_id, question_id=question_id).first()

    def attach_question(self, quiz, question, points=None):
        """Adds a bank question to the quiz. Returns False when it is already there."""
        if any(link.question_id == question.id for link in quiz.quiz_questions):
            return False
        position = max([link.position for link in quiz.quiz_questions] + [0]) + 1
        self.add(QuizQuestion(quiz_id=quiz.id, question_id=question.id,
                              points=points or question.points, position=position))
        self.flush()
        self.refresh(quiz)
        return True

    def remove_link(self, quiz, link):
        self.delete(link)
        self.flush()
        self.refresh(quiz)


class AccommodationRepository(BaseRepository):
    model = Accommodation

    def find(self, quiz_id, student_id):
        return Accommodation.query.filter_by(quiz_id=quiz_id, student_id=student_id).first()

    def for_quiz(self, quiz_id):
        return Accommodation.query.filter_by(quiz_id=quiz_id).order_by(Accommodation.id).all()
