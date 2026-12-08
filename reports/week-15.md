# Semester Week 15 Progress Report

## Completed Work

This week's milestone is reliability: failure handling, stronger validation, more tests. Done on 8 December.

- Reviewed the agent loop for ways it could fail or lose information and fixed four weaknesses:
  1. If the model call failed after a data-changing tool had already run (for example a card was saved), the user only saw an error and the completed action was lost. Now the agent returns a result with `stop_reason="model_error"` that names the actions already completed (saved cards, graded answers). If the model fails before any tool ran, `LLMError` is raised and the history stays unchanged so the user can retry.
  2. The conversation history grew without limit. It is now trimmed to 40 messages by dropping whole turns, so an assistant tool call is never separated from its tool result (the API rejects such a history). The newest turn is always kept.
  3. A model could repeat a call that had already failed for a permanent reason (`invalid_input`, `not_found`) until the step limit. Such an identical call (argument order and spacing ignored) is no longer executed; the model receives `repeated_call`. Repeating a successful read is still allowed, because listing cards again after saving one is legitimate.
  4. An unexpected exception ended the whole chat with a traceback. The CLI now prints only the exception class name and keeps running; Ctrl+C cancels the current request only.
- Empty model answers and the step and tool-call limits now also report completed data-changing actions.
- Added an evaluation runner (`python -m linguaagent.evaluate`) and 12 cases in `evaluation/cases.json`. The cases check behaviour, not wording: which tools are called, in which order, with which arguments and outcomes. Each case uses its own temporary flashcard file and log. Cases cover a definition, translations (en→ru, kk→ru), two requests without tools, translate-and-save, an unknown word, an unsupported language, listing cards (with and without cards) and a quiz (with and without cards).
- Ran the evaluation on the real model (`gpt-4o-mini`, real dictionary and translation services): 12 of 12 passed. The report is in `evaluation/latest-results.md`.
- Added 37 tests (125 project tests in total). To check that the new tests are not vacuous, I deliberately broke the code four ways (never remembering failed calls, always raising on model failure, trimming nothing, hiding completed actions); each change made at least one test fail, and the code was restored afterwards.
- Disclosure: the code was written with the help of an AI coding assistant (Claude Code); I ran it against the real model, reviewed it and test it myself.

## Important Commits

- Commit hash: f3fda38
- Description: Handle model failures, long histories and repeated failing calls in the agent loop
- Link: https://github.com/ars512/css4007-ai-agents-final/commit/f3fda38

- Commit hash: ba9847e
- Description: Keep the chat running after unexpected errors and Ctrl+C
- Link: https://github.com/ars512/css4007-ai-agents-final/commit/ba9847e

- Commit hash: de5ca94
- Description: Add evaluation runner and 12 behaviour cases for the real model
- Link: https://github.com/ars512/css4007-ai-agents-final/commit/de5ca94

- Commit hash: f4fe610
- Description: Add 37 tests for reliability and the evaluation checker
- Link: https://github.com/ars512/css4007-ai-agents-final/commit/f4fe610

- Commit hash: 01a63a2
- Description: Record first evaluation run on gpt-4o-mini: 12 of 12 passed
- Link: https://github.com/ars512/css4007-ai-agents-final/commit/01a63a2

- Commit hash: 0280451
- Description: Document reliability behaviour and the evaluation runner
- Link: https://github.com/ars512/css4007-ai-agents-final/commit/0280451

## Current Functionality

The agent from Week 14 now survives the failures that were not covered before: a model outage in the middle of a request (with a clear message about what was already done), very long conversations, a model that insists on a wrong call, and unexpected errors in the chat. A fixed set of 12 requests can be run against the real model with one command and produces a Markdown report; the first run passed all 12 cases, for example `Translate 'house' to Kazakh and save it as a flashcard` → `translate_text` then `save_flashcard`, and `What does the word 'xqzvbn' mean?` → `lookup_word` returned `not_found` and the agent said so.

## Problems Encountered

- The weaknesses above were found by reviewing the loop and thinking through failures, not from a failing run; the real model did not hit them during the evaluation.
- The first evaluation run passed all 12 cases, so it has not found any defect yet. That can mean the cases are too easy, not only that the agent is reliable. I have not tested what happens when a real service is down or when the model is given misleading input.
- The evaluation depends on live services, so a result can change between runs and a failure can come from a service outage rather than from the agent.
- The conversation history uses a message count, not a token count, so a few very long turns could still be large.

## Solutions

- For the passing evaluation: the checker itself is covered by unit tests with a failing case for each kind of problem, and mutation checks showed that the agent tests react to broken code. The report shows tool outcomes, so a service outage can be told apart from an agent mistake.
- For Week 16: add harder and unseen-style cases (misspelled words, mixed-language requests, a request with two tasks, a quiz with answers) and run the evaluation several times to see how stable the results are.
- The message-count limit is a deliberate simple choice; individual messages are already limited (user input at 1000 characters, tool results by their own limits).

## What I Learned

- A failure after a side effect is more dangerous than a failure before it: the program must remember what it already changed and tell the user, instead of just reporting an error.
- A tool-calling history has structure: an assistant message with tool calls must always be followed by its tool results, so trimming has to work on whole turns.
- Which repeated calls are harmful: repeating a failed call that cannot succeed wastes steps, while repeating a read after a write is normal, so the rule must depend on the kind of error.
- A passing evaluation says little unless the checks can fail, so I tested the checker and the tests by breaking the code on purpose.

## Next Week

Week 16: evaluation and improvement. Run the full test suite and the evaluation several times and record the results in `reports/week-16.md`, add harder cases, analyze every failure (agent, prompt or service), improve the implementation, and update the documentation and the architecture explanation for the final report.
