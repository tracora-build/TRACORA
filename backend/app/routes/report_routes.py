from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.services.report_service import ReportService

report_bp = Blueprint(
    "reports",
    __name__,
    url_prefix="/api/reports"
)


def current_user_id():
    return int(get_jwt_identity())


def serialize_report(report):
    return {
        "report_id": report.report_id,
        "case_id": report.case_id,
        "generated_by": report.generated_by,
        "report_title": report.report_title,
        "report_type": report.report_type,
        "file_format": report.file_format,
        "report_status": report.report_status,
        "file_path": report.file_path,
        "created_at": (
            report.created_at.isoformat()
            if report.created_at else None
        ),
        "generated_at": (
            report.generated_at.isoformat()
            if report.generated_at else None
        )
    }


@report_bp.route("/cases/<int:case_id>", methods=["POST"])
@jwt_required()
def generate_report(case_id):
    try:
        data = request.get_json(silent=True) or {}

        report = ReportService.generate_forensic_report(
            case_id=case_id,
            user_id=current_user_id(),
            report_title=data.get("report_title"),
            report_type=data.get("report_type", "CASE_SUMMARY")
        )

        return jsonify({
            "status": "success",
            "message": "Forensic report generated",
            "report": serialize_report(report)
        }), 201

    except ValueError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Report generation failed"
        }), 500


@report_bp.route("/cases/<int:case_id>", methods=["GET"])
@jwt_required()
def get_case_reports(case_id):
    try:
        reports = ReportService.get_case_reports(
            case_id=case_id,
            user_id=current_user_id()
        )

        return jsonify({
            "status": "success",
            "reports": [
                serialize_report(report)
                for report in reports
            ]
        }), 200

    except ValueError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 403

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to retrieve reports"
        }), 500


@report_bp.route("/<int:report_id>/download", methods=["GET"])
@jwt_required()
def download_report(report_id):
    try:
        signed_url = ReportService.get_report_download_url(
            report_id=report_id,
            user_id=current_user_id()
        )

        return jsonify({
            "status": "success",
            "download_url": signed_url
        }), 200

    except ValueError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 404

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to generate report download URL"
        }), 500