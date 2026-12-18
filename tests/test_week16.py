"""Week 16 tests: the extended evaluation checker, multi-run reports, the evaluation cases file
and the stricter save_flashcard schema. No network or API key is needed."""
import json
from datetime import datetime, timezone

import pytest

from linguaagent.agent import AGENT_SYSTEM_PROMPT, AgentResult, ToolCallRecord
from linguaagent.evaluate import CASES_PATH, CaseResult, check_case, render_report
from linguaagent.tools import TOOL_SCHEMAS

WHEN = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)


def record(name, outcome="ok", **arguments):
    result = {} if outcome == "ok" else {"error": "e", "error_type": outcome}
    return ToolCallRecord(name, arguments, json.dumps(arguments), result)


def result_of(*records):
    return AgentResult("An answer.", list(records), 1, "answered")


# ---------- new checks ----------


def test_expect_tools_accepts_any_order_and_reports_missing_tools():
    case = {"expect_tools": ["lookup_word", "translate_text"]}
    assert check_case(case, result_of(record("translate_text"), record("lookup_word"))) == []
    problems = check_case(case, result_of(record("lookup_word")))
    assert problems == ["expected tool translate_text was not called"]


def test_forbid_outcomes_catches_a_rejected_call_from_any_tool():
    case = {"forbid_outcomes": ["invalid_input"]}
    assert check_case(case, result_of(record("translate_text"))) == []
    assert check_case(case, result_of()) == []  # asking the user instead of calling is fine
    problems = check_case(case, result_of(record("save_flashcard", "invalid_input", word="apple")))
    assert problems == ["forbidden outcome 'invalid_input' from: save_flashcard"]


# ---------- multi-run report ----------


def test_report_for_several_runs_shows_stability_and_distinct_problems():
    results = [
        CaseResult("stable", "r1", True, answer="ok"),
        CaseResult("stable", "r1", True, answer="ok"),
        CaseResult("flaky", "r2", True, answer="fine"),
        CaseResult("flaky", "r2", False, problems=["no tool was expected, but called: lookup_word"]),
        CaseResult("flaky", "r2", False, problems=["no tool was expected, but called: lookup_word"]),
    ]
    # runs per case differ in this artificial example; the report uses the largest number
    report = render_report(results, "m", WHEN)
    assert "Runs per case: 3" in report and "Passed: **3 of 5**" in report
    assert "| stable | 2/2 |" in report and "| flaky | 1/3 |" in report
    assert report.count("no tool was expected, but called: lookup_word") == 1  # listed once


def test_report_for_one_run_keeps_the_pass_fail_format():
    report = render_report([CaseResult("a", "r", True, answer="x")], "m", WHEN)
    assert "Runs per case: 1" in report and "| a | PASS |" in report


# ---------- the cases file ----------

KNOWN_KEYS = {
    "id", "request", "seed_cards", "expect_sequence", "expect_tools", "expect_no_tools",
    "expect_args", "expect_outcome", "forbid_tools", "forbid_outcomes", "stop_reason",
}


def test_every_evaluation_case_is_well_formed():
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids)) >= 20  # unique ids and a meaningful number of cases
    tool_names = {t["function"]["name"] for t in TOOL_SCHEMAS}
    for case in cases:
        assert set(case) <= KNOWN_KEYS, f"unknown key in {case['id']}"
        assert case["request"].strip()
        mentioned = (
            set(case.get("expect_sequence", []))
            | set(case.get("expect_tools", []))
            | set(case.get("forbid_tools", []))
            | set(case.get("expect_args", {}))
            | set(case.get("expect_outcome", {}))
        )
        assert mentioned <= tool_names, f"unknown tool in {case['id']}: {mentioned - tool_names}"
        assert any(
            k in case for k in ("expect_sequence", "expect_tools", "expect_no_tools", "forbid_tools",
                                "forbid_outcomes")
        ), f"{case['id']} checks nothing about tools"


# ---------- stricter save_flashcard contract ----------


def test_save_flashcard_schema_forbids_empty_word_and_translation():
    schema = next(t for t in TOOL_SCHEMAS if t["function"]["name"] == "save_flashcard")
    props = schema["function"]["parameters"]["properties"]
    assert props["word"]["minLength"] == 1 and props["translation"]["minLength"] == 1


def test_prompt_tells_the_model_never_to_save_an_empty_translation():
    assert "empty translation" in AGENT_SYSTEM_PROMPT


@pytest.mark.parametrize("name", ["save_flashcard", "translate_text"])
def test_required_parameters_are_declared_in_every_write_or_translate_schema(name):
    schema = next(t for t in TOOL_SCHEMAS if t["function"]["name"] == name)["function"]["parameters"]
    assert set(schema["required"]) <= set(schema["properties"]) and schema["additionalProperties"] is False
