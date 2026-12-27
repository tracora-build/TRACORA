from argon2 import PasswordHasher
from argon2.exceptions import (
    VerifyMismatchError,
    VerificationError,
    InvalidHashError
)

from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.user import User


class AuthService:

    password_hasher = PasswordHasher(
        time_cost=3,
        memory_cost=65536,
        parallelism=4,
        hash_len=32,
        salt_len=16
    )

    @staticmethod
    def validate_registration(full_name, email, password):

        full_name = (full_name or "").strip()
        email = (email or "").strip().lower()

        if not full_name or not email or not password:
            return "All fields are required"

        if len(full_name) > 100:
            return "Full name cannot exceed 100 characters"

        if len(email) > 255:
            return "Email cannot exceed 255 characters"

        if len(password) < 12:
            return "Password must contain at least 12 characters"

        if len(password.encode("utf-8")) > 1024:
            return "Password is too long"

        return None

    @classmethod
    def register_user(cls, full_name, email, password):

        full_name = (full_name or "").strip()
        email = (email or "").strip().lower()

        error = cls.validate_registration(
            full_name,
            email,
            password
        )

        if error:
            return None, error

        existing_user = User.query.filter_by(
            email=email
        ).first()

        if existing_user:
            return None, "Email is already registered"

        try:
            password_hash = cls.password_hasher.hash(password)

            user = User(
                full_name=full_name,
                email=email,
                password_hash=password_hash,
                is_email_verified=False,
                is_active=True
            )

            db.session.add(user)
            db.session.commit()

            return user, None

        except IntegrityError:
            db.session.rollback()
            return None, "Email is already registered"

        except Exception:
            db.session.rollback()
            raise

    @classmethod
    def verify_password(cls, stored_hash, password):

        try:
            return cls.password_hasher.verify(
                stored_hash,
                password
            )

        except (
            VerifyMismatchError,
            VerificationError,
            InvalidHashError
        ):
            return False

    @classmethod
    def login_user(cls, email, password):

        email = (email or "").strip().lower()

        if not email or not password:
            return None, "Email and password are required"

        user = User.query.filter_by(
            email=email
        ).first()

        if not user:
            return None, "Invalid email or password"

        if not user.is_active:
            return None, "Account is inactive"

        if not cls.verify_password(
            user.password_hash,
            password
        ):
            return None, "Invalid email or password"

        # Upgrade password hash when Argon2 parameters change.
        if cls.password_hasher.check_needs_rehash(
            user.password_hash
        ):
            user.password_hash = cls.password_hasher.hash(password)
            db.session.commit()

        return user, None

    @staticmethod
    def get_user_by_id(user_id):

        return db.session.get(User, user_id)