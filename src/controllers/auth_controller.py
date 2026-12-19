import re
import uuid
from datetime import datetime, timedelta, timezone
from functools import wraps

import bcrypt
import jwt
from flask import (Blueprint, current_app, flash, g, jsonify, make_response, redirect,
                   render_template, request, url_for)

from models import db
from models.user_course import RevokedToken, User

auth_bp = Blueprint("auth", __name__)

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+\.)+[A-Za-z]{2,}$")


def generate_token(user, jti=None):
    minutes = current_app.config.get("JWT_EXPIRATION_MINUTES", 30)
    payload = {
        "user_id": user.id,
        "role": user.role,
        "jti": jti or uuid.uuid4().hex,   # same id for the whole session, so logout revokes all renewals
        "iat": datetime.now(timezone.utc),
        "exp": datetime.now(timezone.utc) + timedelta(minutes=minutes),
    }
    return jwt.encode(payload, current_app.config["SECRET_KEY"], algorithm="HS256")


def get_current_user():
    """Reads the JWT from the cookie (or Bearer header). A valid token is renewed
    after the request, so the 30 minutes count from the last activity (FR02)."""
    token = request.cookies.get("access_token")
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header.split(" ", 1)[1]
    if not token:
        return None
    try:
        data = jwt.decode(token, current_app.config["SECRET_KEY"], algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        g.session_expired = True
        return None
    except jwt.InvalidTokenError:
        return None
    if RevokedToken.query.filter_by(jti=data.get("jti", "")).first():
        return None          # the user already logged out with this token
    user = db.session.get(User, data["user_id"])
    if user:
        g.renewed_token = generate_token(user, data.get("jti"))
    return user


@auth_bp.after_app_request
def renew_session_cookie(response):
    token = g.get("renewed_token")
    if token and request.cookies.get("access_token"):
        response.set_cookie("access_token", token, httponly=True, samesite="Lax")
    return response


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


def validate_registration(full_name, email, password, role):
    """Returns an error message, or None when everything is fine (FR01)."""
    if not full_name or not email or not password or role not in ("student", "instructor"):
        return "Please fill in all fields and select a valid role."
    domain = current_app.config["UNIVERSITY_EMAIL_DOMAIN"]
    if not EMAIL_PATTERN.match(email):
        return "Please enter a valid email address."
    if not email.endswith("@" + domain):
        return f"Please use your university email (name@{domain})."
    min_len = current_app.config["MIN_PASSWORD_LENGTH"]
    if len(password) < min_len or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return f"Password must be at least {min_len} characters and contain both letters and numbers."
    if User.query.filter_by(email=email).first():
        return "Email is already registered."
    return None


@auth_bp.route("/register", methods=["GET"])
def register_page():
    if get_current_user():
        return redirect(url_for("course.dashboard"))
    return render_template("register.html", domain=current_app.config["UNIVERSITY_EMAIL_DOMAIN"])


@auth_bp.route("/register", methods=["POST"])
def register():
    full_name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    role = request.form.get("role", "").strip().lower()

    error = validate_registration(full_name, email, password, role)
    if error:
        flash(error, "danger")
        return redirect(url_for("auth.register_page"))

    hashed_pw = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=current_app.config["BCRYPT_ROUNDS"])).decode("utf-8")
    new_user = User(full_name=full_name, email=email, password_hash=hashed_pw, role=role)
    db.session.add(new_user)
    db.session.commit()

    flash("Account created successfully. Please log in.", "success")
    return redirect(url_for("auth.login_page"))


@auth_bp.route("/login", methods=["GET"])
def login_page():
    if get_current_user():
        return redirect(url_for("course.dashboard"))
    return render_template("login.html")


@auth_bp.route("/login", methods=["POST"])
def login():
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    user = User.query.filter_by(email=email).first()
    if not user or not bcrypt.checkpw(password.encode("utf-8"), user.password_hash.encode("utf-8")):
        flash("Invalid email or password.", "danger")
        return redirect(url_for("auth.login_page"))

    response = make_response(redirect(url_for("course.dashboard")))
    response.set_cookie("access_token", generate_token(user), httponly=True, samesite="Lax")
    return response


@auth_bp.route("/logout", methods=["GET"])
def logout():
    # revoke the token on the server too, not only delete the cookie (FR02)
    token = request.cookies.get("access_token")
    if token:
        try:
            data = jwt.decode(token, current_app.config["SECRET_KEY"], algorithms=["HS256"])
            if data.get("jti") and not RevokedToken.query.filter_by(jti=data["jti"]).first():
                db.session.add(RevokedToken(jti=data["jti"]))
                db.session.commit()
        except jwt.InvalidTokenError:
            pass
    response = make_response(redirect(url_for("auth.login_page")))
    response.delete_cookie("access_token")
    flash("You have been logged out.", "info")
    return response
