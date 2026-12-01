from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe

from apps.accounts.decorators import role_required
from apps.core.models import AuditLog
from apps.core.views import get_page_context


@role_required("Admin")
@never_cache
@require_safe
def activity_logs(request):
    search = request.GET.get("q", "").strip()[:150]
    action_filter = request.GET.get("action", "").strip()

    logs = AuditLog.objects.all()

    if search:
        logs = logs.filter(
            Q(actor_username__icontains=search)
            | Q(target_username__icontains=search)
        )

    if action_filter in AuditLog.Action.values:
        logs = logs.filter(action=action_filter)
    else:
        action_filter = ""

    logs = logs.order_by("-created_at", "-id")

    paginator = Paginator(logs, 20)
    page_obj = paginator.get_page(
        request.GET.get("page")
    )

    context = get_page_context(
        "settings",
        request.user,
    )

    context.update(
        {
            "page_title": "Activity Logs",
            "page_obj": page_obj,
            "search": search,
            "action_filter": action_filter,
            "action_choices": AuditLog.Action.choices,
        }
    )

    return render(
        request,
        "accounts/activity_logs.html",
        context,
    )