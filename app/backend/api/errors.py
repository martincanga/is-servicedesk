from flask import jsonify
from werkzeug.exceptions import HTTPException

from ..db.models import db

ERROR_CODES = {401: "unauthorized", 404: "not_found"}


def error_response(code, message, status):
    return jsonify(error=code, message=message), status


def register_errors(app, jwt):
    def unauthorized(message):
        return error_response("unauthorized", message, 401)

    jwt.unauthorized_loader(unauthorized)
    jwt.invalid_token_loader(unauthorized)
    jwt.expired_token_loader(lambda header, payload: unauthorized("Token has expired"))

    @app.errorhandler(HTTPException)
    def http_error(exc):
        code = ERROR_CODES.get(exc.code, "bad_request")
        return error_response(code, exc.description, exc.code)

    @app.errorhandler(Exception)
    def unexpected_error(exc):
        db.session.rollback()
        app.logger.exception("Unexpected API error")
        return error_response("internal_error", "An unexpected server error occurred", 500)
