"""Week 15 tests: failures of the model call, history limits, repeated failing calls, the CLI
safety net and the evaluation checker. No network or API key is needed."""
import json
import os
from types import SimpleNamespace

import pytest

from linguaagent import cli
from linguaagent.agent import (
    MAX_HISTORY_MESSAGES,
    AgentResult,
    ToolCallRecord,
    run_agent,
    trim_history,
)
from linguaagent.config import Settings
from linguaagent.errors import LLMError
from linguaagent.evaluate import _is_subsequence, check_case, render_report, run_case, CaseResult
from linguaagent.tools import TOOL_FUNCTIONS


def call(name, arguments, call_id="c1"):
    args = arguments if isinstance(arguments, str) or arguments is None else json.dumps(arguments)
    return SimpleNamespace(id=call_id, function=SimpleNamespace(name=name, arguments=args))


def reply(content=None, calls=None):
    return SimpleNamespace(content=content, tool_calls=calls)


class FakeClient:
    """Stands in for LLMClient: returns prepared messages or raises prepared errors."""

    def __init__(self, *script):
        self.script = list(script)
        self.requests = []

    def complete(self, messages, tools=None, system_prompt=""):
        self.requests.append([dict(m) for m in messages])
        item = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        if isinstance(item, Exception):
            raise item
        return item


@pytest.fixture
def counted_tools(monkeypatch):
    """Replace tools with recorders; set `results[name]` to change what a tool returns."""
    calls, results = [], {
        "save_flashcard": {"saved": True, "card_id": 1},
        "translate_text": {"error": "bad pair", "error_type": "invalid_input"},
        "lookup_word": {"error": "no such word", "error_type": "not_found"},
        "list_flashcards": {"cards": [], "total": 0},
    }

    def make(name):
        def fn(**kwargs):
            calls.append((name, kwargs))
            return results[name]

        return fn

    for name in results:
        monkeypatch.setitem(TOOL_FUNCTIONS, name, make(name))
    return calls, results


def turn_messages(i):
    return [
        {"role": "user", "content": f"q{i}"},
        {"role": "assistant", "content": "", "tool_calls": [{"id": f"t{i}"}]},
        {"role": "tool", "tool_call_id": f"t{i}", "content": "{}"},
        {"role": "assistant", "content": f"a{i}"},
    ]


# ---------- history trimming ----------


def test_trim_history_does_nothing_below_the_limit():
    history = turn_messages(1) + turn_messages(2)
    assert trim_history(history, max_messages=8) == 0
    assert len(history) == 8


def test_trim_history_drops_whole_turns_so_tool_results_keep_their_calls():
    history = turn_messages(1) + turn_messages(2) + turn_messages(3)
    removed = trim_history(history, max_messages=9)
    assert removed == 4 and len(history) == 8
    assert history[0] == {"role": "user", "content": "q2"}  # never starts in the middle of a turn


def test_trim_history_always_keeps_the_newest_turn():
    history = turn_messages(1) + turn_messages(2)
    trim_history(history, max_messages=3)
    assert [m["content"] for m in history if m["role"] == "user"] == ["q2"]
    assert len(history) == 4


def test_run_agent_trims_old_turns_in_place():
    history = []
    for i in range(30):
        history += [{"role": "user", "content": f"q{i}"}, {"role": "assistant", "content": f"a{i}"}]
    run_agent(FakeClient(reply("ok")), "new question", history=history)
    assert len(history) <= MAX_HISTORY_MESSAGES + 2
    assert history[0]["role"] == "user" and "q0" not in [m["content"] for m in history]
    assert history[-2:] == [
        {"role": "user", "content": "new question"},
        {"role": "assistant", "content": "ok"},
    ]


# ---------- failures of the model call ----------


def test_model_failure_before_any_tool_raises_and_keeps_history_unchanged():
    history = [{"role": "user", "content": "old"}, {"role": "assistant", "content": "old answer"}]
    before = list(history)
    with pytest.raises(LLMError):
        run_agent(FakeClient(LLMError("The model did not answer in time.")), "hello", history=history)
    assert history == before


def test_model_failure_after_a_write_reports_the_completed_action(counted_tools):
    calls, _ = counted_tools
    client = FakeClient(
        reply(calls=[call("save_flashcard", {"word": "book", "translation": "книга"})]),
        LLMError("The model did not answer in time."),
    )
    history = []
    result = run_agent(client, "save book", history=history)

    assert result.stop_reason == "model_error"
    assert "did not answer in time" in result.answer
    assert "save_flashcard(word='book', translation='книга') -> ok" in result.answer
    assert [name for name, _ in calls] == ["save_flashcard"]  # the write happened exactly once
    assert [m["role"] for m in history] == ["user", "assistant", "tool", "assistant"]


def test_history_after_a_model_failure_is_valid_for_the_next_request(counted_tools):
    client = FakeClient(
        reply(calls=[call("save_flashcard", {"word": "a", "translation": "b"})]),
        LLMError("down"),
        reply("Yes, it was saved."),
    )
    history = []
    run_agent(client, "save a", history=history)
    run_agent(client, "was it saved?", history=history)
    roles = [m["role"] for m in client.requests[-1]]
    assert roles == ["user", "assistant", "tool", "assistant", "user"]  # calls stay paired with results


def test_read_only_tools_are_not_listed_as_completed_actions(counted_tools):
    client = FakeClient(reply(calls=[call("list_flashcards", {})]), LLMError("down"))
    result = run_agent(client, "show cards")
    assert result.stop_reason == "model_error" and "already completed" not in result.answer


def test_empty_model_answer_after_tools_is_reported_with_completed_actions(counted_tools):
    client = FakeClient(
        reply(calls=[call("save_flashcard", {"word": "a", "translation": "b"})]),
        reply(content="   "),
    )
    result = run_agent(client, "save a")
    assert result.stop_reason == "empty_answer"
    assert "could not produce an answer" in result.answer and "save_flashcard" in result.answer


def test_step_limit_message_names_completed_writes(counted_tools):
    client = FakeClient(reply(calls=[call("save_flashcard", {"word": "a", "translation": "b"})]))
    result = run_agent(client, "save a", max_steps=2)
    assert result.stop_reason == "max_steps" and "save_flashcard" in result.answer


# ---------- repeated failing calls and malformed calls ----------


def test_identical_failing_call_is_not_executed_again(counted_tools):
    calls, _ = counted_tools
    client = FakeClient(
        reply(calls=[call("translate_text", {"text": "x", "source_lang": "en", "target_lang": "kk"}, "c1")]),
        # the same arguments in a different order and spacing
        reply(calls=[call("translate_text", '{"target_lang": "kk",  "text": "x", "source_lang": "en"}', "c2")]),
        reply("I cannot translate that."),
    )
    result = run_agent(client, "translate x")
    assert len(calls) == 1
    assert [r.outcome for r in result.tool_calls] == ["invalid_input", "repeated_call"]
    assert result.tool_calls[1].attempts == 0
    assert "repeated_call" in client.requests[-1][-1]["content"]  # the model is told why


def test_different_arguments_after_a_failure_are_still_executed(counted_tools):
    calls, _ = counted_tools
    client = FakeClient(
        reply(calls=[call("lookup_word", {"word": "xqzvbn"}, "c1")]),
        reply(calls=[call("lookup_word", {"word": "xqzvb"}, "c2")]),
        reply("not found"),
    )
    run_agent(client, "define xqzvbn")
    assert len(calls) == 2


def test_repeating_a_successful_read_is_allowed(counted_tools):
    calls, _ = counted_tools
    client = FakeClient(
        reply(calls=[call("list_flashcards", {}, "c1")]),
        reply(calls=[call("list_flashcards", {}, "c2")]),
        reply("done"),
    )
    run_agent(client, "show cards twice")
    assert len(calls) == 2  # e.g. listing again after saving a card is legitimate


@pytest.mark.parametrize("arguments", [None, "", "{broken", "[1, 2]", '{"word": null}'])
def test_malformed_model_arguments_never_crash_the_loop(counted_tools, arguments):
    calls, _ = counted_tools
    client = FakeClient(reply(calls=[call("lookup_word", arguments)]), reply("sorry"))
    result = run_agent(client, "define something")
    assert calls == []  # rejected before execution
    assert result.tool_calls[0].outcome == "invalid_input"
    assert result.answer == "sorry"


# ---------- CLI safety net ----------


@pytest.fixture
def cli_env(monkeypatch):
    monkeypatch.setattr(cli, "get_settings", lambda: Settings(api_key="k"))
    monkeypatch.setattr(cli, "LLMClient", lambda settings: object())

    def feed(lines, outcomes):
        inputs, results = iter(lines), iter(outcomes)
        monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))

        def fake_answer(client, message, history, use_tools):
            outcome = next(results)
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome

        monkeypatch.setattr(cli, "answer", fake_answer)

    return feed


def test_chat_continues_after_an_unexpected_error(cli_env, capsys):
    cli_env(["one", "two", "exit"], [RuntimeError("bug"), "fine answer"])
    assert cli.main([]) == 0
    out = capsys.readouterr().out
    assert "Unexpected error (RuntimeError)" in out and "fine answer" in out
    assert "bug" not in out  # internal details are not printed


def test_ctrl_c_during_a_request_cancels_only_that_request(cli_env, capsys):
    cli_env(["one", "two", "exit"], [KeyboardInterrupt(), "second answer"])
    assert cli.main([]) == 0
    out = capsys.readouterr().out
    assert "Cancelled" in out and "second answer" in out


def test_one_shot_unexpected_error_returns_exit_code_1(cli_env, capsys):
    cli_env([], [RuntimeError("bug")])
    assert cli.main(["hello"]) == 1
    assert "Unexpected error (RuntimeError)" in capsys.readouterr().err


# ---------- evaluation checker ----------


def record(name, outcome="ok", **arguments):
    result = {} if outcome == "ok" else {"error": "e", "error_type": outcome}
    return ToolCallRecord(name, arguments, json.dumps(arguments), result)


def agent_result(*records, answer="An answer.", stop="answered"):
    return AgentResult(answer, list(records), 1, stop)


def test_check_case_passes_when_everything_matches():
    case = {
        "expect_sequence": ["translate_text", "save_flashcard"],
        "expect_args": {"translate_text": {"target_lang": "KK"}},  # comparison ignores case
        "expect_outcome": {"save_flashcard": "ok"},
        "forbid_tools": ["start_quiz"],
    }
    result = agent_result(
        record("translate_text", source_lang="en", target_lang="kk"), record("save_flashcard", word="a")
    )
    assert check_case(case, result) == []


@pytest.mark.parametrize(
    "case, result, fragment",
    [
        ({"expect_no_tools": True}, agent_result(record("lookup_word")), "no tool was expected"),
        ({"expect_sequence": ["a", "b"]}, agent_result(record("b"), record("a")), "in this order"),
        ({"expect_sequence": ["a"]}, agent_result(), "in this order"),
        ({"forbid_tools": ["a"]}, agent_result(record("a")), "forbidden tool"),
        ({"expect_args": {"a": {"x": "1"}}}, agent_result(record("a", x="2")), "had the arguments"),
        ({"expect_args": {"a": {"x": "1"}}}, agent_result(), "had the arguments"),
        ({"expect_outcome": {"a": "ok"}}, agent_result(record("a", "not_found")), "should end with 'ok'"),
        ({"expect_outcome": {"a": "ok"}}, agent_result(), "not called"),
        ({}, agent_result(stop="max_steps"), "stop reason was 'max_steps'"),
        ({}, agent_result(answer="  "), "answer is empty"),
    ],
)
def test_check_case_reports_each_kind_of_problem(case, result, fragment):
    assert any(fragment in problem for problem in check_case(case, result))


def test_subsequence_allows_extra_calls_between_expected_ones():
    assert _is_subsequence(["a", "c"], ["a", "b", "c"])
    assert not _is_subsequence(["c", "a"], ["a", "b", "c"])


@pytest.mark.parametrize("seed, outcome", [([{"word": "book", "translation": "книга"}], "ok"), ([], "not_found")])
def test_run_case_uses_its_own_seeded_flashcards_and_restores_the_environment(monkeypatch, seed, outcome):
    monkeypatch.setenv("FLASHCARDS_PATH", "sentinel-path")
    monkeypatch.delenv("TOOL_LOG_PATH", raising=False)
    case = {
        "id": "quiz",
        "request": "Quiz me",
        "seed_cards": seed,
        "expect_sequence": ["start_quiz"],
        "expect_outcome": {"start_quiz": outcome},
    }
    client = FakeClient(reply(calls=[call("start_quiz", {"count": 1})]), reply("Here is the quiz."))
    result = run_case(client, case)
    assert result.passed, result.problems
    assert os.environ["FLASHCARDS_PATH"] == "sentinel-path" and "TOOL_LOG_PATH" not in os.environ


def test_run_case_turns_a_model_failure_into_a_failed_result():
    result = run_case(FakeClient(LLMError("down")), {"id": "x", "request": "hello"})
    assert result.passed is False and result.problems[0].startswith("error:")


def test_render_report_summarises_passes_and_failures():
    from datetime import datetime, timezone

    report = render_report(
        [
            CaseResult("a", "req a", True, calls=["lookup_word(word='x') -> ok"], answer="Fine."),
            CaseResult("b", "req b", False, problems=["forbidden tool was called: x"]),
        ],
        "test-model",
        datetime(2026, 12, 8, 10, 0, tzinfo=timezone.utc),
    )
    assert "Passed: **1 of 2**" in report and "`test-model`" in report
    assert "| a | PASS |" in report and "| b | FAIL |" in report
    assert "forbidden tool was called: x" in report
