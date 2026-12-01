
import os
import uuid
from io import BytesIO
from datetime import datetime

from werkzeug.utils import secure_filename
from werkzeug.security import check_password_hash, generate_password_hash

from flask import (
    Blueprint, render_template, request, redirect,
    url_for, flash, abort, current_app, send_file
)
from flask_login import login_required, current_user
from flask_mail import Message
from sqlalchemy import or_

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle
)
from reportlab.lib.units import mm

from app import db, mail
from app.models import User, Complaint, Notice, Notification


main = Blueprint("main", __name__)


# ==========================================
# GLOBAL STUDENT UNREAD NOTIFICATION COUNT
# ==========================================

@main.app_context_processor
def inject_unread_notification_count():

    unread_count = 0

    if current_user.is_authenticated and current_user.role == "student":
        unread_count = Notification.query.filter_by(
            user_id=current_user.id,
            is_read=False
        ).count()

    return {
        "unread_notification_count": unread_count
    }


# ==========================================
# EMAIL NOTIFICATION HELPER
# ==========================================

# def send_campuscare_email(recipient, subject, body):

#     try:
#         sender = (
#             current_app.config.get("MAIL_DEFAULT_SENDER")
#             or current_app.config.get("MAIL_USERNAME")
#         )

#         if not recipient or not sender:
#             current_app.logger.warning(
#                 "Email not sent: recipient or sender is missing."
#             )
#             return False

#         msg = Message(
#             subject=subject,
#             sender=sender,
#             recipients=[recipient],
#             body=body
#         )

#         mail.send(msg)

#         current_app.logger.info(
#             "Email sent successfully to %s", recipient
#         )

#         return True

#     except Exception:
#         current_app.logger.exception(
#             "CampusCare email sending failed."
#         )
#         return False
def send_campuscare_email(recipient, subject, body):

    if not current_app.config.get("MAIL_ENABLED", True):
        current_app.logger.info(
            "Email skipped because MAIL_ENABLED is disabled."
        )
        return False

    try:
        sender = (
            current_app.config.get("MAIL_DEFAULT_SENDER")
            or current_app.config.get("MAIL_USERNAME")
        )

        if not recipient or not sender:
            current_app.logger.warning(
                "Email not sent: recipient or sender is missing."
            )
            return False

        msg = Message(
            subject=subject,
            sender=sender,
            recipients=[recipient],
            body=body
        )

        mail.send(msg)

        current_app.logger.info(
            "Email sent successfully to %s", recipient
        )

        return True

    except Exception:
        current_app.logger.exception(
            "CampusCare email sending failed."
        )
        return False

# ==========================================
# CREATE STUDENT IN-APP NOTIFICATION
# ==========================================

def create_student_notification(
    user_id,
    title,
    message,
    notification_type="general",
    link=None
):

    notification = Notification(
        user_id=user_id,
        title=title,
        message=message,
        notification_type=notification_type,
        link=link,
        is_read=False
    )

    db.session.add(notification)

    return notification


# ==========================================
# HOME PAGE
# ==========================================

@main.route("/")
def home():

    return render_template("home.html")


# ==========================================
# DASHBOARD
# ==========================================

@main.route("/dashboard")
@login_required
def dashboard():

    if current_user.role == "admin":
        return redirect(url_for("main.admin_dashboard"))

    return render_template(
        "dashboard.html",
        user=current_user
    )


# ==========================================
# STUDENT PROFILE
# ==========================================

@main.route("/profile", methods=["GET", "POST"])
@login_required
def student_profile():

    if current_user.role != "student":
        abort(403)

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()

        if not name or not email:
            flash("Please fill in all fields.", "danger")
            return redirect(url_for("main.student_profile"))

        existing_user = User.query.filter(
            User.email == email,
            User.id != current_user.id
        ).first()

        if existing_user:
            flash("This email is already registered.", "danger")
            return redirect(url_for("main.student_profile"))

        current_user.name = name
        current_user.email = email

        db.session.commit()

        flash("Profile updated successfully!", "success")

        return redirect(url_for("main.student_profile"))

    return render_template(
        "student_profile.html",
        user=current_user
    )


# ==========================================
# STUDENT: NEW COMPLAINT WITH IMAGE UPLOAD
# ==========================================

@main.route("/complaint/new", methods=["GET", "POST"])
@login_required
def new_complaint():

    if current_user.role != "student":
        abort(403)

    if request.method == "POST":

        title = request.form.get("title", "").strip()
        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()

        if not title or not category or not description:
            flash("Please fill in all required fields.", "danger")
            return redirect(url_for("main.new_complaint"))

        image_file = request.files.get("image")
        image_filename = None

        if image_file and image_file.filename:

            allowed_extensions = {"jpg", "jpeg", "png"}

            original_filename = secure_filename(image_file.filename)

            if not original_filename or "." not in original_filename:
                flash("Invalid image filename.", "danger")
                return redirect(url_for("main.new_complaint"))

            extension = original_filename.rsplit(".", 1)[1].lower()

            if extension not in allowed_extensions:
                flash(
                    "Only JPG, JPEG and PNG images are allowed.",
                    "danger"
                )
                return redirect(url_for("main.new_complaint"))

            # Maximum image size: 5 MB
            image_file.stream.seek(0, os.SEEK_END)
            file_size = image_file.stream.tell()
            image_file.stream.seek(0)

            if file_size > 5 * 1024 * 1024:
                flash(
                    "Image size must not exceed 5 MB.",
                    "danger"
                )
                return redirect(url_for("main.new_complaint"))

            image_filename = f"{uuid.uuid4().hex}.{extension}"

            upload_folder = os.path.join(
                current_app.static_folder,
                "uploads",
                "complaints"
            )

            os.makedirs(upload_folder, exist_ok=True)

            image_path = os.path.join(
                upload_folder,
                image_filename
            )

            image_file.save(image_path)

        complaint = Complaint(
            title=title,
            category=category,
            description=description,
            student_id=current_user.id,
            image=image_filename
        )

        try:
            db.session.add(complaint)
            db.session.commit()

        except Exception:
            db.session.rollback()

            if image_filename:

                image_path = os.path.join(
                    current_app.static_folder,
                    "uploads",
                    "complaints",
                    image_filename
                )

                if os.path.exists(image_path):
                    os.remove(image_path)

            current_app.logger.exception(
                "Complaint submission failed."
            )

            flash(
                "Unable to submit complaint. Please try again.",
                "danger"
            )

            return redirect(url_for("main.new_complaint"))

        email_sent = send_campuscare_email(
            recipient=current_user.email,
            subject="CampusCare - Complaint Submitted Successfully",
            body=f"""
Hello {current_user.name},

Your complaint has been submitted successfully.

Complaint Details:

Complaint ID: {complaint.id}
Title: {complaint.title}
Category: {complaint.category}
Description: {complaint.description}
Status: {complaint.status}

Our administration team will review your complaint.

Thank you for using CampusCare.

Regards,
CampusCare Team
"""
        )

        if email_sent:
            flash(
                "Complaint submitted successfully! Confirmation email sent.",
                "success"
            )
        else:
            flash(
                "Complaint submitted successfully, but email could not be sent.",
                "warning"
            )

        return redirect(url_for("main.my_complaints"))

    return render_template("new_complaint.html")


# ==========================================
# STUDENT: MY COMPLAINTS
# ==========================================

@main.route("/complaints")
@login_required
def my_complaints():

    if current_user.role != "student":
        abort(403)

    complaints = Complaint.query.filter_by(
        student_id=current_user.id
    ).order_by(
        Complaint.created_at.desc()
    ).all()

    return render_template(
        "my_complaints.html",
        complaints=complaints
    )


# ==========================================
# STUDENT: NOTIFICATION CENTER
# ==========================================

@main.route("/notifications")
@login_required
def student_notifications():

    if current_user.role != "student":
        abort(403)

    notifications = Notification.query.filter_by(
        user_id=current_user.id
    ).order_by(
        Notification.created_at.desc()
    ).all()

    unread_count = Notification.query.filter_by(
        user_id=current_user.id,
        is_read=False
    ).count()

    return render_template(
        "notifications.html",
        notifications=notifications,
        unread_count=unread_count
    )


# ==========================================
# STUDENT: MARK ONE NOTIFICATION AS READ
# ==========================================

@main.route(
    "/notification/<int:notification_id>/read",
    methods=["POST"]
)
@login_required
def mark_notification_read(notification_id):

    if current_user.role != "student":
        abort(403)

    notification = Notification.query.filter_by(
        id=notification_id,
        user_id=current_user.id
    ).first_or_404()

    notification.is_read = True

    db.session.commit()

    flash("Notification marked as read.", "success")

    return redirect(url_for("main.student_notifications"))


# ==========================================
# STUDENT: MARK ALL NOTIFICATIONS AS READ
# ==========================================

@main.route(
    "/notifications/mark-all-read",
    methods=["POST"]
)
@login_required
def mark_all_notifications_read():

    if current_user.role != "student":
        abort(403)

    Notification.query.filter_by(
        user_id=current_user.id,
        is_read=False
    ).update(
        {"is_read": True},
        synchronize_session=False
    )

    db.session.commit()

    flash("All notifications marked as read.", "success")

    return redirect(url_for("main.student_notifications"))


# ==========================================
# STUDENT: DELETE ONE NOTIFICATION
# ==========================================

@main.route(
    "/notification/<int:notification_id>/delete",
    methods=["POST"]
)
@login_required
def delete_notification(notification_id):

    if current_user.role != "student":
        abort(403)

    notification = Notification.query.filter_by(
        id=notification_id,
        user_id=current_user.id
    ).first_or_404()

    db.session.delete(notification)
    db.session.commit()

    flash("Notification deleted successfully.", "success")

    return redirect(url_for("main.student_notifications"))


# ==========================================
# ADMIN DASHBOARD
# ==========================================

@main.route("/admin/dashboard")
@login_required
def admin_dashboard():

    if current_user.role != "admin":
        abort(403)

    search = request.args.get("search", "").strip()
    status_filter = request.args.get("status", "").strip()
    category_filter = request.args.get("category", "").strip()

    query = Complaint.query

    if search:

        query = query.join(User).filter(
            or_(
                Complaint.title.ilike(f"%{search}%"),
                User.name.ilike(f"%{search}%")
            )
        )

    if status_filter in ["Pending", "In Progress", "Resolved"]:
        query = query.filter(
            Complaint.status == status_filter
        )

    if category_filter:
        query = query.filter(
            Complaint.category == category_filter
        )

    complaints = query.order_by(
        Complaint.created_at.desc()
    ).all()

    total = Complaint.query.count()

    pending = Complaint.query.filter_by(
        status="Pending"
    ).count()

    in_progress = Complaint.query.filter_by(
        status="In Progress"
    ).count()

    resolved = Complaint.query.filter_by(
        status="Resolved"
    ).count()

    total_students = User.query.filter_by(
        role="student"
    ).count()

    categories = [
        row[0]
        for row in db.session.query(
            Complaint.category
        ).distinct().order_by(
            Complaint.category
        ).all()
    ]

    return render_template(
        "admin_dashboard.html",
        complaints=complaints,
        total=total,
        pending=pending,
        in_progress=in_progress,
        resolved=resolved,
        total_students=total_students,
        search=search,
        status_filter=status_filter,
        category_filter=category_filter,
        categories=categories
    )


# ==========================================
# ADMIN: MANAGE STUDENTS
# ==========================================

@main.route("/admin/students")
@login_required
def admin_students():

    if current_user.role != "admin":
        abort(403)

    search = request.args.get("search", "").strip()

    query = User.query.filter_by(role="student")

    if search:

        query = query.filter(
            or_(
                User.name.ilike(f"%{search}%"),
                User.email.ilike(f"%{search}%")
            )
        )

    students = query.order_by(
        User.created_at.desc()
    ).all()

    return render_template(
        "admin_students.html",
        students=students,
        search=search
    )


# ==========================================
# ADMIN: EDIT STUDENT
# ==========================================

@main.route(
    "/admin/student/<int:student_id>/edit",
    methods=["GET", "POST"]
)
@login_required
def edit_student(student_id):

    if current_user.role != "admin":
        abort(403)

    student = db.session.get(User, student_id)

    if student is None:
        abort(404)

    if student.role != "student":
        abort(403)

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()

        if not name or not email:
            flash("Please fill in all fields.", "danger")
            return redirect(
                url_for(
                    "main.edit_student",
                    student_id=student.id
                )
            )

        existing_user = User.query.filter(
            User.email == email,
            User.id != student.id
        ).first()

        if existing_user:
            flash("This email is already registered.", "danger")
            return redirect(
                url_for(
                    "main.edit_student",
                    student_id=student.id
                )
            )

        student.name = name
        student.email = email

        db.session.commit()

        flash(
            "Student details updated successfully!",
            "success"
        )

        return redirect(url_for("main.admin_students"))

    return render_template(
        "edit_student.html",
        student=student
    )


# ==========================================
# ADMIN: VIEW STUDENT COMPLAINTS
# ==========================================

@main.route(
    "/admin/student/<int:student_id>/complaints"
)
@login_required
def student_complaints(student_id):

    if current_user.role != "admin":
        abort(403)

    student = db.session.get(User, student_id)

    if student is None or student.role != "student":
        abort(404)

    complaints = Complaint.query.filter_by(
        student_id=student.id
    ).order_by(
        Complaint.created_at.desc()
    ).all()

    return render_template(
        "student_complaints.html",
        student=student,
        complaints=complaints
    )


# ==========================================
# ADMIN: DELETE STUDENT
# ==========================================

@main.route(
    "/admin/student/<int:student_id>/delete",
    methods=["POST"]
)
@login_required
def delete_student(student_id):

    if current_user.role != "admin":
        abort(403)

    student = db.session.get(User, student_id)

    if student is None:
        abort(404)

    if student.role != "student":
        abort(403)

    if Complaint.query.filter_by(
        student_id=student.id
    ).first():

        flash(
            "Cannot delete this student because complaint records exist.",
            "danger"
        )

        return redirect(url_for("main.admin_students"))

    try:

        # Delete student's notifications first
        Notification.query.filter_by(
            user_id=student.id
        ).delete(synchronize_session=False)

        db.session.delete(student)
        db.session.commit()

        flash("Student deleted successfully!", "success")

    except Exception:

        db.session.rollback()

        current_app.logger.exception(
            "Student deletion failed."
        )

        flash("Unable to delete student.", "danger")

    return redirect(url_for("main.admin_students"))


# ==========================================
# ADMIN: VIEW COMPLAINT DETAILS
# ==========================================

@main.route(
    "/admin/complaint/<int:complaint_id>"
)
@login_required
def complaint_details(complaint_id):

    if current_user.role != "admin":
        abort(403)

    complaint = db.session.get(
        Complaint,
        complaint_id
    )

    if complaint is None:
        abort(404)

    return render_template(
        "complaint_details.html",
        complaint=complaint
    )


# ==========================================
# ADMIN: UPDATE COMPLAINT STATUS
# ==========================================

@main.route(
    "/admin/complaint/<int:complaint_id>/status",
    methods=["POST"]
)
@login_required
def update_complaint_status(complaint_id):

    if current_user.role != "admin":
        abort(403)

    complaint = db.session.get(
        Complaint,
        complaint_id
    )

    if complaint is None:
        abort(404)

    new_status = request.form.get("status")

    allowed_statuses = [
        "Pending",
        "In Progress",
        "Resolved"
    ]

    if new_status not in allowed_statuses:
        abort(400)

    if complaint.status != new_status:

        complaint.status = new_status
        complaint.status_updated_at = datetime.utcnow()
        complaint.status_seen = False

        student = db.session.get(
            User,
            complaint.student_id
        )

        # Create an in-app notification
        if student:

            create_student_notification(
                user_id=student.id,
                title="Complaint Status Updated",
                message=(
                    f"Your complaint '{complaint.title}' "
                    f"has been updated to {complaint.status}."
                ),
                notification_type="complaint",
                link=url_for("main.my_complaints")
            )

        try:
            db.session.commit()

        except Exception:

            db.session.rollback()

            current_app.logger.exception(
                "Complaint status or notification update failed."
            )

            flash(
                "Unable to update complaint status. Please try again.",
                "danger"
            )

            return redirect(
                url_for(
                    "main.complaint_details",
                    complaint_id=complaint.id
                )
            )

        email_sent = False

        if student and student.email:

            email_sent = send_campuscare_email(
                recipient=student.email,
                subject="CampusCare - Complaint Status Updated",
                body=f"""
Hello {student.name},

Your complaint status has been updated.

Complaint Details:

Complaint ID: {complaint.id}
Title: {complaint.title}
Category: {complaint.category}

New Status: {complaint.status}

Please log in to your CampusCare account
for more details.

Regards,
CampusCare Administration Team
"""
            )

        if email_sent:

            flash(
                "Complaint status updated successfully! "
                "In-app and email notifications sent.",
                "success"
            )

        else:

            flash(
                "Complaint status updated successfully! "
                "In-app notification created, but email could not be sent.",
                "warning"
            )

    else:

        flash(
            "Complaint status is already the same.",
            "info"
        )

    return redirect(
        url_for(
            "main.complaint_details",
            complaint_id=complaint.id
        )
    )


# ==========================================
# STUDENT: CHANGE PASSWORD
# ==========================================

@main.route(
    "/change-password",
    methods=["GET", "POST"]
)
@login_required
def change_password():

    if current_user.role != "student":
        abort(403)

    if request.method == "POST":

        current_password = request.form.get(
            "current_password",
            ""
        )

        new_password = request.form.get(
            "new_password",
            ""
        )

        confirm_password = request.form.get(
            "confirm_password",
            ""
        )

        if not current_password or not new_password or not confirm_password:

            flash(
                "Please fill in all fields.",
                "danger"
            )

            return redirect(
                url_for("main.change_password")
            )

        if not check_password_hash(
            current_user.password,
            current_password
        ):

            flash(
                "Current password is incorrect.",
                "danger"
            )

            return redirect(
                url_for("main.change_password")
            )

        if len(new_password) < 8:

            flash(
                "Password must contain at least 8 characters.",
                "danger"
            )

            return redirect(
                url_for("main.change_password")
            )

        if new_password != confirm_password:

            flash(
                "Passwords do not match.",
                "danger"
            )

            return redirect(
                url_for("main.change_password")
            )

        current_user.password = generate_password_hash(
            new_password
        )

        db.session.commit()

        flash(
            "Password changed successfully!",
            "success"
        )

        return redirect(
            url_for("main.student_profile")
        )

    return render_template("change_password.html")


# ==========================================
# DOWNLOAD COMPLAINT PDF
# ==========================================

@main.route(
    "/complaint/<int:complaint_id>/download-pdf"
)
@login_required
def download_complaint_pdf(complaint_id):

    if current_user.role != "student":
        abort(403)

    complaint = Complaint.query.filter_by(
        id=complaint_id,
        student_id=current_user.id
    ).first_or_404()

    buffer = BytesIO()

    pdf = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        "CampusCareTitle",
        parent=styles["Title"],
        textColor=colors.HexColor("#172554"),
        alignment=TA_CENTER,
        fontSize=22,
        spaceAfter=8
    )

    subtitle_style = ParagraphStyle(
        "CampusCareSubtitle",
        parent=styles["Normal"],
        alignment=TA_CENTER,
        textColor=colors.HexColor("#64748b"),
        fontSize=10,
        spaceAfter=20
    )

    story = []

    story.append(
        Paragraph("CampusCare", title_style)
    )

    story.append(
        Paragraph(
            "Campus Issue Management System",
            subtitle_style
        )
    )

    story.append(
        Paragraph(
            "COMPLAINT SUBMISSION RECEIPT",
            styles["Heading2"]
        )
    )

    story.append(Spacer(1, 15))

    data = [
        ["Complaint ID", f"CC-{complaint.id:05d}"],
        ["Student Name", complaint.student.name],
        ["Student Email", complaint.student.email],
        ["Complaint Title", complaint.title],
        ["Category", complaint.category],
        ["Priority", complaint.priority or "Normal"],
        [
            "Description",
            Paragraph(
                complaint.description,
                styles["BodyText"]
            )
        ],
        ["Current Status", complaint.status],
        [
            "Submitted Date",
            complaint.created_at.strftime(
                "%d-%m-%Y %I:%M %p"
            ) if complaint.created_at else "Not available"
        ]
    ]

    table = Table(
        data,
        colWidths=[42 * mm, 118 * mm]
    )

    table.setStyle(TableStyle([
        (
            "BACKGROUND",
            (0, 0),
            (0, -1),
            colors.HexColor("#eff6ff")
        ),
        (
            "TEXTCOLOR",
            (0, 0),
            (0, -1),
            colors.HexColor("#172554")
        ),
        (
            "FONTNAME",
            (0, 0),
            (0, -1),
            "Helvetica-Bold"
        ),
        (
            "GRID",
            (0, 0),
            (-1, -1),
            0.5,
            colors.HexColor("#e2e8f0")
        ),
        (
            "VALIGN",
            (0, 0),
            (-1, -1),
            "TOP"
        ),
        (
            "FONTSIZE",
            (0, 0),
            (-1, -1),
            9
        ),
        (
            "LEFTPADDING",
            (0, 0),
            (-1, -1),
            10
        ),
        (
            "RIGHTPADDING",
            (0, 0),
            (-1, -1),
            10
        ),
        (
            "TOPPADDING",
            (0, 0),
            (-1, -1),
            10
        ),
        (
            "BOTTOMPADDING",
            (0, 0),
            (-1, -1),
            10
        ),
    ]))

    story.append(table)

    story.append(Spacer(1, 30))

    story.append(
        Paragraph(
            "This document is generated by CampusCare "
            "for complaint record purposes.",
            subtitle_style
        )
    )

    pdf.build(story)

    buffer.seek(0)

    return send_file(
        buffer,
        as_attachment=True,
        download_name=f"CampusCare_Complaint_{complaint.id}.pdf",
        mimetype="application/pdf"
    )


# ==========================================
# ADMIN: CREATE AND MANAGE NOTICES
# ==========================================

@main.route(
    "/admin/notices",
    methods=["GET", "POST"]
)
@login_required
def admin_notices():

    if current_user.role != "admin":
        abort(403)

    if request.method == "POST":

        title = request.form.get(
            "title",
            ""
        ).strip()

        message = request.form.get(
            "message",
            ""
        ).strip()

        if not title or not message:

            flash(
                "Please enter notice title and message.",
                "danger"
            )

            return redirect(
                url_for("main.admin_notices")
            )

        if len(title) > 150:

            flash(
                "Notice title must not exceed 150 characters.",
                "danger"
            )

            return redirect(
                url_for("main.admin_notices")
            )

        notice = Notice(
            title=title,
            message=message,
            admin_id=current_user.id
        )

        try:

            db.session.add(notice)
            db.session.commit()

        except Exception:

            db.session.rollback()

            current_app.logger.exception(
                "Notice creation failed."
            )

            flash(
                "Unable to publish notice. Please try again.",
                "danger"
            )

            return redirect(
                url_for("main.admin_notices")
            )

        students = User.query.filter_by(
            role="student"
        ).all()

        # Create an in-app notification for every student
        try:

            for student in students:

                create_student_notification(
                    user_id=student.id,
                    title=f"New Campus Notice: {title}",
                    message=message,
                    notification_type="announcement",
                    link=url_for("main.student_notices")
                )

            db.session.commit()

        except Exception:

            db.session.rollback()

            current_app.logger.exception(
                "Notice in-app notification creation failed."
            )

        sent_count = 0
        failed_count = 0

        # Send individual email to every student
        for student in students:

            if not student.email:
                failed_count += 1
                continue

            email_sent = send_campuscare_email(
                recipient=student.email,
                subject=f"CampusCare Notice: {title}",
                body=f"""
Hello {student.name},

A new notice has been published on CampusCare.

NOTICE TITLE:
{title}

NOTICE DETAILS:
{message}

Please log in to your CampusCare account
to stay updated.

Regards,
CampusCare Administration Team
"""
            )

            if email_sent:
                sent_count += 1
            else:
                failed_count += 1

        flash(
            f"Notice published successfully! "
            f"Emails sent: {sent_count}. "
            f"Failed: {failed_count}.",
            "success"
        )

        return redirect(
            url_for("main.admin_notices")
        )

    notices = Notice.query.order_by(
        Notice.created_at.desc()
    ).all()

    return render_template(
        "admin_notices.html",
        notices=notices
    )


# ==========================================
# ADMIN: DELETE NOTICE
# ==========================================

@main.route(
    "/admin/notice/<int:notice_id>/delete",
    methods=["POST"]
)
@login_required
def delete_notice(notice_id):

    if current_user.role != "admin":
        abort(403)

    notice = db.session.get(
        Notice,
        notice_id
    )

    if notice is None:
        abort(404)

    try:

        db.session.delete(notice)
        db.session.commit()

        flash(
            "Notice deleted successfully!",
            "success"
        )

    except Exception:

        db.session.rollback()

        current_app.logger.exception(
            "Notice deletion failed."
        )

        flash(
            "Unable to delete notice.",
            "danger"
        )

    return redirect(
        url_for("main.admin_notices")
    )


# ==========================================
# STUDENT: VIEW CAMPUS NOTICES
# ==========================================

@main.route("/student/notices")
@login_required
def student_notices():

    if current_user.role != "student":
        abort(403)

    notices = Notice.query.order_by(
        Notice.created_at.desc()
    ).all()

    return render_template(
        "student_notices.html",
        notices=notices
    )
