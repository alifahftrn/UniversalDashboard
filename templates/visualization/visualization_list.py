
{% extends "base.html" %}

{% block title %}Visualization Builder | Universal Dashboard Studio{% endblock %}

{% block content %}

<div class="page-heading">
    <div>
        <h1>Visualization Builder</h1>
        <p>Create, manage, and reuse your data visualizations.</p>
    </div>

    <div>
        <a href="#" class="button-primary">
            + Create Visualization
        </a>
    </div>
</div>

<div class="workspace-info-bar">
    <div>
        <span class="status-dot"></span>
        <strong>Visualization Library</strong>
        <span class="workspace-info-divider">|</span>
        <span>Your saved visualizations</span>
    </div>

    <div class="workspace-info-right">
        {{ visualizations|length }} visualization(s)
    </div>
</div>

<div class="dashboard-grid">

    {% for visualization in visualizations %}
        <div class="dashboard-card">

            <div class="dashboard-card-header">
                <span class="status-dot"></span>
                <span>{{ visualization.get_chart_type_display }}</span>
            </div>

            <h3>{{ visualization.name }}</h3>

            <p>
                {{ visualization.description|default:"No description provided." }}
            </p>

            <div class="dashboard-card-footer">
                <span>
                    Updated {{ visualization.updated_at|date:"d M Y" }}
                </span>
            </div>

        </div>

    {% empty %}
        <div class="workspace-empty">
            <div class="workspace-empty-icon">▥</div>

            <h2>No visualizations yet</h2>

            <p>
                You haven't created any visualizations.
                Start by creating your first chart.
            </p>

            <a href="#" class="button-primary">
                + Create Your First Visualization
            </a>
        </div>
    {% endfor %}

</div>

{% endblock %}

