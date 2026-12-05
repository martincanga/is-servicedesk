import re

from flask import request
from werkzeug.exceptions import BadRequest


def body(fields, *, nonempty=(), enums=None):
    """Return the JSON body, requiring exactly `fields`, all as strings."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise BadRequest("Request body must be a JSON object")

    unknown = data.keys() - set(fields)
    if unknown:
        raise BadRequest(f"Unknown field: {sorted(unknown)[0]}")

    for field in fields:
        if field not in data:
            raise BadRequest(f"'{field}' is required")
        if not isinstance(data[field], str):
            raise BadRequest(f"'{field}' must be a string")
        if field in nonempty and not data[field]:
            raise BadRequest(f"'{field}' must not be empty")

    for field, enum in (enums or {}).items():
        try:
            data[field] = enum(data[field])
        except ValueError:
            raise BadRequest(f"Invalid '{field}'") from None
    return data


def pagination(name, default, maximum=None):
    """Return a positive integer query parameter, or `default` when absent."""
    value = request.args.get(name)
    if value is None:
        return default
    if not re.fullmatch(r"[0-9]+", value):
        raise BadRequest(f"'{name}' must be an integer")

    number = int(value)
    if number < 1 or (maximum is not None and number > maximum):
        raise BadRequest(f"'{name}' is outside its allowed range")
    return number
