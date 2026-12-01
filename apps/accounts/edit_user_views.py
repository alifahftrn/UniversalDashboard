
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponse
from django.shortcuts import (
    get_object_or_404,
    redirect,
    render,
)
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from apps.accounts.access import ROLE_PRIORITY
from apps.accounts.decorators import role_required
from apps.core.audit_service import record_user_event
from apps.core.models import AuditLog
from apps.core.views import get_page_context

from .edit_user_forms import EditUserForm
from .user_management_access import can_manage_user


User = get_user_model()


def get_editable_user(actor, user_id):
    target = get_object_or_404(
        User,
        pk=user_id,
    )

    if not can_manage_user(actor, target):
        raise PermissionDenied(
            "You cannot manage this account."
        )

    return target


@role_required("Admin")
@never_cache
@require_http_methods(["GET", "POST"])
def edit_user(request, user_id):
    is_modal = (
        request.headers.get("X-Requested-With")
        == "XMLHttpRequest"
    )

    saved = False

    if request.method == "POST":
        try:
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

                previous_roles = set(
                    target.groups.filter(
                        name__in=ROLE_PRIORITY
                    ).values_list(
                        "name",
                        flat=True,
                    )
                )

                previous_role = next(
                    (
                        role
                        for role in ROLE_PRIORITY
                        if role in previous_roles
                    ),
                    AuditLog.Role.UNASSIGNED,
                )

                previous_profile = (
                    target.first_name,
                    target.last_name,
                    target.email,
                )

                form = EditUserForm(
                    request.POST,
                    actor=actor,
                    instance=target,
                )

                if form.is_valid():
                    new_role = form.cleaned_data["role"]

                    role = Group.objects.get(
                        name=new_role
                    )

                    updated_user = form.save(
                        commit=False
                    )

                    new_profile = (
                        updated_user.first_name,
                        updated_user.last_name,
                        updated_user.email,
                    )

                    profile_changed = (
                        previous_profile != new_profile
                    )

                    membership_changed = (
                        previous_roles != {new_role}
                    )

                    if profile_changed:
                        updated_user.save(
                            update_fields=[
                                "first_name",
                                "last_name",
                                "email",
                            ]
                        )

                    if membership_changed:
                        existing_roles = list(
                            updated_user.groups.filter(
                                name__in=ROLE_PRIORITY
                            ).values_list(
                                "pk",
                                flat=True,
                            )
                        )

                        updated_user.groups.remove(
                            *existing_roles
                        )

                        updated_user.groups.add(role)

                    if profile_changed or (
                        membership_changed
                        and previous_role == new_role
                    ):
                        record_user_event(
                            actor=actor,
                            target=updated_user,
                            action=AuditLog.Action.UPDATE_USER,
                        )

                    if previous_role != new_role:
                        record_user_event(
                            actor=actor,
                            target=updated_user,
                            action=AuditLog.Action.CHANGE_ROLE,
                            previous_role=previous_role,
                            new_role=new_role,
                        )

                    saved = True

        except Group.DoesNotExist:
            form.add_error(
                "role",
                "The selected role is unavailable.",
            )

        except IntegrityError:
            saved = False

            form.add_error(
                None,
                "Unable to update user. Please try again.",
            )

    else:
        target = get_editable_user(
            request.user,
            user_id,
        )

        form = EditUserForm(
            actor=request.user,
            instance=target,
        )

    if saved:
        messages.success(
            request,
            "User updated successfully.",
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
            "page_title": "Edit User",
            "target": target,
            "form": form,
        }
    )

    if is_modal:
        return render(
            request,
            "accounts/user_edit_fields.html",
            context,
            status=422 if request.method == "POST" else 200,
        )

    return render(
        request,
        "accounts/user_edit.html",
        context,
    )
