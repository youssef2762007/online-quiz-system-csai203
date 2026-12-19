"""One shared instance of every repository (they keep no state, the database session is the state)."""
from repositories.attempts import AttemptRepository
from repositories.courses import CourseRepository, EnrollmentRepository
from repositories.questions import QuestionBankRepository, QuestionRepository
from repositories.quizzes import AccommodationRepository, QuizRepository
from repositories.users import RevokedTokenRepository, UserRepository

users = UserRepository()
revoked_tokens = RevokedTokenRepository()
courses = CourseRepository()
enrollments = EnrollmentRepository()
banks = QuestionBankRepository()
questions = QuestionRepository()
quizzes = QuizRepository()
accommodations = AccommodationRepository()
attempts = AttemptRepository()


def commit():
    """Saves the work of the current request (one transaction per request)."""
    users.commit()


def rollback():
    users.rollback()
