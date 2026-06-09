"""Visualization utilities for URL-based GUI test results.

This script creates self-contained SVG charts so it does not depend on matplotlib.

Usage:
    python3 url_viz.py --input url_test_results.json --output url_actions.svg --chart actions
    python3 url_viz.py --input url_test_results.json --output url_personas.svg --chart personas
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path


def load_results(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def svg_header(width: int, height: int, title: str) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        f'<text x="20" y="30" font-family="Arial" font-size="20" fill="black">{title}</text>',
    ]


def svg_footer() -> list[str]:
    return ["</svg>"]


def bar_chart(labels: list[str], values: list[float], title: str, y_label: str) -> str:
    width = 1000
    height = 560
    left = 80
    top = 80
    chart_w = 840
    chart_h = 340
    bar_gap = 18
    if not values:
        values = [0.0]
        labels = ["N/A"]
    bar_w = (chart_w - bar_gap * (len(values) - 1)) / len(values)
    max_v = max(values) if values else 1.0

    parts = svg_header(width, height, title)
    parts.append(f'<line x1="{left}" y1="{top + chart_h}" x2="{left + chart_w}" y2="{top + chart_h}" stroke="black"/>')
    parts.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + chart_h}" stroke="black"/>')
    parts.append(f'<text x="20" y="{top + chart_h / 2}" font-family="Arial" font-size="14" transform="rotate(-90 20,{top + chart_h / 2})">{y_label}</text>')

    for i, (label, value) in enumerate(zip(labels, values)):
        h = 0 if max_v == 0 else (value / max_v) * chart_h
        x = left + i * (bar_w + bar_gap)
        y = top + chart_h - h
        parts.append(f'<rect x="{x}" y="{y}" width="{bar_w}" height="{h}" fill="rgb(58, 123, 213)"/>')
        parts.append(f'<text x="{x + bar_w/2}" y="{top + chart_h + 24}" text-anchor="middle" font-family="Arial" font-size="13">{label}</text>')
        parts.append(f'<text x="{x + bar_w/2}" y="{y - 6}" text-anchor="middle" font-family="Arial" font-size="12">{value:.2f}</text>')

    parts.extend(svg_footer())
    return "\n".join(parts)


def pie_chart(counts: Counter, title: str) -> str:
    width = 800
    height = 520
    cx, cy = 260, 260
    radius = 160
    total = sum(counts.values()) or 1
    palette = ["#4c78a8", "#f58518", "#54a24b", "#e45756", "#72b7b2", "#b279a2", "#ff9da6", "#9d755d"]
    items = list(counts.items()) or [("N/A", 1)]

    parts = svg_header(width, height, title)
    parts.append(f'<circle cx="{cx}" cy="{cy}" r="{radius}" fill="#f3f3f3" stroke="#ddd"/>')

    # Simple text-only legend and count list to avoid complex arc math.
    legend_x = 500
    legend_y = 100
    parts.append(f'<text x="{legend_x}" y="{legend_y - 24}" font-family="Arial" font-size="16">Trace count by persona</text>')
    for idx, (label, value) in enumerate(items):
        color = palette[idx % len(palette)]
        y = legend_y + idx * 34
        pct = value / total * 100
        parts.append(f'<rect x="{legend_x}" y="{y - 14}" width="18" height="18" fill="{color}"/>')
        parts.append(f'<text x="{legend_x + 28}" y="{y}" font-family="Arial" font-size="14">{label}: {value} ({pct:.1f}%)</text>')

    parts.append(f'<text x="{cx}" y="{cy - 4}" text-anchor="middle" font-family="Arial" font-size="18">{total}</text>')
    parts.append(f'<text x="{cx}" y="{cy + 20}" text-anchor="middle" font-family="Arial" font-size="13">total traces</text>')
    parts.extend(svg_footer())
    return "\n".join(parts)


def plot_actions(results: dict, output_path: str) -> None:
    traces = results.get("traces", [])
    click_count = 0
    input_count = 0
    for trace in traces:
        for action in trace.get("actions", []):
            if action.get("kind") == "click":
                click_count += 1
            elif action.get("kind") == "input":
                input_count += 1

    svg = bar_chart(
        ["click", "input"],
        [float(click_count), float(input_count)],
        "URL test action distribution",
        "Action count",
    )
    Path(output_path).write_text(svg, encoding="utf-8")


def plot_personas(results: dict, output_path: str) -> None:
    traces = results.get("traces", [])
    counter = Counter()
    for trace in traces:
        code = trace.get("persona", {}).get("code", "?")
        counter[code] += 1

    svg = pie_chart(counter, "URL test traces by persona")
    Path(output_path).write_text(svg, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Visualize URL GUI test results")
    parser.add_argument("--input", default="url_test_results.json")
    parser.add_argument("--output", default="url_actions.svg")
    parser.add_argument("--chart", choices=["actions", "personas"], default="actions")
    args = parser.parse_args()

    results = load_results(args.input)
    if args.chart == "personas":
        plot_personas(results, args.output)
    else:
        plot_actions(results, args.output)
    print(f"Saved {args.chart} chart to {Path(args.output).resolve()}")


if __name__ == "__main__":
    main()
