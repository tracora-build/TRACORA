from flask import Flask
from flask_cors import CORS

from app.config import Config
from app.extensions import db, migrate, jwt


def create_app():

    app = Flask(__name__)
    app.config.from_object(Config)

    # Initialize extensions
    db.init_app(app)
    jwt.init_app(app)
    migrate.init_app(app, db)

    # Register database models
    from app import models

    # Member 1 - Authentication and Investigator Management
    from app.routes.auth_routes import auth_bp
    from app.routes.email_verification_routes import email_verification_bp
    from app.routes.mfa_routes import mfa_bp
    from app.routes.investigator_routes import investigator_bp
    from app.routes.case_routes import case_bp
    from app.routes.case_invitation_routes import case_invitation_bp
    from app.routes.evidence_acquisition_routes import evidence_acquisition_bp
    from app.routes.password_reset_routes import password_reset_bp

    # Member 2 - Evidence Security and Forensic Operations
    from app.routes.evidence_routes import evidence_bp
    from app.routes.sharing_routes import sharing_bp
    from app.routes.transfer_routes import transfer_bp
    from app.routes.version_routes import version_bp
    from app.routes.retention_routes import retention_bp
    from app.routes.audit_routes import audit_bp
    from app.routes.relationship_routes import relationship_bp
    from app.routes.report_routes import report_bp

    # Register Member 1 blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(email_verification_bp)
    app.register_blueprint(mfa_bp)
    app.register_blueprint(investigator_bp)
    app.register_blueprint(case_bp)
    app.register_blueprint(case_invitation_bp)
    app.register_blueprint(evidence_acquisition_bp)
    app.register_blueprint(password_reset_bp)

    # Register Member 2 blueprints
    app.register_blueprint(evidence_bp)
    app.register_blueprint(sharing_bp)
    app.register_blueprint(transfer_bp)
    app.register_blueprint(version_bp)
    app.register_blueprint(retention_bp)
    app.register_blueprint(audit_bp)
    app.register_blueprint(relationship_bp)
    app.register_blueprint(report_bp)

    # Configure CORS
    CORS(
        app,
        resources={
            r"/api/*": {
                "origins": [
                    "http://localhost:5173",
                    "http://127.0.0.1:5173"
                ]
            }
        }
    )

    @app.route("/")
    def home():
        return {
            "message": "TRACORA API is running",
            "status": "success"
        }

    return app