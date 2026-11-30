# Semester Week 14 Progress Report

## Completed Work

Note: the Week 13 milestone (tool integration) was also implemented in this window, on 30 November; see `week-13.md`. The work below is the Week 14 milestone (complete tool-calling workflow and tool error handling), also done on 30 November.

- Completed the tool-calling workflow with two new tools, six in total:
  - `start_quiz(count)` returns random saved words without their translations, so the model cannot see the answers.
  - `check_answer(word, answer)` grades the answer in code against the stored translation. Case, punctuation and ё/е are ignored, and alternatives such as "книга, книжка" are accepted. Correct/wrong counters are saved per card.
- Tool error handling: `execute()` retries `lookup_word` and `translate_text` once, with a short backoff, after an `unavailable` result (timeout, network, quota). Tools that write the flashcard file and permanent errors (`invalid_input`, `not_found`) are never retried. The system prompt tells the model to report a service outage instead of answering from memory.
- Execution log: every tool call is appended to `logs/tool_calls.jsonl` with time, request id, tool, validated arguments (or the rejected raw arguments), outcome, error, number of attempts and duration. Key-like values are masked and long values truncated; a failure to write the log never breaks the agent.
- Fixed a conversation bug found by running real quiz sessions: the history kept only the text of each turn, so on later turns the model no longer saw the quiz words and invented new ones ("sun", "friend", "apple"). The whole turn, including tool calls and results, is now kept.
- Changed `check_answer` to take the asked word instead of a card id, because the model mixed up ids and words; an invented word now returns `not_found` instead of being graded.
- Added 17 tests (88 project tests in total) and documented the quiz, retries, log and history in `PROJECT.md`.
- Disclosure: the code was written with the help of an AI coding assistant (Claude Code); I ran it against the real model, reviewed it and test it myself.

## Important Commits

- Commit hash: 80dfc9f
- Description: Add quiz tools graded by the program
- Link: https://github.com/ars512/css4007-ai-agents-final/commit/80dfc9f

- Commit hash: 5d4599c
- Description: Add JSONL tool execution logger with secret masking
- Link: https://github.com/ars512/css4007-ai-agents-final/commit/5d4599c

- Commit hash: b23944a
- Description: Register quiz tools and retry temporary failures of read-only tools
- Link: https://github.com/ars512/css4007-ai-agents-final/commit/b23944a

- Commit hash: 5f70d23
- Description: Wire retries, logging and quiz rules into the agent; keep tool results in history
- Link: https://github.com/ars512/css4007-ai-agents-final/commit/5f70d23

- Commit hash: 988ed78
- Description: Add 17 tests for quiz, retries, execution log and history
- Link: https://github.com/ars512/css4007-ai-agents-final/commit/988ed78

- Commit hash: 1bd19df
- Description: Document quiz, retries, execution log and history
- Link: https://github.com/ars512/css4007-ai-agents-final/commit/1bd19df

## Current Functionality

The end-to-end workflow works in the interactive chat with the real model. Besides dictionary lookups, translations and saving cards, the user can say "Проверь меня по моим карточкам, 2 вопроса": the agent calls `start_quiz`, asks the returned words one by one, grades every answer with `check_answer` and reports the correct translation. Each call appears in the terminal as `[tool] ...` and in `logs/tool_calls.jsonl`, for example:

`{"request_id": "be9ce628", "tool": "check_answer", "arguments": {"word": "water", "answer": "книга"}, "outcome": "ok", "attempts": 1, "duration_ms": 4}`

## Problems Encountered

- In the first real quiz the model asked "water" but graded the answer with the id of "book", and then invented the word "sun".
- After switching to word-based grading the model still invented later quiz words, because tool results were not part of the conversation history.
- Retrying blindly could duplicate writes or waste time on errors that cannot succeed (an unknown word stays unknown).
- A shell command with a long here-document failed to parse, so a patch was not applied the first time.

## Solutions

- `check_answer` takes the word that was asked; unknown words return `not_found`, covered by a test.
- The history now stores the full turn (assistant tool calls and `tool` messages); a test checks that the next request contains the earlier tool result. Two more real runs asked only the saved words and graded every answer with the tool.
- Retries only for read-only tools and only for `unavailable`, at most one retry with a backoff; tests cover retry, give-up and no-retry cases.
- Moved the patch scripts into separate files and checked every replacement before running the tests.

## What I Learned

- Real runs find problems that unit tests with a scripted model do not: the model's misuse of ids and its forgetting of tool results.
- Conversation state in a tool-calling agent must include tool messages, not just the visible text.
- Which failures are worth retrying (temporary, read-only) and which are not (writes, invalid input, not found).
- What a useful execution log contains and how to keep secrets out of it.

## Next Week

Week 15: reliability. Handle errors of the model call inside the loop (keep partial results and give a clear message), test more failure scenarios end to end (timeouts, malformed model output, quota), add tests for unseen-style requests, and expand the evaluation script that runs a fixed set of requests against the real model.
