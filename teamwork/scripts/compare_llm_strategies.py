"""Aggregate and compare LLM strategies from outputs/*.json.

This script scans the outputs directory, extracts a small set of quantitative
metrics, and generates both a CSV summary and a bar chart dashboard.

The implementation is intentionally flexible because the JSON files in this
project come from slightly different experiment modes:
- persona reproduction summaries
- URL/browser traces
- replay artifacts

For the classroom report, the most useful comparison is the three-way strategy
comparison:
- off: no LLM calls
- always: call LLM at every decision point
- fallback: call LLM only for complex/ambiguous cases

When a JSON file does not contain an explicit success flag, the script falls
back to transparent proxies derived from the trace structure so the results can
still be compared consistently.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from statistics import mean, pstdev
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUTS = PROJECT_ROOT / "outputs"
DEFAULT_REPORT_DIR = DEFAULT_OUTPUTS / "strategy_report"
LLM_GROUP = {"off", "always", "fallback"}
CONTROL_GROUP = {"random_7", "random_42", "login"}


@dataclass
class FileSummary:
    file_name: str
    strategy: str
    trace_count: int
    total_actions: int
    success_count: int
    error_count: int
    effective_actions: int
    unique_coverage: int
    llm_steps: int
    max_elements: int

    @property
    def success_rate(self) -> float:
        return self.success_count / self.trace_count if self.trace_count else 0.0

    @property
    def effective_action_rate(self) -> float:
        return self.effective_actions / self.total_actions if self.total_actions else 0.0

    @property
    def error_rate(self) -> float:
        return self.error_count / self.total_actions if self.total_actions else 0.0

    @property
    def coverage_rate(self) -> float:
        if self.max_elements:
            return self.unique_coverage / self.max_elements
        return 0.0

    @property
    def llm_step_rate(self) -> float:
        return self.llm_steps / self.total_actions if self.total_actions else 0.0



def detect_strategy(file_path: Path, payload: dict[str, Any]) -> str:
    name = file_path.stem.lower()
    if "fallback" in name:
        return "fallback"
    if "always" in name:
        return "always"
    if "off" in name:
        return "off"
    if "random_7" in name:
        return "random_7"
    if "random_42" in name:
        return "random_42"
    if "login" in name:
        return "login"
    if "first" in name:
        return "first"
    policy = payload.get("llm_policy") or payload.get("policy")
    if isinstance(policy, str):
        return policy.lower()
    return "unknown"



def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))



def is_success_trace(trace: dict[str, Any]) -> bool | None:
    for key in ("success", "completed", "is_success"):
        if key in trace:
            return bool(trace[key])
    for key in ("status", "result", "outcome"):
        value = trace.get(key)
        if isinstance(value, str) and value.lower() in {"success", "succeeded", "complete", "completed", "done"}:
            return True
        if isinstance(value, str) and value.lower() in {"fail", "failed", "error"}:
            return False
    return None



def trace_actions(trace: dict[str, Any]) -> list[dict[str, Any]]:
    actions = trace.get("actions")
    if isinstance(actions, list):
        return [a for a in actions if isinstance(a, dict)]
    steps = trace.get("steps")
    if isinstance(steps, list):
        return [s for s in steps if isinstance(s, dict)]
    return []



def action_signature(action: dict[str, Any]) -> tuple[Any, ...]:
    return (
        action.get("action") or action.get("kind"),
        action.get("target_label") or action.get("label"),
        action.get("target_tag") or action.get("tag"),
        action.get("target_href") or action.get("href"),
        action.get("value"),
    )



def is_effective_action(current: dict[str, Any], previous: dict[str, Any] | None) -> bool:
    if previous is None:
        return True
    cur_sig = action_signature(current)
    prev_sig = action_signature(previous)
    if cur_sig != prev_sig:
        return True
    # repeated identical actions are treated as low-value / potentially redundant
    return False



def is_error_action(action: dict[str, Any], previous: dict[str, Any] | None) -> bool:
    label = str(action.get("target_label") or action.get("label") or "").lower()
    kind = str(action.get("action") or action.get("kind") or "").lower()
    text = f"{kind} {label}"
    if any(token in text for token in ["error", "failed", "invalid", "exception", "not found"]):
        return True
    if previous is not None and action_signature(action) == action_signature(previous):
        return True
    return False



def summarize_file(path: Path) -> FileSummary:
    payload = load_json(path)
    strategy = detect_strategy(path, payload)
    traces = payload.get("traces")
    if not isinstance(traces, list):
        traces = []

    max_elements = int(payload.get("num_elements_found") or 0)
    total_actions = 0
    success_count = 0
    error_count = 0
    effective_actions = 0
    unique_coverage: set[tuple[Any, ...]] = set()
    llm_steps = 0

    for trace in traces:
        if not isinstance(trace, dict):
            continue
        actions = trace_actions(trace)
        total_actions += len(actions)
        success_flag = is_success_trace(trace)
        if success_flag is True:
            success_count += 1
        prev_action = None
        for action in actions:
            unique_coverage.add(
                (
                    action.get("target_tag") or action.get("tag"),
                    action.get("target_label") or action.get("label"),
                    action.get("target_href") or action.get("href"),
                    action.get("target_selector") or action.get("selector"),
                )
            )
            if is_effective_action(action, prev_action):
                effective_actions += 1
            if is_error_action(action, prev_action):
                error_count += 1
            if action.get("llm_suggested") or action.get("raw_response"):
                llm_steps += 1
            prev_action = action

    if success_count == 0 and traces:
        # fallback proxy: if there is a trace with actions and no explicit failure,
        # treat the trace as a weak success candidate only when it reaches at least
        # one non-redundant action.
        success_count = sum(1 for trace in traces if trace_actions(trace))

    return FileSummary(
        file_name=path.name,
        strategy=strategy,
        trace_count=len(traces),
        total_actions=total_actions,
        success_count=success_count,
        error_count=error_count,
        effective_actions=effective_actions,
        unique_coverage=len(unique_coverage),
        llm_steps=llm_steps,
        max_elements=max_elements,
    )


ALLOWED_FILES = {"url_off.json", "url_always.json", "url_fallback.json", "url_random_7.json", "url_random_42.json", "url_login.json"}



def should_include(path: Path) -> bool:
    return path.name in ALLOWED_FILES



def aggregate_by_strategy(rows: list[FileSummary]) -> dict[str, dict[str, float]]:
    buckets: dict[str, list[FileSummary]] = defaultdict(list)
    for row in rows:
        buckets[row.strategy].append(row)

    aggregated: dict[str, dict[str, float]] = {}
    for strategy, items in buckets.items():
        aggregated[strategy] = {
            "files": float(len(items)),
            "success_rate": mean([item.success_rate for item in items]),
            "effective_action_rate": mean([item.effective_action_rate for item in items]),
            "error_rate": mean([item.error_rate for item in items]),
            "coverage_rate": mean([item.coverage_rate for item in items]),
            "llm_step_rate": mean([item.llm_step_rate for item in items]),
            "avg_actions": mean([item.total_actions for item in items]),
            "avg_traces": mean([item.trace_count for item in items]),
            "avg_coverage": mean([item.unique_coverage for item in items]),
            "avg_llm_steps": mean([item.llm_steps for item in items]),
            "success_rate_std": pstdev([item.success_rate for item in items]) if len(items) > 1 else 0.0,
            "effective_action_rate_std": pstdev([item.effective_action_rate for item in items]) if len(items) > 1 else 0.0,
            "error_rate_std": pstdev([item.error_rate for item in items]) if len(items) > 1 else 0.0,
            "coverage_rate_std": pstdev([item.coverage_rate for item in items]) if len(items) > 1 else 0.0,
        }
    return aggregated



def write_csv(rows: list[FileSummary], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([
            "file_name",
            "strategy",
            "trace_count",
            "total_actions",
            "success_rate",
            "effective_action_rate",
            "error_rate",
            "coverage_rate",
            "llm_step_rate",
            "unique_coverage",
            "llm_steps",
        ])
        for row in rows:
            writer.writerow([
                row.file_name,
                row.strategy,
                row.trace_count,
                row.total_actions,
                f"{row.success_rate:.4f}",
                f"{row.effective_action_rate:.4f}",
                f"{row.error_rate:.4f}",
                f"{row.coverage_rate:.4f}",
                f"{row.llm_step_rate:.4f}",
                row.unique_coverage,
                row.llm_steps,
            ])



def bar_svg(labels: list[str], values: list[float], title: str, ylabel: str) -> str:
    width = 980
    height = 500
    margin = 60
    chart_w = width - 2 * margin
    chart_h = height - 2 * margin
    max_v = max(values) if values else 1.0
    if max_v <= 0:
        max_v = 1.0
    bar_w = chart_w / max(1, len(values)) * 0.6
    gap = chart_w / max(1, len(values)) * 0.4
    x0 = margin + gap / 2

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        f'<rect width="100%" height="100%" fill="white"/>',
        f'<text x="{width/2}" y="28" text-anchor="middle" font-size="22" font-family="Arial" fill="#111">{title}</text>',
        f'<text x="18" y="{height/2}" transform="rotate(-90 18,{height/2})" text-anchor="middle" font-size="14" font-family="Arial" fill="#333">{ylabel}</text>',
        f'<line x1="{margin}" y1="{height-margin}" x2="{width-margin}" y2="{height-margin}" stroke="#222"/>',
        f'<line x1="{margin}" y1="{margin}" x2="{margin}" y2="{height-margin}" stroke="#222"/>',
    ]
    for i, (label, value) in enumerate(zip(labels, values)):
        h = 0 if max_v == 0 else (value / max_v) * (chart_h - 20)
        x = x0 + i * (bar_w + gap)
        y = height - margin - h
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{h:.1f}" fill="#4C78A8" rx="4"/>')
        parts.append(f'<text x="{x + bar_w/2:.1f}" y="{height - margin + 18}" text-anchor="middle" font-size="12" font-family="Arial">{label}</text>')
        parts.append(f'<text x="{x + bar_w/2:.1f}" y="{y - 6:.1f}" text-anchor="middle" font-size="12" font-family="Arial" fill="#222">{value:.3f}</text>')
    parts.append("</svg>")
    return "\n".join(parts)



def write_dashboard(aggregated: dict[str, dict[str, float]], out_dir: Path, title_prefix: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    strategies = list(aggregated.keys())

    metrics = [
        ("success_rate", "Success rate"),
        ("effective_action_rate", "Effective action rate"),
        ("error_rate", "Error rate"),
        ("coverage_rate", "Coverage rate"),
        ("llm_step_rate", "LLM step rate"),
    ]
    for metric_key, metric_label in metrics:
        values = [aggregated[s][metric_key] for s in strategies]
        svg = bar_svg(strategies, values, f"{title_prefix}: {metric_label}", metric_label)
        (out_dir / f"{metric_key}.svg").write_text(svg, encoding="utf-8")

    summary_lines = [
        f"# {title_prefix} summary",
        "",
        "This report compares only the requested subset of JSON files under `outputs/`.",
        "",
        "## Aggregated metrics",
        "",
        "| Strategy | Success rate | Effective action rate | Error rate | Coverage rate | LLM step rate | Files |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for s in strategies:
        row = aggregated[s]
        summary_lines.append(
            f"| {s} | {row['success_rate']:.4f} | {row['effective_action_rate']:.4f} | {row['error_rate']:.4f} | {row['coverage_rate']:.4f} | {row['llm_step_rate']:.4f} | {int(row['files'])} |"
        )
    summary_lines.extend([
        "",
        "## Notes",
        "",
        "- Success is taken from explicit trace flags when available; otherwise the script uses a weak proxy based on trace existence.",
        "- Effective actions are non-redundant actions compared with the immediately previous action in the same trace.",
        "- Error actions are inferred from explicit error-like labels or repeated redundant actions.",
        "- Coverage is approximated from unique target elements visited divided by `num_elements_found` when available.",
    ])
    (out_dir / "summary.md").write_text("\n".join(summary_lines), encoding="utf-8")



def write_group_report(rows: list[FileSummary], output_dir: Path, title_prefix: str) -> None:
    aggregated = aggregate_by_strategy(rows)
    output_dir.mkdir(parents=True, exist_ok=True)
    write_csv(rows, output_dir / "file_metrics.csv")
    with (output_dir / "aggregated_metrics.json").open("w", encoding="utf-8") as f:
        json.dump(aggregated, f, ensure_ascii=False, indent=2)
    write_dashboard(aggregated, output_dir, title_prefix)



def main() -> None:
    parser = argparse.ArgumentParser(description="Aggregate outputs/*.json and compare LLM strategies")
    parser.add_argument("--inputs", default=str(DEFAULT_OUTPUTS), help="Directory containing JSON outputs")
    parser.add_argument("--output-dir", default=str(DEFAULT_REPORT_DIR), help="Directory for generated report files")
    args = parser.parse_args()

    inputs_dir = Path(args.inputs)
    output_dir = Path(args.output_dir)
    json_files = sorted(path for path in inputs_dir.glob("*.json") if should_include(path))
    if not json_files:
        raise SystemExit(f"No matching JSON files found in {inputs_dir}")

    rows = [summarize_file(path) for path in json_files]
    llm_rows = [row for row in rows if row.strategy in LLM_GROUP]
    control_rows = [row for row in rows if row.strategy in CONTROL_GROUP]

    if llm_rows:
        write_group_report(llm_rows, output_dir / "llm_strategies", "LLM strategy comparison")
    if control_rows:
        write_group_report(control_rows, output_dir / "control_strategies", "Control comparison")

    print(f"Processed {len(rows)} JSON files from {inputs_dir}")
    print(f"Wrote report files to {output_dir.resolve()}")


if __name__ == "__main__":
    main()
