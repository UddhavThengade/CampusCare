
from getpass import getpass
from werkzeug.security import generate_password_hash
from app import create_app, db
from app.models import User

app = create_app()

with app.app_context():

    print("\n===== CampusCare Admin Registration =====")

    name = input("Enter Admin Name: ").strip()
    email = input("Enter Admin Email: ").strip().lower()
    password = getpass("Enter Admin Password: ")

    if not name or not email or len(password) < 8:
        print("Invalid details. Password must be at least 8 characters.")

    elif User.query.filter_by(email=email).first():
        print("This email is already registered.")

    else:
        admin = User(
            name=name,
            email=email,
            password=generate_password_hash(password),
            role="admin"
        )

        db.session.add(admin)
        db.session.commit()

        print("\nAdmin Account Created Successfully!")
