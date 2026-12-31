"""Audit trail: search, verification, checkpoints and signed export."""
from __future__ import annotations

from flask import Blueprint, request

from ..errors import ValidationError
from ..extensions import limiter
from ..models import AuditCheckpoint, AuditLog
from ..models.audit_log import AUDIT_CATEGORIES
from ..services import audit_service
from ..utils.auth import auth_required, current_user
from ..utils.responses import paginate, success
from ..utils.validation import F, query_args

bp = Blueprint("audit", __name__)


@bp.get("/audit/logs")
@auth_required("audit:read")
def logs():
    args = query_args({"actor_id": F("uuid"), "category": F(choices=AUDIT_CATEGORIES), "event_type": F(max_len=64),
                       "outcome": F(choices=("success", "failure", "denied")), "case_id": F("uuid"),
                       "since": F("datetime"), "until": F("datetime")})
    query = audit_service.query_entries(**args).order_by(AuditLog.id.desc())
    return success(paginate(query, lambda e: e.to_dict(), default_per_page=50))


@bp.get("/audit/verify")
@limiter.limit("6 per minute")
@auth_required("audit:verify")
def verify():
    result = audit_service.verify_chain()
    audit_service.record("audit.verified", category="audit", actor_id=current_user().id,
                         details={"valid": result["valid"], "entries_checked": result["entries_checked"]})
    from ..extensions import db
    db.session.commit()
    return success(result, "Audit chain intact." if result["valid"] else "AUDIT CHAIN VERIFICATION FAILED.")


@bp.post("/audit/checkpoints")
@auth_required("audit:checkpoint")
def create_checkpoint():
    checkpoint = audit_service.create_checkpoint(current_user().id)
    if checkpoint is None:
        return success(None, "The audit log is empty.")
    return success(checkpoint.to_dict(), "Checkpoint signed.", 201)


@bp.get("/audit/checkpoints")
@auth_required("audit:read")
def checkpoints():
    return success(paginate(AuditCheckpoint.query.order_by(AuditCheckpoint.id.desc()), lambda c: c.to_dict()))


@bp.get("/audit/export")
@limiter.limit("6 per hour")
@auth_required("audit:export", step_up=True)
def export():
    try:
        from_id = int(request.args.get("from_id", 1))
        limit = int(request.args.get("limit", 1000))
    except ValueError as exc:
        raise ValidationError(details={"query": "from_id and limit must be integers."}) from exc
    if from_id < 1 or limit < 1:
        raise ValidationError(details={"query": "from_id and limit must be positive."})
    return success(audit_service.export_bundle(current_user().id, from_id=from_id, limit=limit),
                   "Signed audit export generated.")
