"""Declarative request validation (strict, allow-list based => mass-assignment safe) and
evidence file validation (extension allow-list, MIME consistency, magic-number checks)."""
from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from typing import Any, Callable

from flask import request

from ..errors import ValidationError

EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$")


def normalize_email(value: str) -> str:
    return value.strip().lower()


class F:
    """Field rule."""

    def __init__(self, kind: str = "str", *, required: bool = False, min_len: int | None = None,
                 max_len: int | None = None, choices: tuple | list | None = None,
                 pattern: str | None = None, nullable: bool = False, min_value: int | None = None,
                 max_value: int | None = None, strip: bool = True, check: Callable[[Any], str | None] | None = None):
        self.kind, self.required, self.min_len, self.max_len = kind, required, min_len, max_len
        self.choices, self.pattern, self.nullable = choices, re.compile(pattern) if pattern else None, nullable
        self.min_value, self.max_value, self.strip, self.check = min_value, max_value, strip, check

    def convert(self, value: Any) -> Any:  # noqa: C901 - small dispatcher
        if value is None:
            if self.nullable:
                return None
            raise ValueError("This field may not be null.")
        kind = self.kind
        if kind in {"str", "email", "uuid", "datetime"}:
            if not isinstance(value, str):
                raise ValueError("Must be a string.")
            if self.strip:
                value = value.strip()
            if "\x00" in value:
                raise ValueError("Contains illegal characters.")
            if kind == "email":
                value = normalize_email(value)
                if len(value) > 320 or not EMAIL_RE.match(value):
                    raise ValueError("Must be a valid email address.")
            if kind == "uuid":
                try:
                    return uuid.UUID(value)
                except ValueError as exc:
                    raise ValueError("Must be a valid UUID.") from exc
            if kind == "datetime":
                try:
                    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
                except ValueError as exc:
                    raise ValueError("Must be an ISO-8601 datetime.") from exc
                return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
            if self.min_len is not None and len(value) < self.min_len:
                raise ValueError(f"Must be at least {self.min_len} characters.")
            if self.max_len is not None and len(value) > self.max_len:
                raise ValueError(f"Must be at most {self.max_len} characters.")
            if self.pattern and not self.pattern.match(value):
                raise ValueError("Has an invalid format.")
        elif kind == "int":
            if isinstance(value, bool) or not isinstance(value, int):
                if isinstance(value, str) and re.fullmatch(r"-?\d+", value.strip()):
                    value = int(value)
                else:
                    raise ValueError("Must be an integer.")
            if self.min_value is not None and value < self.min_value:
                raise ValueError(f"Must be >= {self.min_value}.")
            if self.max_value is not None and value > self.max_value:
                raise ValueError(f"Must be <= {self.max_value}.")
        elif kind == "bool":
            if isinstance(value, str) and value.lower() in {"true", "false"}:
                return value.lower() == "true"
            if not isinstance(value, bool):
                raise ValueError("Must be a boolean.")
        elif kind == "dict":
            if not isinstance(value, dict):
                raise ValueError("Must be an object.")
            if len(str(value)) > 8192:
                raise ValueError("Object is too large.")
        else:  # pragma: no cover
            raise ValueError("Unsupported field type.")
        if self.choices is not None and value not in self.choices:
            raise ValueError(f"Must be one of: {', '.join(map(str, self.choices))}.")
        if self.check:
            problem = self.check(value)
            if problem:
                raise ValueError(problem)
        return value


def validate(data: Any, schema: dict[str, F], *, partial: bool = False) -> dict[str, Any]:
    """Validate ``data`` against ``schema``; unknown fields are rejected."""
    if not isinstance(data, dict):
        raise ValidationError(details={"body": "A JSON object is required."})
    errors: dict[str, str] = {}
    clean: dict[str, Any] = {}
    for key in data:
        if key not in schema:
            errors[key] = "Unknown or read-only field."
    for name, rule in schema.items():
        if name not in data:
            if rule.required and not partial:
                errors[name] = "This field is required."
            continue
        try:
            clean[name] = rule.convert(data[name])
        except ValueError as exc:
            errors[name] = str(exc)
    if errors:
        raise ValidationError(details=errors)
    return clean


def json_body(schema: dict[str, F], *, partial: bool = False, allow_empty: bool = False) -> dict[str, Any]:
    if request.content_length and request.content_length > 0 and not request.is_json:
        raise ValidationError("Content-Type must be application/json.", code="unsupported_media_type",
                              status_code=415)
    data = request.get_json(silent=True)
    if data is None:
        if allow_empty and not request.get_data():
            data = {}
        else:
            raise ValidationError("Request body must be valid JSON.", details={"body": "Malformed or missing JSON."})
    return validate(data, schema, partial=partial)


def query_args(schema: dict[str, F]) -> dict[str, Any]:
    """Validate optional query-string filters (unknown keys such as paging/sort are ignored)."""
    raw = {k: v for k, v in request.args.items() if k in schema}
    return validate(raw, schema, partial=True)


# ----------------------------------------------------------------- evidence files
# extension -> (canonical MIME, accepted declared MIME types, magic prefixes, kind)
_OCTET = "application/octet-stream"
FILE_RULES: dict[str, dict[str, Any]] = {
    "pdf": {"mime": "application/pdf", "magic": [b"%PDF-"]},
    "png": {"mime": "image/png", "magic": [b"\x89PNG\r\n\x1a\n"]},
    "jpg": {"mime": "image/jpeg", "magic": [b"\xff\xd8\xff"]},
    "jpeg": {"mime": "image/jpeg", "magic": [b"\xff\xd8\xff"]},
    "gif": {"mime": "image/gif", "magic": [b"GIF87a", b"GIF89a"]},
    "bmp": {"mime": "image/bmp", "magic": [b"BM"]},
    "tif": {"mime": "image/tiff", "magic": [b"II*\x00", b"MM\x00*"]},
    "tiff": {"mime": "image/tiff", "magic": [b"II*\x00", b"MM\x00*"]},
    "zip": {"mime": "application/zip", "magic": [b"PK\x03\x04", b"PK\x05\x06"], "alt": ["application/x-zip-compressed"]},
    "docx": {"mime": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "magic": [b"PK\x03\x04"]},
    "xlsx": {"mime": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "magic": [b"PK\x03\x04"]},
    "7z": {"mime": "application/x-7z-compressed", "magic": [b"7z\xbc\xaf'\x1c"]},
    "gz": {"mime": "application/gzip", "magic": [b"\x1f\x8b"], "alt": ["application/x-gzip"]},
    "sqlite": {"mime": "application/vnd.sqlite3", "magic": [b"SQLite format 3\x00"], "alt": ["application/x-sqlite3"]},
    "db": {"mime": "application/vnd.sqlite3", "magic": [b"SQLite format 3\x00"], "alt": ["application/x-sqlite3"]},
    "pcap": {"mime": "application/vnd.tcpdump.pcap",
             "magic": [b"\xa1\xb2\xc3\xd4", b"\xd4\xc3\xb2\xa1", b"\xa1\xb2\x3c\x4d", b"\x4d\x3c\xb2\xa1"],
             "alt": ["application/x-pcap"]},
    "pcapng": {"mime": "application/x-pcapng", "magic": [b"\x0a\x0d\x0d\x0a"]},
    "e01": {"mime": _OCTET, "magic": [b"EVF\x09\x0d\x0a\xff\x00"]},
    "wav": {"mime": "audio/wav", "magic": [b"RIFF"], "alt": ["audio/x-wav"]},
    "mp3": {"mime": "audio/mpeg", "magic": [b"ID3", b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"]},
    "mp4": {"mime": "video/mp4", "magic_at": (4, [b"ftyp"])},
    "mov": {"mime": "video/quicktime", "magic_at": (4, [b"ftyp", b"moov", b"wide", b"mdat"])},
    # text-like formats must be valid UTF-8 without NUL bytes
    "txt": {"mime": "text/plain", "text": True},
    "log": {"mime": "text/plain", "text": True},
    "csv": {"mime": "text/csv", "text": True, "alt": ["application/vnd.ms-excel", "text/plain"]},
    "json": {"mime": "application/json", "text": True, "alt": ["text/plain"]},
    "xml": {"mime": "application/xml", "text": True, "alt": ["text/xml", "text/plain"]},
    "eml": {"mime": "message/rfc822", "text": True, "alt": ["text/plain"]},
    # raw forensic artefacts (no reliable magic number)
    "dd": {"mime": _OCTET, "raw": True},
    "img": {"mime": _OCTET, "raw": True},
    "raw": {"mime": _OCTET, "raw": True},
    "bin": {"mime": _OCTET, "raw": True},
    "mem": {"mime": _OCTET, "raw": True},
    "dmp": {"mime": _OCTET, "raw": True},
    "vmdk": {"mime": _OCTET, "raw": True},
    "vhd": {"mime": _OCTET, "raw": True},
}
ALLOWED_EXTENSIONS = frozenset(FILE_RULES)


def validate_evidence_file(sanitized_name: str, declared_mime: str | None, data: bytes) -> str:
    """Validate extension/MIME/content consistency. Returns the server-determined MIME type."""
    if not data:
        raise ValidationError("Evidence file is empty.", details={"file": "Empty files cannot be acquired."})
    ext = sanitized_name.rsplit(".", 1)[-1].lower() if "." in sanitized_name else ""
    rule = FILE_RULES.get(ext)
    if rule is None:
        raise ValidationError("File type is not permitted.",
                              details={"file": f"Extension '.{ext}' is not on the evidence allow-list."},
                              code="unsupported_file_type", status_code=415)
    declared = (declared_mime or "").split(";")[0].strip().lower()
    accepted = {rule["mime"], _OCTET, ""} | set(rule.get("alt", []))
    if declared not in accepted:
        raise ValidationError("Declared content type does not match the file extension.",
                              details={"file": f"'{declared}' is inconsistent with '.{ext}'."},
                              code="mime_mismatch", status_code=415)
    if "magic" in rule and not any(data.startswith(sig) for sig in rule["magic"]):
        raise ValidationError("File content does not match its extension.",
                              details={"file": "Magic-number check failed."}, code="content_mismatch",
                              status_code=415)
    if "magic_at" in rule:
        offset, sigs = rule["magic_at"]
        if data[offset:offset + 4] not in sigs:
            raise ValidationError("File content does not match its extension.",
                                  details={"file": "Magic-number check failed."}, code="content_mismatch",
                                  status_code=415)
    if rule.get("text"):
        head = data[:65536]
        try:
            head.decode("utf-8")
        except UnicodeDecodeError as exc:
            if exc.start < len(head) - 4:  # tolerate a multibyte char truncated at the 64 KiB boundary
                raise ValidationError("Text evidence must be valid UTF-8.", details={"file": "Invalid encoding."},
                                      code="content_mismatch", status_code=415) from exc
        if b"\x00" in head:
            raise ValidationError("Text evidence must not contain NUL bytes.", details={"file": "Binary content."},
                                  code="content_mismatch", status_code=415)
    return rule["mime"]
