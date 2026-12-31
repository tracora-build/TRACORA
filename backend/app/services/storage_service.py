"""Evidence vault storage (Supabase Storage, private bucket ``evidence-vault``).

* Credentials (service-role key) live only in backend environment variables and are never returned
  to clients. Clients only ever receive short-lived signed URLs, issued after authorisation.
* Every object is tracked in ``storage_objects`` so that failed/partial uploads can be detected and
  removed (``cleanup_orphans``).
"""
from __future__ import annotations

import logging
import secrets
import time
from datetime import timedelta
from urllib.parse import quote

import requests
from flask import current_app
from sqlalchemy import or_, select

from ..errors import StorageError
from ..extensions import db
from ..models import StorageObject
from ..utils.hashing import sha256_hex
from ..utils.security import utcnow

logger = logging.getLogger("tracora.storage")


class StorageNotFound(StorageError):
    status_code = 404
    code = "storage_object_missing"
    message = "The stored evidence object is missing."


class StorageBackend:
    bucket: str

    def upload(self, path: str, data: bytes, content_type: str) -> None: raise NotImplementedError
    def download(self, path: str) -> bytes: raise NotImplementedError
    def delete(self, path: str) -> None: raise NotImplementedError
    def stat(self, path: str) -> dict | None: raise NotImplementedError
    def signed_url(self, path: str, ttl: int, download_name: str | None = None) -> str: raise NotImplementedError
    def assert_private(self) -> bool: raise NotImplementedError


class MemoryStorage(StorageBackend):
    """In-process backend for tests/local development ONLY (refused in production)."""

    def __init__(self, bucket: str) -> None:
        self.bucket = bucket
        self.objects: dict[str, tuple[bytes, str]] = {}
        self.fail_uploads = False
        self.fail_deletes = False

    def upload(self, path, data, content_type):
        if self.fail_uploads:
            raise StorageError("Simulated storage outage.")
        if path in self.objects:
            raise StorageError("Object already exists.", code="storage_conflict")
        self.objects[path] = (data, content_type)

    def download(self, path):
        if path not in self.objects:
            raise StorageNotFound()
        return self.objects[path][0]

    def delete(self, path):
        if self.fail_deletes:
            raise StorageError("Simulated delete failure.")
        self.objects.pop(path, None)

    def stat(self, path):
        return {"size": len(self.objects[path][0])} if path in self.objects else None

    def signed_url(self, path, ttl, download_name=None):
        if path not in self.objects:
            raise StorageNotFound()
        return f"memory://{self.bucket}/{quote(path)}?token={secrets.token_urlsafe(16)}&expires={int(time.time()) + ttl}"

    def assert_private(self):
        return True


class SupabaseStorage(StorageBackend):
    def __init__(self, base_url: str, service_key: str, bucket: str, timeout: int) -> None:
        self.base, self.bucket, self.timeout = base_url.rstrip("/") + "/storage/v1", bucket, timeout
        self._http = requests.Session()
        self._http.headers.update({"Authorization": f"Bearer {service_key}", "apikey": service_key})

    def _object_url(self, prefix: str, path: str) -> str:
        return f"{self.base}/{prefix}/{self.bucket}/{quote(path, safe='/')}"

    def _request(self, method: str, url: str, **kwargs) -> requests.Response:
        try:
            return self._http.request(method, url, timeout=self.timeout, **kwargs)
        except requests.RequestException as exc:
            logger.error("storage_request_failed", extra={"error_class": type(exc).__name__})
            raise StorageError() from exc

    @staticmethod
    def _fail(response: requests.Response, action: str) -> StorageError:
        logger.error("storage_error", extra={"action": action, "http_status": response.status_code})
        return StorageError(f"Storage {action} failed.")

    def upload(self, path, data, content_type):
        response = self._request("POST", self._object_url("object", path), data=data,
                                 headers={"Content-Type": content_type, "x-upsert": "false",
                                          "Cache-Control": "no-store"})
        if response.status_code not in (200, 201):
            raise self._fail(response, "upload")

    def download(self, path):
        response = self._request("GET", self._object_url("object", path))
        if response.status_code in (400, 404):
            raise StorageNotFound()
        if response.status_code != 200:
            raise self._fail(response, "download")
        return response.content

    def delete(self, path):
        response = self._request("DELETE", self._object_url("object", path))
        if response.status_code not in (200, 204, 404):
            raise self._fail(response, "delete")

    def stat(self, path):
        response = self._request("GET", self._object_url("object/info", path))
        if response.status_code in (400, 404):
            return None
        if response.status_code != 200:
            raise self._fail(response, "stat")
        return {"size": response.json().get("size")}

    def signed_url(self, path, ttl, download_name=None):
        response = self._request("POST", self._object_url("object/sign", path), json={"expiresIn": ttl})
        if response.status_code in (400, 404):
            raise StorageNotFound()
        if response.status_code != 200:
            raise self._fail(response, "sign")
        signed = response.json().get("signedURL") or response.json().get("signedUrl")
        if not signed:
            raise StorageError()
        url = signed if signed.startswith("http") else f"{self.base}{signed}"
        if download_name:
            url += f"&download={quote(download_name)}"
        return url

    def assert_private(self):
        response = self._request("GET", f"{self.base}/bucket/{self.bucket}")
        if response.status_code != 200:
            raise self._fail(response, "bucket lookup")
        return response.json().get("public") is False


def build_storage(config) -> StorageBackend:
    if config["STORAGE_BACKEND"] == "memory":
        if config.get("ENV_NAME") == "production":
            raise RuntimeError("Memory storage is not permitted in production.")
        return MemoryStorage(config["SUPABASE_BUCKET"])
    return SupabaseStorage(config["SUPABASE_URL"], config["SUPABASE_SERVICE_ROLE_KEY"],
                           config["SUPABASE_BUCKET"], config["STORAGE_TIMEOUT_SECONDS"])


def get_storage() -> StorageBackend:
    return current_app.extensions["tracora_storage"]


# ------------------------------------------------------------------ tracked upload workflow
def store_object(path: str, data: bytes, sha256: str, content_type: str) -> StorageObject:
    """Upload + verify (size and SHA-256 read back). Raises StorageError and cleans up on failure."""
    storage = get_storage()
    record = StorageObject(bucket=storage.bucket, path=path, size_bytes=len(data), sha256=sha256, state="pending")
    db.session.add(record)
    db.session.commit()  # the intent is durable *before* bytes leave the process
    try:
        storage.upload(path, data, content_type)
        info = storage.stat(path)
        if info is None or (info.get("size") is not None and int(info["size"]) != len(data)):
            raise StorageError("Upload verification failed (size mismatch).", code="upload_verification_failed")
        if sha256_hex(storage.download(path)) != sha256:
            raise StorageError("Upload verification failed (hash mismatch).", code="upload_verification_failed")
    except StorageError:
        abort_object(path)
        raise
    return record


def abort_object(path: str) -> None:
    """Delete an object whose database transaction failed; mark orphaned when deletion fails."""
    db.session.rollback()
    record = db.session.execute(select(StorageObject).where(StorageObject.path == path)).scalar_one_or_none()
    try:
        get_storage().delete(path)
        state, error = "deleted", None
    except StorageError:
        state, error = "orphaned", "delete failed"
        logger.error("storage_orphan_created", extra={"path": path})
    if record is not None and record.state != "committed":
        record.state, record.last_error = state, error
        db.session.commit()


def cleanup_orphans() -> dict:
    """Delete orphaned objects and stale ``pending`` objects that never reached a committed evidence row."""
    cutoff = utcnow() - timedelta(minutes=current_app.config["ORPHAN_GRACE_MINUTES"])
    candidates = db.session.execute(select(StorageObject).where(or_(
        StorageObject.state == "orphaned",
        (StorageObject.state == "pending") & (StorageObject.created_at < cutoff)))).scalars().all()
    deleted = failed = 0
    for record in candidates:
        try:
            get_storage().delete(record.path)
            record.state, record.last_error = "deleted", None
            deleted += 1
        except StorageError:
            record.state, record.last_error = "orphaned", "delete failed"
            failed += 1
    db.session.commit()
    return {"examined": len(candidates), "deleted": deleted, "failed": failed}
