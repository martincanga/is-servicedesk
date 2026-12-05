import os
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask

from .db.cli import register_cli
from .db.models import db


def create_app(config=None):
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")

    app = Flask(__name__)
    app.config.from_mapping(
        SQLALCHEMY_DATABASE_URI=os.environ.get("DATABASE_URL"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
    )
    if config:
        app.config.update(config)
    if not app.config["SQLALCHEMY_DATABASE_URI"]:
        raise RuntimeError("DATABASE_URL must be configured")

    db.init_app(app)

    register_cli(app)
    return app
