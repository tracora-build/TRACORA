"""Evidence retrieval, status management, integrity verification and signed download URLs."""
from __future__ import annotations

from flask import Blueprint

from ..models.evidence import EVIDENCE_STATUSES
from ..services import evidence_service as svc
from ..utils.auth import auth_required, current_session, current_user, has_recent_step_up
from ..utils.responses import paginate, success
from ..utils.validation import F, json_body, query_args

bp = Blueprint("evidence", __name__)


@bp.get("/cases/<uuid:case_id>/evidence")
@auth_required()
def list_evidence(case_id):
    args = query_args({"status": F(choices=EVIDENCE_STATUSES), "q": F(max_len=100), "is_derivative": F("bool"),
                       "custodian_id": F("uuid")})
    query = svc.list_query(current_user(), case_id, status=args.get("status"), q=args.get("q"),
                           is_derivative=args.get("is_derivative"), custodian_id=args.get("custodian_id"))
    return success(paginate(query, lambda e: e.to_dict()))


@bp.get("/evidence/<uuid:evidence_id>")
@auth_required()
def get_evidence(evidence_id):
    evidence, access = svc.load_evidence(current_user(), evidence_id, "evidence:read")
    data = evidence.to_dict()
    data["my_case_role"] = access.role
    return success(data)


@bp.patch("/evidence/<uuid:evidence_id>")
@auth_required()
def update_evidence(evidence_id):
    data = json_body({"title": F(min_len=1, max_len=255), "description": F(max_len=10000)}, partial=True)
    return success(svc.update_details(current_user(), evidence_id, data).to_dict(), "Evidence updated.")


@bp.patch("/evidence/<uuid:evidence_id>/status")
@auth_required()
def change_status(evidence_id):
    data = json_body({"status": F(required=True), "reason": F(required=True, min_len=3, max_len=1000)})
    evidence = svc.change_status(current_user(), evidence_id, data["status"], data["reason"],
                                 step_up_ok=has_recent_step_up(current_session()))
    return success(evidence.to_dict(), "Evidence status updated.")


@bp.post("/evidence/<uuid:evidence_id>/verify")
@auth_required()
def verify(evidence_id):
    result = svc.verify_integrity(current_user(), evidence_id)
    return success(result, "Integrity verified." if result["ok"] else "INTEGRITY VERIFICATION FAILED.")


@bp.get("/evidence/<uuid:evidence_id>/download-url")
@auth_required()
def download_url(evidence_id):
    return success(svc.issue_download_url(current_user(), evidence_id), "Short-lived download URL issued.")


@bp.get("/evidence/<uuid:evidence_id>/derivatives")
@auth_required()
def derivatives(evidence_id):
    return success(paginate(svc.derivatives_query(current_user(), evidence_id), lambda e: e.to_dict()))
