"""Visualization utilities for the PersonaTester minimal reproduction.

This version avoids third-party plotting dependencies and writes a self-contained SVG.

Usage:
    python3 personatester_viz.py --input personatester_results.json --output persona_heatmap.svg
    python3 personatester_viz.py --input personatester_results.json --output persona_cohesion.svg --chart cohesion
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def load_results(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def build_similarity_matrix(results: dict) -> tuple[list[str], list[list[float]]]:
    personas = [p["code"] for p in results["personas"]]
    n = len(personas)
    matrix = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]

    separation = results.get("separation", {})
    for i, p1 in enumerate(personas):
        for j, p2 in enumerate(personas):
            if i == j:
                continue
            key = f"{p1}-{p2}"
            rev_key = f"{p2}-{p1}"
            value = separation.get(key, separation.get(rev_key))
            if value is not None:
                matrix[i][j] = float(value)

    return personas, matrix


def value_to_rgb(value: float) -> str:
    value = max(0.0, min(1.0, value))
    stops = [
        (0.0, (68, 1, 84)),
        (0.25, (59, 82, 139)),
        (0.5, (33, 145, 140)),
        (0.75, (94, 201, 97)),
        (1.0, (253, 231, 37)),
    ]
    for (v0, c0), (v1, c1) in zip(stops, stops[1:]):
        if v0 <= value <= v1:
            t = (value - v0) / (v1 - v0 or 1.0)
            rgb = tuple(int(c0[k] + t * (c1[k] - c0[k])) for k in range(3))
            return f"rgb({rgb[0]},{rgb[1]},{rgb[2]})"
    rgb = stops[-1][1]
    return f"rgb({rgb[0]},{rgb[1]},{rgb[2]})"


def svg_header(width: int, height: int, title: str) -> list[str]:
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        f'<text x="20" y="30" font-family="Arial" font-size="20" fill="black">{title}</text>',
    ]


def svg_footer() -> list[str]:
    return ["</svg>"]


def matrix_to_svg(personas: list[str], matrix: list[list[float]], title: str) -> str:
    cell = 52
    margin = 120
    size = margin + cell * len(personas) + 30
    parts = svg_header(size, size, title)

    for idx, p in enumerate(personas):
        x = margin + idx * cell + cell / 2
        y = margin - 20
        parts.append(f'<text x="{x}" y="{y}" text-anchor="middle" font-family="Arial" font-size="16">{p}</text>')
        parts.append(f'<text x="{margin - 20}" y="{margin + idx * cell + cell / 2 + 5}" text-anchor="end" font-family="Arial" font-size="16">{p}</text>')

    for i, row in enumerate(matrix):
        for j, val in enumerate(row):
            x = margin + j * cell
            y = margin + i * cell
            parts.append(f'<rect x="{x}" y="{y}" width="{cell}" height="{cell}" fill="{value_to_rgb(val)}" stroke="white"/>')
            text_color = "black" if val > 0.55 else "white"
            parts.append(
                f'<text x="{x + cell/2}" y="{y + cell/2 + 5}" text-anchor="middle" font-family="Arial" font-size="14" fill="{text_color}">{val:.2f}</text>'
            )

    parts.extend(svg_footer())
    return "\n".join(parts)


def bar_chart_svg(labels: list[str], values: list[float], title: str) -> str:
    width = 1000
    height = 520
    left = 80
    top = 80
    chart_w = 820
    chart_h = 320
    bar_gap = 14
    bar_w = (chart_w - bar_gap * (len(values) - 1)) / len(values)
    max_v = max(values) if values else 1.0

    parts = svg_header(width, height, title)
    # axes
    parts.append(f'<line x1="{left}" y1="{top + chart_h}" x2="{left + chart_w}" y2="{top + chart_h}" stroke="black"/>')
    parts.append(f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + chart_h}" stroke="black"/>')

    for i, (label, value) in enumerate(zip(labels, values)):
        h = 0 if max_v == 0 else (value / max_v) * chart_h
        x = left + i * (bar_w + bar_gap)
        y = top + chart_h - h
        parts.append(f'<rect x="{x}" y="{y}" width="{bar_w}" height="{h}" fill="rgb(58, 123, 213)"/>')
        parts.append(f'<text x="{x + bar_w/2}" y="{top + chart_h + 22}" text-anchor="middle" font-family="Arial" font-size="14">{label}</text>')
        parts.append(f'<text x="{x + bar_w/2}" y="{y - 6}" text-anchor="middle" font-family="Arial" font-size="12" fill="black">{value:.3f}</text>')

    parts.append(f'<text x="{left + chart_w/2}" y="50" text-anchor="middle" font-family="Arial" font-size="18">{title}</text>')
    parts.extend(svg_footer())
    return "\n".join(parts)


def plot_heatmap(results: dict, output_path: str) -> None:
    personas, matrix = build_similarity_matrix(results)
    svg = matrix_to_svg(personas, matrix, "Persona similarity heatmap")
    Path(output_path).write_text(svg, encoding="utf-8")


def plot_cohesion(results: dict, output_path: str) -> None:
    cohesion = results.get("cohesion", {})
    labels = list(cohesion.keys())
    values = [float(cohesion[k]) for k in labels]
    svg = bar_chart_svg(labels, values, "Persona cohesion (intra-persona similarity)")
    Path(output_path).write_text(svg, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Plot PersonaTester visualizations")
    parser.add_argument("--input", default="personatester_results.json")
    parser.add_argument("--output", default="persona_heatmap.svg")
    parser.add_argument("--chart", choices=["heatmap", "cohesion"], default="heatmap")
    args = parser.parse_args()

    results = load_results(args.input)
    if args.chart == "cohesion":
        plot_cohesion(results, args.output)
    else:
        plot_heatmap(results, args.output)
    print(f"Saved {args.chart} chart to {Path(args.output).resolve()}")


if __name__ == "__main__":
    main()
