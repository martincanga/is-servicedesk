from flask import Blueprint, jsonify
from flask_jwt_extended import (
    create_access_token,
    create_refresh_token,
    get_jwt_identity,
    jwt_required,
)
from werkzeug.exceptions import Unauthorized

from ..db.models import User, db
from .validation import body

auth = Blueprint("auth", __name__, url_prefix="/api/auth")


@auth.post("/login")
def login():
    data = body(("email", "password"))
    user = db.session.scalar(db.select(User).where(User.email == data["email"]))
    if user is None or not user.check_password(data["password"]):
        raise Unauthorized("Invalid email or password")

    identity = str(user.id)
    return jsonify(
        access_token=create_access_token(identity=identity),
        refresh_token=create_refresh_token(identity=identity),
    )


@auth.post("/refresh")
@jwt_required(refresh=True)
def refresh():
    return jsonify(access_token=create_access_token(identity=get_jwt_identity()))
