import json
import math

from django.core.exceptions import RequestDataTooBig

from .exceptions import APIError


MAX_JSON_BODY_BYTES = 1024 * 1024


def reject_duplicate_keys(pairs):
    result = {}

    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key.")

        result[key] = value

    return result


def reject_invalid_constant(value):
    raise ValueError("Invalid JSON constant.")


def parse_finite_float(value):
    result = float(value)

    if not math.isfinite(result):
        raise ValueError("Invalid JSON number.")

    return result


def parse_json_body(request):
    if request.content_type != "application/json":
        raise APIError(
            code="INVALID_REQUEST",
            message="Content-Type must be application/json.",
            status=400,
        )

    try:
        body = request.body

    except RequestDataTooBig:
        raise APIError(
            code="INVALID_REQUEST",
            message="Request body is too large.",
            status=400,
        ) from None

    if len(body) > MAX_JSON_BODY_BYTES:
        raise APIError(
            code="INVALID_REQUEST",
            message="Request body is too large.",
            status=400,
        )

    try:
        payload = json.loads(
            body.decode("utf-8"),
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=reject_invalid_constant,
            parse_float=parse_finite_float,
        )

    except (ValueError, UnicodeError, RecursionError):
        raise APIError(
            code="INVALID_REQUEST",
            message="Invalid JSON request body.",
            status=400,
        ) from None

    if not isinstance(payload, dict):
        raise APIError(
            code="INVALID_REQUEST",
            message="JSON body must be an object.",
            status=400,
        )

    return payload