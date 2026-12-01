
from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import login_user, logout_user, current_user
from itsdangerous import URLSafeTimedSerializer, SignatureExpired, BadSignature

from app import db, mail
from app.models import User
from flask_mail import Message

auth = Blueprint("auth", __name__)


# PASSWORD RESET TOKEN
def generate_reset_token(email):
    serializer = URLSafeTimedSerializer(current_app.config["SECRET_KEY"])
    return serializer.dumps(email, salt="password-reset-salt")


def verify_reset_token(token):
    serializer = URLSafeTimedSerializer(current_app.config["SECRET_KEY"])

    try:
        email = serializer.loads(
            token,
            salt="password-reset-salt",
            max_age=current_app.config.get("PASSWORD_RESET_MAX_AGE", 900)
        )
    except (SignatureExpired, BadSignature):
        return None

    return email


# STUDENT REGISTRATION
@auth.route("/register", methods=["GET", "POST"])
def register():

    if request.method == "POST":

        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not name or not email or not password:
            flash("Please fill in all fields.", "danger")
            return redirect(url_for("auth.register"))

        if len(password) < 8:
            flash("Password must be at least 8 characters.", "danger")
            return redirect(url_for("auth.register"))

        if User.query.filter_by(email=email).first():
            flash("Email already registered.", "danger")
            return redirect(url_for("auth.register"))

        user = User(
            name=name,
            email=email,
            password=generate_password_hash(password),
            role="student"
        )

        db.session.add(user)
        db.session.commit()

        flash("Registration successful. Please log in.", "success")
        return redirect(url_for("auth.login"))

    return render_template("register.html")


# STUDENT LOGIN
@auth.route("/login", methods=["GET", "POST"])
def login():

    if current_user.is_authenticated:
        if current_user.role == "admin":
            return redirect(url_for("main.admin_dashboard"))
        return redirect(url_for("main.dashboard"))

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()

        if (
            user
            and user.role == "student"
            and check_password_hash(user.password, password)
        ):
            login_user(user)
            flash("Student login successful!", "success")
            return redirect(url_for("main.dashboard"))

        flash("Invalid student email or password.", "danger")

    return render_template("login.html", login_type="student")


# ADMIN LOGIN
@auth.route("/admin-login", methods=["GET", "POST"])
def admin_login():

    if current_user.is_authenticated:

        if current_user.role == "admin":
            return redirect(url_for("main.admin_dashboard"))

        return redirect(url_for("main.dashboard"))

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        admin = User.query.filter_by(
            email=email,
            role="admin"
        ).first()

        if admin and check_password_hash(admin.password, password):

            login_user(admin)

            flash("Admin login successful!", "success")

            return redirect(url_for("main.admin_dashboard"))

        flash("Invalid admin email or password.", "danger")

    return render_template("login.html", login_type="admin")


# FORGOT PASSWORD
@auth.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first()

        # Same response whether email exists or not
        flash(
            "If this email is registered, a password reset link will be sent.",
            "info"
        )

        if user:
            token = generate_reset_token(user.email)

            reset_link = url_for(
                "auth.reset_password",
                token=token,
                _external=True
            )

            try:
                message = Message(
                    subject="CampusCare - Password Reset",
                    recipients=[user.email]
                )

                message.body = (
                    f"Hello {user.name},\n\n"
                    f"We received a request to reset your CampusCare password.\n\n"
                    f"Click the link below to reset your password:\n"
                    f"{reset_link}\n\n"
                    f"This link expires in 15 minutes.\n\n"
                    f"If you did not request this, ignore this email."
                )

                mail.send(message)

            except Exception:
                current_app.logger.exception("Password reset email failed.")

        return redirect(url_for("auth.forgot_password"))

    return render_template("forgot_password.html")


# RESET PASSWORD
@auth.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):

    email = verify_reset_token(token)

    if not email:
        flash("Password reset link is invalid or expired.", "danger")
        return redirect(url_for("auth.forgot_password"))

    user = User.query.filter_by(email=email).first()

    if not user:
        flash("Account not found.", "danger")
        return redirect(url_for("auth.forgot_password"))

    if request.method == "POST":

        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if len(password) < 8:
            flash("Password must be at least 8 characters.", "danger")
            return render_template("reset_password.html", token=token)

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template("reset_password.html", token=token)

        user.password = generate_password_hash(password)
        db.session.commit()

        flash("Password reset successful. Please log in.", "success")
        return redirect(url_for("auth.login"))

    return render_template("reset_password.html", token=token)


# LOGOUT
@auth.route("/logout")
def logout():

    logout_user()

    flash("You have been logged out.", "success")

    return redirect(url_for("auth.login"))
