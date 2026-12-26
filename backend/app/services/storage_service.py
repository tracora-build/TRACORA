import os
import uuid

from flask import current_app
from supabase import create_client


class StorageService:

    @staticmethod
    def _get_client():
        url = current_app.config.get("SUPABASE_URL")
        key = current_app.config.get("SUPABASE_SERVICE_ROLE_KEY")

        if not url or not key:
            raise RuntimeError("Supabase credentials are not configured.")

        return create_client(url, key)

    @staticmethod
    def _get_bucket():
        bucket = current_app.config.get(
            "SUPABASE_BUCKET", "evidence-vault"
        )

        return bucket

    @classmethod
    def upload_file(cls, file, case_id, evidence_id):
        if not file or not file.filename:
            raise ValueError("No file provided.")

        extension = os.path.splitext(file.filename)[1].lower()

        if not extension:
            raise ValueError("File extension is required.")

        unique_name = f"{uuid.uuid4().hex}{extension}"

        storage_path = (
            f"cases/{case_id}/evidence/{evidence_id}/{unique_name}"
        )

        client = cls._get_client()
        bucket = cls._get_bucket()

        file_data = file.read()

        if not file_data:
            raise ValueError("Uploaded file is empty.")

        client.storage.from_(bucket).upload(
            path=storage_path,
            file=file_data,
            file_options={
                "content-type": file.mimetype or "application/octet-stream",
                "upsert": "false"
            }
        )

        return storage_path

    @classmethod
    def download_file(cls, storage_path):
        if not storage_path:
            raise ValueError("Storage path is required.")

        client = cls._get_client()
        bucket = cls._get_bucket()

        return client.storage.from_(bucket).download(storage_path)

    @classmethod
    def delete_file(cls, storage_path):
        if not storage_path:
            raise ValueError("Storage path is required.")

        client = cls._get_client()
        bucket = cls._get_bucket()

        client.storage.from_(bucket).remove([storage_path])

        return True