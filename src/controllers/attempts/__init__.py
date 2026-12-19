from flask import Blueprint

attempt_bp = Blueprint("attempt", __name__)

from controllers.attempts import routes  # noqa: E402,F401
