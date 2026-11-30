# Semester Week 13 Progress Report

## Completed Work

Note on timing: I made no commits during the Week 13 window (23–29 November). The Week 13 milestone (tool integration) was implemented on 30 November, so these commits are dated in the Week 14 window. I am reporting this honestly rather than changing any dates.

- Extended the LLM client: `complete()` sends tool schemas and returns the assistant message, including any tool calls, with the same error handling as before.
- Registered four tools with the model through OpenAI function calling (`linguaagent/tools.py`): `lookup_word`, `translate_text`, `save_flashcard`, `list_flashcards`. Each has a description and a JSON schema with required fields, enums for languages and no extra properties.
- Implemented a validating dispatcher: unknown tools, invalid JSON, missing or unexpected arguments and wrong types are rejected in code before execution; the tools then apply their own validation (languages, lengths, limits). A crashing tool is contained and reported as `unavailable`.
- Implemented the tool-calling loop (`linguaagent/agent.py`): the model chooses the tool, the program executes it, the result goes back to the model as a `tool` message, and the model answers from it. Requests that need no tool are answered directly. Limits: 5 model calls and 8 tool calls per request. The interactive chat keeps conversation history.
- Updated the CLI to use the agent and to print each tool call as `[tool] name(args) -> outcome`.
- Tested against the real model and improved the system prompt after the model answered "xqzvbn" from memory instead of calling the dictionary.
- Added 20 tests with a scripted fake model (71 project tests in total) and documented the tool-calling flow and an example session in `PROJECT.md`.
- Disclosure: the code was written with the help of an AI coding assistant (Claude Code); I ran it against the real model, reviewed it and test it myself.

## Important Commits

- Commit hash: 8dafa77
- Description: Let the LLM client send tool schemas and return tool calls
- Link: https://github.com/ars512/css4007-ai-agents-final/commit/8dafa77

- Commit hash: 72bacb6
- Description: Add tool schemas and a validating dispatcher
- Link: https://github.com/ars512/css4007-ai-agents-final/commit/72bacb6

- Commit hash: 34e8889
- Description: Implement the tool-calling agent loop
- Link: https://github.com/ars512/css4007-ai-agents-final/commit/34e8889

- Commit hash: 2226bda
- Description: Use the agent in the CLI and show each tool call
- Link: https://github.com/ars512/css4007-ai-agents-final/commit/2226bda

- Commit hash: 220c877
- Description: Add 20 tests for schemas, dispatcher and agent loop
- Link: https://github.com/ars512/css4007-ai-agents-final/commit/220c877

- Commit hash: 65d5474
- Description: Document tool calling, CLI usage and an example session
- Link: https://github.com/ars512/css4007-ai-agents-final/commit/65d5474

## Current Functionality

LinguaAgent is now a working tool-using chat agent in the terminal. Observed with the real model (`gpt-4o-mini`):

- "What does resilient mean?" → `lookup_word(word='resilient')`, answer based on the dictionary definitions.
- "Переведи слово книга на английский и казахский и сохрани английский вариант в карточки" → `translate_text` (ru→en), `translate_text` (ru→kk), `save_flashcard(word='book', translation='кітап')`, then a confirmation.
- "В чем разница между affect и effect?" → no tool call, direct answer.
- "Что значит xqzvbn?" → `lookup_word` returns `not_found`; the agent says the word was not found and does not invent a meaning.
- "Покажи мои карточки" → `list_flashcards`.
- "Переведи hello на немецкий" → the agent explains that only English, Russian and Kazakh are supported.

## Problems Encountered

- No work was committed during the Week 13 window itself.
- For an invented word the model first answered from its own knowledge instead of calling `lookup_word`, so the answer was not grounded in a tool result.
- The SDK returns tool calls as objects, but the next request needs them as plain messages, and every tool call must be answered with a matching `tool_call_id`.
- A model that keeps calling tools could loop forever and spend tokens.

## Solutions

- Did the Week 13 work on 30 November and recorded the timing above; the Week 14 work is planned separately.
- Added an explicit rule to the system prompt (always call `lookup_word` for meaning questions, even for strange words); after the change the model called the tool and reported `not_found`.
- `_assistant_message()` converts the SDK message to a dict; every tool result is sent as a `tool` message with the same id, including errors.
- Added limits on model calls and tool calls with a clear stop message, covered by tests.

## What I Learned

- How OpenAI function calling works: the model receives JSON schemas, proposes a call with JSON arguments, and my program decides whether and how to execute it.
- Why argument validation must live in code: the model can send wrong types, extra fields or unknown tool names, and a prompt alone does not prevent that.
- How to test an agent deterministically with a scripted fake model that returns prepared tool calls.
- How prompt wording changes tool selection, and why it must be checked against the real model.

## Next Week

Week 14: complete the tool-calling workflow: write tool execution logs to a JSONL file (tool, validated arguments, outcome, duration, no secrets), improve tool error handling (retry for temporary failures, clear messages), add a quiz over saved flashcards, and add tests for these cases.
