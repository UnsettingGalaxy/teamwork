"""Minimal reproduction of the core idea in *Towards Automated Crowdsourced Testing via Personified-LLM*.

This script does **not** reimplement the full Android/MLLM system from the paper.
Instead, it reproduces the paper's central experimental idea in a lightweight way:

1. Model nine personas as combinations of:
   - testing mindset
   - exploration strategy
   - interaction habit
2. Generate persona-conditioned GUI test traces.
3. Compare trace similarity using the paper's idea of action-text encoding + sequence embedding.
4. Measure intra-persona cohesion and inter-persona separation.

The implementation is deterministic and self-contained, so it can run without API keys.
It is suitable as a compact code reproduction scaffold for the paper.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations, product
from pathlib import Path
import argparse
import json
import math
import random
from typing import Iterable, Sequence


# -----------------------------
# Persona definition
# -----------------------------

MINDSSETS = {
    "A": "sequential_and_coherent",
    "B": "divergent_and_non_linear",
}

STRATEGIES = {
    "a": "click_oriented",
    "b": "core_function_focused",
    "c": "input_oriented",
}

HABITS = {
    "i": "valid_and_short",
    "ii": "valid_and_long",
    "iii": "invalid",
}


@dataclass(frozen=True)
class Persona:
    code: str
    mindset: str
    strategy: str
    habit: str

    @property
    def label(self) -> str:
        return f"Persona {self.code}"


@dataclass(frozen=True)
class Action:
    verb: str
    target: str
    value: str | None = None

    def to_text(self) -> str:
        if self.value is None:
            return f"{self.verb} {self.target}".strip()
        return f"{self.verb} {self.target} {self.value}".strip()


GUI_WIDGETS = [
    "alarm switch",
    "add button",
    "save button",
    "menu button",
    "type dropdown",
    "hour field",
    "minute field",
    "vibration toggle",
    "sound settings",
    "help button",
]


# -----------------------------
# Trace generation
# -----------------------------


def build_personas() -> list[Persona]:
    codes = ["A", "B", "C", "D", "E", "F", "G", "H", "I"]
    combos = list(product(MINDSSETS.items(), STRATEGIES.items(), HABITS.items()))
    personas = []
    for code, ((_, m_val), (_, s_val), (_, h_val)) in zip(codes, combos):
        personas.append(Persona(code=code, mindset=m_val, strategy=s_val, habit=h_val))
    return personas


def persona_seed(persona: Persona, task: str, run_id: int) -> int:
    import hashlib

    payload = f"{persona.code}|{persona.mindset}|{persona.strategy}|{persona.habit}|{task}|{run_id}".encode("utf-8")
    return int(hashlib.sha256(payload).hexdigest()[:8], 16)


def choose_widget(strategy: str, rng: random.Random) -> str:
    if strategy == "click_oriented":
        pool = ["alarm switch", "add button", "save button", "menu button", "help button", "vibration toggle"]
    elif strategy == "core_function_focused":
        pool = ["alarm switch", "menu button", "type dropdown", "hour field", "minute field", "save button"]
    else:
        pool = ["hour field", "minute field", "type dropdown", "save button"]
    return rng.choice(pool)


def generate_input_value(habit: str, widget: str, rng: random.Random) -> str:
    if habit == "valid_and_short":
        return rng.choice(["7:30", "08", "on", "work"])
    if habit == "valid_and_long":
        return rng.choice([
            "This is a very long note used to stress the input component",
            "999999999999999999999999999999",
            "Alarm for tomorrow morning with many repeated characters xxxxxxxxxxxxxxxxx",
        ])
    return rng.choice(["@#!", "-1", "", "   ", "abc\n123"])


def generate_trace(persona: Persona, task: str, run_id: int, steps: int = 8) -> list[Action]:
    rng = random.Random(persona_seed(persona, task, run_id))
    actions: list[Action] = []

    if persona.mindset == "sequential_and_coherent":
        base_order = ["add button", "menu button", "type dropdown", "hour field", "minute field", "save button"]
    else:
        base_order = ["add button", "help button", "vibration toggle", "sound settings", "menu button", "save button"]

    for i in range(steps):
        if i < len(base_order) and persona.strategy != "click_oriented":
            widget = base_order[i]
        else:
            widget = choose_widget(persona.strategy, rng)

        if widget in {"hour field", "minute field", "type dropdown"}:
            value = generate_input_value(persona.habit, widget, rng)
            actions.append(Action("input", widget, value))
        else:
            actions.append(Action("click", widget))

    return actions


# -----------------------------
# Similarity computation
# -----------------------------


def action_vector(action_text: str, dim: int = 32) -> list[float]:
    vec = [0.0] * dim
    for idx, ch in enumerate(action_text.lower()):
        vec[idx % dim] += (ord(ch) % 97) / 97.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def embed_trace(actions: Sequence[Action]) -> list[float]:
    dim = 32
    seq = [action_vector(a.to_text(), dim=dim) for a in actions]
    if not seq:
        return [0.0] * dim
    # lightweight BiLSTM-like summary: forward + backward weighted averages
    forward = [0.0] * dim
    backward = [0.0] * dim
    for i, v in enumerate(seq, 1):
        w = i / len(seq)
        for j in range(dim):
            forward[j] += w * v[j]
    for i, v in enumerate(reversed(seq), 1):
        w = i / len(seq)
        for j in range(dim):
            backward[j] += w * v[j]
    emb = [f + b for f, b in zip(forward, backward)]
    norm = math.sqrt(sum(v * v for v in emb)) or 1.0
    return [v / norm for v in emb]


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def pairwise_mean(values: Iterable[float]) -> float:
    vals = list(values)
    return sum(vals) / len(vals) if vals else 0.0


# -----------------------------
# Experiment runner
# -----------------------------


def run_experiment(task: str = "alarm clock management", runs_per_persona: int = 5) -> dict:
    personas = build_personas()
    traces: dict[str, list[list[Action]]] = {}
    embeddings: dict[str, list[list[float]]] = {}

    for persona in personas:
        p_traces = [generate_trace(persona, task, run_id) for run_id in range(runs_per_persona)]
        traces[persona.code] = p_traces
        embeddings[persona.code] = [embed_trace(trace) for trace in p_traces]

    cohesion = {}
    for persona in personas:
        sims = []
        embs = embeddings[persona.code]
        for i, j in combinations(range(runs_per_persona), 2):
            sims.append(cosine_similarity(embs[i], embs[j]))
        cohesion[persona.code] = pairwise_mean(sims)

    separation = {}
    for p1, p2 in combinations(personas, 2):
        sims = []
        for e1 in embeddings[p1.code]:
            for e2 in embeddings[p2.code]:
                sims.append(cosine_similarity(e1, e2))
        separation[f"{p1.code}-{p2.code}"] = pairwise_mean(sims)

    return {
        "task": task,
        "runs_per_persona": runs_per_persona,
        "personas": [
            {
                "code": p.code,
                "mindset": p.mindset,
                "strategy": p.strategy,
                "habit": p.habit,
            }
            for p in personas
        ],
        "cohesion": cohesion,
        "separation": separation,
        "sample_traces": {
            p.code: [trace[0].to_text() for trace in traces[p.code]] for p in personas[:3]
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Minimal reproduction of PersonaTester")
    parser.add_argument("--task", default="alarm clock management")
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--output", default="personatester_results.json")
    args = parser.parse_args()

    result = run_experiment(task=args.task, runs_per_persona=args.runs)
    out_path = Path(args.output)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"Saved results to {out_path.resolve()}")
    print("Top-3 persona cohesion:")
    for code, score in sorted(result["cohesion"].items(), key=lambda kv: kv[1], reverse=True)[:3]:
        print(f"  Persona {code}: {score:.4f}")


if __name__ == "__main__":
    main()
