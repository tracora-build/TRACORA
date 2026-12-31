"""Evidence acquisition (multipart upload)."""
from __future__ import annotations

from flask import Blueprint, request

from ..errors import ValidationError
from ..extensions import limiter
from ..services import acquisition_service
from ..utils.auth import auth_required, current_user
from ..utils.responses import created
from ..utils.validation import F, validate

bp = Blueprint("acquisition", __name__)

FIELDS = {
    "title": F(min_len=1, max_len=255), "description": F(max_len=10000),
    "source_device": F(max_len=255), "acquisition_method": F(max_len=255), "acquisition_tool": F(max_len=255),
    "tool_version": F(max_len=64), "collection_location": F(max_len=255), "collected_at": F("datetime"),
    "notes": F(max_len=10000),
}
DERIVATIVE_FIELDS = {**FIELDS, "derivation_note": F(required=True, min_len=3, max_len=2000)}


def _upload():
    if not request.mimetype or not request.mimetype.startswith("multipart/form-data"):
        raise ValidationError("Use multipart/form-data with a 'file' part.", code="unsupported_media_type",
                              status_code=415)
    if set(request.files) - {"file"}:
        raise ValidationError(details={"file": "Only a single 'file' part is accepted."})
    return request.files.get("file")


@bp.post("/cases/<uuid:case_id>/acquisitions")
@limiter.limit("60 per hour")
@auth_required("evidence:acquire")
def acquire(case_id):
    upload = _upload()
    fields = validate(request.form.to_dict(), FIELDS)
    evidence = acquisition_service.acquire_evidence(current_user(), case_id, upload, fields)
    return created(evidence.to_dict(), "Evidence acquired and sealed in the vault.")


@bp.post("/evidence/<uuid:evidence_id>/derivatives")
@limiter.limit("60 per hour")
@auth_required("evidence:acquire")
def derive(evidence_id):
    upload = _upload()
    fields = validate(request.form.to_dict(), DERIVATIVE_FIELDS)
    evidence = acquisition_service.create_derivative(current_user(), evidence_id, upload, fields)
    return created(evidence.to_dict(), "Derivative evidence registered; the original is unchanged.")
