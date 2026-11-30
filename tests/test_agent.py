"""Tests for tool schemas, the dispatcher and the tool-calling loop.

The model is a scripted fake: each call returns the next prepared message, so the tests
check what the program does with the model's choices (no network, no key).
"""
import json
from types import SimpleNamespace

import pytest

from linguaagent.agent import AGENT_SYSTEM_PROMPT, run_agent
from linguaagent.config import Settings
from linguaagent.errors import InvalidInputError
from linguaagent.llm_client import LLMClient
from linguaagent.tools import TOOL_FUNCTIONS, TOOL_SCHEMAS, dispatch

SETTINGS = Settings(api_key="test-key", model="test-model")


def tool_call(name, arguments, call_id="call_1"):
    args = arguments if isinstance(arguments, str) else json.dumps(arguments)
    return SimpleNamespace(id=call_id, type="function", function=SimpleNamespace(name=name, arguments=args))


def reply(content=None, calls=None):
    return SimpleNamespace(content=content, tool_calls=calls)


class ScriptedOpenAI:
    """Returns the prepared messages one by one and records every request."""

    def __init__(self, *messages):
        self.requests = []
        self._messages = list(messages)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.requests.append(json.loads(json.dumps(kwargs, default=str)))
        message = self._messages.pop(0) if len(self._messages) > 1 else self._messages[0]
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


@pytest.fixture
def fake_tools(monkeypatch):
    """Replace the real tool functions with recorders (no HTTP, no files)."""
    calls = []

    def make(name, result):
        def fn(**kwargs):
            calls.append((name, kwargs))
            return result

        return fn

    monkeypatch.setitem(TOOL_FUNCTIONS, "lookup_word", make("lookup_word", {"word": "resilient", "meanings": [{"definition": "able to recover quickly"}]}))
    monkeypatch.setitem(TOOL_FUNCTIONS, "translate_text", make("translate_text", {"translation": "кітап", "source_lang": "en", "target_lang": "kk"}))
    monkeypatch.setitem(TOOL_FUNCTIONS, "save_flashcard", make("save_flashcard", {"saved": True, "card_id": 1}))
    monkeypatch.setitem(TOOL_FUNCTIONS, "list_flashcards", make("list_flashcards", {"cards": [], "total": 0}))
    return calls


def agent(*messages):
    fake = ScriptedOpenAI(*messages)
    return LLMClient(SETTINGS, client=fake), fake


# ---------- schemas ----------


def test_every_schema_matches_a_registered_function():
    names = [t["function"]["name"] for t in TOOL_SCHEMAS]
    assert names == list(TOOL_FUNCTIONS) == [
        "lookup_word",
        "translate_text",
        "save_flashcard",
        "list_flashcards",
        "start_quiz",
        "check_answer",
    ]
    for tool in TOOL_SCHEMAS:
        params = tool["function"]["parameters"]
        assert tool["type"] == "function" and tool["function"]["description"]
        assert set(params["required"]) <= set(params["properties"])
        assert params["additionalProperties"] is False


# ---------- dispatcher ----------


@pytest.mark.parametrize(
    "name, raw, fragment",
    [
        ("delete_files", "{}", "Unknown tool"),
        ("lookup_word", "{not json", "not valid JSON"),
        ("lookup_word", "[1, 2]", "JSON object"),
        ("lookup_word", "{}", "Missing required"),
        ("lookup_word", '{"word": "a", "path": "/etc"}', "Unexpected argument"),
        ("lookup_word", '{"word": 5}', "type string"),
        ("list_flashcards", '{"limit": "3"}', "type integer"),
        ("list_flashcards", '{"limit": true}', "type integer"),
    ],
)
def test_dispatch_rejects_bad_calls_before_execution(fake_tools, name, raw, fragment):
    result, args = dispatch(name, raw)
    assert result["error_type"] == "invalid_input"
    assert fragment in result["error"]
    assert args is None
    assert fake_tools == []


def test_dispatch_executes_a_valid_call(fake_tools):
    result, args = dispatch("translate_text", '{"text": "book", "source_lang": "en", "target_lang": "kk"}')
    assert result["translation"] == "кітап"
    assert args == {"text": "book", "source_lang": "en", "target_lang": "kk"}
    assert fake_tools == [("translate_text", args)]


def test_dispatch_contains_a_crashing_tool():
    def broken(**kwargs):
        raise RuntimeError("boom")

    result, args = dispatch("lookup_word", '{"word": "a"}', functions={"lookup_word": broken})
    assert result["error_type"] == "unavailable"
    assert args == {"word": "a"}


def test_dispatch_uses_real_validation_of_the_tool(tmp_path, monkeypatch):
    monkeypatch.setenv("FLASHCARDS_PATH", str(tmp_path / "cards.json"))
    result, _ = dispatch("translate_text", '{"text": "book", "source_lang": "en", "target_lang": "de"}')
    assert result["error_type"] == "invalid_input"  # unsupported language rejected by the tool itself
    result, _ = dispatch("list_flashcards", '{"limit": 99}')
    assert result["error_type"] == "invalid_input"


# ---------- agent loop ----------


def test_model_selects_lookup_and_answer_uses_the_tool_result(fake_tools):
    client, fake = agent(
        reply(calls=[tool_call("lookup_word", {"word": "resilient"})]),
        reply("Resilient means able to recover quickly."),
    )
    result = run_agent(client, "What does resilient mean?")

    assert fake_tools == [("lookup_word", {"word": "resilient"})]
    assert result.answer == "Resilient means able to recover quickly."
    assert result.stop_reason == "answered" and result.steps == 2
    assert [r.summary() for r in result.tool_calls] == ["lookup_word(word='resilient') -> ok"]
    first, second = fake.requests
    assert first["messages"][0] == {"role": "system", "content": AGENT_SYSTEM_PROMPT}
    assert [t["function"]["name"] for t in first["tools"]] == list(TOOL_FUNCTIONS)
    tool_message = second["messages"][-1]
    assert tool_message["role"] == "tool" and tool_message["tool_call_id"] == "call_1"
    assert "able to recover quickly" in tool_message["content"]  # the real result went back to the model


def test_request_without_tools_makes_no_tool_call(fake_tools):
    client, fake = agent(reply("Affect is usually a verb, effect a noun."))
    result = run_agent(client, "Difference between affect and effect?")
    assert result.tool_calls == [] and result.steps == 1
    assert fake_tools == []
    assert len(fake.requests) == 1


def test_model_can_chain_several_tools(fake_tools):
    client, _ = agent(
        reply(calls=[tool_call("translate_text", {"text": "book", "source_lang": "en", "target_lang": "kk"}, "c1")]),
        reply(calls=[tool_call("save_flashcard", {"word": "book", "translation": "кітап"}, "c2")]),
        reply("Saved: book = кітап."),
    )
    result = run_agent(client, "Translate book to Kazakh and save it")
    assert [name for name, _ in fake_tools] == ["translate_text", "save_flashcard"]
    assert all(r.ok for r in result.tool_calls)
    assert result.answer == "Saved: book = кітап."


def test_invalid_model_arguments_are_returned_as_error_not_executed(fake_tools):
    client, fake = agent(
        reply(calls=[tool_call("translate_text", {"text": "book"})]),
        reply("Sorry, I need the languages."),
    )
    result = run_agent(client, "translate book")
    assert fake_tools == []
    assert result.tool_calls[0].result["error_type"] == "invalid_input"
    assert "Missing required" in fake.requests[1]["messages"][-1]["content"]


def test_step_limit_stops_a_model_that_never_answers(fake_tools):
    looping = reply(calls=[tool_call("list_flashcards", {})])
    client, fake = agent(looping)
    result = run_agent(client, "show cards", max_steps=3)
    assert result.stop_reason == "max_steps"
    assert len(fake.requests) == 3
    assert "step limit" in result.answer


def test_tool_call_limit_blocks_extra_calls(fake_tools):
    many = reply(calls=[tool_call("list_flashcards", {}, f"c{i}") for i in range(4)])
    client, _ = agent(many)
    result = run_agent(client, "show cards", max_tool_calls=2)
    assert result.stop_reason == "max_tool_calls"
    assert len(fake_tools) == 2  # only two were executed
    assert result.tool_calls[2].result["error_type"] == "limit"


def test_history_is_kept_between_turns(fake_tools):
    client, fake = agent(reply("Hi!"))
    history = []
    run_agent(client, "hello", history=history)
    run_agent(client, "and again", history=history)
    assert [m["role"] for m in history] == ["user", "assistant", "user", "assistant"]
    assert fake.requests[1]["messages"][1] == {"role": "user", "content": "hello"}


def test_history_keeps_tool_results_for_the_next_turn(fake_tools):
    client, fake = agent(
        reply(calls=[tool_call("list_flashcards", {})]),
        reply("You have no cards."),
        reply("Still none."),
    )
    history = []
    run_agent(client, "show my cards", history=history)
    assert [m["role"] for m in history] == ["user", "assistant", "tool", "assistant"]
    run_agent(client, "and now?", history=history)
    sent = fake.requests[-1]["messages"]
    assert any(m["role"] == "tool" and '"total": 0' in m["content"] for m in sent)


def test_empty_message_is_rejected_before_the_model_is_called():
    client, fake = agent(reply("unused"))
    with pytest.raises(InvalidInputError):
        run_agent(client, "   ")
    assert fake.requests == []
