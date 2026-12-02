
(function () {
    // SINGLE SAMPLE DATA SOURCE
    const sampleData = {
        categories: ["January", "February", "March", "April", "May", "June"],
        values: [120, 200, 150, 280, 220, 310],
        secondValues: [90, 160, 130, 210, 180, 250]
    };

    const defaultColor = "#2563eb";

    function createColorShades(hex, count = 8) {
        const cleanHex = hex.replace("#", "");
        const r = parseInt(cleanHex.substring(0, 2), 16);
        const g = parseInt(cleanHex.substring(2, 4), 16);
        const b = parseInt(cleanHex.substring(4, 6), 16);

        const shades = [];

        for (let i = 0; i < count; i++) {
            const factor = 0.65 - (i / (count - 1)) * 0.85;

            const mix = (value) => factor >= 0
                ? Math.round(value + (255 - value) * factor)
                : Math.round(value * (1 + factor));

            const toHex = (value) =>
                mix(value).toString(16).padStart(2, "0");

            shades.push(`#${toHex(r)}${toHex(g)}${toHex(b)}`);
        }

        return shades;
    }

    function renderVisualization(element, chartType, config = {}, name = "") {
        if (!element || typeof echarts === "undefined") {
            return null;
        }

        if (element._chartInstance) {
            element._chartInstance.dispose();
            element._chartInstance = null;
        }

        const categories = sampleData.categories;
        const values = sampleData.values;
        const secondValues = sampleData.secondValues;

        const title = config.title || name || "Chart Preview";
        const showLegend = config.show_legend !== false;
        const showLabels = config.show_labels === true;

        const selectedColor = /^#[0-9a-f]{6}$/i.test(config.color_palette || "")
            ? config.color_palette
            : defaultColor;

        const colors = createColorShades(selectedColor);

        const categoryAxis = {
            type: "category",
            data: categories,
            name: config.x_axis_label || "",
            nameLocation: "middle",
            nameGap: 30
        };

        const valueAxis = {
            type: "value",
            name: config.y_axis_label || "",
            nameLocation: "middle",
            nameGap: 45
        };

        const baseOption = {
            title: {
                text: title,
                left: "center",
                top: 5,
                textStyle: {
                    fontSize: 13,
                    fontWeight: 600
                }
            },
            color: colors,
            tooltip: {
                trigger: "axis"
            },
            legend: {
                show: showLegend,
                bottom: 0,
                textStyle: {
                    fontSize: 10
                }
            },
            grid: {
                left: 55,
                right: 25,
                top: 45,
                bottom: showLegend ? 55 : 35,
                containLabel: true
            },
            xAxis: categoryAxis,
            yAxis: valueAxis,
            series: []
        };

        let option = baseOption;

        // BAR
        if (chartType === "bar") {
            option.series = [{
                name: "Series A",
                type: "bar",
                data: values,
                barMaxWidth: 35,
                itemStyle: {
                    borderRadius: [5, 5, 0, 0]
                },
                label: {
                    show: showLabels,
                    position: "top",
                    fontSize: 10
                }
            }];
        }

        // HORIZONTAL BAR
        else if (chartType === "horizontal_bar") {
            option.xAxis = valueAxis;
            option.yAxis = {
                ...categoryAxis,
                inverse: true
            };

            option.series = [{
                name: "Series A",
                type: "bar",
                data: values,
                label: {
                    show: showLabels,
                    position: "right"
                }
            }];
        }

        // STACKED BAR
        else if (chartType === "stacked_bar") {
            option.series = [
                {
                    name: "Series A",
                    type: "bar",
                    stack: "total",
                    data: values
                },
                {
                    name: "Series B",
                    type: "bar",
                    stack: "total",
                    data: secondValues
                }
            ];
        }

        // HISTOGRAM
        else if (chartType === "histogram") {
            option.xAxis = {
                ...categoryAxis,
                axisLabel: {
                    interval: 0
                }
            };

            option.series = [{
                name: "Frequency",
                type: "bar",
                barWidth: "70%",
                data: values
            }];
        }

        // WATERFALL
        else if (chartType === "waterfall") {
            const changes = values.map((value, index) =>
                value - (index === 0 ? 0 : values[index - 1])
            );

            let runningTotal = 0;

            const helper = changes.map(change => {
                const base = runningTotal + Math.min(change, 0);
                runningTotal += change;
                return base;
            });

            option.series = [
                {
                    name: "Base",
                    type: "bar",
                    stack: "total",
                    data: helper,
                    itemStyle: {
                        color: "transparent"
                    },
                    emphasis: {
                        itemStyle: {
                            color: "transparent"
                        }
                    }
                },
                {
                    name: "Increase",
                    type: "bar",
                    stack: "total",
                    data: changes.map(change => Math.max(change, 0))
                },
                {
                    name: "Decrease",
                    type: "bar",
                    stack: "total",
                    data: changes.map(change => Math.max(-change, 0))
                }
            ];
        }

        // LINE
        else if (chartType === "line") {
            option.series = [
                {
                    name: "Series A",
                    type: "line",
                    smooth: true,
                    symbolSize: 8,
                    data: values,
                    label: {
                        show: showLabels
                    }
                },
                {
                    name: "Series B",
                    type: "line",
                    smooth: true,
                    symbolSize: 8,
                    data: secondValues,
                    label: {
                        show: showLabels
                    }
                }
            ];
        }

        // AREA
        else if (chartType === "area") {
            option.series = [
                {
                    name: "Series A",
                    type: "line",
                    smooth: true,
                    data: values,
                    areaStyle: {},
                    label: {
                        show: showLabels
                    }
                },
                {
                    name: "Series B",
                    type: "line",
                    smooth: true,
                    data: secondValues,
                    areaStyle: {},
                    label: {
                        show: showLabels
                    }
                }
            ];
        }

        // STACKED AREA
        else if (chartType === "stacked_area") {
            option.series = [
                {
                    name: "Series A",
                    type: "line",
                    stack: "total",
                    areaStyle: {},
                    smooth: true,
                    data: values
                },
                {
                    name: "Series B",
                    type: "line",
                    stack: "total",
                    areaStyle: {},
                    smooth: true,
                    data: secondValues
                }
            ];
        }

        // COMBO
        else if (chartType === "combo") {
            option.series = [
                {
                    name: "Series A",
                    type: "bar",
                    data: values
                },
                {
                    name: "Series B",
                    type: "line",
                    smooth: true,
                    data: secondValues
                }
            ];
        }

        // PIE AND DOUGHNUT
        else if (["pie", "doughnut"].includes(chartType)) {
            option.tooltip = {
                trigger: "item"
            };

            option.grid = undefined;
            option.xAxis = undefined;
            option.yAxis = undefined;

            option.series = [{
                name: "Series A",
                type: "pie",
                radius: chartType === "doughnut"
                    ? ["40%", "70%"]
                    : "65%",
                data: categories.map((category, index) => ({
                    name: category,
                    value: values[index]
                })),
                label: {
                    show: showLabels
                }
            }];
        }

        // TREEMAP
        else if (chartType === "treemap") {
            option.tooltip = {
                trigger: "item"
            };

            option.grid = undefined;
            option.xAxis = undefined;
            option.yAxis = undefined;

            option.series = [{
                type: "treemap",
                data: categories.map((category, index) => ({
                    name: category,
                    value: values[index]
                })),
                label: {
                    show: showLabels
                }
            }];
        }

        // FUNNEL
        else if (chartType === "funnel") {
            option.tooltip = {
                trigger: "item"
            };

            option.grid = undefined;
            option.xAxis = undefined;
            option.yAxis = undefined;

            option.series = [{
                type: "funnel",
                left: "10%",
                width: "80%",
                data: categories.map((category, index) => ({
                    name: category,
                    value: values[index]
                })),
                label: {
                    show: showLabels
                }
            }];
        }

        // SCATTER
        else if (chartType === "scatter") {
            option.xAxis = {
                ...valueAxis,
                name: config.x_axis_label || ""
            };

            option.yAxis = {
                ...valueAxis,
                name: config.y_axis_label || ""
            };

            option.series = [{
                name: "Series A",
                type: "scatter",
                symbolSize: 12,
                data: values.map((value, index) => [
                    index + 1,
                    value
                ])
            }];
        }

        // BUBBLE
        else if (chartType === "bubble") {
            option.xAxis = {
                ...valueAxis,
                name: config.x_axis_label || ""
            };

            option.yAxis = {
                ...valueAxis,
                name: config.y_axis_label || ""
            };

            option.series = [{
                name: "Series A",
                type: "scatter",
                symbolSize: data => Math.max(10, data[2] / 5),
                data: values.map((value, index) => [
                    index + 1,
                    value,
                    value
                ])
            }];
        }

        // RADAR
        else if (chartType === "radar") {
            option.grid = undefined;
            option.xAxis = undefined;
            option.yAxis = undefined;

            option.radar = {
                indicator: categories.map(category => ({
                    name: category,
                    max: 350
                }))
            };

            option.series = [{
                type: "radar",
                data: [
                    {
                        name: "Series A",
                        value: values
                    },
                    {
                        name: "Series B",
                        value: secondValues
                    }
                ],
                label: {
                    show: showLabels
                }
            }];
        }

        // HEATMAP
        else if (chartType === "heatmap") {
            const heatmapData = [];

            values.forEach((value, index) => {
                heatmapData.push([index, 0, value]);
            });

            secondValues.forEach((value, index) => {
                heatmapData.push([index, 1, value]);
            });

            option.grid = {
                left: "12%",
                right: "12%",
                top: 45,
                bottom: 75,
                containLabel: true
            };

            option.xAxis = {
                type: "category",
                data: categories,
                axisLabel: {
                    interval: 0,
                    fontSize: 10
                }
            };

            option.yAxis = {
                type: "category",
                data: ["Series A", "Series B"]
            };

            option.visualMap = {
                min: 0,
                max: 350,
                calculable: true,
                orient: "horizontal",
                left: "center",
                bottom: 5
            };

            option.series = [{
                type: "heatmap",
                data: heatmapData,
                label: {
                    show: showLabels,
                    fontSize: 9
                }
            }];
        }

        // GAUGE
        else if (chartType === "gauge") {
            option.grid = undefined;
            option.xAxis = undefined;
            option.yAxis = undefined;

            option.series = [{
                type: "gauge",
                progress: {
                    show: true
                },
                detail: {
                    formatter: "{value}%"
                },
                data: [{
                    value: Math.round(
                        values.reduce((total, value) => total + value, 0)
                        / values.length / 3.5
                    ),
                    name: "Series A"
                }]
            }];
        }

        // BOX PLOT
        else if (chartType === "boxplot") {
            option.xAxis = {
                type: "category",
                data: categories
            };

            option.yAxis = valueAxis;

            option.series = [{
                name: "Series A",
                type: "boxplot",
                data: values.map(value => [
                    value * 0.7,
                    value * 0.85,
                    value,
                    value * 1.15,
                    value * 1.3
                ])
            }];
        }

        // SANKEY
        else if (chartType === "sankey") {
            option.tooltip = {
                trigger: "item"
            };

            option.grid = undefined;
            option.xAxis = undefined;
            option.yAxis = undefined;

            option.series = [{
                type: "sankey",
                layout: "none",
                emphasis: {
                    focus: "adjacency"
                },
                data: categories.map(name => ({
                    name
                })),
                links: categories.slice(0, -1).map((name, index) => ({
                    source: name,
                    target: categories[index + 1],
                    value: values[index]
                }))
            }];
        }

        // TABLE
        else if (chartType === "table") {
            element.innerHTML = `
                <div style="overflow-x:auto;">
                    <table style="width:100%;border-collapse:collapse;text-align:left;">
                        <thead>
                            <tr>
                                <th style="padding:12px;border-bottom:1px solid #e2e8f0;">Month</th>
                                <th style="padding:12px;border-bottom:1px solid #e2e8f0;">Series A</th>
                                <th style="padding:12px;border-bottom:1px solid #e2e8f0;">Series B</th>
                            </tr>
                        </thead>
                        <tbody>
                            ${categories.map((category, index) => `
                                <tr>
                                    <td style="padding:12px;border-bottom:1px solid #e2e8f0;">${category}</td>
                                    <td style="padding:12px;border-bottom:1px solid #e2e8f0;">${values[index]}</td>
                                    <td style="padding:12px;border-bottom:1px solid #e2e8f0;">${secondValues[index]}</td>
                                </tr>
                            `).join("")}
                        </tbody>
                    </table>
                </div>
            `;

            return null;
        }

        else {
            console.warn("Unsupported chart type:", chartType);
            return null;
        }

        const chart = echarts.init(element);

        chart.setOption(option, true);

        element._chartInstance = chart;

        return chart;
    }

    window.renderVisualization = renderVisualization;
})();
