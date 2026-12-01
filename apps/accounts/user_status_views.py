
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import (
    get_object_or_404,
    redirect,
    render,
)
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from apps.accounts.decorators import role_required
from apps.core.audit_service import record_user_event
from apps.core.models import AuditLog
from apps.core.views import get_page_context

from .user_management_access import can_manage_user


User = get_user_model()


@role_required("Admin")
@never_cache
@require_http_methods(["GET", "POST"])
def change_user_status(request, user_id, action):
    if action not in ("activate", "deactivate"):
        raise Http404()

    desired_status = action == "activate"

    is_modal = (
        request.headers.get("X-Requested-With")
        == "XMLHttpRequest"
    )

    if request.method == "POST":
        with transaction.atomic():
            accounts = {
                account.pk: account
                for account in User.objects.select_for_update()
                .filter(pk__in=[request.user.pk, user_id])
                .order_by("pk")
            }

            actor = accounts.get(request.user.pk)
            target = accounts.get(user_id)

            if actor is None:
                raise PermissionDenied()

            if target is None:
                raise Http404()

            if not can_manage_user(actor, target):
                raise PermissionDenied(
                    "You cannot manage this account."
                )

            changed = target.is_active != desired_status

            if changed:
                target.is_active = desired_status
                target.session_version += 1

                target.save(
                    update_fields=[
                        "is_active",
                        "session_version",
                    ]
                )

                audit_action = (
                    AuditLog.Action.ACTIVATE_USER
                    if desired_status
                    else AuditLog.Action.DEACTIVATE_USER
                )

                record_user_event(
                    actor=actor,
                    target=target,
                    action=audit_action,
                )

        status_label = (
            "activated" if desired_status else "deactivated"
        )

        if changed:
            messages.success(
                request,
                f"User {status_label} successfully.",
            )
        else:
            messages.info(
                request,
                f"User is already {status_label}.",
            )

        if is_modal:
            return HttpResponse(status=204)

        return redirect("core:settings")

    target = get_object_or_404(
        User,
        pk=user_id,
    )

    if not can_manage_user(request.user, target):
        raise PermissionDenied(
            "You cannot manage this account."
        )

    context = get_page_context(
        "settings",
        request.user,
    )

    context.update(
        {
            "page_title": (
                "Activate User"
                if desired_status
                else "Deactivate User"
            ),
            "target": target,
            "action": action,
            "desired_status": desired_status,
        }
    )

    template = (
        "accounts/user_status_fields.html"
        if is_modal
        else "accounts/user_status.html"
    )

    return render(
        request,
        template,
        context,
    )