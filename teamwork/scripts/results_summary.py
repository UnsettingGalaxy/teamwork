"""Generate a short markdown report from PersonaTester or URL test results.

Usage:
    python3 results_summary.py --input personatester_results.json --output results_summary.md
    python3 results_summary.py --input url_test_results.json --output results_summary.md
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def load_results(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def summarize_persona_results(results: dict) -> str:
    personas = results.get("personas", [])
    cohesion = results.get("cohesion", {})
    separation = results.get("separation", {})

    if cohesion:
        best_persona = max(cohesion.items(), key=lambda kv: kv[1])
        worst_persona = min(cohesion.items(), key=lambda kv: kv[1])
        avg_cohesion = sum(cohesion.values()) / len(cohesion)
    else:
        best_persona = ("N/A", 0.0)
        worst_persona = ("N/A", 0.0)
        avg_cohesion = 0.0

    if separation:
        pairs = sorted(separation.items(), key=lambda kv: kv[1])
        most_different = pairs[0]
        most_similar = pairs[-1]
        avg_separation = sum(separation.values()) / len(separation)
    else:
        most_different = ("N/A", 0.0)
        most_similar = ("N/A", 0.0)
        avg_separation = 0.0

    lines = []
    lines.append("# PersonaTester Results Summary")
    lines.append("")
    lines.append(f"- Task: `{results.get('task', 'N/A')}`")
    lines.append(f"- Runs per persona: `{results.get('runs_per_persona', 'N/A')}`")
    lines.append(f"- Personas: `{len(personas)}`")
    lines.append("")
    lines.append("## Key observations")
    lines.append("")
    lines.append(f"- Highest cohesion: `{best_persona[0]}` = `{best_persona[1]:.4f}`")
    lines.append(f"- Lowest cohesion: `{worst_persona[0]}` = `{worst_persona[1]:.4f}`")
    lines.append(f"- Average cohesion: `{avg_cohesion:.4f}`")
    lines.append(f"- Most different pair: `{most_different[0]}` = `{most_different[1]:.4f}`")
    lines.append(f"- Most similar pair: `{most_similar[0]}` = `{most_similar[1]:.4f}`")
    lines.append(f"- Average separation: `{avg_separation:.4f}`")
    lines.append("")
    lines.append("## Top personas by cohesion")
    lines.append("")
    for code, score in sorted(cohesion.items(), key=lambda kv: kv[1], reverse=True)[:5]:
        lines.append(f"- `{code}`: `{score:.4f}`")
    lines.append("")
    lines.append("## Notes")
    lines.append("")
    lines.append("This summary is derived from the lightweight reproduction, not from the full Android + MLLM pipeline in the paper.")
    lines.append("Use `persona_heatmap.svg` to inspect pairwise persona similarity and `persona_cohesion.svg` to inspect intra-persona consistency.")

    return "\n".join(lines) + "\n"


def summarize_url_results(results: dict) -> str:
    traces = results.get("traces", [])
    elements = results.get("elements", [])
    mode = results.get("mode", "N/A")
    url = results.get("url", "N/A")
    title = results.get("title", "N/A")

    personas = sorted({t.get("persona", {}).get("code", "?") for t in traces if isinstance(t, dict)})
    action_counts = [t.get("num_actions", 0) for t in traces if isinstance(t, dict)]
    avg_actions = sum(action_counts) / len(action_counts) if action_counts else 0.0

    click_count = 0
    input_count = 0
    for trace in traces:
        for action in trace.get("actions", []):
            if action.get("kind") == "click":
                click_count += 1
            elif action.get("kind") == "input":
                input_count += 1

    lines = []
    lines.append("# URL Test Summary")
    lines.append("")
    lines.append(f"- URL: `{url}`")
    lines.append(f"- Title: `{title}`")
    lines.append(f"- Mode: `{mode}`")
    lines.append(f"- Interactive elements found: `{len(elements)}`")
    lines.append(f"- Personas used: `{', '.join(personas) if personas else 'N/A'}`")
    lines.append(f"- Traces: `{len(traces)}`")
    total_actions = click_count + input_count
    input_ratio = (input_count / total_actions) if total_actions else 0.0
    llm_used_traces = sum(1 for t in traces if t.get("llm_used"))
    browser_traces = sum(1 for t in traces if t.get("mode") == "browser")
    fallback_traces = sum(1 for t in traces if t.get("mode") == "html-fallback")
    screenshot_traces = sum(1 for t in traces if any(s for s in t.get("steps", []) if s.get("screenshot_path")))
    lines.append(f"- Average actions per trace: `{avg_actions:.2f}`")
    lines.append(f"- Total clicks: `{click_count}`")
    lines.append(f"- Total inputs: `{input_count}`")
    lines.append(f"- Input ratio: `{input_ratio:.2%}`")
    lines.append(f"- Browser traces: `{browser_traces}`")
    lines.append(f"- HTML fallback traces: `{fallback_traces}`")
    lines.append(f"- Traces with screenshots: `{screenshot_traces}`")
    lines.append(f"- Traces that used LLM: `{llm_used_traces}`")
    lines.append("")
    lines.append("## Suggested reportable metrics")
    lines.append("")
    lines.append("- Persona cohesion / separation from the lightweight reproduction")
    lines.append("- URL exploration breadth: interactive elements discovered, actions executed, and persona diversity")
    lines.append("- Browser vs fallback ratio")
    lines.append("- Screenshot-backed traces and LLM-in-the-loop traces")
    lines.append("")
    lines.append("## Notes")
    lines.append("")
    lines.append("This report summarizes the URL-based GUI tester. If browser/network access is unavailable, the script may fall back to offline mode.")
    lines.append("For the PersonaTester reproduction, use the other summary section generated from `personatester_results.json`.")

    return "\n".join(lines) + "\n"


def summarize(results: dict) -> str:
    if "traces" in results and "url" in results:
        return summarize_url_results(results)
    return summarize_persona_results(results)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate markdown summary from PersonaTester results")
    parser.add_argument("--input", default="personatester_results.json")
    parser.add_argument("--output", default="results_summary.md")
    args = parser.parse_args()

    results = load_results(args.input)
    text = summarize(results)
    Path(args.output).write_text(text, encoding="utf-8")
    print(f"Saved summary to {Path(args.output).resolve()}")


if __name__ == "__main__":
    main()
