from repositories import attempts as attempt_repo
from services.grading_strategies import strategy_for
from utils import now


class GradingService:
    """FR15 / FR16 / FR17: grading rules that are used by several controllers."""

    def refresh_totals(self, attempt):
        """Adds up the points and decides the status (after auto grading and after manual grading)."""
        attempt.score = sum(a.points_awarded for a in attempt.answers)
        attempt.max_score = sum(a.max_points for a in attempt.answers)
        waiting = any(a.content.qtype == "sa" and not a.graded for a in attempt.answers)
        attempt.status = "Pending Grading" if waiting else "Graded"
        attempt_repo.commit()
        return attempt

    def grade_attempt(self, attempt, auto=False):
        for answer in attempt.answers:
            strategy_for(answer.content.qtype).grade(answer, attempt.quiz)
        attempt.submitted_at = now()
        attempt.auto_submitted = auto
        return self.refresh_totals(attempt)

    def submit_expired(self, attempts):
        """FR15 - an attempt whose time is over is submitted with the answers saved on the server.
        There is no background job, so this runs whenever someone looks at the attempts."""
        changed = False
        for attempt in attempts:
            if attempt.in_progress and attempt.remaining_seconds() == 0:
                self.grade_attempt(attempt, auto=True)
                changed = True
        return changed

    def auto_submit_if_expired(self, attempt):
        return self.submit_expired([attempt])


grading_service = GradingService()
