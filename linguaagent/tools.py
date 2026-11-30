"""Tool registry: JSON schemas shown to the model and a dispatcher that validates and runs calls.

The model only *proposes* a call (a name and a JSON string of arguments). The dispatcher
decides whether it is allowed: unknown tools, malformed JSON, missing or unexpected arguments
and wrong types are rejected here, in code, before any function runs.
"""
from __future__ import annotations

import json
from typing import Any, Callable

from .dictionary import lookup_word
from .flashcards import list_flashcards, save_flashcard
from .translation import translate_text
from .validation import MAX_LIST_LIMIT, SUPPORTED_LANGUAGES

LANG_ENUM = list(SUPPORTED_LANGUAGES)

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "lookup_word",
            "description": (
                "Look up an English word in a real dictionary. Returns parts of speech, "
                "definitions and example sentences. Use it whenever the user asks what an "
                "English word means or wants examples. English words only."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "word": {"type": "string", "description": "A single English word, e.g. 'resilient'."}
                },
                "required": ["word"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "translate_text",
            "description": (
                "Translate a word or short phrase (up to 200 characters) between English (en), "
                "Russian (ru) and Kazakh (kk). Use it for every translation the user asks for."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "Word or short phrase to translate."},
                    "source_lang": {"type": "string", "enum": LANG_ENUM},
                    "target_lang": {"type": "string", "enum": LANG_ENUM},
                },
                "required": ["text", "source_lang", "target_lang"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "save_flashcard",
            "description": (
                "Save a word and its translation as a flashcard for later review. Only call it "
                "when the user asks to save, remember or add a word."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "word": {"type": "string"},
                    "translation": {"type": "string"},
                    "example": {"type": "string", "description": "Optional example sentence."},
                },
                "required": ["word", "translation"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_flashcards",
            "description": "List the user's saved flashcards, newest first.",
            "parameters": {
                "type": "object",
                "properties": {
                    "limit": {"type": "integer", "minimum": 1, "maximum": MAX_LIST_LIMIT}
                },
                "required": [],
                "additionalProperties": False,
            },
        },
    },
]

TOOL_FUNCTIONS: dict[str, Callable[..., dict[str, Any]]] = {
    "lookup_word": lookup_word,
    "translate_text": translate_text,
    "save_flashcard": save_flashcard,
    "list_flashcards": list_flashcards,
}

_JSON_TYPES = {"string": str, "integer": int}


def _error(message: str, kind: str = "invalid_input") -> dict[str, Any]:
    return {"error": message, "error_type": kind}


def parse_arguments(name: str, raw_arguments: str | None) -> dict[str, Any]:
    """Parse and check the model's argument JSON against the tool's schema.

    Return the arguments dict, or raise ValueError with a message for the model.
    """
    schema = next(t["function"]["parameters"] for t in TOOL_SCHEMAS if t["function"]["name"] == name)
    try:
        args = json.loads(raw_arguments or "{}")
    except json.JSONDecodeError as exc:
        raise ValueError(f"Arguments for {name} are not valid JSON.") from exc
    if not isinstance(args, dict):
        raise ValueError(f"Arguments for {name} must be a JSON object.")
    properties = schema["properties"]
    unexpected = sorted(set(args) - set(properties))
    if unexpected:
        raise ValueError(f"Unexpected argument(s) for {name}: {', '.join(unexpected)}.")
    missing = [key for key in schema["required"] if key not in args]
    if missing:
        raise ValueError(f"Missing required argument(s) for {name}: {', '.join(missing)}.")
    for key, value in args.items():
        expected = _JSON_TYPES[properties[key]["type"]]
        if isinstance(value, bool) or not isinstance(value, expected):
            raise ValueError(f"Argument '{key}' for {name} must be of type {properties[key]['type']}.")
    return args


def dispatch(
    name: str,
    raw_arguments: str | None,
    functions: dict[str, Callable[..., dict[str, Any]]] | None = None,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Validate and execute one tool call.

    Return (result, validated_arguments). `validated_arguments` is None when the call was
    rejected before execution. The result is always a JSON-serialisable dict.
    """
    registry = functions if functions is not None else TOOL_FUNCTIONS
    if name not in registry:
        return _error(f"Unknown tool '{name}'. Available tools: {', '.join(registry)}."), None
    try:
        args = parse_arguments(name, raw_arguments)
    except ValueError as exc:
        return _error(str(exc)), None
    try:
        result = registry[name](**args)
    except Exception as exc:  # a tool must never crash the agent
        return _error(f"The tool {name} failed unexpectedly ({exc.__class__.__name__}).", "unavailable"), args
    if not isinstance(result, dict):
        return _error(f"The tool {name} returned an invalid result.", "unavailable"), args
    return result, args
