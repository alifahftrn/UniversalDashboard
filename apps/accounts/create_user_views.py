from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods

from apps.accounts.access import get_user_role
from apps.accounts.decorators import role_required
from apps.core.audit_service import record_user_event
from apps.core.models import AuditLog
from apps.core.views import get_page_context

from .create_user_forms import CreateUserForm


User = get_user_model()


@sensitive_post_parameters("password1", "password2")
@role_required("Admin")
@never_cache
@require_http_methods(["GET", "POST"])
def create_user(request):
    is_modal = (
        request.headers.get("X-Requested-With")
        == "XMLHttpRequest"
    )

    saved = False

    if request.method == "POST":
        try:
            with transaction.atomic():
                actor = (
                    User.objects.select_for_update()
                    .filter(pk=request.user.pk)
                    .first()
                )

                if actor is None:
                    raise PermissionDenied()

                if get_user_role(actor) != "Admin":
                    raise PermissionDenied()

                form = CreateUserForm(
                    request.POST,
                    actor=actor,
                )

                if form.is_valid():
                    role = Group.objects.get(
                        name=form.cleaned_data["role"]
                    )

                    user = form.save(commit=False)
                    user.is_staff = False
                    user.is_superuser = False
                    user.save()
                    user.groups.set([role])

                    record_user_event(
                        actor=actor,
                        target=user,
                        action=AuditLog.Action.CREATE_USER,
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
                "Unable to create user. Please check the submitted information.",
            )

    else:
        form = CreateUserForm(
            actor=request.user
        )

    if saved:
        messages.success(
            request,
            "User created successfully.",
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
            "page_title": "Create User",
            "form": form,
        }
    )

    if is_modal:
        return render(
            request,
            "accounts/user_create_fields.html",
            context,
            status=422 if request.method == "POST" else 200,
        )

    return render(
        request,
        "accounts/user_create.html",
        context,
    )