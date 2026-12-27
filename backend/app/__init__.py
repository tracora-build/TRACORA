from flask import Flask
from flask_cors import CORS

from app.config import Config
from app.extensions import db, migrate, jwt


def create_app():

    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)
    jwt.init_app(app)
    migrate.init_app(app, db)

    from app import models

    # Available blueprints
    from app.routes.auth_routes import auth_bp
    from app.routes.evidence_routes import evidence_bp

    from app.routes.email_verification_routes import email_verification_bp
    app.register_blueprint(email_verification_bp)

    from app.routes.mfa_routes import mfa_bp
    app.register_blueprint(mfa_bp)

    from app.routes.investigator_routes import investigator_bp
    app.register_blueprint(investigator_bp)

    from app.routes.case_routes import case_bp
    app.register_blueprint(case_bp)

    from app.routes.evidence_acquisition_routes import evidence_acquisition_bp
    app.register_blueprint(evidence_acquisition_bp)

    from app.routes.case_invitation_routes import case_invitation_bp
    app.register_blueprint(case_invitation_bp)

    from app.routes.password_reset_routes import password_reset_bp
    app.register_blueprint(password_reset_bp)

    app.register_blueprint(auth_bp)
    app.register_blueprint(evidence_bp)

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