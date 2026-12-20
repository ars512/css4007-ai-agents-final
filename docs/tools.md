# Tool definitions

Generated from `linguaagent/tools.py` (`TOOL_SCHEMAS`). The model sees these schemas; the program validates
every call against them and the tool applies its own checks before anything runs.

## `lookup_word`

Look up an English word in a real dictionary. Returns parts of speech, definitions and example sentences. Use it whenever the user asks what an English word means or wants examples. English words only.

| Parameter | Type | Required | Constraints |
|---|---|---|---|
| `word` | string | yes | — |

- Success result: `{word, meanings:[{part_of_speech, definition, example}]}`
- Error result: `{error, error_type}` with `invalid_input`, `not_found` or `unavailable`
- Kind: read-only; retried once after `unavailable`

## `translate_text`

Translate a word or short phrase (up to 200 characters) between English (en), Russian (ru) and Kazakh (kk). Use it for every translation the user asks for.

| Parameter | Type | Required | Constraints |
|---|---|---|---|
| `text` | string | yes | — |
| `source_lang` | string | yes | enum: ['en', 'ru', 'kk'] |
| `target_lang` | string | yes | enum: ['en', 'ru', 'kk'] |

- Success result: `{translation, source_lang, target_lang}`
- Error result: `{error, error_type}` with `invalid_input`, `not_found` or `unavailable`
- Kind: read-only; retried once after `unavailable`

## `save_flashcard`

Save a word and its translation as a flashcard for later review. Only call it when the user asks to save, remember or add a word.

| Parameter | Type | Required | Constraints |
|---|---|---|---|
| `word` | string | yes | minLength: 1 |
| `translation` | string | yes | minLength: 1 |
| `example` | string | no | — |

- Success result: `{saved:true, card_id, card}`
- Error result: `{error, error_type}` with `invalid_input`, `not_found` or `unavailable`
- Kind: changes stored data; never retried

## `list_flashcards`

List the user's saved flashcards, newest first.

| Parameter | Type | Required | Constraints |
|---|---|---|---|
| `limit` | integer | no | minimum: 1; maximum: 50 |

- Success result: `{cards:[newest first], total}`
- Error result: `{error, error_type}` with `invalid_input`, `not_found` or `unavailable`
- Kind: read-only; never retried

## `start_quiz`

Pick random saved flashcards for a quiz. Returns the words only, without translations. Ask exactly these words, one at a time, in the given order; do not reveal answers and do not add other words.

| Parameter | Type | Required | Constraints |
|---|---|---|---|
| `count` | integer | no | minimum: 1; maximum: 10 |

- Success result: `{questions:[{card_id, word}], total_cards}` (no translations)
- Error result: `{error, error_type}` with `invalid_input`, `not_found` or `unavailable`
- Kind: read-only; never retried

## `check_answer`

Grade the user's translation of a quiz word. Pass the exact word you asked about. Always use it to decide whether an answer is correct; it returns the expected translation and the card's statistics.

| Parameter | Type | Required | Constraints |
|---|---|---|---|
| `word` | string | yes | — |
| `answer` | string | yes | — |

- Success result: `{card_id, word, correct, expected, stats:{correct, wrong}}`
- Error result: `{error, error_type}` with `invalid_input`, `not_found` or `unavailable`
- Kind: changes stored data; never retried
