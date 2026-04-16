"""Title similarity detection and duplicate filtering."""

import re
import logging
from typing import List, Tuple, Set, Optional
from difflib import SequenceMatcher
from dataclasses import dataclass


log = logging.getLogger(__name__)


@dataclass
class SimilarityResult:
    """Result of similarity analysis."""
    is_similar: bool
    similarity_score: float
    matched_title: Optional[str] = None
    reason: str = ""


class TitleSimilarityDetector:
    """Detect similar titles to avoid duplicate notifications."""

    def __init__(self, similarity_threshold: float = 0.8):
        """
        Initialize similarity detector.

        Args:
            similarity_threshold: Threshold for considering titles similar (0.0-1.0)
        """
        self.similarity_threshold = similarity_threshold
        self.seen_titles: List[str] = []
        self.title_cache: Set[str] = set()

    def normalize_title(self, title: str) -> str:
        """Normalize title for better comparison."""
        if not title:
            return ""

        # Convert to lowercase
        normalized = title.lower()

        # Remove common prefixes and suffixes
        prefixes = ['re:', 'fw:', '转发:', '回复:', '[转载]', '[分享]']
        for prefix in prefixes:
            if normalized.startswith(prefix.lower()):
                normalized = normalized[len(prefix):].strip()

        # Remove extra whitespace and special characters
        normalized = re.sub(r"\s+", " ", normalized)
        normalized = re.sub(r"[^\w\s\u4e00-\u9fff]", "", normalized)  # Keep alphanumeric and Chinese

        # Remove version-like tokens and timestamps (e.g., v1.2, 版本2, 第3期, 2024-05-01, 12:30)
        normalized = re.sub(r"\b(v\d+(?:\.\d+)*|版本\d+|第\d+期?)\b", "", normalized)
        normalized = re.sub(r"\b\d{4}[-/]\d{1,2}[-/]\d{1,2}\b", "", normalized)
        normalized = re.sub(r"\b\d{1,2}:\d{2}(:\d{2})?\b", "", normalized)

        return normalized.strip()

    def calculate_similarity(self, title1: str, title2: str) -> float:
        """Calculate similarity score between two titles."""
        if not title1 or not title2:
            return 0.0

        # Normalize titles
        norm1 = self.normalize_title(title1)
        norm2 = self.normalize_title(title2)

        if not norm1 or not norm2:
            return 0.0

        # Exact match after normalization
        if norm1 == norm2:
            return 1.0

        # Use SequenceMatcher for fuzzy matching
        matcher = SequenceMatcher(None, norm1, norm2)
        base_similarity = matcher.ratio()

        # Additional checks for better similarity detection

        # Check for substring containment
        shorter, longer = (norm1, norm2) if len(norm1) < len(norm2) else (norm2, norm1)
        if len(shorter) > 10 and shorter in longer:
            containment_bonus = 0.2
        else:
            containment_bonus = 0.0

        # Check for word overlap
        words1 = set(norm1.split())
        words2 = set(norm2.split())
        if words1 and words2:
            word_overlap = len(words1.intersection(words2)) / len(words1.union(words2))
            word_bonus = word_overlap * 0.3
        else:
            word_bonus = 0.0

        # Final similarity score
        final_score = min(1.0, base_similarity + containment_bonus + word_bonus)
        return final_score

    def find_similar_title(self, title: str) -> SimilarityResult:
        """Find if title is similar to any previously seen titles."""
        if not title or not title.strip():
            return SimilarityResult(
                is_similar=False,
                similarity_score=0.0,
                reason="empty_title"
            )

        # Quick exact match check using cache
        normalized_title = self.normalize_title(title)
        if normalized_title in self.title_cache:
            return SimilarityResult(
                is_similar=True,
                similarity_score=1.0,
                matched_title=title,
                reason="exact_match"
            )

        # Check for similarity with existing titles
        best_match = None
        best_score = 0.0

        for seen_title in self.seen_titles:
            similarity_score = self.calculate_similarity(title, seen_title)
            if similarity_score > best_score:
                best_score = similarity_score
                best_match = seen_title

        is_similar = best_score >= self.similarity_threshold

        if is_similar:
            reason = "fuzzy_match"
        else:
            reason = "not_similar"

        return SimilarityResult(
            is_similar=is_similar,
            similarity_score=best_score,
            matched_title=best_match,
            reason=reason
        )

    def add_title(self, title: str) -> None:
        """Add title to the seen titles list."""
        if not title or not title.strip():
            return

        # Add to both lists
        self.seen_titles.append(title)
        normalized = self.normalize_title(title)
        if normalized:
            self.title_cache.add(normalized)

        # Limit memory usage by keeping only recent titles
        max_titles = 1000
        if len(self.seen_titles) > max_titles:
            # Remove oldest titles
            removed_title = self.seen_titles.pop(0)
            removed_normalized = self.normalize_title(removed_title)
            self.title_cache.discard(removed_normalized)

    def filter_similar_titles(self, titles: List[str]) -> List[Tuple[str, bool, SimilarityResult]]:
        """
        Filter a list of titles, marking similar ones.

        Returns:
            List of tuples: (title, should_process, similarity_result)
        """
        results = []

        for title in titles:
            similarity_result = self.find_similar_title(title)
            should_process = not similarity_result.is_similar

            # Add title to seen list regardless of similarity
            # This ensures we catch future duplicates
            self.add_title(title)

            results.append((title, should_process, similarity_result))

            if similarity_result.is_similar:
                log.debug(f"Filtered similar title: '{title}' (similar to: '{similarity_result.matched_title}')")

        return results

    def get_stats(self) -> dict:
        """Get similarity detector statistics."""
        return {
            "total_seen_titles": len(self.seen_titles),
            "cached_normalized_titles": len(self.title_cache),
            "similarity_threshold": self.similarity_threshold
        }

    def clear_cache(self) -> None:
        """Clear the title cache."""
        self.seen_titles.clear()
        self.title_cache.clear()
        log.info("Title similarity cache cleared")


# Global similarity detector instance
_similarity_detector: Optional[TitleSimilarityDetector] = None


def get_similarity_detector(similarity_threshold: float = 0.8) -> TitleSimilarityDetector:
    """Get or create the global similarity detector."""
    global _similarity_detector
    if _similarity_detector is None:
        _similarity_detector = TitleSimilarityDetector(similarity_threshold)
        log.info(f"Initialized title similarity detector with threshold {similarity_threshold}")
    return _similarity_detector


def load_historical_titles_from_db() -> None:
    """Load historical titles from database to initialize similarity detector."""
    try:
        from .storage import _get_connection

        detector = get_similarity_detector()

        with _get_connection() as conn:
            # Load recent titles that were notified or filtered
            cursor = conn.execute(
                "SELECT title FROM posts WHERE status IN ('notified', 'filtered') "
                "ORDER BY created_at DESC LIMIT 500"
            )

            historical_titles = [row[0] for row in cursor.fetchall()]

            for title in historical_titles:
                detector.add_title(title)

            log.info(f"Loaded {len(historical_titles)} historical titles for similarity detection")

    except Exception as e:
        log.warning(f"Failed to load historical titles: {e}")


def check_title_similarity(title: str) -> SimilarityResult:
    """Check if a title is similar to previously seen titles."""
    detector = get_similarity_detector()
    return detector.find_similar_title(title)


def filter_duplicate_titles(titles: List[str]) -> List[str]:
    """Filter out duplicate/similar titles from a list."""
    detector = get_similarity_detector()
    filtered_results = detector.filter_similar_titles(titles)

    # Return only titles that should be processed
    filtered_titles = [title for title, should_process, _ in filtered_results if should_process]

    original_count = len(titles)
    filtered_count = len(filtered_titles)

    if filtered_count < original_count:
        log.info(
            f"Filtered {original_count - filtered_count} similar titles, keeping {filtered_count} unique titles"
        )

    return filtered_titles

