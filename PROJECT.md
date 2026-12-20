# LinguaAgent

A tool-using AI agent for learning English, Russian and Kazakh vocabulary (course project, level C).
See [reports/proposal.md](reports/proposal.md) for the full plan.

**Status: final version (level C).** LinguaAgent is a command-line chat agent. The model receives the schemas
of six tools, decides by itself which tool to call (or none), the program validates the arguments and
runs the tool, and the model answers from the real result. Every tool call is written to an execution
log, temporary failures of read-only tools are retried once, and saved flashcards can be practised in a
quiz that the program grades. Failures of the model call, long conversations, repeated failing calls and
unexpected errors are handled, and a fixed set of 22 requests can be run against the real model (several times, to see stability).

Documents: [final report](reports/final-report.md) · [tool definitions](docs/tools.md) ·
[recorded demo session and execution log](docs/demo-session.md) · [evaluation results](evaluation/latest-results.md) ·
[proposal](reports/proposal.md)

## Setup

Requires Python 3.11+ (tested with 3.15) and an OpenAI API key. The steps below were checked in a fresh clone of
the repository without a `.env` file: dependencies install, all project tests pass, and the program reports a
clear message that the key is missing.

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
6. Retries: `lookup_word` and `translate_text` are retried once after an `unavailable` result
   (timeout, network, quota). Tools that write the flashcard file are never retried automatically.
7. The conversation history keeps tool calls and results, so later turns can use them (for example the
   quiz words returned by `start_quiz`).

## Reliability

| Situation | Behaviour |
|---|---|
| Model call fails before any tool ran | `LLMError` is raised, the history is unchanged, the user can simply retry. |
| Model call fails after tools ran | The agent returns `stop_reason="model_error"` and names the data-changing actions that were already done (saved cards, graded answers), so nothing is silently lost or done twice. |
| Empty final answer | Reported as `empty_answer`, again with the completed actions. |
| Model repeats a call that failed permanently (`invalid_input`, `not_found`) | The call is **not executed again**; the model gets `repeated_call`. Argument order and spacing do not matter. Repeating a successful read is still allowed. |
| Malformed tool arguments (`null`, broken JSON, a list, wrong types) | Rejected before execution with `invalid_input`; the loop continues. |
| Too many steps or tool calls | The loop stops (`max_steps`, `max_tool_calls`) with a message and the completed actions. |
| Long conversation | At most 40 history messages are kept; whole turns are dropped, so a tool call is never separated from its result. |
| Unexpected exception in the chat | The CLI prints `Unexpected error (ClassName)` and keeps running; Ctrl+C cancels only the current request. |

## Evaluation on the real model

`evaluation/cases.json` holds 22 requests with expectations about *behaviour*, not about the wording of the
answer: tools that must be called (`expect_sequence` in order, `expect_tools` in any order), tools that must
not be called (`forbid_tools`, `expect_no_tools`), arguments (`expect_args`), outcomes (`expect_outcome`) and
rejected calls that must not happen (`forbid_outcomes`). The cases cover plain lookups and translations,
requests without tools, chains, an unknown or misspelled word, unsupported languages, duplicates, a limit
argument, grading a quiz answer, mixed-language requests and an attempt to override the instructions.

```bash
python -m linguaagent.evaluate                 # all cases, writes evaluation/latest-results.md
python -m linguaagent.evaluate --runs 3          # every case three times, shows stability (1/3, 2/3, 3/3)
python -m linguaagent.evaluate --only unknown-word
```

Every case uses its own temporary flashcard file and log, so your own cards are not touched. The dictionary
and translation services are real: a failed case can also mean that a service was down, which the report
shows through the tool outcomes. The latest run (3 runs of 22 cases) is in [evaluation/latest-results.md](evaluation/latest-results.md); the run
that found a defect, before the fix, is kept in
[evaluation/results-before-fix-2026-12-18.md](evaluation/results-before-fix-2026-12-18.md).

## Test results (Week 16)

| Check | Result |
|---|---|
| `python -m pytest -q` (project tests, mocked model and services) | 134 passed |
| `npm test` (instructor starter utilities) | 10 passed |
| Evaluation on the real model, before the fix | 63 of 66 (`save-without-translation` failed 3/3) |
| Evaluation on the real model, after the fix | 66 of 66 |

The defect: for "Save the word 'apple' to my flashcards" the model called `save_flashcard` with an empty
translation, the call was rejected, and only then did the model ask the user. Fix: `minLength: 1` for `word`
and `translation` in the schema, a prompt rule never to call it with an empty translation, and a corrected
expectation (translate first or ask the user; a rejected call is forbidden).

## Known limitations

- Translations come from a free translation-memory service; quality varies for rare words, especially Kazakh.
- The dictionary covers English words only; Russian and Kazakh words are handled through translation.
- Evaluation results can change between runs because the model and the services are live.
- History is limited by message count, not by tokens.
- Flashcards and logs are local files without locking; the app is meant for one user at a time.

## Quiz

`start_quiz(count)` picks random saved cards and returns only the words, so the model cannot see the
answers. `check_answer(word, answer)` grades the user's answer against the stored translation in code
(case, punctuation and ё/е are ignored; alternatives such as `книга, книжка` are accepted) and updates
the card's `correct`/`wrong` counters. A word that is not a saved card returns `not_found`, so an
invented quiz word cannot be graded.

```
> Проверь меня по моим карточкам, 2 вопроса
  [tool] start_quiz(count=2) -> ok
Первый вопрос: Как переводится "water"?
> су
  [tool] check_answer(word='water', answer='су') -> ok
Правильно! Второй вопрос: ...
```

## Execution log

Each tool call is appended to `logs/tool_calls.jsonl` (git-ignored; change with `TOOL_LOG_PATH`):

```json
{"time": "2026-11-30T14:17:45+00:00", "request_id": "be9ce628", "tool": "check_answer",
 "arguments": {"word": "water", "answer": "книга"}, "rejected_raw_arguments": null,
 "outcome": "ok", "error": null, "attempts": 1, "duration_ms": 4}
```

Only observable facts are logged (tool, validated arguments, outcome, attempts, duration). Rejected calls
store the raw arguments instead. Values that look like API keys are masked, long values are truncated, and
a failure to write the log never breaks the answer.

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
| `linguaagent/tools.py` | tool schemas, the validating dispatcher and `execute()` with retries |
| `linguaagent/quiz.py` | `start_quiz`, `check_answer`, answer normalisation |
| `linguaagent/tool_log.py` | JSONL execution log with secret masking |
| `linguaagent/evaluate.py` | runs `evaluation/cases.json` against the real model and writes a report |
| `linguaagent/http_client.py` | JSON GET helper; maps HTTP/network/timeout failures to tool errors |
| `linguaagent/dictionary.py` | `lookup_word` |
| `linguaagent/translation.py` | `translate_text` |
| `linguaagent/flashcards.py` | `FlashcardStore`, `save_flashcard`, `list_flashcards` |
| `linguaagent/tools_cli.py` | run the core functions directly |
| `tests/test_llm_client.py` | tests for input validation, config and the LLM wrapper (mocked) |
| `tests/test_tools.py` | tests for validators, the three functions and the HTTP helper (mocked) |
| `tests/test_agent.py` | tests for schemas, dispatcher and agent loop with a scripted fake model |
| `tests/test_quiz_retry_logging.py` | tests for the quiz tools, retries and the execution log |
| `tests/test_week16.py` | tests for the extended evaluation checks, multi-run reports, the cases file and the stricter save schema |
| `tests/test_reliability.py` | tests for model failures, history trimming, repeated calls, the CLI safety net and the evaluation checker |
| `evaluation/` | evaluation cases and the latest results |
| `docs/` | generated tool definitions and a recorded demo session with the execution log |
| `reports/` | proposal, weekly reports 10–17 and the final report |

## AI assistant disclosure

Almost all of the code, tests, documentation and reports in this repository were written by an AI coding
assistant, Claude Code (Anthropic), working in this repository on my instructions. I chose the topic, the level,
the language (Python), the model provider (OpenAI) and the weekly scope, and the commits are made under my GitHub
account. The assistant also ran the tests and the evaluations on the real model; I am responsible for
understanding the result and for explaining and modifying it in the defense. Details are in the
[final report](reports/final-report.md#ai-assistance-disclosure).
