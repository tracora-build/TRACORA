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

    # Register API blueprints
    from app.routes.evidence_routes import evidence_bp
    from app.routes.sharing_routes import sharing_bp
    from app.routes.transfer_routes import transfer_bp
    from app.routes.version_routes import version_bp
    from app.routes.retention_routes import retention_bp
    from app.routes.audit_routes import audit_bp
    from app.routes.relationship_routes import relationship_bp
    from app.routes.report_routes import report_bp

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
            "message": "TRACEBACK API is running",
            "status": "success"
        }

    return app