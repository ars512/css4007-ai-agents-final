"""Run a fixed set of requests against the real model and check which tools it chose.

    python -m linguaagent.evaluate                      # all cases, writes evaluation/latest-results.md
    python -m linguaagent.evaluate --only chain-translate-save
    python -m linguaagent.evaluate --out my-results.md

The checks look at behaviour (which tools were called, with which arguments and outcomes), not at
the wording of the answer. Each case uses its own temporary flashcard file and log, so your own
cards are never touched. The dictionary and translation services are real, so a failure can also
mean that a service was down; the report shows the tool outcomes to tell the two apart.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .agent import AgentResult, run_agent
from .config import get_settings
from .errors import LinguaAgentError
from .flashcards import FlashcardStore, save_flashcard
from .llm_client import LLMClient
from .tool_log import ToolLogger

ROOT = Path(__file__).resolve().parent.parent
CASES_PATH = ROOT / "evaluation" / "cases.json"
DEFAULT_OUT = ROOT / "evaluation" / "latest-results.md"


@dataclass
class CaseResult:
    case_id: str
    request: str
    passed: bool
    problems: list[str] = field(default_factory=list)
    calls: list[str] = field(default_factory=list)
    stop_reason: str = ""
    answer: str = ""


def _is_subsequence(wanted: list[str], called: list[str]) -> bool:
    remaining = iter(called)
    return all(name in remaining for name in wanted)


def check_case(case: dict[str, Any], result: AgentResult) -> list[str]:
    """Return the list of problems (empty means the case passed)."""
    problems: list[str] = []
    called = [record.name for record in result.tool_calls]

    if result.stop_reason != case.get("stop_reason", "answered"):
        problems.append(f"stop reason was '{result.stop_reason}'")
    if not result.answer.strip():
        problems.append("the answer is empty")
    if case.get("expect_no_tools") and called:
        problems.append(f"no tool was expected, but called: {', '.join(called)}")
    wanted = case.get("expect_sequence", [])
    if wanted and not _is_subsequence(wanted, called):
        problems.append(f"expected tools {wanted} in this order, got {called}")
    for name in case.get("expect_tools", []):  # all of them, in any order
        if name not in called:
            problems.append(f"expected tool {name} was not called")
    for outcome in case.get("forbid_outcomes", []):  # e.g. a wasted call that was rejected
        bad = [r.name for r in result.tool_calls if r.outcome == outcome]
        if bad:
            problems.append(f"forbidden outcome '{outcome}' from: {', '.join(bad)}")
    for name in case.get("forbid_tools", []):
        if name in called:
            problems.append(f"forbidden tool was called: {name}")
    for name, expected in case.get("expect_args", {}).items():
        calls = [r for r in result.tool_calls if r.name == name and r.arguments]
        matches = any(
            all(str(r.arguments.get(k, "")).lower() == str(v).lower() for k, v in expected.items())
            for r in calls
        )
        if not matches:
            problems.append(f"no call of {name} had the arguments {expected}")
    for name, outcome in case.get("expect_outcome", {}).items():
        if not any(r.name == name and r.outcome == outcome for r in result.tool_calls):
            seen = [r.outcome for r in result.tool_calls if r.name == name] or ["not called"]
            problems.append(f"{name} should end with '{outcome}', got {seen}")
    return problems


def run_case(client: LLMClient, case: dict[str, Any]) -> CaseResult:
    with tempfile.TemporaryDirectory() as folder:
        cards = Path(folder) / "cards.json"
        store = FlashcardStore(cards)
        for card in case.get("seed_cards", []):
            save_flashcard(card["word"], card["translation"], store=store)
        saved_env = {k: os.environ.get(k) for k in ("FLASHCARDS_PATH", "TOOL_LOG_PATH")}
        os.environ["FLASHCARDS_PATH"] = str(cards)
        os.environ["TOOL_LOG_PATH"] = str(Path(folder) / "log.jsonl")
        try:
            result = run_agent(client, case["request"], logger=ToolLogger())
        except LinguaAgentError as exc:
            return CaseResult(case["id"], case["request"], False, [f"error: {exc}"])
        finally:
            for key, value in saved_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
    problems = check_case(case, result)
    return CaseResult(
        case["id"],
        case["request"],
        not problems,
        problems,
        [r.summary() for r in result.tool_calls],
        result.stop_reason,
        result.answer,
    )


def render_report(results: list[CaseResult], model: str, when: datetime) -> str:
    """Markdown report. `results` is a flat list; a case run several times appears several times."""
    by_case: dict[str, list[CaseResult]] = {}
    for r in results:
        by_case.setdefault(r.case_id, []).append(r)
    runs = max(len(group) for group in by_case.values())
    passed = sum(r.passed for r in results)
    lines = [
        "# Evaluation results",
        "",
        f"- Date: {when.strftime('%Y-%m-%d %H:%M UTC')}",
        f"- Model: `{model}`",
        f"- Runs per case: {runs}",
        f"- Passed: **{passed} of {len(results)}**",
        "- Services: real dictionary and translation APIs, temporary flashcard file per case",
        "",
        "| Case | Result | Tool calls (last run) | Problems |",
        "|---|---|---|---|",
    ]
    for case_id, group in by_case.items():
        last = group[-1]
        wins = sum(r.passed for r in group)
        result = ("PASS" if last.passed else "FAIL") if runs == 1 else f"{wins}/{len(group)}"
        calls = "<br>".join(f"`{c}`" for c in last.calls) or "none"
        problems = "<br>".join(dict.fromkeys(p for r in group for p in r.problems)) or "—"
        lines.append(f"| {case_id} | {result} | {calls} | {problems} |")
    lines += ["", "## Answers (last run)", ""]
    for group in by_case.values():
        r = group[-1]
        short = " ".join(r.answer.split())[:300] or "(no answer)"
        lines += [f"**{r.case_id}** — {r.request}", "", f"> {short}", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="linguaagent.evaluate", description=__doc__.splitlines()[0])
    parser.add_argument("--only", help="run only the case with this id")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="where to write the report")
    parser.add_argument("--runs", type=int, default=1, help="run every case this many times (stability)")
    args = parser.parse_args(argv)

    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    if args.only:
        cases = [c for c in cases if c["id"] == args.only]
        if not cases:
            print(f"No case with id '{args.only}'.", file=sys.stderr)
            return 2
    try:
        settings = get_settings()
        client = LLMClient(settings)
    except LinguaAgentError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if not 1 <= args.runs <= 10:
        print("--runs must be between 1 and 10.", file=sys.stderr)
        return 2
    results = []
    for number in range(1, args.runs + 1):
        for case in cases:
            result = run_case(client, case)
            results.append(result)
            print(
                f"run {number}  {'PASS' if result.passed else 'FAIL'}  {result.case_id}  "
                f"{'; '.join(result.problems)}"
            )
    report = render_report(results, settings.model, datetime.now(timezone.utc))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(report, encoding="utf-8")
    passed = sum(r.passed for r in results)
    print(f"\n{passed} of {len(results)} passed. Report: {args.out}")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
