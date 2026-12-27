import hashlib
import mimetypes
import os

from datetime import datetime, timezone
from io import BytesIO

from PIL import Image, ExifTags
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models.evidence import Evidence
from app.models.evidence_metadata import EvidenceMetadata
from app.models.case_investigator import CaseInvestigator
from app.services.storage_service import StorageService


class EvidenceAcquisitionService:

    MAX_FILE_SIZE = 50 * 1024 * 1024

    @staticmethod
    def calculate_sha256(file_data):
        """Calculate SHA-256 hash of file bytes."""
        return hashlib.sha256(file_data).hexdigest()

    @staticmethod
    def extract_metadata(file_data, filename, mime_type):
        """Extract available metadata without modifying original bytes."""

        metadata = {
            "file_format": (
                os.path.splitext(filename)[1].lstrip(".").upper() or None
            ),
            "image_width": None,
            "image_height": None,
            "camera_make": None,
            "camera_model": None,
            "software_used": None,
            "original_creation_time": None,
            "metadata_json": {}
        }

        if not mime_type or not mime_type.startswith("image/"):
            return metadata

        try:
            image = Image.open(BytesIO(file_data))
            metadata["image_width"] = image.width
            metadata["image_height"] = image.height

            exif_data = image.getexif()
            exif_values = {}

            for tag_id, value in exif_data.items():
                tag_name = ExifTags.TAGS.get(tag_id, str(tag_id))

                if isinstance(value, bytes):
                    value = value.decode("utf-8", errors="replace")

                if isinstance(value, (str, int, float, bool)):
                    exif_values[tag_name] = value

            metadata["camera_make"] = exif_values.get("Make")
            metadata["camera_model"] = exif_values.get("Model")
            metadata["software_used"] = exif_values.get("Software")

            date_value = (
                exif_values.get("DateTimeOriginal")
                or exif_values.get("DateTime")
            )

            if date_value:
                try:
                    metadata["original_creation_time"] = (
                        datetime.strptime(
                            date_value, "%Y:%m:%d %H:%M:%S"
                        ).replace(tzinfo=timezone.utc)
                    )
                except ValueError:
                    pass

            metadata["metadata_json"] = exif_values

        except Exception:
            # Metadata extraction failure must not alter original evidence.
            pass

        return metadata

    @staticmethod
    def check_case_access(case_id, user_id):
        """Check accepted case membership."""

        return CaseInvestigator.query.filter_by(
            case_id=case_id,
            user_id=user_id,
            invitation_status="ACCEPTED"
        ).first() is not None

    @staticmethod
    def find_duplicate(sha256_hash, case_id=None):
        """Find existing active evidence with the same hash."""

        query = Evidence.query.filter_by(
            sha256_hash=sha256_hash,
            status="ACTIVE"
        )

        if case_id is not None:
            query = query.filter_by(case_id=case_id)

        return query.first()

    @staticmethod
    def acquire_evidence(
        user_id,
        case_id,
        file,
        evidence_name,
        evidence_type=None,
        description=None,
        collection_source=None,
        collected_at=None
    ):
        """Store original evidence and create acquisition records."""

        if not file or not file.filename:
            raise ValueError("A valid evidence file is required.")

        if not evidence_name or not evidence_name.strip():
            raise ValueError("Evidence name is required.")

        if not EvidenceAcquisitionService.check_case_access(
            case_id, user_id
        ):
            raise PermissionError("You are not authorized for this case.")

        original_filename = os.path.basename(file.filename)

        if not original_filename:
            raise ValueError("Invalid filename.")

        file_data = file.read()

        if not file_data:
            raise ValueError("Empty files are not allowed.")

        file_size = len(file_data)

        if file_size > EvidenceAcquisitionService.MAX_FILE_SIZE:
            raise ValueError("File exceeds the 50 MB size limit.")

        sha256_hash = EvidenceAcquisitionService.calculate_sha256(
            file_data
        )

        duplicate = EvidenceAcquisitionService.find_duplicate(
            sha256_hash, case_id
        )

        if duplicate:
            return {
                "duplicate": True,
                "evidence_id": duplicate.evidence_id,
                "sha256_hash": sha256_hash
            }

        mime_type = (
            getattr(file, "mimetype", None)
            or mimetypes.guess_type(original_filename)[0]
            or "application/octet-stream"
        )

        file_extension = os.path.splitext(original_filename)[1].lower()

        metadata = EvidenceAcquisitionService.extract_metadata(
            file_data,
            original_filename,
            mime_type
        )

        storage_path = None

        try:
            upload_file = BytesIO(file_data)
            upload_file.filename = original_filename
            upload_file.mimetype = mime_type

            # StorageService signature must match this call.
            storage_path = StorageService.upload_file(
                upload_file,
                case_id=case_id,
                evidence_id=None
            )

            if not storage_path:
                raise ValueError("Storage upload failed.")

            evidence = Evidence(
                case_id=case_id,
                owner_id=user_id,
                evidence_name=evidence_name.strip(),
                original_filename=original_filename,
                file_extension=file_extension,
                mime_type=mime_type,
                file_size=file_size,
                storage_path=storage_path,
                sha256_hash=sha256_hash,
                evidence_type=evidence_type,
                description=description,
                collection_source=collection_source,
                collected_at=collected_at,
                status="ACTIVE"
            )

            db.session.add(evidence)
            db.session.flush()

            evidence_metadata = EvidenceMetadata(
                evidence_id=evidence.evidence_id,
                **metadata
            )

            db.session.add(evidence_metadata)
            db.session.commit()

            return {
                "duplicate": False,
                "evidence_id": evidence.evidence_id,
                "sha256_hash": sha256_hash,
                "file_size": file_size,
                "metadata": metadata
            }

        except Exception:
            db.session.rollback()

            if storage_path:
                try:
                    StorageService.delete_file(storage_path)
                except Exception:
                    pass

            raise

    @staticmethod
    def verify_integrity(evidence_id, user_id):
        """Compare stored file hash with original acquisition hash."""

        evidence = db.session.get(Evidence, evidence_id)

        if not evidence:
            raise ValueError("Evidence not found.")

        membership = CaseInvestigator.query.filter_by(
            case_id=evidence.case_id,
            user_id=user_id,
            invitation_status="ACCEPTED"
        ).first()

        if not membership:
            raise PermissionError("Evidence access denied.")

        file_data = StorageService.download_file(
            evidence.storage_path
        )

        if hasattr(file_data, "read"):
            file_data = file_data.read()

        if not isinstance(file_data, bytes):
            raise ValueError("Unable to retrieve evidence file bytes.")

        current_hash = EvidenceAcquisitionService.calculate_sha256(
            file_data
        )

        return {
            "evidence_id": evidence.evidence_id,
            "original_hash": evidence.sha256_hash,
            "current_hash": current_hash,
            "integrity_verified": (
                current_hash == evidence.sha256_hash
            ),
            "verified_at": datetime.now(timezone.utc).isoformat()
        }