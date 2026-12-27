from datetime import datetime, timezone

from app.extensions import db
from app.models.evidence import Evidence
from app.models.evidence_share import EvidenceShare
from app.models.case_investigator import CaseInvestigator


class SharingService:

    @staticmethod
    def grant_access(
        evidence_id,
        owner_id,
        shared_with_user_id,
        can_view=True,
        can_download=False,
        expires_at=None
    ):
        if owner_id == shared_with_user_id:
            raise ValueError("Cannot share evidence with yourself.")

        if not isinstance(can_view, bool) or not isinstance(can_download, bool):
            raise ValueError("Permissions must be boolean.")

        if not can_view and can_download:
            raise ValueError("Download requires view permission.")

        evidence = Evidence.query.filter_by(
            evidence_id=evidence_id,
            owner_id=owner_id,
            status="ACTIVE"
        ).first()

        if not evidence:
            raise ValueError("Evidence not found or ownership denied.")

        receiver_membership = CaseInvestigator.query.filter_by(
            case_id=evidence.case_id,
            user_id=shared_with_user_id,
            invitation_status="ACCEPTED"
        ).first()

        if not receiver_membership:
            raise ValueError("Receiver is not an accepted case investigator.")

        now = datetime.now(timezone.utc)

        if expires_at:
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=timezone.utc)

            if expires_at <= now:
                raise ValueError("Expiry must be in the future.")

        existing = EvidenceShare.query.filter_by(
            evidence_id=evidence_id,
            shared_with_user_id=shared_with_user_id
        ).first()

        if existing:
            if existing.status == "ACTIVE" and existing.revoked_at is None:
                raise ValueError("Access already exists.")

            existing.owner_id = owner_id
            existing.can_view = can_view
            existing.can_download = can_download
            existing.granted_at = now
            existing.expires_at = expires_at
            existing.revoked_at = None
            existing.status = "ACTIVE"

            db.session.commit()
            return existing

        share = EvidenceShare(
            evidence_id=evidence_id,
            owner_id=owner_id,
            shared_with_user_id=shared_with_user_id,
            can_view=can_view,
            can_download=can_download,
            granted_at=now,
            expires_at=expires_at,
            status="ACTIVE"
        )

        db.session.add(share)
        db.session.commit()

        return share

    @staticmethod
    def check_permission(evidence_id, user_id, action="view"):

        if action not in ("view", "download"):
            return False

        evidence = Evidence.query.filter_by(
            evidence_id=evidence_id,
            status="ACTIVE"
        ).first()

        if not evidence:
            return False

        if evidence.owner_id == user_id:
            return True

        membership = CaseInvestigator.query.filter_by(
            case_id=evidence.case_id,
            user_id=user_id,
            invitation_status="ACCEPTED"
        ).first()

        if not membership:
            return False

        share = EvidenceShare.query.filter_by(
            evidence_id=evidence_id,
            shared_with_user_id=user_id,
            status="ACTIVE"
        ).first()

        if not share or share.revoked_at is not None:
            return False

        now = datetime.now(timezone.utc)

        if share.expires_at:
            expiry = share.expires_at

            if expiry.tzinfo is None:
                expiry = expiry.replace(tzinfo=timezone.utc)

            if expiry <= now:
                share.status = "EXPIRED"
                db.session.commit()
                return False

        if action == "view":
            return share.can_view

        return share.can_view and share.can_download

    @staticmethod
    def revoke_access(evidence_id, owner_id, shared_with_user_id):

        share = EvidenceShare.query.filter_by(
            evidence_id=evidence_id,
            owner_id=owner_id,
            shared_with_user_id=shared_with_user_id,
            status="ACTIVE"
        ).first()

        if not share or share.revoked_at is not None:
            raise ValueError("Active sharing permission not found.")

        share.status = "REVOKED"
        share.revoked_at = datetime.now(timezone.utc)

        db.session.commit()
        return share

    @staticmethod
    def update_permission(
        evidence_id,
        owner_id,
        shared_with_user_id,
        can_view,
        can_download
    ):

        if not isinstance(can_view, bool) or not isinstance(can_download, bool):
            raise ValueError("Permissions must be boolean.")

        if not can_view and can_download:
            raise ValueError("Download requires view permission.")

        share = EvidenceShare.query.filter_by(
            evidence_id=evidence_id,
            owner_id=owner_id,
            shared_with_user_id=shared_with_user_id,
            status="ACTIVE"
        ).first()

        if not share or share.revoked_at is not None:
            raise ValueError("Active sharing permission not found.")

        share.can_view = can_view
        share.can_download = can_download

        db.session.commit()
        return share