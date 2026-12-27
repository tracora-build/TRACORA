import hashlib
import secrets

from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher

from app.extensions import db
from app.models.user import User
from app.models.password_reset import PasswordReset


class PasswordResetService:

    TOKEN_EXPIRY_MINUTES = 15

    password_hasher = PasswordHasher(
        time_cost=3,
        memory_cost=65536,
        parallelism=4,
        hash_len=32,
        salt_len=16
    )

    @staticmethod
    def validate_password(password):
        if not password or len(password) < 12:
            raise ValueError(
                "Password must contain at least 12 characters."
            )

        if len(password.encode("utf-8")) > 1024:
            raise ValueError("Password is too long.")

    @staticmethod
    def hash_token(token):
        return hashlib.sha256(
            token.encode("utf-8")
        ).hexdigest()

    @staticmethod
    def create_reset_request(email):
        if not email:
            raise ValueError("Email is required.")

        user = User.query.filter_by(
            email=email.strip().lower(),
            is_active=True
        ).first()

        if not user:
            return None

        now = datetime.now(timezone.utc)

        try:
            PasswordReset.query.filter_by(
                user_id=user.user_id,
                is_used=False
            ).update({
                "is_used": True,
                "used_at": now
            })

            raw_token = secrets.token_urlsafe(32)

            reset_record = PasswordReset(
                user_id=user.user_id,
                token_hash=PasswordResetService.hash_token(raw_token),
                expires_at=now + timedelta(minutes=15)
            )

            db.session.add(reset_record)
            db.session.commit()

            return raw_token

        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def reset_password(token, new_password):
        if not token:
            raise ValueError("Reset token is required.")

        PasswordResetService.validate_password(new_password)

        token_hash = PasswordResetService.hash_token(token)

        try:
            reset_record = PasswordReset.query.filter_by(
                token_hash=token_hash,
                is_used=False
            ).with_for_update().first()

            if not reset_record:
                raise ValueError("Invalid or already used reset token.")

            now = datetime.now(timezone.utc)
            expires_at = reset_record.expires_at

            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)

            if now >= expires_at:
                reset_record.is_used = True
                reset_record.used_at = now
                db.session.commit()
                raise ValueError("Password reset token has expired.")

            user = db.session.get(User, reset_record.user_id)

            if not user or not user.is_active:
                raise ValueError("User account is unavailable.")

            user.password_hash = (
                PasswordResetService.password_hasher.hash(new_password)
            )

            reset_record.is_used = True
            reset_record.used_at = now

            PasswordReset.query.filter(
                PasswordReset.user_id == user.user_id,
                PasswordReset.reset_id != reset_record.reset_id,
                PasswordReset.is_used.is_(False)
            ).update({
                "is_used": True,
                "used_at": now
            })

            db.session.commit()
            return True

        except ValueError:
            raise

        except Exception:
            db.session.rollback()
            raise