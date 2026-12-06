import os
import sys

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from flask import Flask, redirect, url_for
from config import Config
from models import db
from utils import fmt_dt, input_dt


def create_app(test_config=None):
    template_dir = os.path.join(CURRENT_DIR, "views", "templates")
    app = Flask(__name__, template_folder=template_dir)
    app.config.from_object(Config)

    if test_config:
        app.config.update(test_config)

    db.init_app(app)

    # models must be imported before create_all() so every table is registered
    import models.user_course
    import models.quiz

    from controllers.auth_controller import auth_bp
    from controllers.course_controller import course_bp
    from controllers.quiz_controller import quiz_bp
    from controllers.attempt_controller import attempt_bp
    from controllers.grading_controller import grading_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(course_bp)
    app.register_blueprint(quiz_bp)
    app.register_blueprint(attempt_bp)
    app.register_blueprint(grading_bp)

    app.jinja_env.filters["dt"] = fmt_dt
    app.jinja_env.filters["input_dt"] = input_dt

    @app.route("/")
    def index():
        return redirect(url_for("auth.login_page"))

    with app.app_context():
        db.create_all()

    return app


if __name__ == "__main__":
    application = create_app()
    application.run(debug=True, port=5000)
