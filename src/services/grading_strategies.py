"""Strategy pattern: every question type has its own grading rule. GradingService picks the right strategy
for each answer, so a new question type only needs a new strategy class (nothing else changes)."""
from abc import ABC, abstractmethod


class GradingStrategy(ABC):
    @abstractmethod
    def grade(self, answer, quiz):
        """Sets is_correct, points_awarded and graded on the answer."""


class ObjectiveStrategy(GradingStrategy):
    """MCQ and True/False: compare with the answer key of the version the student saw (FR16)."""

    def grade(self, answer, quiz):
        content = answer.content
        if answer.selected_option is None:
            answer.is_correct = False
            answer.points_awarded = min(quiz.unanswered_score, answer.max_points)   # FR11
        else:
            answer.is_correct = answer.selected_option == content.correct_option
            answer.points_awarded = answer.max_points if answer.is_correct else 0
        answer.graded = True


class ManualReviewStrategy(GradingStrategy):
    """Short answer: the instructor gives the points later (FR17). An empty answer has nothing to review."""

    def grade(self, answer, quiz):
        answer.is_correct = None
        answer.points_awarded = 0
        answer.graded = not (answer.text_response or "").strip()


STRATEGIES = {"mcq": ObjectiveStrategy(), "tf": ObjectiveStrategy(), "sa": ManualReviewStrategy()}


def strategy_for(qtype):
    return STRATEGIES[qtype]
