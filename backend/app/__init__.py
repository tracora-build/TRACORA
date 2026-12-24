from flask import Flask

from app.config import Config
from app.extensions import db, migrate


def create_app():
    app = Flask(__name__)

    app.config.from_object(Config)

    # Initialize extensions
    db.init_app(app)
    migrate.init_app(app, db)

    # Test database connection
    with app.app_context():
        try:
            with db.engine.connect() as connection:
                print("TRACEBACK DATABASE CONNECTED SUCCESSFULLY!")
        except Exception as e:
            print("DATABASE CONNECTION FAILED:", e)

    @app.route("/")
    def home():
        return {
            "message": "TRACEBACK API is running",
            "status": "success"
        }

    return app