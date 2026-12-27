import os
import uuid

from flask import current_app
from supabase import create_client


class StorageService:

    MAX_FILE_SIZE = 50 * 1024 * 1024

    @staticmethod
    def _get_client():
        url = current_app.config.get("SUPABASE_URL")
        key = current_app.config.get("SUPABASE_SERVICE_ROLE_KEY")

        if not url or not key:
            raise RuntimeError("Supabase credentials are not configured")

        return create_client(url, key)

    @staticmethod
    def _get_bucket():
        return current_app.config.get(
            "SUPABASE_BUCKET",
            "evidence-vault"
        )

    @classmethod
    def upload_file(cls, file, case_id, evidence_id):

        if not file or not file.filename:
            raise ValueError("No file provided")

        if not isinstance(case_id, int) or case_id <= 0:
            raise ValueError("Invalid case ID")

        if not isinstance(evidence_id, int) or evidence_id <= 0:
            raise ValueError("Invalid evidence ID")

        original_name = os.path.basename(file.filename)
        extension = os.path.splitext(original_name)[1].lower()

        if not extension:
            raise ValueError("File extension is required")

        file_data = file.read()

        if not file_data:
            raise ValueError("Uploaded file is empty")

        if len(file_data) > cls.MAX_FILE_SIZE:
            raise ValueError("File exceeds 50 MB limit")

        unique_name = f"{uuid.uuid4().hex}{extension}"

        storage_path = (
            f"cases/{case_id}/evidence/"
            f"{evidence_id}/{unique_name}"
        )

        client = cls._get_client()

        client.storage.from_(cls._get_bucket()).upload(
            path=storage_path,
            file=file_data,
            file_options={
                "content-type": (
                    file.mimetype or "application/octet-stream"
                ),
                "upsert": "false"
            }
        )

        return storage_path

    @classmethod
    def download_file(cls, storage_path):

        if not storage_path or not isinstance(storage_path, str):
            raise ValueError("Invalid storage path")

        client = cls._get_client()

        return client.storage.from_(
            cls._get_bucket()
        ).download(storage_path)

    @classmethod
    def create_signed_url(cls, storage_path, expires_in=300):

        if not storage_path or not isinstance(storage_path, str):
            raise ValueError("Invalid storage path")

        if (
            not isinstance(expires_in, int)
            or not 1 <= expires_in <= 3600
        ):
            raise ValueError("Invalid expiry time")

        client = cls._get_client()

        result = client.storage.from_(
            cls._get_bucket()
        ).create_signed_url(
            storage_path,
            expires_in
        )

        if isinstance(result, dict):
            return (
                result.get("signedURL")
                or result.get("signedUrl")
            )

        return getattr(result, "signed_url", None)

    @classmethod
    def delete_file(cls, storage_path):

        if not storage_path or not isinstance(storage_path, str):
            raise ValueError("Invalid storage path")

        client = cls._get_client()

        client.storage.from_(
            cls._get_bucket()
        ).remove([storage_path])

        return True