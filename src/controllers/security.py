"""Login check used by all controllers: reads the JWT cookie and renews it (FR02)."""
from functools import wraps

from flask import current_app, flash, g, jsonify, redirect, request, url_for

import repositories as repo
from services.adapters import PasswordHasher, TokenError, TokenExpired, TokenService


def token_service():
    return TokenService(current_app.config["SECRET_KEY"], current_app.config.get("JWT_EXPIRATION_MINUTES", 30))


def password_hasher():
    return PasswordHasher(current_app.config["BCRYPT_ROUNDS"])


def get_current_user():
    """Reads the JWT from the cookie (or Bearer header). A valid token is renewed
    after the request, so the 30 minutes count from the last activity."""
    token = request.cookies.get("access_token")
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header.split(" ", 1)[1]
    if not token:
        return None
    try:
        data = token_service().read(token)
    except TokenExpired:
        g.session_expired = True
        return None
    except TokenError:
        return None
    if repo.revoked_tokens.is_revoked(data.get("jti", "")):
        return None          # the user already logged out with this token
    user = repo.users.get(data["user_id"])
    if user:
        g.renewed_token = token_service().issue(user, data.get("jti"))
    return user


def login_required(role=None):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            user = get_current_user()
            if not user:
                if request.is_json:
                    # autosave calls come from JavaScript, so they get a JSON answer and not a redirect
                    return jsonify(status="unauthorized", message="Please log in again."), 401
                if g.get("session_expired"):
                    flash("Your session expired after 30 minutes of inactivity. Please log in again.", "warning")
                else:
                    flash("Please log in to continue.", "warning")
                return redirect(url_for("auth.login_page"))
            if role and user.role != role:
                flash("Access denied for your role.", "danger")
                return redirect(url_for("course.dashboard"))
            return f(user, *args, **kwargs)
        return wrapper
    return decorator
