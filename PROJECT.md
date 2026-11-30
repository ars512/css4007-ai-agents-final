# LinguaAgent

A tool-using AI agent for learning English, Russian and Kazakh vocabulary (course project, level C).
See [reports/proposal.md](reports/proposal.md) for the full plan.

**Status (tool calling):** LinguaAgent is a command-line chat agent. The model receives the schemas
of four tools, decides by itself which tool to call (or none), the program validates the arguments and
runs the tool, and the model answers from the real result. Remaining work: execution logs to a file,
more failure scenarios and the final evaluation.

## Setup

Requires Python 3.11+ and an OpenAI API key.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt   # Windows
# source .venv/bin/activate && pip install -r requirements.txt   # macOS/Linux
cp .env.example .env     # then put your key into .env (the file is git-ignored)
```

## Run

```bash
python -m linguaagent.cli "What does the word 'resilient' mean?"   # one request
python -m linguaagent.cli                                          # interactive chat (keeps history)
python -m linguaagent.cli --no-tools "hello"                       # plain chat without tools
```

Example session (real model output, shortened):

```
> Переведи слово книга на английский и казахский и сохрани английский вариант в карточки
  [tool] translate_text(text='книга', source_lang='ru', target_lang='en') -> ok
  [tool] translate_text(text='книга', source_lang='ru', target_lang='kk') -> ok
  [tool] save_flashcard(word='book', translation='кітап') -> ok
Слово "книга" на английском — "book", на казахском — "кітап". Карточка сохранена.
> Что значит xqzvbn?
  [tool] lookup_word(word='xqzvbn') -> not_found
Слово "xqzvbn" не найдено в словаре. Возможно, это опечатка.
> В чем разница между affect и effect?
(answered directly, no tool call)
```

## How tool calling works

1. `agent.run_agent` validates the message and sends it with the four tool schemas (`tools.TOOL_SCHEMAS`).
2. The model either answers or returns tool calls (name + JSON arguments). There is no keyword routing.
3. `tools.dispatch` rejects unknown tools, invalid JSON, missing/unexpected arguments and wrong types
   **before** execution; the tool then applies its own validation (languages, lengths, limits).
4. Each result (or structured error) is sent back to the model as a `tool` message, and the loop repeats.
5. Limits: at most 5 model calls and 8 tool calls per request (`MAX_STEPS`, `MAX_TOOL_CALLS`).

## Core functions (Week 12)

Each function validates its arguments first and returns a structured dict. It never raises for expected
problems: on failure it returns `{"error": "...", "error_type": "invalid_input | not_found | unavailable"}`.

| Function | Returns on success | Source |
|---|---|---|
| `lookup_word(word, lang="en")` | `{"word", "meanings": [{"part_of_speech", "definition", "example"}]}` | Free Dictionary API |
| `translate_text(text, source_lang, target_lang)` | `{"translation", "source_lang", "target_lang"}` (`en`, `ru`, `kk`) | MyMemory API |
| `save_flashcard(word, translation, example="")` | `{"saved": true, "card_id", "card"}` | `data/flashcards.json` (git-ignored) |
| `list_flashcards(limit=10)` | `{"cards": [...newest first], "total"}` | `data/flashcards.json` |

Try them without the LLM:

```bash
python -m linguaagent.tools_cli lookup resilient
python -m linguaagent.tools_cli translate book en kk
python -m linguaagent.tools_cli save book книга --example "I read a book."
python -m linguaagent.tools_cli list
```

Known limitation: the free translation service is a translation memory, so quality varies for rare
words, especially in Kazakh. The storage path can be changed with `FLASHCARDS_PATH`.

## Test

```bash
python -m pytest -q      # project tests; they use a mocked client, no key or network needed
npm test                 # starter utilities from the instructor repository
```

## Layout

| Path | Purpose |
|---|---|
| `linguaagent/config.py` | loads settings from the environment / `.env`, never prints the key |
| `linguaagent/validation.py` | validates user input before the model is called |
| `linguaagent/llm_client.py` | OpenAI wrapper; converts provider failures into `LLMError` |
| `linguaagent/cli.py` | command-line chat; prints each tool call as `[tool] ...` |
| `linguaagent/agent.py` | tool-calling loop, system prompt, step and tool-call limits |
| `linguaagent/tools.py` | tool schemas for the model and the validating dispatcher |
| `linguaagent/http_client.py` | JSON GET helper; maps HTTP/network/timeout failures to tool errors |
| `linguaagent/dictionary.py` | `lookup_word` |
| `linguaagent/translation.py` | `translate_text` |
| `linguaagent/flashcards.py` | `FlashcardStore`, `save_flashcard`, `list_flashcards` |
| `linguaagent/tools_cli.py` | run the core functions directly |
| `tests/test_llm_client.py` | tests for input validation, config and the LLM wrapper (mocked) |
| `tests/test_tools.py` | tests for validators, the three functions and the HTTP helper (mocked) |
| `tests/test_agent.py` | tests for schemas, dispatcher and agent loop with a scripted fake model |

## AI assistant disclosure

The code and documents in this repository were written with the help of an AI coding assistant
(Claude Code). I review, run and test the generated code and am responsible for explaining it.
