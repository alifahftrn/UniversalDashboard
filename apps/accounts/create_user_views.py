from django.contrib import messages
from django.contrib.auth.models import Group
from django.db import IntegrityError, transaction
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from apps.accounts.decorators import role_required
from apps.core.views import get_page_context

from .create_user_forms import CreateUserForm


@role_required("Admin")
@never_cache
@require_http_methods(["GET", "POST"])
def create_user(request):
    is_modal = (
        request.headers.get("X-Requested-With")
        == "XMLHttpRequest"
    )

    form = CreateUserForm(
        request.POST if request.method == "POST" else None,
        actor=request.user,
    )

    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                role = Group.objects.get(
                    name=form.cleaned_data["role"]
                )

                user = form.save(commit=False)
                user.is_staff = False
                user.is_superuser = False
                user.save()

                user.groups.set([role])

        except Group.DoesNotExist:
            form.add_error(
                "role",
                "The selected role is unavailable.",
            )

        except IntegrityError:
            form.add_error(
                None,
                "Unable to create user. Please check the submitted information.",
            )

        else:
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