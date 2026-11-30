"""Tools: a quiz over the user's saved flashcards.

The program, not the model, picks the cards and grades the answers, so the score is based on
the stored translations rather than on the model's opinion.
"""
from __future__ import annotations

import random
import re
from typing import Any

from .errors import NotFoundError, ToolError
from .flashcards import FlashcardStore
from .validation import MAX_QUIZ_QUESTIONS, validate_int_range, validate_phrase

_PUNCTUATION = re.compile(r"[\s\.,!?;:\"'«»()\-]+")


def normalize_answer(text: str) -> str:
    """Case-, punctuation- and ё/е-insensitive form used to compare answers."""
    return _PUNCTUATION.sub(" ", text.casefold().replace("ё", "е")).strip()


def _accepted_answers(translation: str) -> set[str]:
    """A stored translation may list alternatives: 'книга, книжка' or 'книга / книжка'."""
    parts = re.split(r"[,;/]", translation)
    return {normalize_answer(p) for p in parts if normalize_answer(p)}


def start_quiz(
    count: int = 3, store: FlashcardStore | None = None, rng: random.Random | None = None
) -> dict[str, Any]:
    """Return {"questions": [{"card_id", "word"}], "total_cards"} without revealing translations."""
    try:
        count = validate_int_range(count, "count", 1, MAX_QUIZ_QUESTIONS)
        cards = (store or FlashcardStore()).all()
        if not cards:
            raise NotFoundError("No flashcards are saved yet. Save some words first.")
        chosen = (rng or random).sample(cards, min(count, len(cards)))
        return {
            "questions": [{"card_id": c["id"], "word": c["word"]} for c in chosen],
            "total_cards": len(cards),
        }
    except ToolError as exc:
        return {"error": str(exc), "error_type": exc.kind}


def check_answer(word: str, answer: str, store: FlashcardStore | None = None) -> dict[str, Any]:
    """Grade the user's translation of the quiz word and update the card's statistics.

    The card is found by the word that was actually asked (not by an id the model might mix up),
    so a grade always belongs to the right question.
    """
    try:
        word = validate_phrase(word, "word")
        answer = validate_phrase(answer, "answer")
        store = store or FlashcardStore()
        key = normalize_answer(word)
        card = next((c for c in store.all() if normalize_answer(str(c.get("word", ""))) == key), None)
        if card is None:
            raise NotFoundError(f"'{word}' is not one of the saved flashcards.")
        correct = normalize_answer(answer) in _accepted_answers(str(card["translation"]))
        updated = store.record_answer(card["id"], correct)
        return {
            "card_id": card["id"],
            "word": card["word"],
            "correct": correct,
            "expected": card["translation"],
            "stats": {"correct": updated.get("correct", 0), "wrong": updated.get("wrong", 0)},
        }
    except ToolError as exc:
        return {"error": str(exc), "error_type": exc.kind}
