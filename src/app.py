import os
import sys

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from flask import Flask, redirect, render_template, url_for
from config import CONFIG_MAP
from extensions import db
from utils import fmt_dt, input_dt


def create_app(config_name=None, overrides=None):
    """Application Factory: builds a new app for the given environment ("development", "testing" or "production").
    Nothing is created at import time, so every test can have its own app and its own database."""
    config_name = config_name or os.environ.get("APP_CONFIG", "development")
    if config_name not in CONFIG_MAP:
        raise ValueError(f"Unknown configuration '{config_name}'. Use one of: {', '.join(CONFIG_MAP)}")

    template_dir = os.path.join(CURRENT_DIR, "views", "templates")
    static_dir = os.path.join(CURRENT_DIR, "views", "static")
    app = Flask(__name__, template_folder=template_dir, static_folder=static_dir)
    app.config.from_object(CONFIG_MAP[config_name])
    if overrides:
        app.config.update(overrides)

    db.init_app(app)

    # models must be imported before create_all() so every table is registered
    import models.user_course  # noqa: F401
    import models.quiz  # noqa: F401

    import repositories
    from controllers import register_blueprints
    register_blueprints(app)

    app.jinja_env.filters["dt"] = fmt_dt
    app.jinja_env.filters["input_dt"] = input_dt

    @app.after_request
    def security_headers(response):
        # simple protections (NFR02): no sniffing, no framing, no referrer leaks
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        return response

    @app.errorhandler(404)
    def not_found(error):
        return render_template("error.html", code=404, message="We could not find that page."), 404

    @app.errorhandler(405)
    def not_allowed(error):
        return render_template("error.html", code=405, message="This action is not allowed here."), 405

    @app.errorhandler(500)
    def server_error(error):
        repositories.rollback()        # never leave a half finished transaction behind (NFR04)
        return render_template("error.html", code=500,
                               message="Something went wrong on our side. Your saved answers are safe."), 500

    @app.route("/")
    def index():
        return redirect(url_for("auth.login_page"))

    with app.app_context():
        db.create_all()

    return app


if __name__ == "__main__":
    application = create_app("development")
    application.run(debug=True, port=5000)
