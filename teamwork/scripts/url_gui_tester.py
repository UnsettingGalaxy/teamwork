"""URL-based GUI tester for the PersonaTester reproduction.

Supports three modes:
1. random URL selection from a built-in list
2. HTML-based lightweight analysis
3. real browser automation via Playwright when installed

If Playwright is unavailable, the script falls back to HTML analysis.

Usage examples:
    python3 url_gui_tester.py --output url_test_results.json
    python3 url_gui_tester.py --random-url --browser --output url_test_results.json
    python3 url_gui_tester.py --url https://example.com --browser --output url_test_results.json
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import random
import re
import textwrap
from dataclasses import dataclass, asdict, field
import time
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OFFLINE_SAMPLE_PATH = PROJECT_ROOT / "data" / "offline_sample.html"


def load_dotenv(path: Path | None = None) -> None:
    env_path = path or PROJECT_ROOT / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


load_dotenv()

try:
    import requests
except ImportError:
    requests = None

from html.parser import HTMLParser


MINDSSETS = {"A": "sequential_and_coherent", "B": "divergent_and_non_linear"}
STRATEGIES = {"a": "click_oriented", "b": "core_function_focused", "c": "input_oriented"}
HABITS = {"i": "valid_and_short", "ii": "valid_and_long", "iii": "invalid"}
RANDOM_URLS = [
    "https://www.wikipedia.org",
    "https://www.python.org",
    "https://www.mozilla.org",
    "https://www.gnu.org",
    "https://www.w3.org",
    "https://www.reddit.com",
    "https://news.ycombinator.com",
    "https://www.stackoverflow.com",
]


@dataclass(frozen=True)
class Persona:
    code: str
    mindset: str
    strategy: str
    habit: str


@dataclass
class WebAction:
    kind: str
    label: str
    value: str | None = None
    href: str | None = None


@dataclass
class StepRecord:
    step_id: int
    action: str
    target_tag: str
    target_label: str
    target_href: str | None
    target_selector: str | None
    value: str | None
    persona_code: str
    strategy: str
    habit: str
    source_mode: str
    candidate_count: int
    screenshot_path: str | None = None
    llm_suggested: dict[str, Any] | None = None
    raw_response: str | None = None


@dataclass
class Element:
    tag: str
    label: str
    href: str | None = None
    input_type: str | None = None
    selector: str | None = None


class FetchError(RuntimeError):
    pass


class BrowserUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class LLMAnalysis:
    page_summary: str
    candidate_actions: list[dict[str, str]]
    suggested_action: dict[str, str] | None
    raw_response: str | None = None
    mode: str = "stub"


def build_personas() -> list[Persona]:
    # Nine representative personas, consistent with the lightweight reproduction.
    selected = [
        ("A", "sequential_and_coherent", "click_oriented", "valid_and_short"),
        ("B", "sequential_and_coherent", "click_oriented", "valid_and_long"),
        ("C", "sequential_and_coherent", "click_oriented", "invalid"),
        ("D", "sequential_and_coherent", "core_function_focused", "valid_and_short"),
        ("E", "sequential_and_coherent", "core_function_focused", "valid_and_long"),
        ("F", "sequential_and_coherent", "core_function_focused", "invalid"),
        ("G", "sequential_and_coherent", "input_oriented", "valid_and_short"),
        ("H", "sequential_and_coherent", "input_oriented", "valid_and_long"),
        ("I", "sequential_and_coherent", "input_oriented", "invalid"),
    ]
    return [Persona(code=c, mindset=m, strategy=s, habit=h) for c, m, s, h in selected]


def persona_seed(persona: Persona, url: str, run_id: int) -> int:
    payload = f"{persona.code}|{persona.mindset}|{persona.strategy}|{persona.habit}|{url}|{run_id}".encode("utf-8")
    return int(hashlib.sha256(payload).hexdigest()[:8], 16)


def select_random_url(seed: int | None = None) -> str:
    urls = [u for u in RANDOM_URLS if u]
    if not urls:
        raise ValueError("No random URLs configured")
    return random.Random(seed).choice(urls)


def fetch_html(url: str, timeout: int = 15) -> str:
    if requests is None:
        return fetch_page_text(url, timeout=timeout)
    headers = {"User-Agent": "Mozilla/5.0 PersonaTester/1.0"}
    session = requests.Session()
    session.trust_env = False
    try:
        response = session.get(url, headers=headers, timeout=timeout)
        response.raise_for_status()
        return response.text
    except requests.RequestException as exc:
        raise FetchError(f"Failed to fetch {url}: {exc}") from exc


def load_offline_sample() -> str:
    if not OFFLINE_SAMPLE_PATH.exists():
        raise FileNotFoundError(f"Offline sample file not found: {OFFLINE_SAMPLE_PATH}")
    return OFFLINE_SAMPLE_PATH.read_text(encoding="utf-8")


def fetch_page_text(url: str, timeout: int = 15) -> str:
    request = Request(url, headers={"User-Agent": "Mozilla/5.0 PersonaTester/1.0"})
    try:
        with urlopen(request, timeout=timeout) as response:
            content_type = response.headers.get_content_type()
            charset = response.headers.get_content_charset() or "utf-8"
            payload = response.read()
            if content_type.startswith("text/") or content_type in {"application/xhtml+xml", "application/xml"}:
                return payload.decode(charset, errors="replace")
            return payload.decode("utf-8", errors="replace")
    except Exception as exc:
        raise FetchError(f"Failed to fetch {url}: {exc}") from exc


class _SimpleHTMLCollector(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.title = ""
        self.h1 = ""
        self.elements: list[Element] = []
        self._capture_title = False
        self._capture_h1 = False
        self._buffer: list[str] = []
        self._current_tag: str | None = None
        self._current_attrs: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs):
        attrs_dict = {k: v for k, v in attrs}
        if tag == "title":
            self._capture_title = True
            self._buffer = []
        elif tag == "h1" and not self.h1:
            self._capture_h1 = True
            self._buffer = []
        if tag in {"a", "button", "input", "textarea", "select"}:
            label = normalize_text(attrs_dict.get("aria-label") or attrs_dict.get("placeholder") or attrs_dict.get("name") or attrs_dict.get("id") or attrs_dict.get("value") or tag)
            href = attrs_dict.get("href")
            self.elements.append(Element(tag=tag, label=label or tag, href=href, input_type=attrs_dict.get("type")))

    def handle_endtag(self, tag: str):
        if tag == "title" and self._capture_title:
            self.title = normalize_text("".join(self._buffer))
            self._capture_title = False
        elif tag == "h1" and self._capture_h1:
            self.h1 = normalize_text("".join(self._buffer))
            self._capture_h1 = False
        self._buffer = []

    def handle_data(self, data: str):
        if self._capture_title or self._capture_h1:
            self._buffer.append(data)


def extract_page_title(html_text: str) -> str:
    parser = _SimpleHTMLCollector()
    parser.feed(html_text)
    return parser.title or parser.h1 or "Untitled page"


def normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()[:80]


def extract_elements(page_url: str, html_text: str, max_items: int = 24) -> list[Element]:
    parser = _SimpleHTMLCollector()
    parser.feed(html_text)
    elements: list[Element] = []
    for el in parser.elements:
        href = urljoin(page_url, el.href) if el.href else None
        elements.append(Element(tag=el.tag, label=el.label, href=href, input_type=el.input_type))
    seen, uniq = set(), []
    for el in elements:
        key = (el.tag, el.label, el.href, el.input_type)
        if key in seen:
            continue
        seen.add(key)
        uniq.append(el)
        if len(uniq) >= max_items:
            break
    return uniq


def choose_targets(persona: Persona, elements: list[Element], rng: random.Random) -> list[Element]:
    if not elements:
        return []
    input_like = [e for e in elements if is_editable_control(e)]
    click_like = [e for e in elements if e.tag in {"a", "button"} or (e.tag == "input" and not is_editable_control(e))]
    if persona.strategy == "click_oriented":
        pool = click_like or input_like or elements
    elif persona.strategy == "core_function_focused":
        pool = [e for e in elements if any(k in e.label.lower() for k in ["login", "search", "submit", "save", "start", "register", "checkout", "sign in", "sign up"])] or click_like or input_like or elements
    else:
        pool = input_like or click_like or elements
    return pool[:5] if persona.mindset == "sequential_and_coherent" else rng.sample(pool, k=min(5, len(pool)))


def field_role_from_candidate(candidate: dict[str, str]) -> str:
    text = " ".join(
        str(candidate.get(key, ""))
        for key in ("target_label", "target_selector", "input_type")
    ).lower()
    input_type = str(candidate.get("input_type", "")).lower()
    if input_type == "password" or "password" in text or "passwd" in text or "pwd" in text:
        return "password"
    if any(k in text for k in ["user", "username", "login", "account", "email", "mail"]):
        return "username"
    if "search" in text or "query" in text or "keyword" in text:
        return "search"
    return "generic"


def generate_input_value(habit: str, rng: random.Random, field_role: str = "generic") -> str:
    if field_role == "username":
        if habit == "invalid":
            return rng.choice(["", "invalid_user", "@@@"])
        return rng.choice(["standard_user", "test_user", "user@example.com"])
    if field_role == "password":
        if habit == "invalid":
            return rng.choice(["", "wrong_password", "123"])
        return rng.choice(["secret_sauce", "Password123!", "test_password"])
    if field_role == "search":
        if habit == "invalid":
            return rng.choice(["", "@@@", "<script>"])
        return rng.choice(["test", "laptop", "python"])
    if habit == "valid_and_short":
        return rng.choice(["test", "abc", "123", "ok"])
    if habit == "valid_and_long":
        return rng.choice([
            "This is a long synthetic input used for GUI testing",
            "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
            "Longer text to explore layout, truncation, and edge cases in the input field",
        ])
    return rng.choice(["", "@@@", "-1", "<script>", "\n", "   "])


EDITABLE_INPUT_TYPES = {"", "text", "search", "email", "password", "url", "tel", "number"}
NON_EDITABLE_INPUT_TYPES = {"button", "submit", "reset", "checkbox", "radio", "file", "hidden", "image", "range", "color", "date", "datetime-local", "month", "time", "week"}


def is_editable_control(el: Element) -> bool:
    tag = el.tag.lower()
    input_type = (el.input_type or "").lower()
    if tag in {"textarea", "select"}:
        return True
    if tag == "input":
        return input_type in EDITABLE_INPUT_TYPES and input_type not in NON_EDITABLE_INPUT_TYPES
    return False


def build_candidate_actions(elements: list[Element], limit: int = 8) -> list[dict[str, str]]:
    candidates: list[dict[str, str]] = []
    for el in elements[:limit]:
        tag = el.tag.lower()
        if is_editable_control(el):
            action_type = "input"
        elif tag in {"button", "a", "input"} or tag:
            action_type = "click"
        else:
            action_type = "click"
        candidates.append(
            {
                "action": action_type,
                "target_tag": el.tag,
                "target_label": el.label,
                "target_href": el.href or "",
                "target_selector": el.selector or "",
                "input_type": el.input_type or "",
            }
        )
    if not candidates:
        candidates.append({"action": "noop", "target_tag": "none", "target_label": "No interactive elements found", "target_href": "", "target_selector": "", "input_type": ""})
    return candidates


def summarize_page(title: str, url: str, elements: list[Element]) -> str:
    tags = sorted({e.tag for e in elements})
    labels = [e.label for e in elements[:5]]
    label_text = ", ".join(labels) if labels else "no obvious interactive controls"
    tag_text = ", ".join(tags) if tags else "none"
    return f"Page '{title}' at {url} exposes {len(elements)} interactive elements. Main tags: {tag_text}. Sample controls: {label_text}."


def choose_suggested_action(candidates: list[dict[str, str]], persona: Persona, rng: random.Random) -> dict[str, str] | None:
    if not candidates:
        return None
    input_candidates = [c for c in candidates if c["action"] == "input"]
    click_candidates = [c for c in candidates if c["action"] == "click"]
    if persona.strategy == "click_oriented":
        preferred = click_candidates or input_candidates
    elif persona.strategy == "core_function_focused":
        preferred = [c for c in candidates if any(k in c["target_label"].lower() for k in ["login", "search", "submit", "save", "start", "register", "checkout", "sign in", "sign up"])] or click_candidates or input_candidates
    else:
        preferred = input_candidates or click_candidates
    if persona.habit == "invalid" and input_candidates:
        preferred = input_candidates
    pool = preferred or candidates
    return rng.choice(pool)


def choose_rule_action(candidates: list[dict[str, str]], persona: Persona, recent_steps: list[dict[str, Any]]) -> dict[str, str] | None:
    if not candidates:
        return None
    done = {(str(s.get("action", "")), str(s.get("selector") or s.get("label") or "")) for s in recent_steps}
    input_candidates = [c for c in candidates if c["action"] == "input" and ("input", c.get("target_selector") or c.get("target_label", "")) not in done]
    click_candidates = [c for c in candidates if c["action"] == "click" and ("click", c.get("target_selector") or c.get("target_label", "")) not in done]

    # Fill login/search/form fields before submitting. Include selector and input_type,
    # because many modern pages use IDs such as #user-name and type=password without
    # visible labels.
    role_priority = {"username": 0, "password": 1, "search": 2, "generic": 3}
    obvious_inputs = [
        c for c in input_candidates
        if field_role_from_candidate(c) != "generic"
        or any(k in c.get("target_label", "").lower() for k in ["first", "last", "postal", "zip"])
    ]
    if obvious_inputs:
        return sorted(obvious_inputs, key=lambda c: role_priority.get(field_role_from_candidate(c), 99))[0]

    # Once inputs are handled, prefer primary action buttons.
    primary_clicks = [
        c for c in click_candidates
        if any(k in " ".join([c.get("target_label", ""), c.get("target_selector", "")]).lower() for k in ["login", "submit", "search", "continue", "checkout", "add to cart", "cart"])
    ]
    if primary_clicks:
        return primary_clicks[0]

    if persona.strategy == "input_oriented" and input_candidates:
        return input_candidates[0]
    if persona.strategy == "core_function_focused" and (primary_clicks or obvious_inputs):
        return (primary_clicks or obvious_inputs)[0]
    if persona.strategy == "click_oriented" and click_candidates:
        return click_candidates[0]
    return None


def build_llm_prompt(title: str, url: str, persona: Persona, candidates: list[dict[str, str]], recent_steps: list[dict[str, Any]] | None = None) -> str:
    recent_steps = recent_steps or []
    enriched_candidates = []
    for candidate in candidates:
        item = dict(candidate)
        if item.get("action") == "input":
            item["field_role"] = field_role_from_candidate(item)
        enriched_candidates.append(item)
    prompt_payload = {
        "page_title": title,
        "url": url,
        "persona": asdict(persona),
        "candidates": enriched_candidates,
        "recent_steps": recent_steps,
        "instruction": (
            "You are controlling a real browser GUI. Choose exactly one next action from candidates and reply with JSON only. "
            "Use target_selector when possible. If filling a login form, fill username/account/email fields before password fields, "
            "then click the login/submit button. For common demo login pages, realistic valid credentials may be username "
            "standard_user and password secret_sauce. If the chosen action is input, include a realistic string in the value field."
        ),
        "decision_hints": {
            "click_oriented": "Prefer clickable links and buttons after necessary fields are filled.",
            "core_function_focused": "Prefer primary page goals such as login, search, submit, save, register, checkout, sign in, sign up.",
            "input_oriented": "Prefer text fields, textareas, select controls, or other editable form elements.",
            "invalid_habit": "Use malformed or edge-case values only when the persona habit is invalid; otherwise use plausible valid values.",
        },
    }
    return json.dumps(prompt_payload, ensure_ascii=False, indent=2)


def _extract_json_object(text: str) -> dict[str, Any] | None:
    if not text:
        return None
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    try:
        return json.loads(text[start : end + 1])
    except Exception:
        return None


def parse_llm_action(raw_response: str | None, candidates: list[dict[str, str]]) -> dict[str, str] | None:
    if not raw_response:
        return None
    payload = _extract_json_object(raw_response)
    if not payload:
        return None
    action = str(payload.get("action", "")).strip().lower()
    target_label = str(payload.get("target_label", "")).strip().lower()
    target_tag = str(payload.get("target_tag", "")).strip().lower()
    value = str(payload.get("value", "")).strip()

    def _normalize_text_for_match(text: str) -> str:
        return normalize_text(text).lower()

    for candidate in candidates:
        cand_action = candidate.get("action", "").strip().lower()
        cand_label = _normalize_text_for_match(candidate.get("target_label", ""))
        cand_tag = candidate.get("target_tag", "").strip().lower()
        if action and cand_action != action:
            continue
        if target_label and target_label not in cand_label:
            continue
        if target_tag and cand_tag != target_tag:
            continue
        resolved = dict(candidate)
        if value and cand_action == "input":
            resolved["value"] = value
        elif cand_action == "input" and not value:
            resolved["value"] = "test"
        return resolved
    return None


def call_llm_next_action(prompt: str, llm_backend: str | None = None, screenshot_base64: str | None = None) -> tuple[str | None, str]:
    backend = (llm_backend or os.getenv("PERSONA_LLM_BACKEND", "stub")).lower()
    if backend in {"stub", "mock", "off"}:
        return None, "stub"

    try:
        from openai import OpenAI
    except Exception as exc:
        raise RuntimeError("openai package is not installed") from exc

    if backend == "deepseek":
        api_key = os.getenv("DEEPSEEK_API_KEY") or os.getenv("OPENAI_API_KEY")
        default_model = "deepseek-chat"
        default_base_url = "https://api.deepseek.com"
    elif backend == "qwen":
        api_key = os.getenv("DASHSCOPE_API_KEY") or os.getenv("QWEN_API_KEY") or os.getenv("OPENAI_API_KEY")
        default_model = "qwen-plus"
        default_base_url = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    else:
        api_key = os.getenv("OPENAI_API_KEY")
        default_model = "gpt-4o-mini"
        default_base_url = None
    if not api_key:
        raise RuntimeError(f"API key is required for backend '{backend}'. Set DEEPSEEK_API_KEY, DASHSCOPE_API_KEY, QWEN_API_KEY, or OPENAI_API_KEY in .env")

    model = os.getenv("PERSONA_LLM_MODEL", default_model)
    base_url = os.getenv("PERSONA_LLM_BASE_URL") or default_base_url

    client_kwargs: dict[str, Any] = {"api_key": api_key}
    if base_url:
        client_kwargs["base_url"] = base_url
    client = OpenAI(**client_kwargs)

    use_responses = os.getenv("PERSONA_LLM_USE_RESPONSES", "0").lower() in {"1", "true", "yes"}
    temperature_env = os.getenv("PERSONA_LLM_TEMPERATURE")
    request_kwargs: dict[str, Any] = {}
    if temperature_env is not None:
        request_kwargs["temperature"] = float(temperature_env)

    if use_responses and hasattr(client, "responses"):
        response_input: Any = prompt
        if screenshot_base64:
            response_input = [
                {
                    "role": "user",
                    "content": [
                        {"type": "input_text", "text": prompt},
                        {"type": "input_image", "image_url": f"data:image/png;base64,{screenshot_base64}"},
                    ],
                }
            ]
        response = client.responses.create(
            model=model,
            input=response_input,
            **request_kwargs,
        )
        text = getattr(response, "output_text", None) or str(response)
        return text, backend

    user_content: Any = prompt
    if screenshot_base64:
        user_content = [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{screenshot_base64}"}},
        ]
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": "You are a GUI testing agent. Return JSON only."},
            {"role": "user", "content": user_content},
        ],
        **request_kwargs,
    )
    text = response.choices[0].message.content or ""
    return text, backend


def get_llm_analysis(title: str, url: str, persona: Persona, candidates: list[dict[str, str]], rng: random.Random, recent_steps: list[dict[str, Any]] | None = None, llm_backend: str | None = None, screenshot_base64: str | None = None) -> LLMAnalysis:
    summary = summarize_page(title, url, [Element(tag=c["target_tag"], label=c["target_label"], href=c["target_href"] or None, input_type=c["input_type"] or None) for c in candidates])
    prompt = build_llm_prompt(title, url, persona, candidates, recent_steps=recent_steps)
    raw_response, backend_mode = call_llm_next_action(prompt, llm_backend=llm_backend, screenshot_base64=screenshot_base64)
    parsed = parse_llm_action(raw_response, candidates)
    suggested = parsed or choose_suggested_action(candidates, persona, rng)
    return LLMAnalysis(page_summary=summary, candidate_actions=candidates, suggested_action=suggested, raw_response=raw_response, mode=backend_mode)


def build_step_records(persona: Persona, run_id: int, elements: list[Element], actions: list[WebAction], source_mode: str, selectors: list[str | None] | None = None, screenshots: list[str | None] | None = None, llm_suggested: dict[str, Any] | None = None, raw_response: str | None = None) -> list[StepRecord]:
    step_records: list[StepRecord] = []
    candidate_count = len(elements)
    for idx, (el, action) in enumerate(zip(elements, actions)):
        step_records.append(
            StepRecord(
                step_id=idx,
                action=action.kind,
                target_tag=el.tag,
                target_label=el.label,
                target_href=el.href,
                target_selector=(selectors[idx] if selectors and idx < len(selectors) else None),
                value=action.value,
                persona_code=persona.code,
                strategy=persona.strategy,
                habit=persona.habit,
                source_mode=source_mode,
                candidate_count=candidate_count,
                screenshot_path=(screenshots[idx] if screenshots and idx < len(screenshots) else None),
                llm_suggested=llm_suggested,
                raw_response=raw_response,
            )
        )
    return step_records


def simulate_visit(url: str, persona: Persona, run_id: int, elements: list[Element]) -> dict:
    rng = random.Random(persona_seed(persona, url, run_id))
    chosen_targets = choose_targets(persona, elements, rng)
    actions: list[WebAction] = []
    selectors: list[str | None] = []
    for el in chosen_targets:
        if is_editable_control(el):
            candidate = {"target_label": el.label, "target_selector": el.selector or "", "input_type": el.input_type or ""}
            actions.append(WebAction(kind="input", label=el.label, value=generate_input_value(persona.habit, rng, field_role_from_candidate(candidate))))
        else:
            actions.append(WebAction(kind="click", label=el.label, href=el.href))
        selectors.append(None)
    step_records = build_step_records(persona, run_id, chosen_targets, actions, "html", selectors=selectors)
    return {
        "persona": asdict(persona),
        "run_id": run_id,
        "actions": [asdict(a) for a in actions],
        "steps": [asdict(step) for step in step_records],
        "num_actions": len(actions),
        "num_steps": len(step_records),
    }


def browser_visit(url: str, persona: Persona, run_id: int, output_dir: Path, llm_backend: str | None = None, max_steps: int = 10, llm_policy: str = "fallback", max_llm_calls: int = 3) -> dict:
    """Explore a page with a browser.

    LLM calls are intentionally optional and budgeted. The default policy uses
    deterministic GUI-testing rules first, and asks the LLM only when the rule
    engine cannot confidently choose a next action.
    """
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        raise BrowserUnavailable("Playwright is not installed") from exc

    llm_policy = (llm_policy or "fallback").lower()
    if llm_policy not in {"off", "fallback", "first", "always"}:
        raise ValueError("llm_policy must be one of: off, fallback, first, always")
    max_llm_calls = max(0, max_llm_calls)

    actions: list[WebAction] = []
    screenshots: list[str | None] = []
    chosen_targets: list[Element] = []
    chosen_selectors: list[str | None] = []
    llm_used = False
    llm_calls = 0
    raw_response: str | None = None
    llm_suggested: dict[str, Any] | None = None

    def _safe_page_content(page) -> str:
        for _ in range(3):
            try:
                page.wait_for_load_state("domcontentloaded", timeout=1000)
            except Exception:
                pass
            try:
                return page.content()
            except Exception:
                try:
                    page.wait_for_timeout(250)
                except Exception:
                    break
        return ""

    def _screenshot_for_llm(page, step_idx: int) -> tuple[str | None, str | None]:
        try:
            screenshot_dir = output_dir / "screenshots"
            screenshot_dir.mkdir(parents=True, exist_ok=True)
            screenshot_path = screenshot_dir / f"persona_{persona.code}_run_{run_id}_step_{step_idx}.png"
            payload = page.screenshot(path=str(screenshot_path), full_page=False)
            return str(screenshot_path), base64.b64encode(payload).decode("ascii")
        except Exception:
            return None, None

    def _collect_elements_from_js(page) -> list[Element]:
        try:
            data = page.evaluate(
                """
                () => {
                  const isVisible = (el) => {
                    const s = window.getComputedStyle(el);
                    const r = el.getBoundingClientRect();
                    return s && s.visibility !== 'hidden' && s.display !== 'none' && r.width > 0 && r.height > 0;
                  };
                  const textOf = (el) => {
                    const aria = el.getAttribute('aria-label') || '';
                    const placeholder = el.getAttribute('placeholder') || '';
                    const name = el.getAttribute('name') || '';
                    const id = el.getAttribute('id') || '';
                    const title = el.getAttribute('title') || '';
                    const value = el.value || el.getAttribute('value') || '';
                    const txt = (el.innerText || el.textContent || '').trim();
                    return aria || placeholder || name || id || title || value || txt || el.tagName.toLowerCase();
                  };
                  const selectorOf = (el) => {
                    if (el.id) return '#' + CSS.escape(el.id);
                    if (el.getAttribute('data-test')) return '[data-test="' + el.getAttribute('data-test') + '"]';
                    if (el.name) return el.tagName.toLowerCase() + '[name="' + el.name + '"]';
                    if (el.placeholder) return el.tagName.toLowerCase() + '[placeholder="' + el.placeholder + '"]';
                    return el.tagName.toLowerCase();
                  };
                  const results = [];
                  const selectors = [
                    'a', 'button', 'input', 'textarea', 'select',
                    '[role="button"]', '[role="textbox"]', '[contenteditable="true"]',
                    '[onclick]', '[tabindex]'
                  ];
                  const seen = new Set();
                  for (const sel of selectors) {
                    document.querySelectorAll(sel).forEach((el) => {
                      if (!isVisible(el)) return;
                      const tag = (el.tagName || '').toLowerCase();
                      const role = (el.getAttribute('role') || '').toLowerCase();
                      const href = el.getAttribute && el.getAttribute('href') ? el.getAttribute('href') : '';
                      const type = el.getAttribute && el.getAttribute('type') ? el.getAttribute('type') : '';
                      const label = textOf(el).slice(0, 120);
                      const selector = selectorOf(el);
                      const key = `${tag}|${role}|${label}|${href}|${type}|${selector}`;
                      if (seen.has(key)) return;
                      seen.add(key);
                      results.push({ tag: tag || (role === 'button' ? 'button' : 'input'), label, href, input_type: type, selector });
                    });
                  }
                  return results.slice(0, 64);
                }
                """
            )
            if isinstance(data, list):
                return [
                    Element(
                        tag=str(item.get("tag", "")).lower() or "input",
                        label=normalize_text(str(item.get("label", ""))) or "control",
                        href=(str(item.get("href", "")) or None),
                        input_type=(str(item.get("input_type", "")) or None),
                        selector=(str(item.get("selector", "")) or None),
                    )
                    for item in data
                ]
        except Exception:
            pass
        return []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.set_default_timeout(1500)
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=15000)
        except Exception as exc:
            browser.close()
            raise BrowserUnavailable(f"Failed to open page in browser: {exc}") from exc

        rng = random.Random(persona_seed(persona, url, run_id))
        recent_steps: list[dict[str, Any]] = []
        initial_content = _safe_page_content(page)
        page_title = extract_page_title(initial_content) if initial_content else page.url
        labels: list[Element] = []
        used_actions: set[tuple[str, str | None]] = set()

        for step_idx in range(max_steps):
            labels = _collect_elements_from_js(page)
            if not labels:
                try:
                    content = _safe_page_content(page)
                    labels = extract_elements(url, content, max_items=64) if content else []
                except Exception:
                    labels = []
            if not labels:
                break

            candidate_elements = [
                el for el in labels
                if ("input", el.selector or el.label) not in used_actions
                or (el.tag not in {"input", "textarea", "select"} and el.tag != "button")
            ]
            if not candidate_elements:
                break

            candidate_actions = build_candidate_actions(candidate_elements[:12])
            rule_chosen = choose_rule_action(candidate_actions, persona, recent_steps)
            should_call_llm = (
                llm_policy == "always"
                or (llm_policy == "first" and step_idx == 0 and rule_chosen is None)
                or (llm_policy == "fallback" and rule_chosen is None)
            ) and llm_calls < max_llm_calls

            step_screenshot_path: str | None = None
            if should_call_llm:
                step_screenshot_path, screenshot_base64 = _screenshot_for_llm(page, step_idx)
                llm = get_llm_analysis(page_title, page.url, persona, candidate_actions, rng, recent_steps=recent_steps, llm_backend=llm_backend, screenshot_base64=screenshot_base64)
                llm_calls += 1
                llm_used = llm_used or llm.mode != "stub"
                raw_response = llm.raw_response or raw_response
                llm_suggested = llm.suggested_action or llm_suggested
                chosen = llm.suggested_action or rule_chosen or choose_suggested_action(candidate_actions, persona, rng)
            else:
                chosen = rule_chosen or choose_suggested_action(candidate_actions, persona, rng)
            if not chosen or chosen.get("action") == "noop":
                break

            resolved = next(
                (
                    e for e in candidate_elements
                    if e.tag == chosen.get("target_tag")
                    and e.label == chosen.get("target_label")
                    and (not chosen.get("target_selector") or e.selector == chosen.get("target_selector"))
                ),
                candidate_elements[0],
            )
            resolved_selector = chosen.get("target_selector") or resolved.selector
            chosen_targets.append(resolved)
            chosen_selectors.append(resolved_selector)
            element = resolved
            action_kind = chosen.get("action")
            before_url = page.url

            if action_kind == "input" and is_editable_control(element):
                field_role = field_role_from_candidate(chosen)
                value = chosen.get("value") or generate_input_value(persona.habit, rng, field_role)
                if field_role == "password":
                    value = chosen.get("value") or generate_input_value(persona.habit, rng, "password")
                loc = None
                if resolved_selector:
                    try:
                        loc = page.locator(resolved_selector).first
                    except Exception:
                        loc = None
                if loc is None and element.label:
                    for selector in [
                        f'input[placeholder="{element.label}"]',
                        f'textarea[placeholder="{element.label}"]',
                        f'input[name="{element.label}"]',
                        f'input[id="{element.label}"]',
                    ]:
                        try:
                            candidate = page.locator(selector).first
                            if candidate.count() > 0:
                                loc = candidate
                                break
                        except Exception:
                            continue
                try:
                    if loc is not None:
                        if element.tag == "select":
                            try:
                                loc.select_option(label=value)
                            except Exception:
                                loc.select_option(index=0)
                        else:
                            loc.click(timeout=500)
                            loc.fill(value, timeout=1000)
                    actions.append(WebAction(kind="input", label=element.label, value=value, href=element.href))
                    used_actions.add(("input", resolved_selector or element.label))
                except Exception:
                    actions.append(WebAction(kind="input", label=element.label, value=value, href=element.href))
            else:
                loc = None
                if resolved_selector:
                    try:
                        loc = page.locator(resolved_selector).first
                    except Exception:
                        loc = None
                if loc is None and element.tag == "button":
                    loc = page.get_by_role("button", name=re.compile(re.escape(element.label), re.I)).first
                elif loc is None and element.tag == "a":
                    loc = page.locator(f'a:has-text("{element.label}")').first
                try:
                    if loc is not None:
                        with page.expect_navigation(wait_until="domcontentloaded", timeout=2500):
                            loc.click(timeout=1500)
                    elif element.tag in {"a", "button"}:
                        page.wait_for_timeout(200)
                except Exception:
                    try:
                        if loc is not None:
                            loc.click(timeout=1500)
                    except Exception:
                        pass
                actions.append(WebAction(kind="click", label=element.label, href=element.href))
                used_actions.add(("click", resolved_selector or element.label))
                try:
                    page.wait_for_load_state("domcontentloaded", timeout=1500)
                except Exception:
                    pass

            screenshots.append(step_screenshot_path)
            recent_steps.append({"step_id": step_idx, "action": actions[-1].kind, "label": element.label, "selector": resolved_selector, "url": before_url})
            content = _safe_page_content(page)
            page_title = extract_page_title(content) if content else page.url

            if page.is_closed():
                break

        browser.close()

    step_records = build_step_records(persona, run_id, chosen_targets, actions, "browser", selectors=chosen_selectors, screenshots=screenshots, llm_suggested=llm_suggested, raw_response=raw_response)
    return {
        "persona": asdict(persona),
        "run_id": run_id,
        "actions": [asdict(a) for a in actions],
        "steps": [asdict(step) for step in step_records],
        "num_actions": len(actions),
        "num_steps": len(step_records),
        "mode": "browser",
        "llm_used": llm_used,
        "llm_policy": llm_policy,
        "llm_calls": llm_calls,
        "max_llm_calls": max_llm_calls,
        "elements": [asdict(e) for e in labels],
        "page_title": page_title,
    }


def run(url: str | None, persona_code: str | None, runs: int, random_url: bool, seed: int | None, browser: bool, output_path: Path | None = None, llm_backend: str | None = None, max_steps: int = 10, llm_policy: str = "fallback", max_llm_calls: int = 3) -> dict:
    if not url or random_url:
        url = select_random_url(seed)

    personas = build_personas()
    if persona_code:
        personas = [p for p in personas if p.code.upper() == persona_code.upper()]
        if not personas:
            raise ValueError(f"Unknown persona code: {persona_code}")

    traces = []
    page_html = None
    title = url
    mode = "browser" if browser else "html"
    elements: list[Element] = []
    llm_summaries: list[dict[str, Any]] = []
    output_dir = (output_path.parent if output_path else Path("outputs"))
    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        if browser:
            browser_mode = True
            for persona in personas:
                for run_id in range(runs):
                    try:
                        traces.append(browser_visit(url, persona, run_id, output_dir, llm_backend=llm_backend, max_steps=max_steps, llm_policy=llm_policy, max_llm_calls=max_llm_calls))
                    except BrowserUnavailable as exc:
                        browser_mode = False
                        page_html = fetch_html(url)
                        elements = extract_elements(url, page_html)
                        title = extract_page_title(page_html)
                        traces.append(simulate_visit(url, persona, run_id, elements) | {"mode": "html-fallback", "browser_error": str(exc)})
            mode = "browser" if browser_mode else "html-fallback"
        else:
            page_html = fetch_html(url)
            title = extract_page_title(page_html)
            elements = extract_elements(url, page_html)
            traces = [simulate_visit(url, persona, run_id, elements) for persona in personas for run_id in range(runs)]
            mode = "html"
    except FetchError:
        offline_html = load_offline_sample()
        title = extract_page_title(offline_html)
        elements = extract_elements("file://offline_sample.html", offline_html)
        traces = [simulate_visit("file://offline_sample.html", persona, run_id, elements) for persona in personas for run_id in range(runs)]
        mode = "offline-fallback"
        url = "file://offline_sample.html"

    if not elements and page_html:
        elements = extract_elements(url, page_html)
        title = title or extract_page_title(page_html)

    browser_elements: list[Element] = []
    for trace in traces:
        trace_elements = trace.get("elements")
        if trace_elements:
            browser_elements = [Element(**e) for e in trace_elements if isinstance(e, dict)]
            break
    if browser_elements:
        elements = browser_elements
    candidate_actions = build_candidate_actions(elements)
    for persona in personas:
        rng = random.Random(persona_seed(persona, url, 0))
        rule_suggestion = choose_rule_action(candidate_actions, persona, []) or choose_suggested_action(candidate_actions, persona, rng)
        summary = summarize_page(title, url, elements)
        llm_summaries.append({
            "persona": persona.code,
            "page_summary": summary,
            "candidate_actions": candidate_actions,
            "suggested_action": rule_suggestion,
            "raw_response": None,
            "mode": "rule",
        })

    step_count = sum(len(trace.get("steps", [])) for trace in traces)
    result = {
        "url": url,
        "title": title,
        "base_domain": urlparse(url).netloc,
        "num_elements_found": len(elements),
        "elements": [asdict(e) for e in elements],
        "traces": traces,
        "llm_summaries": llm_summaries,
        "candidate_actions": candidate_actions,
        "step_count": step_count,
        "mode": mode,
    }
    return result


def _find_trace_for_persona(traces: list[dict[str, Any]], persona_code: str) -> dict[str, Any] | None:
    for trace in traces:
        persona = trace.get("persona", {})
        if str(persona.get("code", "")).upper() == persona_code.upper():
            return trace
    return None


def _best_selector_for_element(el: Element) -> str | None:
    if el.selector:
        return el.selector
    if el.href and el.tag == "a":
        return f'a[href="{el.href}"]'
    if el.input_type and el.tag == "input":
        if el.label:
            return f'{el.tag}[type="{el.input_type}"]'
        return f'{el.tag}[type="{el.input_type}"]'
    return None


def replay_trace(trace: dict[str, Any], source_url: str, output_dir: Path, headless: bool = False, delay: float = 0.0) -> dict:
    try:
        from playwright.sync_api import sync_playwright
    except Exception as exc:
        raise BrowserUnavailable("Playwright is not installed") from exc

    persona = trace.get("persona", {})
    steps = trace.get("steps", [])
    if not steps:
        raise ValueError("Selected persona has no steps to replay")

    replay_dir = output_dir / "replay"
    replay_dir.mkdir(parents=True, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.set_default_timeout(2000)
        page.goto(source_url, wait_until="domcontentloaded", timeout=20000)

        replay_log: list[dict[str, Any]] = []
        for idx, step in enumerate(steps):
            action = step.get("action")
            target_label = step.get("target_label", "")
            target_tag = step.get("target_tag", "")
            target_href = step.get("target_href") or ""
            target_selector = step.get("target_selector") or ""
            value = step.get("value") or ""

            executed = False
            error: str | None = None
            locator = None
            if target_selector:
                try:
                    locator = page.locator(target_selector).first
                except Exception:
                    locator = None
            if action == "input":
                selectors = []
                if target_label:
                    selectors.extend([
                        f'input[placeholder="{target_label}"]',
                        f'input[name="{target_label}"]',
                        f'input[id="{target_label}"]',
                        f'textarea[placeholder="{target_label}"]',
                    ])
                if target_tag:
                    selectors.append(target_tag)
                for selector in selectors:
                    try:
                        candidate = page.locator(selector).first
                        if candidate.count() > 0:
                            locator = candidate
                            break
                    except Exception:
                        continue
                try:
                    if locator is not None:
                        locator.click(timeout=500)
                        locator.fill(value, timeout=1000)
                        actual_value = locator.input_value(timeout=500)
                        executed = actual_value == value
                        if not executed:
                            error = f"input value mismatch: {actual_value!r}"
                    else:
                        error = "input locator not found"
                except Exception as exc:
                    error = str(exc)
            elif action == "click":
                if locator is None and target_href:
                    try:
                        locator = page.locator(f'a[href="{target_href}"]').first
                    except Exception:
                        locator = None
                if locator is None and target_label and target_tag == "button":
                    try:
                        locator = page.get_by_role("button", name=re.compile(re.escape(target_label), re.I)).first
                    except Exception:
                        locator = None
                if locator is None and target_label:
                    try:
                        locator = page.locator(f":text-is(\"{target_label}\")").first
                    except Exception:
                        locator = None
                try:
                    if locator is not None:
                        locator.click(timeout=1000)
                        executed = True
                except Exception as exc:
                    error = str(exc)

            replay_log.append({
                "step_id": step.get("step_id", idx),
                "action": action,
                "target_label": target_label,
                "target_tag": target_tag,
                "target_href": target_href,
                "target_selector": target_selector,
                "value": value,
                "executed": executed,
                "error": error,
            })
            if delay > 0:
                page.wait_for_timeout(int(delay * 1000))

        browser.close()

    return {
        "persona": persona,
        "source_url": source_url,
        "step_count": len(steps),
        "replay_steps": replay_log,
        "replay_dir": str(replay_dir),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Persona-guided URL GUI tester")
    parser.add_argument("--url", default=None, help="URL to test; if omitted, a random URL is chosen")
    parser.add_argument("--random-url", action="store_true", help="Force selecting a random URL")
    parser.add_argument("--seed", type=int, default=None, help="Seed for random URL selection")
    parser.add_argument("--browser", action="store_true", help="Try real browser automation via Playwright")
    parser.add_argument("--llm-backend", default=None, help="LLM backend for action decisions: stub, openai, qwen, deepseek")
    parser.add_argument("--llm-policy", default="fallback", choices=["off", "fallback", "first", "always"], help="When browser mode may call the LLM: off, fallback, first, always")
    parser.add_argument("--max-llm-calls", type=int, default=3, help="Maximum LLM calls per browser trace")
    parser.add_argument("--replay", default=None, help="Replay an existing JSON result file in browser mode")
    parser.add_argument("--replay-persona", default=None, help="Persona code to replay from the JSON file")
    parser.add_argument("--replay-headless", action="store_true", help="Run replay in headless mode")
    parser.add_argument("--replay-delay", type=float, default=0.0, help="Delay between replay steps in seconds")
    parser.add_argument("--output", default="url_test_results.json", help="Output JSON file")
    parser.add_argument("--report-html", default=None, help="Optional HTML report path")
    parser.add_argument("--report-md", default=None, help="Optional Markdown report path")
    parser.add_argument("--persona", default=None, help="Optional persona code like A, B, C")
    parser.add_argument("--runs", type=int, default=1, help="How many traces to generate per persona")
    parser.add_argument("--max-steps", type=int, default=10, help="Maximum browser exploration steps per trace")
    args = parser.parse_args()

    try:
        if args.replay:
            replay_path = Path(args.replay)
            replay_data = json.loads(replay_path.read_text(encoding="utf-8"))
            persona_code = args.replay_persona or args.persona
            if not persona_code:
                raise ValueError("Please provide --replay-persona or --persona")
            trace = _find_trace_for_persona(replay_data.get("traces", []), persona_code)
            if trace is None:
                raise ValueError(f"Persona {persona_code} not found in {replay_path}")
            result = replay_trace(trace, replay_data.get("url", ""), Path(args.output).parent, headless=args.replay_headless, delay=args.replay_delay)
            out_path = Path(args.output)
            out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"Saved replay result to {out_path.resolve()}")
            print(f"Persona: {persona_code}")
            print(f"Replayed steps: {result['step_count']}")
            print(f"Replay dir: {result['replay_dir']}")
            return

        result = run(args.url, args.persona, args.runs, args.random_url, args.seed, args.browser, Path(args.output), llm_backend=args.llm_backend, max_steps=args.max_steps, llm_policy=args.llm_policy, max_llm_calls=args.max_llm_calls)
    except Exception as exc:
        print(f"Error: {exc}")
        raise SystemExit(1)

    out_path = Path(args.output)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved URL test results to {out_path.resolve()}")
    print(f"Target URL: {result['url']}")
    print(f"Mode: {result['mode']}")
    print(f"Traces generated: {len(result['traces'])}")


if __name__ == "__main__":
    main()
