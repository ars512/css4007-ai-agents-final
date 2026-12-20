# Semester Week 17 Progress Report

## Completed Work

The final window is only two days (21–22 December), so the application code was already frozen on 18 December (`cc7ca52`). This week was final verification and documentation.

- Verified the setup instructions in a fresh clone of my fork without a `.env` file: the dependencies installed, 134 project tests passed, and starting the chat without a key printed a clear message instead of a traceback.
- Re-ran the whole evaluation on the real model (`gpt-4o-mini`, live services): 22 cases × 3 runs, **66 of 66 passed**. Re-ran `python -m pytest -q` (134 passed), `npm test` (10 passed) and `npm run validate`.
- Recorded a real demo session (definition, translate-and-save chain, listing cards, an unknown word, an unsupported language, a quiz) together with the matching execution-log entries: `docs/demo-session.md`.
- Generated the tool definitions from the code schemas so the documentation cannot drift from the implementation: `docs/tools.md`.
- Finalized the README: `PROJECT.md` (status, verified setup, links, layout, AI disclosure) and a pointer at the top of the instructor's `README.md`.
- Wrote `reports/final-report.md`: fork URL, demonstrated level with a requirement-to-evidence table, setup, architecture and decisions, evaluation results and limitations, tool selection evidence, and the AI assistance disclosure. The A-level sections say "Not applicable — C level".
- Disclosure: this week's documents and checks were produced with the help of an AI coding assistant (Claude Code); see the final report.

## Important Commits

- Commit hash: 944f97c
- Description: Add generated tool definitions and a recorded demo session with its execution log
- Link: https://github.com/ars512/css4007-ai-agents-final/commit/944f97c

- Commit hash: b0a5199
- Description: Record final evaluation: 66 of 66 over 3 runs of 22 cases
- Link: https://github.com/ars512/css4007-ai-agents-final/commit/b0a5199

- Commit hash: e1fa0b5
- Description: Finalize README: verified setup, document links, precise AI assistance disclosure
- Link: https://github.com/ars512/css4007-ai-agents-final/commit/e1fa0b5

- Commit hash: cc7ca52 (code freeze, 18 December)
- Description: Add Week 16 progress report — last change to the application code
- Link: https://github.com/ars512/css4007-ai-agents-final/commit/cc7ca52

## Current Functionality

The final application is a terminal chat agent in which the model chooses among six tools (dictionary lookup, translation, saving and listing flashcards, starting a quiz, grading an answer). Arguments are validated in code, temporary failures of read-only tools are retried once, every call is logged, model failures and long conversations are handled, and 134 offline tests plus a 22-case evaluation on the real model support it. Example from the recorded session: "Translate resilient to Kazakh and save it as a flashcard" → `translate_text(... 'kk') -> ok`, then `save_flashcard(word='resilient', translation='төзімді') -> ok`; "What does xqzvbn mean?" → `lookup_word -> not_found` and an honest answer.

## Problems Encountered

- A report cannot contain the hash of the commit that stores it, so the final commit hash is given in the submission and not inside the repository.
- Week 13 has no commits; the tool-calling milestone was done on 30 November.
- The quality of Kazakh translations from the free service varies, and the evaluation depends on live services and a live model.
- With two days left there is no room for large changes, so I froze the code on 18 December.

## Solutions

- The final report names the code-freeze commit (`cc7ca52`) and states that the exact head of `main` is given in the submission.
- Both facts about Week 13 and the other limitations are written openly in the final report and `PROJECT.md` instead of being hidden.
- Used the remaining time for verification (fresh clone, full test and evaluation re-run) rather than for new features.

## What I Learned

- A project is easier to defend when each requirement can be pointed to a file, a test or a recorded run, so the final report maps every C-level requirement to evidence.
- Documentation generated from the code (tool schemas) stays correct, while hand-written copies drift.
- A fresh-clone check finds setup mistakes that the working folder hides (a missing file, a hidden dependency).
- What the agent cannot claim is as important as what it can: this is level C, and the A-level sections are marked as not applicable.

## Next Week

The course project ends here. For the defense: rehearse the 3-minute demo from `docs/demo-session.md`, the 2-minute architecture explanation (the loop in `agent.py`, the dispatcher in `tools.py`, the error types), and the unseen tests (an unknown word, an unsupported language, invalid arguments, a service failure, an instruction override). Submit the fork URL and the final commit hash.
