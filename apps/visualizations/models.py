
from django.conf import settings
from django.db import models


class Visualization(models.Model):

    CHART_TYPES = [
        # Comparison
        ("bar", "Bar Chart"),
        ("horizontal_bar", "Horizontal Bar"),
        ("stacked_bar", "Stacked Bar"),
        ("histogram", "Histogram"),
        ("waterfall", "Waterfall"),

        # Trend
        ("line", "Line Chart"),
        ("area", "Area Chart"),
        ("stacked_area", "Stacked Area"),
        ("combo", "Combo Chart"),

        # Composition
        ("pie", "Pie Chart"),
        ("doughnut", "Doughnut Chart"),
        ("treemap", "Treemap"),
        ("funnel", "Funnel Chart"),

        # Relationship
        ("scatter", "Scatter Plot"),
        ("bubble", "Bubble Chart"),

        # Advanced
        ("radar", "Radar Chart"),
        ("heatmap", "Heatmap"),
        ("gauge", "Gauge"),
        ("boxplot", "Box Plot"),
        ("sankey", "Sankey Diagram"),

        # Data
        ("table", "Data Table"),
    ]

    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="visualizations",
    )

    name = models.CharField(max_length=150)
    description = models.TextField(blank=True)

    chart_type = models.CharField(
        max_length=30,
        choices=CHART_TYPES,
        default="bar",
    )

    dataset_config = models.JSONField(default=dict, blank=True)
    chart_config = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self):
        return self.name
