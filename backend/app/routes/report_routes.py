"""PDF investigation reports."""
from __future__ import annotations

from flask import Blueprint, Response

from ..extensions import limiter
from ..services import report_service
from ..utils.auth import auth_required, current_user
from ..utils.responses import success
from ..utils.validation import F, json_body, query_args

bp = Blueprint("reports", __name__)


@bp.get("/cases/<uuid:case_id>/report.pdf")
@limiter.limit("20 per hour")
@auth_required("reports:generate")
def case_report(case_id):
    args = query_args({"verify": F("bool")})
    pdf, data, seal = report_service.generate_report(current_user(), case_id, verify=args.get("verify", True))
    filename = f"{data['case']['case_number']}-report.pdf"
    response = Response(pdf, mimetype="application/pdf")
    response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    response.headers["X-Report-Id"] = data["report_id"]
    response.headers["X-Report-Content-SHA256"] = seal["content_sha256"]
    response.headers["X-Report-Signature-Key-Id"] = seal["key_id"]
    response.headers["X-Report-Signature"] = seal["signature"]
    return response


@bp.post("/reports/verify")
@auth_required("reports:generate")
def verify_seal():
    data = json_body({"content_sha256": F(required=True, pattern=r"^[0-9a-f]{64}$"),
                      "key_id": F(required=True, max_len=64), "signature": F(required=True, max_len=200)})
    valid = report_service.verify_seal(data["content_sha256"], data["key_id"], data["signature"])
    return success({"valid": valid}, "Seal is authentic." if valid else "Seal is NOT valid.")
