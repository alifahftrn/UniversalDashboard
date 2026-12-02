
import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.shortcuts import render, redirect, get_object_or_404

from apps.core.views import get_page_context
from apps.visualizations.models import Visualization
from .models import Dashboard, DashboardWidget

from django.urls import reverse


@login_required
def dashboard_list(request):
    context = get_page_context("my-dashboards", request.user)
    context["dashboards"] = Dashboard.objects.filter(
        owner=request.user
    )

    return render(request, "dashboards/dashboard_list.html", context)


@login_required
def dashboard_create(request):
    context = get_page_context("my-dashboards", request.user)

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        description = request.POST.get("description", "").strip()

        if name:
            Dashboard.objects.create(
                name=name,
                description=description,
                owner=request.user,
            )
            return redirect("dashboards:list")

        context["error"] = "Dashboard name is required."

    return render(request, "dashboards/dashboard_create.html", context)


@login_required
def dashboard_detail(request, dashboard_id):
    dashboard = get_object_or_404(
        Dashboard,
        id=dashboard_id,
        owner=request.user,
    )

    context = get_page_context("my-dashboards", request.user)
    context["dashboard"] = dashboard
    context["widgets"] = dashboard.widgets.select_related(
        "visualization"
    ).all()
    context["available_visualizations"] = Visualization.objects.filter(
        owner=request.user
    ).exclude(
        dashboard_widgets__dashboard=dashboard
    )

    return render(
        request,
        "dashboards/dashboard_detail.html",
        context,
    )


@login_required
@require_POST
def dashboard_add_widget(request, dashboard_id):
    dashboard = get_object_or_404(
        Dashboard,
        id=dashboard_id,
        owner=request.user,
    )

    visualization = get_object_or_404(
        Visualization,
        id=request.POST.get("visualization_id"),
        owner=request.user,
    )

    DashboardWidget.objects.get_or_create(
        dashboard=dashboard,
        visualization=visualization,
    )

    return redirect(
        "dashboards:detail",
        dashboard_id=dashboard.id,
    )


@login_required
@require_POST
def dashboard_remove_widget(request, dashboard_id, widget_id):
    dashboard = get_object_or_404(
        Dashboard,
        id=dashboard_id,
        owner=request.user,
    )

    widget = get_object_or_404(
        DashboardWidget,
        id=widget_id,
        dashboard=dashboard,
    )

    widget.delete()

    dashboard.save(update_fields=["updated_at"])

    return redirect(
        "dashboards:detail",
        dashboard_id=dashboard.id,
    )


@login_required
@require_POST
def dashboard_bulk_remove_widgets(request, dashboard_id):
    dashboard = get_object_or_404(
        Dashboard,
        id=dashboard_id,
        owner=request.user,
    )

    widget_ids = request.POST.getlist("widget_ids")

    deleted_count = 0

    if widget_ids:
        deleted_count, _ = DashboardWidget.objects.filter(
            dashboard=dashboard,
            id__in=widget_ids,
        ).delete()

        if deleted_count:
            dashboard.save(update_fields=["updated_at"])

    dashboard_url = reverse(
        "dashboards:detail",
        args=[dashboard.id],
    )

    if deleted_count:
        return redirect(f"{dashboard_url}?deleted=1")

    return redirect(dashboard_url)

@login_required
@require_POST
def dashboard_save_layout(request, dashboard_id):
    dashboard = get_object_or_404(
        Dashboard,
        id=dashboard_id,
        owner=request.user,
    )

    try:
        payload = json.loads(request.body)
        layout = payload.get("layout")

        if not isinstance(layout, list):
            return JsonResponse(
                {"success": False, "error": "Invalid layout data."},
                status=400,
            )

        updates = []
        seen_ids = set()

        for item in layout:
            if not isinstance(item, dict):
                raise ValueError("Invalid widget data.")

            widget_id = int(item["id"])
            x = int(item["x"])
            y = int(item["y"])
            width = int(item["w"])
            height = int(item["h"])

            if widget_id in seen_ids:
                raise ValueError("Duplicate widget ID.")

            if (
                x < 0 or y < 0
                or width < 1 or width > 12
                or x + width > 12
                or height < 1 or height > 20
                or y > 1000
            ):
                raise ValueError("Invalid widget dimensions.")

            seen_ids.add(widget_id)
            updates.append((widget_id, x, y, width, height))

    except (ValueError, TypeError, KeyError, json.JSONDecodeError):
        return JsonResponse(
            {"success": False, "error": "Invalid layout data."},
            status=400,
        )

    widgets = {
        widget.id: widget
        for widget in DashboardWidget.objects.filter(
            dashboard=dashboard,
            id__in=seen_ids,
        )
    }

    if len(widgets) != len(seen_ids):
        return JsonResponse(
            {"success": False, "error": "Widget not found."},
            status=400,
        )

    for widget_id, x, y, width, height in updates:
        DashboardWidget.objects.filter(
            id=widget_id,
            dashboard=dashboard,
        ).update(
            x=x,
            y=y,
            width=width,
            height=height,
        )

    dashboard.save(update_fields=["updated_at"])

    return JsonResponse({"success": True})

