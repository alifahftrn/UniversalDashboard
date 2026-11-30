from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.shortcuts import (
    get_object_or_404,
    redirect,
    render,
)
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from apps.accounts.access import ROLE_PRIORITY
from apps.accounts.decorators import role_required
from apps.core.views import get_page_context

from .edit_user_forms import EditUserForm
from .user_management_access import can_manage_user


User = get_user_model()


def get_editable_user(actor, user_id, lock=False):
    queryset = User.objects.all()

    if lock:
        queryset = queryset.select_for_update()

    target = get_object_or_404(
        queryset,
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
                target = get_editable_user(
                    request.user,
                    user_id,
                    lock=True,
                )

                form = EditUserForm(
                    request.POST,
                    actor=request.user,
                    instance=target,
                )

                if form.is_valid():
                    role = Group.objects.get(
                        name=form.cleaned_data["role"]
                    )

                    updated_user = form.save(
                        commit=False
                    )

                    updated_user.save(
                        update_fields=[
                            "first_name",
                            "last_name",
                            "email",
                        ]
                    )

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