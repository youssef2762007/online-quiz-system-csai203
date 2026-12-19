from sqlalchemy import or_

from models.quiz import DIFFICULTIES, Question, QuestionBank
from repositories.base import BaseRepository


class QuestionBankRepository(BaseRepository):
    model = QuestionBank

    def get_or_create(self, course, name):
        name = (name or "").strip() or "Main bank"
        bank = QuestionBank.query.filter_by(course_id=course.id, name=name).first()
        if not bank:
            bank = self.add(QuestionBank(course_id=course.id, name=name))
            self.flush()
        return bank


class QuestionRepository(BaseRepository):
    model = Question

    def create(self, course, bank, data, meta):
        question = self.add(Question(course_id=course.id, bank_id=bank.id, version=1, **data, **meta))
        self.flush()
        return question

    def search(self, course_ids, keyword="", course_id=None, topic="", difficulty=""):
        """FR06 - keyword + course + topic + difficulty filters, all of them can be used together."""
        query = Question.query.filter(Question.course_id.in_(course_ids)) if course_ids else Question.query.filter(False)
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

    def topics(self, course_ids):
        rows = Question.query.filter(Question.course_id.in_(course_ids or [0])).all()
        return sorted({q.topic for q in rows})

    def update_with_version(self, question, changes):
        """FR07 - the old content is saved as a version before the question changes."""
        self.add(question.snapshot())
        for key, value in changes.items():
            setattr(question, key, value)
        question.version += 1
