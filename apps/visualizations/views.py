
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse

from apps.core.views import get_page_context
from .models import Visualization


CHART_CATEGORY_MAP = [
    ("Comparison", [
        "bar", "horizontal_bar", "stacked_bar",
        "histogram", "waterfall",
    ]),
    ("Trend", [
        "line", "area", "stacked_area", "combo",
    ]),
    ("Composition", [
        "pie", "doughnut", "treemap", "funnel",
    ]),
    ("Relationship", [
        "scatter", "bubble",
    ]),
    ("Advanced", [
        "radar", "heatmap", "gauge", "boxplot", "sankey",
    ]),
    ("Data", [
        "table",
    ]),
]


DEFAULT_CHART_CONFIG = {
    "title": "",
    "x_axis_label": "",
    "y_axis_label": "",
    "color_palette": "#2563eb",
    "show_legend": True,
    "show_labels": False,
}


def get_chart_categories():
    return [
        {
            "name": category,
            "charts": [
                (value, label)
                for value, label in Visualization.CHART_TYPES
                if value in chart_values
            ],
        }
        for category, chart_values in CHART_CATEGORY_MAP
    ]


def get_chart_config(request):
    return {
        "title": request.POST.get("chart_title", "").strip(),
        "x_axis_label": request.POST.get("x_axis_label", "").strip(),
        "y_axis_label": request.POST.get("y_axis_label", "").strip(),
        "color_palette": request.POST.get(
            "color_palette", "#2563eb"
        ),
        "show_legend": request.POST.get("show_legend") == "on",
        "show_labels": request.POST.get("show_labels") == "on",
    }


def normalize_chart_config(chart_config):
    """
    Melengkapi konfigurasi chart lama yang masih kosong
    atau belum memiliki semua key.
    """
    config = DEFAULT_CHART_CONFIG.copy()

    if isinstance(chart_config, dict):
        config.update(chart_config)

    return config


@login_required
def visualization_list(request):
    context = get_page_context("visualization-builder", request.user)

    context["visualizations"] = Visualization.objects.filter(
        owner=request.user
    )

    return render(
        request,
        "visualizations/visualization_list.html",
        context,
    )


@login_required
def visualization_create(request):
    context = get_page_context("visualization-builder", request.user)
    context["chart_categories"] = get_chart_categories()
    context["is_edit"] = False

    context["visualization"] = {
        "name": "",
        "description": "",
        "chart_type": "bar",
        "chart_config": DEFAULT_CHART_CONFIG.copy(),
    }

    valid_chart_types = dict(Visualization.CHART_TYPES)

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        description = request.POST.get("description", "").strip()
        chart_type = request.POST.get("chart_type", "bar")

        if not name:
            context["error"] = "Visualization name is required."

        elif chart_type not in valid_chart_types:
            context["error"] = "Invalid chart type."

        else:
            Visualization.objects.create(
                owner=request.user,
                name=name,
                description=description,
                chart_type=chart_type,
                dataset_config={},
                chart_config=get_chart_config(request),
            )

            return redirect(
                f"{reverse('visualizations:list')}?created=1"
            )

        context["visualization"]["name"] = name
        context["visualization"]["description"] = description
        context["visualization"]["chart_type"] = chart_type
        context["visualization"]["chart_config"] = {
            **DEFAULT_CHART_CONFIG,
            **get_chart_config(request),
        }

    return render(
        request,
        "visualizations/visualization_create.html",
        context,
    )


@login_required
def visualization_edit(request, visualization_id):
    visualization = get_object_or_404(
        Visualization,
        id=visualization_id,
        owner=request.user,
    )

    visualization.chart_config = normalize_chart_config(
        visualization.chart_config
    )

    context = get_page_context("visualization-builder", request.user)
    context["chart_categories"] = get_chart_categories()
    context["visualization"] = visualization
    context["is_edit"] = True

    valid_chart_types = dict(Visualization.CHART_TYPES)

    if request.method == "POST":
        name = request.POST.get("name", "").strip()
        description = request.POST.get("description", "").strip()
        chart_type = request.POST.get("chart_type", "bar")

        if not name:
            context["error"] = "Visualization name is required."

        elif chart_type not in valid_chart_types:
            context["error"] = "Invalid chart type."

        else:
            visualization.name = name
            visualization.description = description
            visualization.chart_type = chart_type
            visualization.chart_config = get_chart_config(request)
            visualization.save()

            return redirect(
                f"{reverse('visualizations:detail', kwargs={'visualization_id': visualization.id})}?updated=1"
            )

        visualization.name = name
        visualization.description = description
        visualization.chart_type = chart_type
        visualization.chart_config = {
            **DEFAULT_CHART_CONFIG,
            **get_chart_config(request),
        }

    return render(
        request,
        "visualizations/visualization_create.html",
        context,
    )


@login_required
def visualization_detail(request, visualization_id):
    visualization = get_object_or_404(
        Visualization,
        id=visualization_id,
        owner=request.user,
    )

    context = get_page_context("visualization-builder", request.user)
    context["visualization"] = visualization

    return render(
        request,
        "visualizations/visualization_detail.html",
        context,
    )


@login_required
@require_POST
def visualization_bulk_delete(request):
    visualization_ids = request.POST.getlist("visualization_ids")

    if not visualization_ids:
        return redirect("visualizations:list")

    deleted_count, _ = Visualization.objects.filter(
        id__in=visualization_ids,
        owner=request.user,
    ).delete()

    return redirect(
        f"{reverse('visualizations:list')}?deleted={deleted_count}"
    )

@login_required
@require_POST
def visualization_delete(request, visualization_id):
    visualization = get_object_or_404(
        Visualization,
        id=visualization_id,
        owner=request.user,
    )

    visualization.delete()

    return redirect(
        f"{reverse('visualizations:list')}?deleted=1"
    )
