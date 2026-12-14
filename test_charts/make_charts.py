"""Draws the sample charts and saves the right answers next to them.

Each chart gets a .png and a .json. The .json is the true data in ChartData
format, so extract.py can be scored against it. All numbers here are made up.

Run from the repo root:  python test_charts/make_charts.py
"""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).parent
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

CHARTS = {
    "line_temperature": {
        "chart_type": "line",
        "title": "Monthly temperature in Austin",
        "x_label": "Month",
        "y_label": "Average high (°F)",
        "y_unit": "°F",
        "series": {"": (MONTHS, [62, 66, 73, 80, 87, 92, 96, 97, 91, 82, 71, 64])},
    },
    "bar_fundraiser": {
        "chart_type": "bar",
        "title": "School fundraiser by grade",
        "x_label": "Grade",
        "y_label": "Money raised ($)",
        "y_unit": "$",
        "series": {
            "": (["Grade 9", "Grade 10", "Grade 11", "Grade 12"], [1200, 1850, 1500, 2400])
        },
    },
    "multi_line_plants": {
        "chart_type": "line",
        "title": "Plant height in sun and shade",
        "x_label": "Day",
        "y_label": "Height (cm)",
        "y_unit": "cm",
        "series": {
            "Sun": ([0, 5, 10, 15, 20, 25], [2, 5, 9, 14, 18, 21]),
            "Shade": ([0, 5, 10, 15, 20, 25], [2, 3, 5, 6, 8, 9]),
        },
    },
    "scatter_study": {
        "chart_type": "scatter",
        "title": "Study time and test score",
        "x_label": "Hours studied",
        "y_label": "Test score (%)",
        "y_unit": "%",
        "series": {"": ([1, 2, 3, 4, 5, 6, 7, 8], [55, 61, 60, 72, 75, 83, 85, 94])},
    },
    "grouped_bar_energy": {
        "chart_type": "bar",
        "title": "Electricity by source",
        "x_label": "Year",
        "y_label": "Share of electricity (%)",
        "y_unit": "%",
        "series": {
            "Solar": (["2021", "2022", "2023", "2024"], [8, 11, 15, 20]),
            "Coal": (["2021", "2022", "2023", "2024"], [30, 27, 21, 16]),
        },
    },
}


def draw(spec, path):
    fig, ax = plt.subplots(figsize=(7, 4.5), dpi=120)
    count = len(spec["series"])
    for i, (name, (xs, ys)) in enumerate(spec["series"].items()):
        if spec["chart_type"] == "line":
            ax.plot(xs, ys, marker="o", label=name)
        elif spec["chart_type"] == "scatter":
            ax.scatter(xs, ys, label=name)
        else:
            width = 0.8 / count
            spots = [n + (i - (count - 1) / 2) * width for n in range(len(xs))]
            ax.bar(spots, ys, width, label=name)
            ax.set_xticks(range(len(xs)), xs)
    ax.set(title=spec["title"], xlabel=spec["x_label"], ylabel=spec["y_label"])
    ax.grid(axis="y", alpha=0.3)
    if count > 1:
        ax.legend()
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def answer(spec):
    series = [
        {"name": name, "points": [{"x": x, "y": y} for x, y in zip(xs, ys)]}
        for name, (xs, ys) in spec["series"].items()
    ]
    return {**spec, "series": series, "confidence": "high", "notes": ""}


if __name__ == "__main__":
    for name, spec in CHARTS.items():
        draw(spec, HERE / f"{name}.png")
        text = json.dumps(answer(spec), indent=2, ensure_ascii=False)
        (HERE / f"{name}.json").write_text(text + "\n", encoding="utf-8")
        print("made", name)
