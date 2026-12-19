from datetime import timedelta
from models import db
from utils import now, fmt_dt

DIFFICULTIES = ("Easy", "Medium", "Hard")


class QuestionContent:
    """Columns that both Question (current text) and QuestionVersion (old copy) have."""
    question_text = db.Column(db.Text, nullable=False)
    qtype = db.Column(db.String(10), nullable=False, default="mcq")   # mcq / tf / sa
    option_a = db.Column(db.String(255), nullable=True)
    option_b = db.Column(db.String(255), nullable=True)
    option_c = db.Column(db.String(255), nullable=True)
    option_d = db.Column(db.String(255), nullable=True)
    correct_option = db.Column(db.String(1), nullable=True)           # A-D, empty for short answer
    points = db.Column(db.Integer, nullable=False, default=1)         # default points when used in a quiz
    explanation = db.Column(db.Text, nullable=True)
    expected_answer = db.Column(db.Text, nullable=True)               # grading guidance for short answer

    def option_list(self):
        pairs = [("A", self.option_a), ("B", self.option_b), ("C", self.option_c), ("D", self.option_d)]
        return [(letter, text) for letter, text in pairs if text]

    def option_text(self, letter):
        return dict(self.option_list()).get(letter)

    @property
    def type_label(self):
        return {"mcq": "Multiple choice", "tf": "True / False", "sa": "Short answer"}.get(self.qtype, self.qtype)


class QuestionBank(db.Model):
    """FR05 - a reusable group of questions that belongs to one course."""
    __tablename__ = "question_banks"
    id = db.Column(db.Integer, primary_key=True)
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id"), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    created_at = db.Column(db.DateTime, default=now)

    questions = db.relationship("Question", backref="bank", lazy=True, cascade="all, delete-orphan",
                                order_by="Question.id")

    __table_args__ = (db.UniqueConstraint("course_id", "name", name="uq_bank_course_name"),)


class Question(QuestionContent, db.Model):
    __tablename__ = "questions"
    id = db.Column(db.Integer, primary_key=True)
    bank_id = db.Column(db.Integer, db.ForeignKey("question_banks.id"), nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id"), nullable=False)
    topic = db.Column(db.String(60), nullable=False, default="General")
    difficulty = db.Column(db.String(10), nullable=False, default="Medium")
    version = db.Column(db.Integer, default=1, nullable=False)
    created_at = db.Column(db.DateTime, default=now)

    versions = db.relationship("QuestionVersion", backref="question", lazy=True, cascade="all, delete-orphan")
    quiz_links = db.relationship("QuizQuestion", backref="question", lazy=True)

    def content_at(self, version_number):
        """The question exactly as it was in the given version (FR07)."""
        if version_number == self.version:
            return self
        old = QuestionVersion.query.filter_by(question_id=self.id, version_number=version_number).first()
        return old or self

    def save_snapshot(self):
        """Copy the current content into question_versions before an edit."""
        db.session.add(QuestionVersion(
            question_id=self.id, version_number=self.version,
            question_text=self.question_text, qtype=self.qtype,
            option_a=self.option_a, option_b=self.option_b,
            option_c=self.option_c, option_d=self.option_d,
            correct_option=self.correct_option, points=self.points,
            explanation=self.explanation, expected_answer=self.expected_answer,
        ))


class QuestionVersion(QuestionContent, db.Model):
    __tablename__ = "question_versions"
    id = db.Column(db.Integer, primary_key=True)
    question_id = db.Column(db.Integer, db.ForeignKey("questions.id"), nullable=False)
    version_number = db.Column(db.Integer, nullable=False)
    saved_at = db.Column(db.DateTime, default=now)


class QuizQuestion(db.Model):
    """FR08 - a bank question chosen for a quiz, with the points it has in this quiz."""
    __tablename__ = "quiz_questions"
    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey("quizzes.id"), nullable=False)
    question_id = db.Column(db.Integer, db.ForeignKey("questions.id"), nullable=False)
    points = db.Column(db.Integer, nullable=False, default=1)
    position = db.Column(db.Integer, nullable=False, default=1)

    __table_args__ = (db.UniqueConstraint("quiz_id", "question_id", name="uq_quiz_question"),)


class Quiz(db.Model):
    __tablename__ = "quizzes"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(150), nullable=False)
    instructions = db.Column(db.Text, default="")
    time_limit_minutes = db.Column(db.Integer, default=15, nullable=False)
    is_published = db.Column(db.Boolean, default=False, nullable=False)
    course_id = db.Column(db.Integer, db.ForeignKey("courses.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=now)

    # FR10 - schedule + passcode
    open_time = db.Column(db.DateTime, nullable=True)
    close_time = db.Column(db.DateTime, nullable=True)
    passcode = db.Column(db.String(50), nullable=True)

    # FR11 - attempt and result settings
    max_attempts = db.Column(db.Integer, default=1, nullable=False)
    passing_score = db.Column(db.Float, default=50.0, nullable=False)       # percentage
    result_release = db.Column(db.String(20), default="immediate", nullable=False)  # immediate / after_close
    unanswered_score = db.Column(db.Float, default=0.0, nullable=False)     # points for an unanswered MCQ / TF

    # FR09 - shuffle, FR18 - show the answer key and explanations after release
    shuffle_on = db.Column(db.Boolean, default=False, nullable=False)
    show_feedback = db.Column(db.Boolean, default=True, nullable=False)

    quiz_questions = db.relationship("QuizQuestion", backref="quiz", lazy=True, cascade="all, delete-orphan",
                                     order_by="QuizQuestion.position, QuizQuestion.id")
    attempts = db.relationship("QuizAttempt", backref="quiz", lazy=True, cascade="all, delete-orphan")

    # ---- business rules (kept in the model, controllers only call them) ----
    @property
    def questions(self):
        return [link.question for link in self.quiz_questions]

    def total_points(self):
        return sum(link.points for link in self.quiz_questions)

    def availability(self, at=None):
        at = at or now()
        if self.open_time and at < self.open_time:
            return "not_open"
        if self.close_time and at > self.close_time:
            return "closed"
        return "open"

    def results_visible(self, at=None):
        at = at or now()
        if self.result_release == "after_close":
            return self.close_time is not None and at > self.close_time
        return True

    def attempts_used(self, student_id):
        return QuizAttempt.query.filter_by(quiz_id=self.id, student_id=student_id).count()

    def check_can_start(self, student_id, passcode, at=None):
        """Returns None if the student may start, otherwise the error message to show."""
        from models.user_course import Enrollment
        at = at or now()
        if not self.is_published:
            return "This quiz is not available yet."
        if not Enrollment.query.filter_by(student_id=student_id, course_id=self.course_id).first():
            return "You must be enrolled in this course to take its quizzes."
        state = self.availability(at)
        if state == "not_open":
            return f"This quiz opens on {fmt_dt(self.open_time)}."
        if state == "closed":
            return "This quiz is closed."
        if self.passcode and (passcode or "").strip() != self.passcode:
            return "Incorrect passcode."
        if self.attempts_used(student_id) >= self.max_attempts:
            return "You have used all your attempts for this quiz."
        return None

    def statistics(self):
        """FR20 - average and score distribution of the graded attempts.
        Returns None when there is nothing graded yet."""
        graded = [a for a in self.attempts if a.status == "Graded"]
        if not graded:
            return None
        percents = [a.percent for a in graded]
        buckets = [("0-20", 0), ("20-40", 0), ("40-60", 0), ("60-80", 0), ("80-100", 0)]
        counts = [0] * 5
        for p in percents:
            counts[min(int(p // 20), 4)] += 1
        passed = sum(1 for a in graded if a.passed)
        return {
            "count": len(graded),
            "average": round(sum(percents) / len(percents), 1),
            "highest": max(percents),
            "lowest": min(percents),
            "pass_rate": round(passed / len(graded) * 100, 1),
            "distribution": [(label, counts[i]) for i, (label, _) in enumerate(buckets)],
        }


class QuizAttempt(db.Model):
    __tablename__ = "quiz_attempts"
    id = db.Column(db.Integer, primary_key=True)
    quiz_id = db.Column(db.Integer, db.ForeignKey("quizzes.id"), nullable=False)
    student_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    attempt_no = db.Column(db.Integer, default=1, nullable=False)
    status = db.Column(db.String(30), default="In Progress", nullable=False)  # In Progress / Pending Grading / Graded
    score = db.Column(db.Float, nullable=True)
    max_score = db.Column(db.Float, nullable=True)
    started_at = db.Column(db.DateTime, default=now, nullable=False)
    submitted_at = db.Column(db.DateTime, nullable=True)
    auto_submitted = db.Column(db.Boolean, default=False, nullable=False)

    student = db.relationship("User")
    answers = db.relationship("AttemptAnswer", backref="attempt", lazy=True,
                              cascade="all, delete-orphan", order_by="AttemptAnswer.position, AttemptAnswer.id")

    @property
    def in_progress(self):
        return self.status == "In Progress"

    def deadline(self):
        return self.started_at + timedelta(minutes=self.quiz.time_limit_minutes)

    def remaining_seconds(self, at=None):
        at = at or now()
        return max(0, int((self.deadline() - at).total_seconds()))

    @property
    def percent(self):
        if not self.max_score:
            return 0.0
        return round((self.score or 0) / self.max_score * 100, 1)

    @property
    def passed(self):
        return self.percent >= self.quiz.passing_score

    @property
    def result_label(self):
        if self.status != "Graded":
            return self.status
        return "Passed" if self.passed else "Failed"


class AttemptAnswer(db.Model):
    __tablename__ = "attempt_answers"
    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(db.Integer, db.ForeignKey("quiz_attempts.id"), nullable=False)
    question_id = db.Column(db.Integer, db.ForeignKey("questions.id"), nullable=False)
    question_version = db.Column(db.Integer, nullable=False)     # version the student actually saw
    max_points = db.Column(db.Float, default=1, nullable=False)  # points of the question in this quiz (pinned at start)
    position = db.Column(db.Integer, default=0, nullable=False)  # FR09 - order of the question in this attempt
    option_order = db.Column(db.String(4), nullable=True)        # FR09 - e.g. "CABD" = order the options are shown
    selected_option = db.Column(db.String(1), nullable=True)
    text_response = db.Column(db.Text, nullable=True)
    flagged = db.Column(db.Boolean, default=False, nullable=False)   # FR14
    last_saved = db.Column(db.DateTime, nullable=True)               # FR13
    is_correct = db.Column(db.Boolean, nullable=True)
    points_awarded = db.Column(db.Float, default=0, nullable=False)
    graded = db.Column(db.Boolean, default=False, nullable=False)    # FR17 - short answer already graded
    feedback = db.Column(db.Text, nullable=True)                     # FR18 - instructor comment

    question = db.relationship("Question")

    @property
    def content(self):
        return self.question.content_at(self.question_version)

    @property
    def answered(self):
        if self.content.qtype == "sa":
            return bool((self.text_response or "").strip())
        return self.selected_option is not None

    def display_options(self):
        """Options in the order this student must see them (FR09). The value of each
        option is still its original letter, so grading does not depend on the order."""
        options = self.content.option_list()
        if not self.option_order:
            return options
        by_letter = dict(options)
        return [(letter, by_letter[letter]) for letter in self.option_order if letter in by_letter]
