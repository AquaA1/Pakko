from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
import math
from pathlib import Path

from rapidfuzz import fuzz, process

from pakko.cache import load_cache
from pakko.config import DEFAULT_SOURCE_PRIORITY
from pakko.models import Package, Source

_NON_APP_SUFFIXES = (
    "-devel",
    "-libs",
    "-debuginfo",
    "-doc",
)

_SEPARATOR_TRANS = str.maketrans("-_./:,", "      ")

_TIER_EXACT = 4
_TIER_PREFIX = 3
_TIER_SUBSTRING = 2
_TIER_FUZZY_NAME = 1
_TIER_SUMMARY = 0


@dataclass(frozen=True, slots=True)
class SearchResult:
    """A ranked search match from the local package cache."""

    package: Package
    score: float
    matched_on: str = "name"


def _normalize_package_text(text: str) -> str:
    """Normalize package text for matching while preserving symbols like '+'."""
    return " ".join(text.casefold().translate(_SEPARATOR_TRANS).split())


def _validate_search_params(
    *,
    query: str,
    sources: Collection[Source] | None,
    source_priority: Sequence[Source],
    limit: int,
    min_score: float,
    few_results_threshold: int,
) -> tuple[frozenset[Source] | None, tuple[Source, ...]]:
    if not isinstance(query, str):
        raise ValueError("query must be a string")
    if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
        raise ValueError("limit must be a positive integer")
    if (
        isinstance(min_score, bool)
        or not isinstance(min_score, (int, float))
        or not math.isfinite(float(min_score))
        or not (0.0 <= float(min_score) <= 100.0)
    ):
        raise ValueError("min_score must be between 0.0 and 100.0")
    if (
        isinstance(few_results_threshold, bool)
        or not isinstance(few_results_threshold, int)
        or few_results_threshold < 0
    ):
        raise ValueError("few_results_threshold must be a non-negative integer")

    allowed_sources: frozenset[Source] | None = None
    if sources is not None:
        if isinstance(sources, (str, bytes)) or not isinstance(sources, Iterable):
            raise ValueError("sources must be an iterable of Source values")
        parsed_sources: list[Source] = []
        for item in sources:
            if isinstance(item, Source):
                parsed_sources.append(item)
            elif isinstance(item, str):
                parsed_sources.append(Source(item))
            else:
                raise ValueError(f"Invalid source value: {item!r}")
        allowed_sources = frozenset(parsed_sources)

    if isinstance(source_priority, (str, bytes)) or not isinstance(
        source_priority, (list, tuple)
    ):
        raise ValueError("source_priority must be a list or tuple of Source values")
    if not source_priority:
        raise ValueError("source_priority must not be empty")

    normalized_list: list[Source] = []
    seen_priority: set[Source] = set()
    for item in source_priority:
        if isinstance(item, Source):
            src = item
        elif isinstance(item, str):
            src = Source(item)
        else:
            raise ValueError(f"Invalid source_priority value: {item!r}")
        if src in seen_priority:
            raise ValueError(f"Duplicate source in source_priority: {src.value!r}")
        seen_priority.add(src)
        normalized_list.append(src)

    return allowed_sources, tuple(normalized_list)


def _is_application_name(name: str) -> bool:
    return bool(name) and not name.endswith(_NON_APP_SUFFIXES)


def _dedupe_candidates(
    packages: Sequence[Package],
    allowed_sources: frozenset[Source] | None,
) -> list[tuple[Package, str]]:
    """Filter non-app suffixes/sources and dedupe deterministically by (source, normalized_name)."""
    selected: dict[tuple[Source, str], tuple[Package, str]] = {}
    for pkg in packages:
        if not _is_application_name(pkg.name):
            continue
        if allowed_sources is not None and pkg.source not in allowed_sources:
            continue

        norm_name = _normalize_package_text(pkg.name)
        key = (pkg.source, norm_name)
        existing = selected.get(key)
        if existing is None:
            selected[key] = (pkg, norm_name)
            continue

        existing_pkg = existing[0]
        if not existing_pkg.summary and pkg.summary:
            selected[key] = (pkg, norm_name)
        elif (
            bool(existing_pkg.summary) == bool(pkg.summary)
            and not existing_pkg.version
            and pkg.version
        ):
            selected[key] = (pkg, norm_name)

    return list(selected.values())


def _strong_name_match_tier(
    name_cf: str,
    norm_name: str,
    query_cf: str,
    norm_query: str,
) -> int | None:
    if name_cf == query_cf or norm_name == norm_query:
        return _TIER_EXACT
    if name_cf.startswith(query_cf) or norm_name.startswith(norm_query):
        return _TIER_PREFIX
    if query_cf in name_cf or norm_query in norm_name:
        return _TIER_SUBSTRING
    return None


def search_packages_detailed(
    query: str,
    packages: Sequence[Package],
    *,
    sources: Collection[Source] | None = None,
    source_priority: Sequence[Source] = DEFAULT_SOURCE_PRIORITY,
    limit: int = 50,
    min_score: float = 60.0,
    few_results_threshold: int = 5,
) -> list[SearchResult]:
    """Search an in-memory package sequence using RapidFuzz and return SearchResults.

    This is the primary in-memory search path for interactive callers such as a TUI.
    """
    allowed_sources, normalized_priority = _validate_search_params(
        query=query,
        sources=sources,
        source_priority=source_priority,
        limit=limit,
        min_score=min_score,
        few_results_threshold=few_results_threshold,
    )

    cleaned = query.strip()
    if not cleaned:
        return []
    if allowed_sources is not None and not allowed_sources:
        return []

    norm_query = _normalize_package_text(cleaned)
    if not norm_query:
        return []

    candidates = _dedupe_candidates(packages, allowed_sources)
    if not candidates:
        return []

    query_cf = cleaned.casefold()
    priority_rank = {src: idx for idx, src in enumerate(normalized_priority)}
    fallback_rank = len(normalized_priority)

    matched_indices: set[int] = set()
    ranked_items: list[tuple[tuple[int, float, int, str, str, str], SearchResult]] = []
    fuzzy_choices: dict[int, str] = {}
    strong_match_count = 0

    # Pass 1a: Evaluate exact, prefix, and substring tiers independently of WRatio cutoffs.
    for idx, (pkg, norm_name) in enumerate(candidates):
        name_cf = pkg.name.casefold()
        tier = _strong_name_match_tier(name_cf, norm_name, query_cf, norm_query)
        if tier is not None:
            matched_indices.add(idx)
            strong_match_count += 1
            effective_score = (
                100.0
                if tier == _TIER_EXACT
                else float(fuzz.WRatio(norm_query, norm_name))
            )
            sort_key = (
                -tier,
                -round(effective_score, 6),
                priority_rank.get(pkg.source, fallback_rank),
                name_cf,
                pkg.name,
                pkg.source.value,
            )
            ranked_items.append(
                (
                    sort_key,
                    SearchResult(package=pkg, score=effective_score, matched_on="name"),
                )
            )
        elif norm_name:
            fuzzy_choices[idx] = norm_name

    # Pass 1b: Fuzzy name match remaining candidates unless strong matches already fill limit.
    if fuzzy_choices and strong_match_count < limit:
        raw_fuzzy_matches = process.extract(
            norm_query,
            fuzzy_choices,
            scorer=fuzz.WRatio,
            processor=None,
            score_cutoff=float(min_score),
            limit=None,
        )
        for norm_name, score, idx in raw_fuzzy_matches:
            # Guard against 1-character normalized names (e.g. 'c') scoring 90.0 via partial_ratio.
            if min(len(norm_name), len(norm_query)) == 1 and len(norm_name) != len(norm_query):
                score = float(fuzz.ratio(norm_query, norm_name))
                if score < float(min_score):
                    continue
            pkg = candidates[idx][0]
            matched_indices.add(idx)
            sort_key = (
                -_TIER_FUZZY_NAME,
                -round(float(score), 6),
                priority_rank.get(pkg.source, fallback_rank),
                pkg.name.casefold(),
                pkg.name,
                pkg.source.value,
            )
            ranked_items.append(
                (
                    sort_key,
                    SearchResult(package=pkg, score=float(score), matched_on="name"),
                )
            )

    # Pass 2: Fall back to summaries only when strong name matches are below threshold.
    if strong_match_count < few_results_threshold and strong_match_count < limit:
        summary_choices: dict[int, str] = {}
        for idx, (pkg, _) in enumerate(candidates):
            if idx not in matched_indices and pkg.summary.strip():
                norm_summary = _normalize_package_text(pkg.summary)
                if norm_summary:
                    summary_choices[idx] = norm_summary

        if summary_choices:
            summary_cutoff = max(float(min_score), 70.0)
            raw_summary_matches = process.extract(
                norm_query,
                summary_choices,
                scorer=fuzz.partial_ratio,
                processor=None,
                score_cutoff=summary_cutoff,
                limit=None,
            )
            for _, score, idx in raw_summary_matches:
                pkg = candidates[idx][0]
                sort_key = (
                    -_TIER_SUMMARY,
                    -round(float(score), 6),
                    priority_rank.get(pkg.source, fallback_rank),
                    pkg.name.casefold(),
                    pkg.name,
                    pkg.source.value,
                )
                ranked_items.append(
                    (
                        sort_key,
                        SearchResult(
                            package=pkg, score=float(score), matched_on="summary"
                        ),
                    )
                )

    ranked_items.sort(key=lambda item: item[0])
    return [result for _, result in ranked_items[:limit]]


def search_packages(
    query: str,
    packages: Sequence[Package],
    *,
    sources: Collection[Source] | None = None,
    source_priority: Sequence[Source] = DEFAULT_SOURCE_PRIORITY,
    limit: int = 50,
    min_score: float = 60.0,
    few_results_threshold: int = 5,
) -> list[Package]:
    """Search an in-memory package sequence and return ranked Package objects.

    Callers such as a live-search TUI should load the catalogue once and call
    search_packages() repeatedly in memory.
    """
    detailed = search_packages_detailed(
        query,
        packages,
        sources=sources,
        source_priority=source_priority,
        limit=limit,
        min_score=min_score,
        few_results_threshold=few_results_threshold,
    )
    return [item.package for item in detailed]


def search_cache(
    query: str,
    *,
    cache_path: Path | None = None,
    sources: Collection[Source] | None = None,
    source_priority: Sequence[Source] = DEFAULT_SOURCE_PRIORITY,
    limit: int = 50,
    min_score: float = 60.0,
    few_results_threshold: int = 5,
) -> list[Package]:
    """Convenience API to load the local JSON cache and search it without refreshing.

    Because this reads and parses the cache file on every call, interactive
    callers should load the catalogue once and use search_packages() instead.
    """
    _validate_search_params(
        query=query,
        sources=sources,
        source_priority=source_priority,
        limit=limit,
        min_score=min_score,
        few_results_threshold=few_results_threshold,
    )
    if not query.strip():
        return []

    cache = load_cache(cache_path=cache_path)
    if cache is None or not cache.packages:
        return []

    return search_packages(
        query,
        cache.packages,
        sources=sources,
        source_priority=source_priority,
        limit=limit,
        min_score=min_score,
        few_results_threshold=few_results_threshold,
    )
