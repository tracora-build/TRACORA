from datetime import datetime, timedelta, timezone

from app.extensions import db
from app.models.retention_policy import RetentionPolicy
from app.models.evidence import Evidence
from app.models.case import Case


class RetentionService:

    @staticmethod
    def create_policy(
        user_id,
        policy_name,
        retention_period_days=None,
        case_id=None,
        evidence_id=None
    ):
        if not policy_name or not policy_name.strip():
            raise ValueError("Policy name is required.")

        if (case_id is None) == (evidence_id is None):
            raise ValueError("Specify exactly one case or evidence.")

        if retention_period_days is not None:
            if not isinstance(retention_period_days, int) or retention_period_days <= 0:
                raise ValueError("Invalid retention period.")

        if case_id is not None:
            target = Case.query.filter_by(
                case_id=case_id,
                created_by=user_id
            ).first()
        else:
            target = Evidence.query.filter_by(
                evidence_id=evidence_id,
                owner_id=user_id
            ).first()

        if not target:
            raise ValueError("Target not found or access denied.")

        now = datetime.now(timezone.utc)

        policy = RetentionPolicy(
            case_id=case_id,
            evidence_id=evidence_id,
            policy_name=policy_name.strip(),
            retention_period_days=retention_period_days,
            retain_until=(
                now + timedelta(days=retention_period_days)
                if retention_period_days else None
            ),
            legal_hold=False,
            hold_reason=None,
            created_by=user_id,
            status="ACTIVE"
        )

        db.session.add(policy)
        db.session.commit()
        return policy

    @staticmethod
    def apply_legal_hold(policy_id, user_id, reason=None):
        policy = RetentionPolicy.query.filter_by(
            policy_id=policy_id,
            created_by=user_id,
            status="ACTIVE"
        ).first()

        if not policy:
            raise ValueError("Active policy not found.")

        policy.legal_hold = True
        policy.hold_reason = reason

        db.session.commit()
        return policy

    @staticmethod
    def release_legal_hold(policy_id, user_id):
        policy = RetentionPolicy.query.filter_by(
            policy_id=policy_id,
            created_by=user_id,
            status="ACTIVE"
        ).first()

        if not policy:
            raise ValueError("Active policy not found.")

        policy.legal_hold = False
        policy.hold_reason = None

        db.session.commit()
        return policy

    @staticmethod
    def check_deletion_allowed(case_id=None, evidence_id=None):
        if (case_id is None) == (evidence_id is None):
            raise ValueError("Specify exactly one target.")

        query = RetentionPolicy.query.filter_by(status="ACTIVE")

        if case_id is not None:
            query = query.filter_by(case_id=case_id)
        else:
            query = query.filter_by(evidence_id=evidence_id)

        now = datetime.now(timezone.utc)

        for policy in query.all():
            if policy.legal_hold:
                return False

            if policy.retain_until:
                expiry = policy.retain_until

                if expiry.tzinfo is None:
                    expiry = expiry.replace(tzinfo=timezone.utc)

                if expiry > now:
                    return False

        return True

    @staticmethod
    def get_policies(user_id):
        return RetentionPolicy.query.filter_by(
            created_by=user_id
        ).order_by(
            RetentionPolicy.created_at.desc()
        ).all()

    @staticmethod
    def deactivate_policy(policy_id, user_id):
        policy = RetentionPolicy.query.filter_by(
            policy_id=policy_id,
            created_by=user_id,
            status="ACTIVE"
        ).first()

        if not policy:
            raise ValueError("Active policy not found.")

        if policy.legal_hold:
            raise ValueError("Cannot deactivate policy under legal hold.")

        policy.status = "INACTIVE"
        db.session.commit()
        return policy