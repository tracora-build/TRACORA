from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.services.relationship_service import RelationshipService

relationship_bp = Blueprint(
    "relationships",
    __name__,
    url_prefix="/api/relationships"
)


def current_user_id():
    return int(get_jwt_identity())


def serialize_relationship(item):
    return {
        "relationship_id": item.relationship_id,
        "source_evidence_id": item.source_evidence_id,
        "target_evidence_id": item.target_evidence_id,
        "relationship_type": item.relationship_type,
        "description": item.description,
        "created_by": item.created_by
    }


@relationship_bp.route("/", methods=["POST"])
@jwt_required()
def create_relationship():
    try:
        data = request.get_json(silent=True) or {}

        source_id = data.get("source_evidence_id")
        target_id = data.get("target_evidence_id")
        relationship_type = data.get("relationship_type")

        if not source_id or not target_id or not relationship_type:
            return jsonify({
                "status": "error",
                "message": "Source, target and relationship type are required"
            }), 400

        relationship = RelationshipService.create_relationship(
            source_evidence_id=int(source_id),
            target_evidence_id=int(target_id),
            relationship_type=relationship_type,
            user_id=current_user_id(),
            description=data.get("description")
        )

        return jsonify({
            "status": "success",
            "relationship": serialize_relationship(relationship)
        }), 201

    except ValueError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 400

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Relationship creation failed"
        }), 500


@relationship_bp.route(
    "/evidence/<int:evidence_id>",
    methods=["GET"]
)
@jwt_required()
def get_relationships(evidence_id):
    try:
        relationships = RelationshipService.get_relationships(
            evidence_id,
            current_user_id()
        )

        return jsonify({
            "status": "success",
            "relationships": [
                serialize_relationship(item)
                for item in relationships
            ]
        }), 200

    except ValueError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 404

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Unable to retrieve relationships"
        }), 500


@relationship_bp.route(
    "/<int:relationship_id>",
    methods=["DELETE"]
)
@jwt_required()
def delete_relationship(relationship_id):
    try:
        RelationshipService.delete_relationship(
            relationship_id,
            current_user_id()
        )

        return jsonify({
            "status": "success",
            "message": "Relationship deleted successfully"
        }), 200

    except ValueError as error:
        return jsonify({
            "status": "error",
            "message": str(error)
        }), 404

    except Exception:
        return jsonify({
            "status": "error",
            "message": "Relationship deletion failed"
        }), 500