import re

from flask import current_app, flash, g, make_response, redirect, render_template, request, url_for

import repositories as repo
from controllers.auth import auth_bp
from controllers.security import get_current_user, login_required, password_hasher, token_service
from models.user_course import User
from services.adapters import TokenError

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@([A-Za-z0-9-]+\.)+[A-Za-z]{2,}$")


@auth_bp.after_app_request
def renew_session_cookie(response):
    token = g.get("renewed_token")
    if token and request.cookies.get("access_token"):
        response.set_cookie("access_token", token, httponly=True, samesite="Lax")
    return response


def password_error(password):
    """Rule for every new password (FR01, FR23). Returns an error text or None."""
    min_len = current_app.config["MIN_PASSWORD_LENGTH"]
    if len(password) < min_len or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return f"Password must be at least {min_len} characters and contain both letters and numbers."
    return None


def validate_registration(full_name, email, password, role):
    """Returns an error message, or None when everything is fine (FR01)."""
    if not full_name or not email or not password or role not in ("student", "instructor"):
        return "Please fill in all fields and select a valid role."
    domain = current_app.config["UNIVERSITY_EMAIL_DOMAIN"]
    if not EMAIL_PATTERN.match(email):
        return "Please enter a valid email address."
    if not email.endswith("@" + domain):
        return f"Please use your university email (name@{domain})."
    error = password_error(password)
    if error:
        return error
    if repo.users.by_email(email):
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

    repo.users.add(User(full_name=full_name, email=email, password_hash=password_hasher().hash(password), role=role))
    repo.commit()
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

    user = repo.users.by_email(email)
    if not user or not password_hasher().verify(password, user.password_hash):
        flash("Invalid email or password.", "danger")
        return redirect(url_for("auth.login_page"))

    response = make_response(redirect(url_for("course.dashboard")))
    response.set_cookie("access_token", token_service().issue(user), httponly=True, samesite="Lax")
    return response


@auth_bp.route("/logout", methods=["GET"])
def logout():
    # revoke the token on the server too, not only delete the cookie (FR02)
    token = request.cookies.get("access_token")
    if token:
        try:
            repo.revoked_tokens.revoke(token_service().read(token).get("jti"))
        except TokenError:
            pass
    response = make_response(redirect(url_for("auth.login_page")))
    response.delete_cookie("access_token")
    flash("You have been logged out.", "info")
    return response


# ------------------------------------------------------------------ FR23 (new in SRS v2.0)
@auth_bp.route("/profile/password", methods=["GET"])
@login_required()
def password_page(user):
    return render_template("profile_password.html", user=user)


@auth_bp.route("/profile/password", methods=["POST"])
@login_required()
def change_password(user):
    """FR23 - a logged-in user changes their own password."""
    back = redirect(url_for("auth.password_page"))
    hasher = password_hasher()
    current = request.form.get("current_password", "")
    new = request.form.get("new_password", "")
    confirm = request.form.get("confirm_password", "")

    if not hasher.verify(current, user.password_hash):
        flash("The current password is not correct.", "danger")
        return back
    error = password_error(new)
    if error:
        flash(error, "danger")
        return back
    if new != confirm:
        flash("The new password and its confirmation are not the same.", "danger")
        return back
    if hasher.verify(new, user.password_hash):
        flash("The new password must be different from the current one.", "danger")
        return back

    user.password_hash = hasher.hash(new)
    repo.commit()
    flash("Your password was changed.", "success")
    return back
