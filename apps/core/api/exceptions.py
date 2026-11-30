DEFAULT_ERRORS = {
    400: ("INVALID_REQUEST", "Invalid request."),
    401: ("AUTHENTICATION_REQUIRED", "Authentication required."),
    403: ("PERMISSION_DENIED", "Permission denied."),
    404: ("NOT_FOUND", "Resource not found."),
    405: ("METHOD_NOT_ALLOWED", "Method not allowed."),
    409: ("VERSION_CONFLICT", "Resource conflict."),
    422: ("VALIDATION_FAILED", "Validation failed."),
    429: ("RATE_LIMITED", "Too many requests."),
    500: ("INTERNAL_ERROR", "An internal server error occurred."),
    503: ("SERVICE_UNAVAILABLE", "Service unavailable."),
}


def get_default_error(status):
    if status in DEFAULT_ERRORS:
        return DEFAULT_ERRORS[status]

    if 400 <= status < 500:
        return DEFAULT_ERRORS[400]

    return DEFAULT_ERRORS[500]


class APIError(Exception):

    def __init__(self, code, message, status=400):
        if not 400 <= status <= 599:
            raise ValueError(
                "API error status must be between 400 and 599."
            )

        self.code = code
        self.message = message
        self.status = status

        super().__init__(message)