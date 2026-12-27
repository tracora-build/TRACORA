from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.extensions import db
from app.models.case import Case
from app.models.case_investigator import CaseInvestigator
from app.models.user import User


class CaseInvitationService:

    @staticmethod
    def invite_investigator(case_id, invited_user_id, requesting_user_id):
        """Invite an investigator to an existing case."""

        case = db.session.get(Case, case_id)

        if not case:
            raise ValueError("Case not found.")

        if case.created_by != requesting_user_id:
            raise PermissionError(
                "Only the case creator can invite investigators."
            )

        if invited_user_id == requesting_user_id:
            raise ValueError("You cannot invite yourself.")

        invited_user = db.session.get(User, invited_user_id)

        if (
            not invited_user
            or not invited_user.is_active
            or not invited_user.is_email_verified
        ):
            raise ValueError(
                "Investigator account is unavailable or unverified."
            )

        existing = CaseInvestigator.query.filter_by(
            case_id=case_id,
            user_id=invited_user_id
        ).first()

        if existing:
            if existing.invitation_status == "PENDING":
                raise ValueError("Invitation is already pending.")

            if existing.invitation_status == "ACCEPTED":
                raise ValueError("Investigator is already a case member.")

            if existing.invitation_status == "REJECTED":
                existing.invitation_status = "PENDING"
                existing.role = "INVESTIGATOR"
                db.session.commit()
                return existing

        invitation = CaseInvestigator(
            case_id=case_id,
            user_id=invited_user_id,
            role="INVESTIGATOR",
            invitation_status="PENDING"
        )

        try:
            db.session.add(invitation)
            db.session.commit()
            return invitation

        except IntegrityError:
            db.session.rollback()
            raise ValueError("An invitation already exists.")

        except SQLAlchemyError:
            db.session.rollback()
            raise

    @staticmethod
    def get_pending_invitations(user_id):
        """Get all pending invitations received by an investigator."""

        return CaseInvestigator.query.filter_by(
            user_id=user_id,
            invitation_status="PENDING"
        ).order_by(
            CaseInvestigator.joined_at.desc()
        ).all()

    @staticmethod
    def respond_to_invitation(membership_id, user_id, response):
        """Accept or reject an invitation belonging to the user."""

        if response not in ("ACCEPTED", "REJECTED"):
            raise ValueError("Response must be ACCEPTED or REJECTED.")

        try:
            invitation = CaseInvestigator.query.filter_by(
                membership_id=membership_id,
                user_id=user_id,
                invitation_status="PENDING"
            ).with_for_update().first()

            if not invitation:
                raise ValueError(
                    "Pending invitation not found."
                )

            invitation.invitation_status = response
            db.session.commit()

            return invitation

        except SQLAlchemyError:
            db.session.rollback()
            raise