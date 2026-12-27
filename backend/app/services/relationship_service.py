from sqlalchemy import or_

from app.extensions import db
from app.models.evidence import Evidence
from app.models.evidence_relationship import EvidenceRelationship


class RelationshipService:

    @staticmethod
    def create_relationship(
        source_evidence_id,
        target_evidence_id,
        relationship_type,
        user_id,
        description=None
    ):
        if source_evidence_id == target_evidence_id:
            raise ValueError("An evidence cannot relate to itself.")

        if not relationship_type or not relationship_type.strip():
            raise ValueError("Relationship type is required.")

        source = Evidence.query.filter_by(
            evidence_id=source_evidence_id,
            owner_id=user_id,
            status="ACTIVE"
        ).first()

        target = Evidence.query.filter_by(
            evidence_id=target_evidence_id,
            owner_id=user_id,
            status="ACTIVE"
        ).first()

        if not source or not target:
            raise ValueError("Evidence not found or access denied.")

        if source.case_id != target.case_id:
            raise ValueError("Both evidence records must belong to the same case.")

        existing = EvidenceRelationship.query.filter(
            EvidenceRelationship.source_evidence_id == source_evidence_id,
            EvidenceRelationship.target_evidence_id == target_evidence_id,
            EvidenceRelationship.created_by == user_id
        ).first()

        if existing:
            raise ValueError("Relationship already exists.")

        relationship = EvidenceRelationship(
            source_evidence_id=source_evidence_id,
            target_evidence_id=target_evidence_id,
            relationship_type=relationship_type.strip(),
            description=description,
            created_by=user_id
        )

        db.session.add(relationship)
        db.session.commit()

        return relationship

    @staticmethod
    def get_relationships(evidence_id, user_id):

        evidence = Evidence.query.filter_by(
            evidence_id=evidence_id,
            owner_id=user_id
        ).first()

        if not evidence:
            raise ValueError("Evidence not found or access denied.")

        return EvidenceRelationship.query.filter(
            or_(
                EvidenceRelationship.source_evidence_id == evidence_id,
                EvidenceRelationship.target_evidence_id == evidence_id
            )
        ).all()

    @staticmethod
    def delete_relationship(relationship_id, user_id):

        relationship = EvidenceRelationship.query.filter_by(
            relationship_id=relationship_id,
            created_by=user_id
        ).first()

        if not relationship:
            raise ValueError("Relationship not found or access denied.")

        db.session.delete(relationship)
        db.session.commit()

        return True