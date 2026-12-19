from flask import flash, redirect, render_template, request, url_for

import repositories as repo
from controllers.courses import course_bp
from controllers.security import login_required
from models.user_course import Course, Enrollment


@course_bp.route("/dashboard", methods=["GET"])
@login_required()
def dashboard(current_user):
    if current_user.role == "instructor":
        courses = repo.courses.for_instructor(current_user.id)
        return render_template("instructor_dashboard.html", user=current_user, courses=courses)

    enrollments = repo.enrollments.for_student(current_user.id)
    enrolled_ids = {e.course_id for e in enrollments}
    return render_template("student_dashboard.html", user=current_user,
                           enrolled_courses=[e.course for e in enrollments],
                           available_courses=repo.courses.all_except(enrolled_ids))


@course_bp.route("/courses/create", methods=["POST"])
@login_required(role="instructor")
def create_course(current_user):
    course_code = request.form.get("course_code", "").strip().upper()
    title = request.form.get("title", "").strip()
    description = request.form.get("description", "").strip()

    if not course_code or not title:
        flash("Course code and title are required.", "danger")
    elif repo.courses.by_code(course_code):
        flash("Course code already exists.", "danger")
    else:
        repo.courses.add(Course(course_code=course_code, title=title, description=description,
                                instructor_id=current_user.id))
        repo.commit()
        flash("Course created successfully.", "success")
    return redirect(url_for("course.dashboard"))


@course_bp.route("/courses/<int:course_id>/enroll", methods=["POST"])
@login_required(role="student")
def enroll_course(current_user, course_id):
    course = repo.courses.get(course_id)
    if not course:
        flash("Course not found.", "danger")
    elif repo.enrollments.find(current_user.id, course_id):
        flash("You are already enrolled in this course.", "info")
    else:
        repo.enrollments.add(Enrollment(student_id=current_user.id, course_id=course_id))
        repo.commit()
        flash(f"Enrolled in {course.title}.", "success")
    return redirect(url_for("course.dashboard"))


@course_bp.route("/courses/<int:course_id>/unenroll", methods=["POST"])
@login_required(role="student")
def unenroll_course(current_user, course_id):
    enrollment = repo.enrollments.find(current_user.id, course_id)
    if not enrollment:
        flash("You are not enrolled in this course.", "warning")
    else:
        title = enrollment.course.title
        repo.enrollments.delete(enrollment)
        repo.commit()
        flash(f"Unenrolled from {title}.", "info")
    return redirect(url_for("course.dashboard"))


@course_bp.route("/courses/<int:course_id>/students", methods=["GET"])
@login_required(role="instructor")
def course_students(current_user, course_id):
    """FR03 - the instructor sees who is enrolled in a course they teach."""
    course = repo.courses.owned_by(current_user.id, course_id)
    if not course:
        flash("Unauthorized or course not found.", "danger")
        return redirect(url_for("course.dashboard"))
    return render_template("course_students.html", user=current_user, course=course, enrollments=course.enrollments)


@course_bp.route("/courses/<int:course_id>/delete", methods=["POST"])
@login_required(role="instructor")
def delete_course(current_user, course_id):
    course = repo.courses.owned_by(current_user.id, course_id)
    if not course:
        flash("Unauthorized or course not found.", "danger")
    else:
        repo.courses.delete(course)
        repo.commit()
        flash("Course deleted.", "info")
    return redirect(url_for("course.dashboard"))
