from functools import wraps

from apps.accounts.access import ROLE_PRIORITY, get_user_role

from .exceptions import APIError


def api_role_required(*allowed_roles):
    if not allowed_roles:
        raise ValueError("At least one role is required.")

    if any(role not in ROLE_PRIORITY for role in allowed_roles):
        raise ValueError("Invalid application role.")

    def decorator(view_func):

        @wraps(view_func)
        def wrapped_view(request, *args, **kwargs):
            user = getattr(request, "user", None)

            if user is None or not user.is_authenticated:
                raise APIError(
                    code="AUTHENTICATION_REQUIRED",
                    message="Authentication required.",
                    status=401,
                )

            if not user.is_active:
                raise APIError(
                    code="PERMISSION_DENIED",
                    message="Permission denied.",
                    status=403,
                )

            user_role = get_user_role(user)

            if user_role not in allowed_roles:
                raise APIError(
                    code="PERMISSION_DENIED",
                    message="Permission denied.",
                    status=403,
                )

            return view_func(request, *args, **kwargs)

        return wrapped_view

    return decorator