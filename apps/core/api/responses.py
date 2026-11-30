from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from django.core.serializers.json import DjangoJSONEncoder
from django.http import JsonResponse

from .exceptions import get_default_error


class APIJSONEncoder(DjangoJSONEncoder):

    def default(self, obj):
        if isinstance(obj, datetime):
            if obj.utcoffset() is None:
                raise ValueError(
                    "Datetime values must include timezone information."
                )

            return (
                obj.astimezone(timezone.utc)
                .isoformat()
                .replace("+00:00", "Z")
            )

        if isinstance(obj, Decimal):
            if not obj.is_finite():
                raise ValueError(
                    "Decimal values must be finite."
                )

            return format(obj, "f")

        return super().default(obj)


def get_request_id(request):
    request_id = getattr(request, "request_id", None)

    if request_id is None:
        request_id = str(uuid4())
        request.request_id = request_id

    return request_id


def api_success(request, data, status=200):
    if status not in (200, 201, 202):
        raise ValueError("Invalid API success status.")

    response = JsonResponse(
        data,
        status=status,
        encoder=APIJSONEncoder,
        json_dumps_params={
            "ensure_ascii": False,
            "allow_nan": False,
        },
    )

    response["X-Request-ID"] = get_request_id(request)
    response["Cache-Control"] = "no-store"

    return response


def api_error(request, code=None, message=None, status=400):
    if not 400 <= status <= 599:
        raise ValueError("Invalid API error status.")

    default_code, default_message = get_default_error(status)

    request_id = get_request_id(request)

    response = JsonResponse(
        {
            "error": {
                "code": code or default_code,
                "message": message or default_message,
                "request_id": request_id,
            }
        },
        status=status,
        encoder=APIJSONEncoder,
        json_dumps_params={
            "ensure_ascii": False,
            "allow_nan": False,
        },
    )

    response["X-Request-ID"] = request_id
    response["Cache-Control"] = "no-store"
    response._uds_api_error = True

    return response