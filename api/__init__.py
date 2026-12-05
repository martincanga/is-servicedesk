"""Incident management JSON API: routes, authentication, validation and errors."""
import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask
from flask_jwt_extended import JWTManager

from .auth import auth
from .db.cli import register_cli
from .db.models import db
from .errors import register_errors
from .metrics import register_metrics
from .routes import api


def create_app(config=None):
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")

    app = Flask(__name__)
    app.config.from_mapping(
        SQLALCHEMY_DATABASE_URI=os.environ.get("DATABASE_URL"),
        JWT_SECRET_KEY=os.environ.get("JWT_SECRET_KEY"),
        JWT_ACCESS_TOKEN_EXPIRES=timedelta(hours=1),
        JWT_REFRESH_TOKEN_EXPIRES=timedelta(days=30),
        JWT_TOKEN_LOCATION=["headers"],
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
    )
    if config:
        app.config.update(config)
    if not app.config["SQLALCHEMY_DATABASE_URI"] or not app.config["JWT_SECRET_KEY"]:
        raise RuntimeError("DATABASE_URL and JWT_SECRET_KEY must be configured")

    db.init_app(app)
    jwt = JWTManager(app)

    register_errors(app, jwt)
    app.register_blueprint(auth)
    app.register_blueprint(api)
    register_cli(app)
    register_metrics(app)

    @app.after_request
    def no_store(response):
        # Responses carry per-user data and tokens: never cache or reuse them.
        response.headers["Cache-Control"] = "no-store"
        return response

    return app
