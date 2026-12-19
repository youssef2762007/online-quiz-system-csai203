from flask import Blueprint, flash, redirect, render_template, request, url_for
from models import db
from models.user_course import Course, Enrollment
from controllers.auth_controller import login_required

course_bp = Blueprint("course", __name__)


@course_bp.route("/dashboard", methods=["GET"])
@login_required()
def dashboard(current_user):
    if current_user.role == "instructor":
        courses = Course.query.filter_by(instructor_id=current_user.id).order_by(Course.created_at.desc()).all()
        return render_template("instructor_dashboard.html", user=current_user, courses=courses)

    enrollments = Enrollment.query.filter_by(student_id=current_user.id).all()
    enrolled_ids = {e.course_id for e in enrollments}
    enrolled_courses = [e.course for e in enrollments]
    available_courses = Course.query.filter(~Course.id.in_(enrolled_ids)).all() if enrolled_ids else Course.query.all()
    return render_template(
        "student_dashboard.html",
        user=current_user,
        enrolled_courses=enrolled_courses,
        available_courses=available_courses
    )


@course_bp.route("/courses/create", methods=["POST"])
@login_required(role="instructor")
def create_course(current_user):
    course_code = request.form.get("course_code", "").strip().upper()
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()

    if not course_code or not title:
        flash("Course code and title are required.", "danger")
        return redirect(url_for("course.dashboard"))

    if Course.query.filter_by(course_code=course_code).first():
        flash("Course code already exists.", "danger")
        return redirect(url_for("course.dashboard"))

    new_course = Course(
        course_code=course_code,
        title=title,
        description=description,
        instructor_id=current_user.id
    )
    db.session.add(new_course)
    db.session.commit()

    flash("Course created successfully.", "success")
    return redirect(url_for("course.dashboard"))


@course_bp.route("/courses/<int:course_id>/enroll", methods=["POST"])
@login_required(role="student")
def enroll_course(current_user, course_id):
    course = db.session.get(Course, course_id)
    if not course:
        flash("Course not found.", "danger")
        return redirect(url_for("course.dashboard"))

    existing = Enrollment.query.filter_by(student_id=current_user.id, course_id=course_id).first()
    if existing:
        flash("You are already enrolled in this course.", "info")
        return redirect(url_for("course.dashboard"))

    enrollment = Enrollment(student_id=current_user.id, course_id=course_id)
    db.session.add(enrollment)
    db.session.commit()

    flash(f"Enrolled in {course.title}.", "success")
    return redirect(url_for("course.dashboard"))


@course_bp.route("/courses/<int:course_id>/unenroll", methods=["POST"])
@login_required(role="student")
def unenroll_course(current_user, course_id):
    enrollment = Enrollment.query.filter_by(student_id=current_user.id, course_id=course_id).first()
    if not enrollment:
        flash("You are not enrolled in this course.", "warning")
        return redirect(url_for("course.dashboard"))

    course_title = enrollment.course.title
    db.session.delete(enrollment)
    db.session.commit()

    flash(f"Unenrolled from {course_title}.", "info")
    return redirect(url_for("course.dashboard"))


@course_bp.route("/courses/<int:course_id>/students", methods=["GET"])
@login_required(role="instructor")
def course_students(current_user, course_id):
    """FR03 - the instructor sees who is enrolled in a course they teach."""
    course = db.session.get(Course, course_id)
    if not course or course.instructor_id != current_user.id:
        flash("Unauthorized or course not found.", "danger")
        return redirect(url_for("course.dashboard"))
    return render_template("course_students.html", user=current_user, course=course,
                           enrollments=course.enrollments)


@course_bp.route("/courses/<int:course_id>/delete", methods=["POST"])
@login_required(role="instructor")
def delete_course(current_user, course_id):
    course = db.session.get(Course, course_id)
    if not course or course.instructor_id != current_user.id:
        flash("Unauthorized or course not found.", "danger")
        return redirect(url_for("course.dashboard"))

    db.session.delete(course)
    db.session.commit()
    flash("Course deleted.", "info")
    return redirect(url_for("course.dashboard"))
