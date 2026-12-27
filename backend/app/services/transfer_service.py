import uuid
import hashlib
from sqlalchemy import or_

from app.extensions import db
from app.models.evidence import Evidence
from app.models.transfer import Transfer
from app.models.case_investigator import CaseInvestigator
from app.services.storage_service import StorageService


class TransferService:

    @staticmethod
    def _hash(data):
        return hashlib.sha256(data).hexdigest()

    @staticmethod
    def initiate_transfer(evidence_id, sender_id, receiver_id, notes=None):
        if sender_id == receiver_id:
            raise ValueError("Cannot transfer evidence to yourself.")

        evidence = Evidence.query.filter_by(
            evidence_id=evidence_id,
            owner_id=sender_id,
            status="ACTIVE"
        ).first()

        if not evidence or not evidence.storage_path:
            raise ValueError("Evidence not found or unavailable.")

        receiver = CaseInvestigator.query.filter_by(
            case_id=evidence.case_id,
            user_id=receiver_id,
            invitation_status="ACCEPTED"
        ).first()

        if not receiver:
            raise ValueError("Receiver is not an accepted case investigator.")

        original_data = StorageService.download_file(evidence.storage_path)
        original_hash = TransferService._hash(original_data)

        if original_hash != evidence.sha256_hash:
            raise ValueError("Original evidence integrity verification failed.")

        destination = (
            f"cases/{evidence.case_id}/transfers/{uuid.uuid4().hex}"
        )

        client = StorageService._get_client()
        bucket = StorageService._get_bucket()
        uploaded = False

        try:
            client.storage.from_(bucket).upload(
                path=destination,
                file=original_data,
                file_options={
                    "content-type": "application/octet-stream",
                    "upsert": "false"
                }
            )
            uploaded = True

            copied = StorageService.download_file(destination)

            if TransferService._hash(copied) != original_hash:
                raise ValueError("Transferred copy verification failed.")

            transfer = Transfer(
                evidence_id=evidence_id,
                case_id=evidence.case_id,
                sender_id=sender_id,
                receiver_id=receiver_id,
                source_storage_path=evidence.storage_path,
                destination_storage_path=destination,
                original_hash=original_hash,
                received_hash=None,
                transfer_status="PENDING",
                receipt_verified=False,
                notes=notes
            )

            db.session.add(transfer)
            db.session.commit()
            return transfer

        except Exception:
            db.session.rollback()
            if uploaded:
                try:
                    StorageService.delete_file(destination)
                except Exception:
                    pass
            raise

    @staticmethod
    def verify_receipt(transfer_id, receiver_id):
        transfer = Transfer.query.filter_by(
            transfer_id=transfer_id,
            receiver_id=receiver_id
        ).first()

        if not transfer:
            raise ValueError("Transfer not found.")

        if transfer.transfer_status != "PENDING":
            raise ValueError("Transfer is not pending.")

        copied = StorageService.download_file(
            transfer.destination_storage_path
        )

        received_hash = TransferService._hash(copied)
        transfer.received_hash = received_hash

        if received_hash == transfer.original_hash:
            transfer.receipt_verified = True
            transfer.transfer_status = "COMPLETED"
        else:
            transfer.receipt_verified = False
            transfer.transfer_status = "FAILED"

        db.session.commit()
        return transfer

    @staticmethod
    def get_transfer(transfer_id, user_id):
        transfer = Transfer.query.filter(
            Transfer.transfer_id == transfer_id,
            or_(
                Transfer.sender_id == user_id,
                Transfer.receiver_id == user_id
            )
        ).first()

        if not transfer:
            raise ValueError("Transfer not found or access denied.")

        return transfer