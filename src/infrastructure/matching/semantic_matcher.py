from __future__ import annotations

import logging

from rapidfuzz import fuzz

from src.domain.entities.pdf_template import PdfTemplate
from src.domain.entities.section_mapping import SectionMapping
from src.domain.entities.source_document import SourceDocument

logger = logging.getLogger(__name__)

# Lazy-loaded to avoid importing heavy ML deps at startup
_sentence_model = None


def _get_sentence_model():
    """Lazy-load sentence-transformers model on first use.

    Uses all-MiniLM-L6-v2 — a lightweight 80MB model that runs
    efficiently on CPU. Falls back to fuzzy matching if unavailable.
    """
    global _sentence_model
    if _sentence_model is None:
        try:
            from sentence_transformers import SentenceTransformer

            _sentence_model = SentenceTransformer("all-MiniLM-L6-v2")
            logger.info("Loaded sentence-transformers model: all-MiniLM-L6-v2")
        except ImportError:
            logger.warning(
                "sentence-transformers not available — falling back to fuzzy matching only"
            )
            _sentence_model = False  # Mark as attempted but unavailable
    return _sentence_model if _sentence_model is not False else None


def _semantic_similarity(text_a: str, text_b: str) -> float:
    """Compute semantic similarity between two strings using sentence embeddings."""
    model = _get_sentence_model()
    if model is None:
        return 0.0

    embeddings = model.encode([text_a, text_b], convert_to_tensor=False)
    # Cosine similarity
    import numpy as np

    vec_a, vec_b = embeddings[0], embeddings[1]
    dot_product = np.dot(vec_a, vec_b)
    norm_a = np.linalg.norm(vec_a)
    norm_b = np.linalg.norm(vec_b)

    if norm_a == 0 or norm_b == 0:
        return 0.0

    return float(dot_product / (norm_a * norm_b))


def _fuzzy_similarity(text_a: str, text_b: str) -> float:
    """Compute fuzzy string similarity using token-based matching.

    Returns 0.0 to 1.0. Uses token_sort_ratio to handle reordered words
    (e.g., "Work Experience" matches "Experience at Work").
    """
    score = fuzz.token_sort_ratio(text_a.lower(), text_b.lower())
    return score / 100.0


class SemanticSectionMatcher:
    """Matches source sections to PDF template sections using semantic understanding.

    Matching strategy (in priority order):
    1. Exact name match (case-insensitive) → confidence 1.0
    2. Semantic similarity via sentence-transformers → confidence = cosine score
    3. Fuzzy string matching via rapidfuzz → confidence = token_sort_ratio / 100

    The highest-confidence match wins. Each source section is matched to at most
    one template section (greedy, best-first assignment).
    """

    def __init__(
        self,
        semantic_threshold: float = 0.65,
        fuzzy_threshold: int = 70,
        use_semantic: bool = True,
    ) -> None:
        self._semantic_threshold = semantic_threshold
        self._fuzzy_threshold = fuzzy_threshold
        self._use_semantic = use_semantic

    def match(
        self,
        source: SourceDocument,
        template: PdfTemplate,
    ) -> list[SectionMapping]:
        logger.info(
            "Matching %d source sections against %d template sections",
            source.section_count,
            template.section_count,
        )

        # Compute all pairwise scores
        scored_pairs: list[tuple[float, int, int]] = []

        for src_idx, src_section in enumerate(source.sections):
            for tpl_idx, tpl_section in enumerate(template.sections):
                confidence = self._compute_match_confidence(
                    src_section.name, tpl_section.name
                )
                if confidence >= self._semantic_threshold:
                    scored_pairs.append((confidence, src_idx, tpl_idx))

        # Greedy best-first assignment: highest confidence first
        scored_pairs.sort(key=lambda x: x[0], reverse=True)
        assigned_sources: set[int] = set()
        assigned_templates: set[int] = set()
        mappings: list[SectionMapping] = []

        for confidence, src_idx, tpl_idx in scored_pairs:
            if src_idx in assigned_sources or tpl_idx in assigned_templates:
                continue

            mapping = SectionMapping(
                source_section=source.sections[src_idx],
                template_section=template.sections[tpl_idx],
                confidence=confidence,
                injected_content=source.sections[src_idx].content,
            )
            mappings.append(mapping)
            assigned_sources.add(src_idx)
            assigned_templates.add(tpl_idx)

        logger.info(
            "Matched %d sections (%.0f%% of source)",
            len(mappings),
            (len(mappings) / max(1, source.section_count)) * 100,
        )

        return mappings

    def _compute_match_confidence(self, source_name: str, template_name: str) -> float:
        """Compute the best matching score between two section names."""
        src_normalized = source_name.strip().lower()
        tpl_normalized = template_name.strip().lower()

        # Exact match
        if src_normalized == tpl_normalized:
            return 1.0

        # Substring containment
        if src_normalized in tpl_normalized or tpl_normalized in src_normalized:
            return 0.9

        scores: list[float] = []

        # Fuzzy string matching
        fuzzy_score = _fuzzy_similarity(source_name, template_name)
        scores.append(fuzzy_score)

        # Semantic matching (if enabled and available)
        if self._use_semantic:
            semantic_score = _semantic_similarity(source_name, template_name)
            if semantic_score > 0:
                scores.append(semantic_score)

        return max(scores) if scores else 0.0
