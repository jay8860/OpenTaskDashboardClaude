"""
Run this script once after first deployment to create the superadmin account.
Usage (from the backend/ directory):
    python create_admin.py

Default credentials: superadmin / admin123  (change these immediately after first login!)
"""
import sys
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from passlib.context import CryptContext

# Setup DB connection
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

MAIN_DB_URL = f"sqlite:///{os.path.join(DATA_DIR, 'main.db')}"
engine = create_engine(MAIN_DB_URL, connect_args={"check_same_thread": False})

# Ensure tables exist before querying
sys.path.insert(0, BASE_DIR)
from database import Base
import main_models  # noqa: registers all models with Base
Base.metadata.create_all(bind=engine)

SessionLocal = sessionmaker(bind=engine)
session = SessionLocal()

# Password Hashing
pwd_context = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")

def get_password_hash(password):
    return pwd_context.hash(password)

def create_super_admin():
    email = os.getenv("ADMIN_EMAIL", "admin@example.com")
    username = os.getenv("ADMIN_USERNAME", "superadmin")
    password = os.getenv("ADMIN_PASSWORD", "admin123")

    user = session.query(main_models.GlobalUser).filter(main_models.GlobalUser.email == email).first()

    if user:
        print(f"User {email} already exists. Updating to superuser...")
        user.is_superuser = True
        user.hashed_password = get_password_hash(password)
        session.commit()
        print("Updated successfully.")
    else:
        print(f"Creating new superuser: username='{username}', email='{email}'...")
        new_user = main_models.GlobalUser(
            username=username,
            email=email,
            hashed_password=get_password_hash(password),
            is_active=True,
            is_superuser=True
        )
        session.add(new_user)
        session.commit()
        print(f"Superadmin created. Login: {username} / {password}")
        print("⚠️  Change the password immediately after first login!")

if __name__ == "__main__":
    create_super_admin()
