"""Tests for the Week 14 features: quiz tools, retries of temporary failures, execution log."""
import json
import random
from types import SimpleNamespace

import pytest

from linguaagent.agent import run_agent
from linguaagent.config import Settings
from linguaagent.flashcards import FlashcardStore, save_flashcard
from linguaagent.llm_client import LLMClient
from linguaagent.quiz import check_answer, normalize_answer, start_quiz
from linguaagent.tool_log import ToolLogger
from linguaagent.tools import TOOL_FUNCTIONS, execute


@pytest.fixture
def store(tmp_path):
    s = FlashcardStore(tmp_path / "cards.json")
    save_flashcard("book", "книга, книжка", store=s)
    save_flashcard("water", "су", store=s)
    save_flashcard("hedgehog", "ёжик", store=s)
    return s


# ---------- quiz ----------


def test_start_quiz_returns_words_without_translations(store):
    quiz = start_quiz(2, store=store, rng=random.Random(1))
    assert quiz["total_cards"] == 3
    assert len(quiz["questions"]) == 2
    for question in quiz["questions"]:
        assert set(question) == {"card_id", "word"}  # the translation is not revealed to the model
    assert len({q["card_id"] for q in quiz["questions"]}) == 2


def test_start_quiz_limits_and_empty_store(tmp_path, store):
    assert len(start_quiz(10, store=store)["questions"]) == 3  # never more than the saved cards
    for bad in (0, 11, "3", True):
        assert start_quiz(bad, store=store)["error_type"] == "invalid_input"
    empty = start_quiz(store=FlashcardStore(tmp_path / "empty.json"))
    assert empty["error_type"] == "not_found"


@pytest.mark.parametrize("answer", ["книга", "  Книжка! ", "КНИГА."])
def test_check_answer_accepts_alternatives_case_and_punctuation(store, answer):
    result = check_answer("book", answer, store=store)
    assert result["correct"] is True
    assert result["expected"] == "книга, книжка"


def test_check_answer_treats_yo_and_ye_as_equal(store):
    assert check_answer("Hedgehog", "ежик", store=store)["correct"] is True


def test_check_answer_wrong_answer_and_statistics_are_persisted(store):
    assert check_answer("water", "вода", store=store)["correct"] is False
    result = check_answer("water", "су", store=store)
    assert result["stats"] == {"correct": 1, "wrong": 1}
    saved = json.loads(store.path.read_text(encoding="utf-8"))
    assert saved[1]["correct"] == 1 and saved[1]["wrong"] == 1


def test_check_answer_rejects_words_that_were_not_saved(store):
    # e.g. the model invents a quiz word ("sun") that is not among the user's cards
    assert check_answer("sun", "солнце", store=store)["error_type"] == "not_found"
    assert check_answer("", "x", store=store)["error_type"] == "invalid_input"
    assert check_answer("book", "   ", store=store)["error_type"] == "invalid_input"


def test_normalize_answer():
    assert normalize_answer("  Ёжик, (мой)! ") == "ежик мой"


# ---------- retries ----------


def flaky(results):
    calls = []

    def fn(**kwargs):
        calls.append(kwargs)
        return results[min(len(calls), len(results)) - 1]

    return fn, calls


DOWN = {"error": "The service did not answer in time.", "error_type": "unavailable"}


def test_read_only_tool_is_retried_after_a_temporary_failure():
    fn, calls = flaky([DOWN, {"translation": "су"}])
    sleeps = []
    run = execute(
        "translate_text",
        '{"text": "water", "source_lang": "en", "target_lang": "kk"}',
        functions={"translate_text": fn},
        sleep=sleeps.append,
    )
    assert run.result == {"translation": "су"}
    assert run.attempts == 2 and len(calls) == 2 and sleeps == [0.5]


def test_repeated_failure_stops_after_the_retry_limit():
    fn, calls = flaky([DOWN])
    run = execute("lookup_word", '{"word": "book"}', functions={"lookup_word": fn}, sleep=lambda s: None)
    assert run.result["error_type"] == "unavailable"
    assert run.attempts == 2 and len(calls) == 2  # one try plus one retry, then give up


@pytest.mark.parametrize(
    "name, raw, result",
    [
        ("save_flashcard", '{"word": "a", "translation": "b"}', DOWN),  # writes are never retried
        ("lookup_word", '{"word": "zzz"}', {"error": "not found", "error_type": "not_found"}),
    ],
)
def test_no_retry_for_writes_or_permanent_errors(name, raw, result):
    fn, calls = flaky([result])
    run = execute(name, raw, functions={name: fn}, sleep=lambda s: None)
    assert run.attempts == 1 and len(calls) == 1


# ---------- execution log ----------


def test_logger_writes_jsonl_and_masks_secrets(tmp_path):
    path = tmp_path / "log.jsonl"
    logger = ToolLogger(path)
    logger.log("r1", "lookup_word", {"word": "book"}, '{"word": "book"}', {"word": "book"}, 1, 12)
    logger.log("r1", "lookup_word", None, '{"word": "sk-abcdefghijklmnop"}', {"error": "bad", "error_type": "invalid_input"}, 1, 0)
    lines = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert lines[0]["outcome"] == "ok" and lines[0]["arguments"] == {"word": "book"}
    assert lines[0]["duration_ms"] == 12 and lines[0]["request_id"] == "r1"
    assert lines[1]["outcome"] == "invalid_input" and lines[1]["arguments"] is None
    assert "sk-abc" not in path.read_text(encoding="utf-8")


def test_logger_failure_does_not_break_the_agent(tmp_path):
    blocked = tmp_path / "file"
    blocked.write_text("x")
    entry = ToolLogger(blocked / "log.jsonl").log("r", "t", {}, "{}", {}, 1, 0)  # parent is a file
    assert entry["outcome"] == "ok"


def test_agent_logs_every_tool_call(tmp_path, monkeypatch):
    monkeypatch.setitem(TOOL_FUNCTIONS, "lookup_word", lambda **kw: {"word": kw["word"], "meanings": []})
    calls = [
        SimpleNamespace(id="a", function=SimpleNamespace(name="lookup_word", arguments='{"word": "book"}')),
        SimpleNamespace(id="b", function=SimpleNamespace(name="delete_files", arguments="{}")),
    ]
    messages = [SimpleNamespace(content=None, tool_calls=calls), SimpleNamespace(content="done", tool_calls=None)]
    fake = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=lambda **kw: SimpleNamespace(choices=[SimpleNamespace(message=messages.pop(0))])
            )
        )
    )
    client = LLMClient(Settings(api_key="sk-secretsecretsecret", model="m"), client=fake)
    path = tmp_path / "log.jsonl"
    result = run_agent(client, "define book", logger=ToolLogger(path))

    entries = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert [(e["tool"], e["outcome"]) for e in entries] == [("lookup_word", "ok"), ("delete_files", "invalid_input")]
    assert {e["request_id"] for e in entries} == {result.request_id}
    assert "sk-secret" not in path.read_text(encoding="utf-8")
