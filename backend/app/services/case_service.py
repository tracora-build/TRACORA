import uuid

from app.extensions import db
from app.models.case import Case
from app.models.case_investigator import CaseInvestigator


class CaseService:

    @staticmethod
    def create_case(user_id, title, description, case_type):
        """Create a new investigation case."""

        if not title or not title.strip():
            raise ValueError("Case title is required.")

        if not case_type or not case_type.strip():
            raise ValueError("Case type is required.")

        title = title.strip()
        description = description.strip() if description else None
        case_type = case_type.strip().upper()

        case_number = f"TRC-{uuid.uuid4().hex[:10].upper()}"

        try:
            case = Case(
                case_number=case_number,
                title=title,
                description=description,
                case_type=case_type,
                status="OPEN",
                created_by=user_id
            )

            db.session.add(case)
            db.session.flush()

            membership = CaseInvestigator(
                case_id=case.case_id,
                user_id=user_id,
                role="LEAD_INVESTIGATOR",
                invitation_status="ACCEPTED"
            )

            db.session.add(membership)
            db.session.commit()

            return case

        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def get_case(case_id, user_id):
        """Retrieve a case only if the investigator is an active member."""

        membership = CaseInvestigator.query.filter_by(
            case_id=case_id,
            user_id=user_id,
            invitation_status="ACCEPTED"
        ).first()

        if not membership:
            return None

        return db.session.get(Case, case_id)

    @staticmethod
    def get_user_cases(user_id):
        """Return cases where the investigator is an accepted member."""

        memberships = CaseInvestigator.query.filter_by(
            user_id=user_id,
            invitation_status="ACCEPTED"
        ).all()

        case_ids = [membership.case_id for membership in memberships]

        if not case_ids:
            return []

        return Case.query.filter(
            Case.case_id.in_(case_ids)
        ).order_by(Case.created_at.desc()).all()

    @staticmethod
    def update_case(case_id, user_id, title=None, description=None,
                    case_type=None):
        """Allow only the case creator to update case details."""

        case = db.session.get(Case, case_id)

        if not case:
            return None

        if case.created_by != user_id:
            raise PermissionError(
                "Only the case creator can update case details."
            )

        if title is not None:
            if not title.strip():
                raise ValueError("Case title cannot be empty.")
            case.title = title.strip()

        if description is not None:
            case.description = description.strip()

        if case_type is not None:
            if not case_type.strip():
                raise ValueError("Case type cannot be empty.")
            case.case_type = case_type.strip().upper()

        try:
            db.session.commit()
            return case

        except Exception:
            db.session.rollback()
            raise