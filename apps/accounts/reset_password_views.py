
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
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods

from apps.accounts.decorators import role_required
from apps.core.audit_service import record_user_event
from apps.core.models import AuditLog
from apps.core.views import get_page_context

from .reset_password_forms import ResetUserPasswordForm
from .user_management_access import can_manage_user


User = get_user_model()


@sensitive_post_parameters(
    "new_password1",
    "new_password2",
)
@role_required("Admin")
@never_cache
@require_http_methods(["GET", "POST"])
def reset_user_password(request, user_id):
    is_modal = (
        request.headers.get("X-Requested-With")
        == "XMLHttpRequest"
    )

    saved = False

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

            form = ResetUserPasswordForm(
                target,
                request.POST,
            )

            if form.is_valid():
                updated_user = form.save(
                    commit=False
                )

                updated_user.save(
                    update_fields=["password"]
                )

                record_user_event(
                    actor=actor,
                    target=updated_user,
                    action=AuditLog.Action.RESET_PASSWORD,
                )

                saved = True

    else:
        target = get_object_or_404(
            User,
            pk=user_id,
        )

        if not can_manage_user(request.user, target):
            raise PermissionDenied(
                "You cannot manage this account."
            )

        form = ResetUserPasswordForm(target)

    if saved:
        messages.success(
            request,
            "User password reset successfully.",
        )

        if is_modal:
            return HttpResponse(status=204)

        return redirect("core:settings")

    context = get_page_context(
        "settings",
        request.user,
    )

    context.update(
        {
            "page_title": "Reset Password",
            "target": target,
            "form": form,
        }
    )

    if is_modal:
        return render(
            request,
            "accounts/user_reset_password_fields.html",
            context,
            status=422 if request.method == "POST" else 200,
        )

    return render(
        request,
        "accounts/user_reset_password.html",
        context,
    )
