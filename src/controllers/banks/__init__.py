from flask import Blueprint

bank_bp = Blueprint("bank", __name__)

from controllers.banks import routes  # noqa: E402,F401
