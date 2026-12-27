import hashlib
import json
from datetime import datetime, timezone

from sqlalchemy import func

from app.extensions import db
from app.models.audit_log import AuditLog
from app.models.audit_checkpoint import AuditCheckpoint


class AuditService:

    @staticmethod
    def _canonical_json(data):
        return json.dumps(
            data,
            sort_keys=True,
            separators=(",", ":"),
            default=str
        )

    @staticmethod
    def _calculate_log_hash(data):
        return hashlib.sha256(
            AuditService._canonical_json(data).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def log_event(
        user_id,
        action,
        case_id=None,
        evidence_id=None,
        result="SUCCESS",
        ip_address=None,
        details=None
    ):
        try:
            latest = (
                AuditLog.query
                .order_by(AuditLog.log_id.desc())
                .with_for_update()
                .first()
            )

            previous_hash = (
                latest.current_hash if latest else "GENESIS"
            )

            timestamp = datetime.now(timezone.utc)

            description = details

            payload = {
                "user_id": user_id,
                "case_id": case_id,
                "evidence_id": evidence_id,
                "action": action,
                "timestamp": timestamp.isoformat(),
                "result": result,
                "ip_address": ip_address,
                "description": description,
                "previous_hash": previous_hash
            }

            current_hash = AuditService._calculate_log_hash(payload)

            log = AuditLog(
                user_id=user_id,
                case_id=case_id,
                evidence_id=evidence_id,
                action=action,
                timestamp=timestamp,
                result=result,
                ip_address=ip_address,
                description=description,
                previous_hash=previous_hash,
                current_hash=current_hash
            )

            db.session.add(log)
            db.session.commit()

            return log

        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def get_evidence_history(evidence_id):
        return AuditLog.query.filter_by(
            evidence_id=evidence_id
        ).order_by(
            AuditLog.log_id.asc()
        ).all()

    @staticmethod
    def get_case_history(case_id):
        return AuditLog.query.filter_by(
            case_id=case_id
        ).order_by(
            AuditLog.log_id.asc()
        ).all()

    @staticmethod
    def verify_chain():
        logs = AuditLog.query.order_by(
            AuditLog.log_id.asc()
        ).all()

        expected_previous_hash = "GENESIS"

        for log in logs:

            timestamp = log.timestamp

            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=timezone.utc)

            payload = {
                "user_id": log.user_id,
                "case_id": log.case_id,
                "evidence_id": log.evidence_id,
                "action": log.action,
                "timestamp": timestamp.isoformat(),
                "result": log.result,
                "ip_address": log.ip_address,
                "description": log.description,
                "previous_hash": log.previous_hash
            }

            calculated_hash = AuditService._calculate_log_hash(payload)

            if log.previous_hash != expected_previous_hash:
                return False

            if log.current_hash != calculated_hash:
                return False

            expected_previous_hash = log.current_hash

        return True

    @staticmethod
    def create_checkpoint(case_id=None):

        query = AuditLog.query.order_by(AuditLog.log_id.asc())

        if case_id is not None:
            query = query.filter_by(case_id=case_id)

        logs = query.all()

        if not logs:
            raise ValueError("Cannot create checkpoint without audit logs.")

        latest_checkpoint_query = AuditCheckpoint.query.order_by(
            AuditCheckpoint.checkpoint_id.desc()
        )

        if case_id is not None:
            latest_checkpoint_query = latest_checkpoint_query.filter_by(
                case_id=case_id
            )

        previous_checkpoint = latest_checkpoint_query.first()

        checkpoint_data = [
            {
                "log_id": log.log_id,
                "current_hash": log.current_hash
            }
            for log in logs
        ]

        checkpoint_hash = AuditService._calculate_log_hash(
            checkpoint_data
        )

        checkpoint = AuditCheckpoint(
            case_id=case_id,
            first_log_id=logs[0].log_id,
            last_log_id=logs[-1].log_id,
            total_logs=len(logs),
            checkpoint_hash=checkpoint_hash,
            previous_checkpoint_hash=(
                previous_checkpoint.checkpoint_hash
                if previous_checkpoint else None
            ),
            created_at=datetime.now(timezone.utc),
            verification_status="PENDING"
        )

        db.session.add(checkpoint)
        db.session.commit()

        return checkpoint

    @staticmethod
    def verify_checkpoint(checkpoint_id):

        checkpoint = db.session.get(
            AuditCheckpoint,
            checkpoint_id
        )

        if not checkpoint:
            raise ValueError("Checkpoint not found.")

        query = AuditLog.query.order_by(AuditLog.log_id.asc())

        if checkpoint.case_id is not None:
            query = query.filter_by(case_id=checkpoint.case_id)

        logs = query.all()

        if not logs:
            return False

        if len(logs) != checkpoint.total_logs:
            return False

        if logs[0].log_id != checkpoint.first_log_id:
            return False

        if logs[-1].log_id != checkpoint.last_log_id:
            return False

        checkpoint_data = [
            {
                "log_id": log.log_id,
                "current_hash": log.current_hash
            }
            for log in logs
        ]

        calculated_hash = AuditService._calculate_log_hash(
            checkpoint_data
        )

        verified = (
            calculated_hash == checkpoint.checkpoint_hash
        )

        checkpoint.verification_status = (
            "VERIFIED" if verified else "FAILED"
        )

        db.session.commit()

        return verified