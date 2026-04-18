from __future__ import annotations

import logging
import re

logger = logging.getLogger(__name__)


def _split_into_sentences(text: str) -> list[str]:
    """Split text into sentences using regex-based boundaries.

    Handles common abbreviations (Dr., Mr., etc.) to avoid false splits.
    """
    # Replace common abbreviations to avoid false sentence splits
    abbreviations = ["Dr.", "Mr.", "Mrs.", "Ms.", "Prof.", "Inc.", "Ltd.", "Jr.", "Sr."]
    protected = text
    for abbr in abbreviations:
        protected = protected.replace(abbr, abbr.replace(".", "<DOT>"))

    # Split on sentence-ending punctuation followed by whitespace and uppercase
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z])", protected)

    # Restore abbreviation dots
    return [s.replace("<DOT>", ".").strip() for s in sentences if s.strip()]


def _score_sentence_importance(sentence: str, full_text: str) -> float:
    """Score a sentence's importance based on position and content signals.

    Higher scores for:
    - First/last sentences (positional importance)
    - Sentences containing dates, numbers, proper nouns
    - Shorter sentences (conciseness signal)
    """
    score = 0.0
    sentences = _split_into_sentences(full_text)

    if not sentences:
        return 0.0

    # Positional scoring: first and last sentences are typically most important
    try:
        position = sentences.index(sentence)
        if position == 0:
            score += 3.0
        elif position == len(sentences) - 1:
            score += 1.5
        else:
            # Earlier sentences get higher scores
            score += max(0, 2.0 - (position / len(sentences)) * 2)
    except ValueError:
        score += 0.5

    # Content signals
    if re.search(r"\d{4}[-/]\d{2}[-/]\d{2}", sentence):
        score += 2.0  # Contains a date
    if re.search(r"\d+", sentence):
        score += 0.5  # Contains numbers
    if any(word[0].isupper() for word in sentence.split() if word):
        score += 0.3  # Contains proper nouns

    # Penalize very long sentences
    word_count = len(sentence.split())
    if word_count > 30:
        score -= 0.5

    return score


class ExtractiveSummarizer:
    """Summarizes text by extracting the most important sentences.

    Uses a scoring heuristic based on:
    - Sentence position (first/last sentences preferred)
    - Presence of dates, numbers, proper nouns
    - Sentence length (concise sentences preferred)

    Designed for placement-ready documents where professional tone matters.
    """

    def __init__(
        self,
        max_sentences: int = 5,
        professional_tone: bool = True,
    ) -> None:
        self._max_sentences = max_sentences
        self._professional_tone = professional_tone

    def summarize(self, text: str, max_chars: int) -> str:
        if len(text) <= max_chars:
            return text

        sentences = _split_into_sentences(text)
        if not sentences:
            return text[:max_chars]

        # Score each sentence
        scored = [
            (sentence, _score_sentence_importance(sentence, text))
            for sentence in sentences
        ]

        # Sort by importance score (descending)
        scored.sort(key=lambda x: x[1], reverse=True)

        # Select top sentences up to max_sentences or max_chars
        selected: list[tuple[str, int]] = []  # (sentence, original_index)
        current_chars = 0

        for sentence, _score in scored:
            if len(selected) >= self._max_sentences:
                break
            if current_chars + len(sentence) + 2 > max_chars:  # +2 for ". "
                continue
            # Store original position index for ordering
            original_idx = sentences.index(sentence)
            selected.append((sentence, original_idx))
            current_chars += len(sentence) + 2

        if not selected:
            # All sentences are too long — truncate the highest-scored one
            best_sentence = scored[0][0]
            return best_sentence[:max_chars - 3] + "..."

        # Restore original order for coherence
        selected.sort(key=lambda x: x[1])
        summary = ". ".join(s for s, _ in selected)

        if not summary.endswith("."):
            summary += "."

        if self._professional_tone:
            summary = self._polish_tone(summary)

        return summary

    def _polish_tone(self, text: str) -> str:
        """Light touch-ups for professional tone.

        Removes casual language markers and ensures proper capitalization.
        """
        # Capitalize first letter
        if text and text[0].islower():
            text = text[0].upper() + text[1:]

        # Remove common casual markers
        casual_words = {
            "basically": "",
            "just": "",
            "like ": "",
            "stuff": "items",
            "things": "elements",
            "a lot of": "numerous",
            "got": "obtained",
        }
        lower_text = text.lower()
        for casual, formal in casual_words.items():
            if casual in lower_text:
                # Case-insensitive replacement preserving surrounding case
                pattern = re.compile(re.escape(casual), re.IGNORECASE)
                text = pattern.sub(formal, text)

        # Clean up double spaces from removals
        text = re.sub(r"\s{2,}", " ", text).strip()

        return text
