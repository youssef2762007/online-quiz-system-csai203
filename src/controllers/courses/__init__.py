from flask import Blueprint

course_bp = Blueprint("course", __name__)

from controllers.courses import routes  # noqa: E402,F401
