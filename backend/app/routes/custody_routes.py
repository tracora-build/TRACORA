"""Chain-of-custody read endpoints (history is append-only; there is deliberately no write API)."""
from __future__ import annotations

from flask import Blueprint

from ..models import ChainOfCustody
from ..services import case_service, custody_service, evidence_service
from ..utils.auth import auth_required, current_user
from ..utils.responses import paginate, success

bp = Blueprint("custody", __name__)


@bp.get("/evidence/<uuid:evidence_id>/custody")
@auth_required()
def evidence_custody(evidence_id):
    evidence, _ = evidence_service.load_evidence(current_user(), evidence_id, "custody:read")
    query = custody_service.history_query(evidence.id).order_by(ChainOfCustody.sequence)
    return success(paginate(query, lambda e: e.to_dict(), default_per_page=50))


@bp.get("/evidence/<uuid:evidence_id>/custody/verify")
@auth_required()
def verify_custody(evidence_id):
    evidence, _ = evidence_service.load_evidence(current_user(), evidence_id, "custody:read")
    return success(custody_service.verify_chain(evidence.id))


@bp.get("/cases/<uuid:case_id>/custody")
@auth_required()
def case_custody(case_id):
    case_service.authorize_case(current_user(), case_id, "custody:read")
    query = ChainOfCustody.query.filter(ChainOfCustody.case_id == case_id).order_by(ChainOfCustody.id.desc())
    return success(paginate(query, lambda e: e.to_dict(), default_per_page=50))
