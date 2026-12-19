"""Controllers (the C of MVC). One sub-package per domain, each with its own Blueprint:
auth, courses, banks, quizzes, attempts, grading (Blueprint modularization)."""


def register_blueprints(app):
    from controllers.auth import auth_bp
    from controllers.courses import course_bp
    from controllers.banks import bank_bp
    from controllers.quizzes import quiz_bp
    from controllers.attempts import attempt_bp
    from controllers.grading import grading_bp

    for blueprint in (auth_bp, course_bp, bank_bp, quiz_bp, attempt_bp, grading_bp):
        app.register_blueprint(blueprint)
