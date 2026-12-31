"""Investigation PDF reports (ReportLab) with integrity results and an Ed25519 authenticity seal.

The seal covers the *canonical JSON of the report data* (not the PDF bytes, which embed layout
metadata). Anyone holding the public key can recompute the content hash from the report data
and check the signature (``POST /api/v1/reports/verify``).
"""
from __future__ import annotations

import io
import uuid
from xml.sax.saxutils import escape

from flask import current_app
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..extensions import db
from ..models import CaseMembership, ChainOfCustody, User
from ..utils.hashing import canonical_json, sha256_hex
from ..utils.security import utcnow
from . import audit_service, case_service, custody_service, evidence_service

SIGNING_PREFIX = b"tracora-report-v1|"


def _keyring():
    return current_app.extensions["tracora_signing"]


def build_report_data(user: User, case_id, *, verify: bool) -> dict:
    access = case_service.authorize_case(user, case_id, "report:generate")
    case = access.case
    can_verify = verify and "evidence:verify" in access.capabilities
    members = db.session.query(CaseMembership).filter(
        CaseMembership.case_id == case.id, CaseMembership.is_active.is_(True)).all()
    evidence_rows = []
    for evidence in evidence_service.select_evidence_for_case(case.id):
        if can_verify:
            custody_service.lock_evidence(evidence.id)
            result = evidence_service._verify_locked(user, evidence)  # noqa: SLF001 - same package
            integrity = {"source": "live_verification", "ok": result["ok"], "verified_at": result["verified_at"],
                         "actual_sha256": result["actual_sha256"]}
        else:
            integrity = {"source": "last_recorded", "ok": evidence.last_verification_ok,
                         "verified_at": evidence.last_verified_at.isoformat() if evidence.last_verified_at else None,
                         "actual_sha256": None}
        entries = custody_service.history_query(evidence.id).order_by(ChainOfCustody.sequence).all()
        chain = custody_service.verify_chain(evidence.id)
        evidence_rows.append({
            "evidence_number": evidence.evidence_number, "title": evidence.title,
            "filename": evidence.original_filename, "content_type": evidence.content_type,
            "size_bytes": evidence.size_bytes, "sha256": evidence.sha256, "status": evidence.status,
            "is_derivative": evidence.is_derivative,
            "parent_id": str(evidence.parent_id) if evidence.parent_id else None,
            "custodian": evidence.custodian.full_name, "acquired_by": evidence.acquirer.full_name,
            "acquired_at": evidence.acquired_at.isoformat(), "scan_status": evidence.scan_status,
            "integrity": integrity,
            "custody_chain_valid": chain["valid"], "custody_head_hash": chain["head_hash"],
            "custody": [{"sequence": e.sequence, "timestamp": e.created_at.isoformat(), "actor": e.actor.full_name,
                         "action": e.action, "entry_hash": e.entry_hash} for e in entries],
        })
    return {
        "report_id": str(uuid.uuid4()), "generated_at": utcnow().isoformat(),
        "generated_by": {"id": str(user.id), "name": user.full_name, "email": user.email},
        "case": {"case_number": case.case_number, "title": case.title, "description": case.description,
                 "status": case.status, "priority": case.priority, "opened_at": case.created_at.isoformat(),
                 "closed_at": case.closed_at.isoformat() if case.closed_at else None,
                 "opened_by": case.creator.full_name},
        "investigators": [{"name": m.user.full_name, "email": m.user.email, "role": m.role} for m in members],
        "evidence": evidence_rows,
        "summary": {"evidence_count": len(evidence_rows),
                    "integrity_failures": sum(1 for e in evidence_rows if e["integrity"]["ok"] is False),
                    "unverified": sum(1 for e in evidence_rows if e["integrity"]["ok"] is None),
                    "live_verification": can_verify},
    }


def seal(data: dict) -> dict:
    content_hash = sha256_hex(canonical_json(data))
    key_id, signature = _keyring().sign(SIGNING_PREFIX + content_hash.encode())
    return {"content_sha256": content_hash, "key_id": key_id, "algorithm": "Ed25519", "signature": signature}


def verify_seal(content_sha256: str, key_id: str, signature: str) -> bool:
    return _keyring().verify(key_id, SIGNING_PREFIX + content_sha256.encode(), signature)


def _p(text, style):
    return Paragraph(escape(str(text if text is not None else "-")), style)


def render_pdf(data: dict, seal_info: dict) -> bytes:
    styles = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=styles["BodyText"], fontSize=9, leading=11)
    small = ParagraphStyle("small", parent=body, fontSize=7, leading=8.5)
    mono = ParagraphStyle("mono", parent=small, fontName="Courier", fontSize=6.5, leading=8)
    h1 = ParagraphStyle("h1", parent=styles["Title"], fontSize=18)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], fontSize=12, spaceBefore=8, spaceAfter=4)
    grid = TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E8EEF4")),
                       ("VALIGN", (0, 0), (-1, -1), "TOP"), ("FONTSIZE", (0, 0), (-1, -1), 8)])
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm,
                            bottomMargin=18 * mm, title=f"TRACORA report {data['case']['case_number']}",
                            author="TRACORA", subject="Digital forensic investigation report")
    case, flow = data["case"], []
    flow += [Paragraph("TRACORA Investigation Report", h1),
             Paragraph(f"Case {escape(case['case_number'])} - {escape(case['title'])}", styles["Heading3"])]
    info = [["Report ID", data["report_id"]], ["Generated at (UTC)", data["generated_at"]],
            ["Generated by", f"{data['generated_by']['name']} <{data['generated_by']['email']}>"],
            ["Case status / priority", f"{case['status']} / {case['priority']}"], ["Opened by", case["opened_by"]],
            ["Opened at", case["opened_at"]], ["Closed at", case["closed_at"] or "-"]]
    flow.append(Table([[_p(k, body), _p(v, body)] for k, v in info], colWidths=[45 * mm, 135 * mm], style=grid))
    flow += [Paragraph("Case description", h2), _p(case["description"] or "No description.", body)]
    flow.append(Paragraph("Investigators", h2))
    rows = [[_p("Name", body), _p("Email", body), _p("Case role", body)]] + \
           [[_p(m["name"], body), _p(m["email"], body), _p(m["role"], body)] for m in data["investigators"]]
    flow.append(Table(rows, colWidths=[60 * mm, 80 * mm, 40 * mm], style=grid, repeatRows=1))
    summary = data["summary"]
    flow.append(Paragraph("Integrity summary", h2))
    flow.append(_p(f"{summary['evidence_count']} evidence item(s); {summary['integrity_failures']} integrity "
                   f"failure(s); {summary['unverified']} never verified. Verification mode: "
                   f"{'live re-hash of stored objects at generation time' if summary['live_verification'] else 'last recorded results (no live verification permission)'}.", body))
    flow.append(Paragraph("Evidence inventory", h2))
    rows = [[_p(h, body) for h in ("No.", "Title / file", "Size", "Status", "Integrity", "SHA-256")]]
    for e in data["evidence"]:
        verdict = {True: "PASS", False: "FAIL", None: "NOT VERIFIED"}[e["integrity"]["ok"]]
        rows.append([_p(e["evidence_number"], small), _p(f"{e['title']} ({e['filename']})", small),
                     _p(e["size_bytes"], small), _p(e["status"] + (" (derivative)" if e["is_derivative"] else ""), small),
                     _p(f"{verdict}\n{e['integrity']['source']}", small), _p(e["sha256"], mono)])
    if len(rows) == 1:
        rows.append([_p("-", small)] * 6)
    flow.append(Table(rows, colWidths=[24 * mm, 45 * mm, 15 * mm, 22 * mm, 24 * mm, 50 * mm], style=grid, repeatRows=1))
    flow.append(PageBreak())
    flow.append(Paragraph("Chain of custody", h1))
    for e in data["evidence"]:
        flow.append(Paragraph(f"{escape(e['evidence_number'])} - {escape(e['title'])}", h2))
        flow.append(_p(f"Current custodian: {e['custodian']} | Acquired by {e['acquired_by']} at {e['acquired_at']} | "
                       f"Custody chain verification: {'VALID' if e['custody_chain_valid'] else 'INVALID'}", small))
        rows = [[_p(h, body) for h in ("#", "Timestamp (UTC)", "Investigator", "Action", "Entry hash")]]
        rows += [[_p(c["sequence"], small), _p(c["timestamp"], small), _p(c["actor"], small), _p(c["action"], small),
                  _p(c["entry_hash"], mono)] for c in e["custody"]]
        flow.append(Table(rows, colWidths=[8 * mm, 36 * mm, 34 * mm, 32 * mm, 70 * mm], style=grid, repeatRows=1))
    flow.append(Paragraph("Report authenticity", h2))
    flow.append(_p("This report is sealed with an Ed25519 signature over the SHA-256 of its canonical data. "
                   "Verify via the TRACORA API (POST /api/v1/reports/verify) or offline with the public key.", body))
    flow.append(Table([[_p("Content SHA-256", body), _p(seal_info["content_sha256"], mono)],
                       [_p("Signature key id", body), _p(seal_info["key_id"], body)],
                       [_p("Signature (Ed25519, base64)", body), _p(seal_info["signature"], mono)]],
                      colWidths=[45 * mm, 135 * mm], style=grid))

    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.drawString(15 * mm, 10 * mm, f"TRACORA | {case['case_number']} | report {data['report_id']} | "
                                            f"sha256 {seal_info['content_sha256'][:16]}...")
        canvas.drawRightString(195 * mm, 10 * mm, f"Page {document.page}")
        canvas.restoreState()

    doc.build(flow, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


def generate_report(user: User, case_id, *, verify: bool = True) -> tuple[bytes, dict, dict]:
    data = build_report_data(user, case_id, verify=verify)
    seal_info = seal(data)
    pdf = render_pdf(data, seal_info)
    audit_service.record("report.generated", category="report", actor_id=user.id, resource_type="case",
                         resource_id=case_id, case_id=case_id,
                         details={"report_id": data["report_id"], "content_sha256": seal_info["content_sha256"],
                                  "key_id": seal_info["key_id"], "evidence_count": data["summary"]["evidence_count"],
                                  "live_verification": data["summary"]["live_verification"],
                                  "pdf_sha256": sha256_hex(pdf)})
    db.session.commit()
    return pdf, data, seal_info
