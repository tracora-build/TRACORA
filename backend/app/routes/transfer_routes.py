"""Evidence custody transfers."""
from __future__ import annotations

from flask import Blueprint

from ..models.evidence_transfer import TRANSFER_STATUSES
from ..services import transfer_service as svc
from ..utils.auth import auth_required, current_user
from ..utils.responses import created, paginate, success
from ..utils.validation import F, json_body, query_args

bp = Blueprint("transfers", __name__)


@bp.post("/evidence/<uuid:evidence_id>/transfers")
@auth_required()
def offer(evidence_id):
    data = json_body({"to_user_id": F("uuid", required=True), "reason": F(required=True, min_len=3, max_len=1000)})
    transfer = svc.create_transfer(current_user(), evidence_id, kind="push", to_user_id=data["to_user_id"],
                                   reason=data["reason"])
    return created(transfer.to_dict(), "Transfer initiated; awaiting the recipient's acceptance.")


@bp.post("/evidence/<uuid:evidence_id>/transfer-requests")
@auth_required()
def request_custody(evidence_id):
    data = json_body({"reason": F(required=True, min_len=3, max_len=1000)})
    transfer = svc.create_transfer(current_user(), evidence_id, kind="pull", to_user_id=None, reason=data["reason"])
    return created(transfer.to_dict(), "Transfer requested; awaiting the custodian's decision.")


@bp.get("/evidence/<uuid:evidence_id>/transfers")
@auth_required()
def history(evidence_id):
    return success(paginate(svc.evidence_transfers_query(current_user(), evidence_id), lambda t: t.to_dict()))


@bp.get("/transfers")
@auth_required()
def mine():
    args = query_args({"direction": F(choices=("incoming", "outgoing", "all")), "status": F(choices=TRANSFER_STATUSES)})
    query = svc.my_transfers_query(current_user(), direction=args.get("direction", "all"), status=args.get("status"))
    return success(paginate(query, lambda t: t.to_dict()))


@bp.post("/transfers/<uuid:transfer_id>/accept")
@auth_required()
def accept(transfer_id):
    data = json_body({"note": F(max_len=1000, nullable=True)}, allow_empty=True)
    return success(svc.respond(current_user(), transfer_id, accept=True, note=data.get("note")).to_dict(),
                   "Transfer accepted; custody updated.")


@bp.post("/transfers/<uuid:transfer_id>/reject")
@auth_required()
def reject(transfer_id):
    data = json_body({"note": F(max_len=1000, nullable=True)}, allow_empty=True)
    return success(svc.respond(current_user(), transfer_id, accept=False, note=data.get("note")).to_dict(),
                   "Transfer rejected.")


@bp.post("/transfers/<uuid:transfer_id>/cancel")
@auth_required()
def cancel(transfer_id):
    return success(svc.cancel(current_user(), transfer_id).to_dict(), "Transfer cancelled.")
