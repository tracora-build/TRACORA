from flask import Flask
from flask_cors import CORS

from app.config import Config
from app.extensions import db, migrate, jwt


def create_app():
    app = Flask(__name__)

    app.config.from_object(Config)

    # Initialize database
    db.init_app(app)
    jwt.init_app(app)

    # Register database models
    from app import models

    # Initialize migrations
    migrate.init_app(app, db)

        # Register API blueprints
    from app.routes.evidence_routes import evidence_bp
    app.register_blueprint(evidence_bp)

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