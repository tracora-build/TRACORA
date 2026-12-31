"""Unified JSON success envelopes and pagination/sorting helpers."""
from __future__ import annotations

from typing import Any, Iterable

from flask import jsonify, request
from sqlalchemy import asc, desc

from ..errors import ValidationError


def success(data: Any = None, message: str = "Operation completed successfully.", status_code: int = 200,
            headers: dict[str, str] | None = None):
    response = jsonify({"status": "success", "message": message, "data": data if data is not None else {}})
    response.status_code = status_code
    for key, value in (headers or {}).items():
        response.headers[key] = value
    return response


def created(data: Any = None, message: str = "Resource created successfully."):
    return success(data, message, 201)


def get_pagination(default_per_page: int = 20, max_per_page: int = 100) -> tuple[int, int]:
    try:
        page = int(request.args.get("page", 1))
        per_page = int(request.args.get("per_page", default_per_page))
    except ValueError as exc:
        raise ValidationError(details={"pagination": "page and per_page must be integers."}) from exc
    if page < 1 or per_page < 1 or per_page > max_per_page:
        raise ValidationError(details={"pagination": f"page >= 1 and 1 <= per_page <= {max_per_page}."})
    return page, per_page


def paginate(query, serializer, *, default_per_page: int = 20):
    """Execute ``query`` with offset pagination and return the response data dict."""
    page, per_page = get_pagination(default_per_page)
    total = query.order_by(None).count()
    rows = query.limit(per_page).offset((page - 1) * per_page).all()
    return {
        "items": [serializer(row) for row in rows],
        "pagination": {
            "page": page,
            "per_page": per_page,
            "total": total,
            "pages": (total + per_page - 1) // per_page,
        },
    }


def apply_sort(query, columns: dict[str, Any], default: str):
    """Apply ``?sort=-created_at,title`` against an allow-list of columns."""
    raw = request.args.get("sort", default)
    for token in [t for t in raw.split(",") if t]:
        direction = desc if token.startswith("-") else asc
        field = token.lstrip("-+")
        if field not in columns:
            raise ValidationError(details={"sort": f"Unsupported sort field '{field}'. Allowed: {sorted(columns)}"})
        query = query.order_by(direction(columns[field]))
    return query


def like_pattern(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def ensure_iterable(value: Iterable | None) -> list:
    return list(value or [])
