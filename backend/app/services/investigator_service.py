from app.extensions import db
from app.models.user import User


class InvestigatorService:

    @staticmethod
    def get_investigator(user_id):
        """Retrieve an investigator using their ID."""

        user = db.session.get(User, user_id)

        if not user:
            return None

        return {
            "user_id": user.user_id,
            "full_name": user.full_name,
            "email": user.email,
            "is_email_verified": user.is_email_verified,
            "is_active": user.is_active,
            "created_at": user.created_at.isoformat()
        }

    @staticmethod
    def search_investigators(search_term):
        """Search active, verified investigators by name or email."""

        if not search_term or not search_term.strip():
            return []

        search_term = search_term.strip()

        investigators = User.query.filter(
            User.is_active.is_(True),
            User.is_email_verified.is_(True),
            db.or_(
                User.full_name.ilike(f"%{search_term}%"),
                User.email.ilike(f"%{search_term}%")
            )
        ).order_by(User.full_name.asc()).limit(50).all()

        return [
            {
                "user_id": user.user_id,
                "full_name": user.full_name,
                "email": user.email
            }
            for user in investigators
        ]

    @staticmethod
    def deactivate_investigator(user_id, requesting_user_id):
        """Allow an investigator to deactivate their own account."""

        if user_id != requesting_user_id:
            raise PermissionError(
                "You can only deactivate your own account."
            )

        user = db.session.get(User, user_id)

        if not user:
            return False

        if not user.is_active:
            return True

        try:
            user.is_active = False
            db.session.commit()
            return True

        except Exception:
            db.session.rollback()
            raise