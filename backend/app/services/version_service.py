import hashlib
import os

from sqlalchemy import func

from app.extensions import db
from app.models.evidence import Evidence
from app.models.evidence_version import EvidenceVersion
from app.services.storage_service import StorageService


class VersionService:

    @staticmethod
    def _hash(data):
        return hashlib.sha256(data).hexdigest()

    @staticmethod
    def preserve_original(evidence_id, user_id):

        evidence = Evidence.query.filter_by(
            evidence_id=evidence_id,
            owner_id=user_id,
            status="ACTIVE"
        ).first()

        if not evidence:
            raise ValueError("Evidence not found or ownership denied.")

        existing = EvidenceVersion.query.filter_by(
            evidence_id=evidence_id,
            version_type="ORIGINAL"
        ).first()

        if existing:
            raise ValueError("Original evidence is already preserved.")

        if not evidence.storage_path:
            raise ValueError("Evidence storage path is missing.")

        file_data = StorageService.download_file(
            evidence.storage_path
        )

        calculated_hash = VersionService._hash(file_data)

        if calculated_hash != evidence.sha256_hash:
            raise ValueError("Original evidence integrity check failed.")

        original_version = EvidenceVersion(
            evidence_id=evidence_id,
            version_number=1,
            storage_path=evidence.storage_path,
            sha256_hash=calculated_hash,
            file_size=len(file_data),
            created_by=user_id,
            version_type="ORIGINAL",
            description="Preserved original evidence."
        )

        try:
            db.session.add(original_version)
            db.session.commit()
            return original_version

        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def create_working_copy(
        evidence_id,
        user_id,
        description=None
    ):

        evidence = Evidence.query.filter_by(
            evidence_id=evidence_id,
            owner_id=user_id,
            status="ACTIVE"
        ).first()

        if not evidence:
            raise ValueError("Evidence not found or ownership denied.")

        original_version = EvidenceVersion.query.filter_by(
            evidence_id=evidence_id,
            version_type="ORIGINAL"
        ).first()

        if not original_version:
            raise ValueError("Preserve original evidence first.")

        original_data = StorageService.download_file(
            original_version.storage_path
        )

        original_hash = VersionService._hash(original_data)

        if original_hash != original_version.sha256_hash:
            raise ValueError("Original evidence integrity check failed.")

        client = StorageService._get_client()
        bucket = StorageService._get_bucket()

        extension = os.path.splitext(
            evidence.original_filename
        )[1].lower()

        from uuid import uuid4

        new_path = (
            f"cases/{evidence.case_id}/evidence/"
            f"{evidence_id}/working-copies/"
            f"{uuid4().hex}{extension}"
        )

        uploaded = False

        try:
            client.storage.from_(bucket).upload(
                path=new_path,
                file=original_data,
                file_options={
                    "content-type": (
                        evidence.mime_type or "application/octet-stream"
                    ),
                    "upsert": "false"
                }
            )

            uploaded = True

            copied_data = StorageService.download_file(new_path)
            copied_hash = VersionService._hash(copied_data)

            if copied_hash != original_hash:
                raise ValueError("Working copy verification failed.")

            with db.session.begin_nested():
                next_version = (
                    db.session.query(
                        func.coalesce(
                            func.max(EvidenceVersion.version_number), 0
                        ) + 1
                    )
                    .filter_by(evidence_id=evidence_id)
                    .scalar()
                )

                working_version = EvidenceVersion(
                    evidence_id=evidence_id,
                    version_number=next_version,
                    storage_path=new_path,
                    sha256_hash=copied_hash,
                    file_size=len(copied_data),
                    created_by=user_id,
                    version_type="WORKING_COPY",
                    description=description or "Working copy created."
                )

                db.session.add(working_version)

            db.session.commit()
            return working_version

        except Exception:
            db.session.rollback()

            if uploaded:
                try:
                    StorageService.delete_file(new_path)
                except Exception:
                    pass

            raise

    @staticmethod
    def upload_modified_copy(
        evidence_id,
        user_id,
        file,
        description=None
    ):

        evidence = Evidence.query.filter_by(
            evidence_id=evidence_id,
            owner_id=user_id,
            status="ACTIVE"
        ).first()

        if not evidence:
            raise ValueError("Evidence not found or ownership denied.")

        if not file or not file.filename:
            raise ValueError("A modified file is required.")

        original = EvidenceVersion.query.filter_by(
            evidence_id=evidence_id,
            version_type="ORIGINAL"
        ).first()

        if not original:
            raise ValueError("Preserve original evidence first.")

        if not file.filename.lower().endswith(
            os.path.splitext(evidence.original_filename)[1].lower()
        ):
            raise ValueError("Modified file extension does not match original.")

        file_data = file.read()

        if not file_data:
            raise ValueError("Uploaded file is empty.")

        calculated_hash = VersionService._hash(file_data)

        # Prevent accidental upload of an unchanged copy.
        if calculated_hash == original.sha256_hash:
            raise ValueError(
                "File is identical to original. No new modified version created."
            )

        storage_path = None

        try:
            storage_path = StorageService.upload_file(
                file,
                evidence.case_id,
                evidence_id
            )

            stored_data = StorageService.download_file(storage_path)
            stored_hash = VersionService._hash(stored_data)

            if stored_hash != calculated_hash:
                raise ValueError("Uploaded version integrity check failed.")

            next_version = (
                db.session.query(
                    func.coalesce(
                        func.max(EvidenceVersion.version_number), 0
                    ) + 1
                )
                .filter_by(evidence_id=evidence_id)
                .scalar()
            )

            version = EvidenceVersion(
                evidence_id=evidence_id,
                version_number=next_version,
                storage_path=storage_path,
                sha256_hash=stored_hash,
                file_size=len(stored_data),
                created_by=user_id,
                version_type="WORKING_COPY",
                description=description or "Modified working copy uploaded."
            )

            db.session.add(version)
            db.session.commit()

            return version

        except Exception:
            db.session.rollback()

            if storage_path:
                try:
                    StorageService.delete_file(storage_path)
                except Exception:
                    pass

            raise

    @staticmethod
    def get_versions(evidence_id, user_id):

        evidence = Evidence.query.filter_by(
            evidence_id=evidence_id,
            owner_id=user_id
        ).first()

        if not evidence:
            raise ValueError("Evidence not found or ownership denied.")

        return EvidenceVersion.query.filter_by(
            evidence_id=evidence_id
        ).order_by(
            EvidenceVersion.version_number.asc()
        ).all()

    @staticmethod
    def get_version_file(version_id, user_id):

        version = (
            EvidenceVersion.query
            .join(
                Evidence,
                EvidenceVersion.evidence_id == Evidence.evidence_id
            )
            .filter(
                EvidenceVersion.version_id == version_id,
                Evidence.owner_id == user_id
            )
            .first()
        )

        if not version:
            raise ValueError("Version not found or access denied.")

        file_data = StorageService.download_file(
            version.storage_path
        )

        calculated_hash = VersionService._hash(file_data)

        if calculated_hash != version.sha256_hash:
            raise ValueError("Version integrity verification failed.")

        return version, file_data