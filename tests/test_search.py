from datetime import datetime, timedelta, timezone
import math
from pathlib import Path
import time

import pytest

from pakko.cache import save_cache
from pakko.models import Package, Source
from pakko.search import (
    SearchResult,
    search_cache,
    search_packages,
    search_packages_detailed,
)


def _pkg(
    name: str,
    source: Source = Source.DNF,
    summary: str = "App",
    version: str = "1.0",
) -> Package:
    return Package(name=name, version=version, summary=summary, source=source)


def test_ranking_tiers_exact_prefix_substring_fuzzy_and_case_insensitive() -> None:
    packages = [
        _pkg("my-firefox-helper", summary="Helper"),
        _pkg("firefox-esr", summary="Extended support"),
        _pkg("firefx-clone", summary="Clone"),
        _pkg("Firefox", source=Source.FLATPAK, summary="Web browser"),
        _pkg("firefox", source=Source.DNF, summary="Web browser"),
    ]
    results = search_packages("FIREFOX", packages)
    assert [p.name for p in results[:4]] == [
        "firefox",
        "Firefox",
        "firefox-esr",
        "my-firefox-helper",
    ]


@pytest.mark.parametrize(
    ("query", "expected_name"),
    [
        ("firefx", "firefox"),
        ("crome", "google-chrome"),
        ("blnder", "Blender"),
        ("vlc", "vlc"),
    ],
)
def test_realistic_typos(query: str, expected_name: str) -> None:
    packages = [
        _pkg("firefox"),
        _pkg("google-chrome"),
        _pkg("Blender", source=Source.FLATPAK),
        _pkg("vlc"),
        _pkg("gimp"),
        _pkg("htop"),
    ]
    results = search_packages(query, packages)
    assert results
    assert results[0].name == expected_name


def test_punctuation_aware_matching_for_symbol_packages() -> None:
    packages = [
        _pkg("c++", summary="C++ compiler"),
        _pkg("g++", summary="GNU C++ compiler"),
        _pkg("google-chrome", summary="Web browser"),
        _pkg("gimp", summary="Image editor"),
        _pkg("git", summary="Version control"),
        _pkg("org.mozilla.firefox", source=Source.FLATPAK, summary="Web browser"),
    ]

    assert search_packages("c++", packages)[0].name == "c++"
    gpp_results = search_packages("g++", packages)
    assert gpp_results
    assert gpp_results[0].name == "g++"
    assert all(
        p.name not in {"google-chrome", "gimp", "git", "org.mozilla.firefox"}
        for p in gpp_results
    )

    crome_results = search_packages("crome", packages)
    assert crome_results
    assert crome_results[0].name == "google-chrome"
    assert all(p.name != "c++" for p in crome_results)


def test_separator_normalized_and_long_prefix_substring_matching() -> None:
    packages = [
        _pkg("obs-studio", source=Source.DNF, summary="Streaming"),
        _pkg("obs_studio", source=Source.FLATPAK, summary="Streaming"),
        _pkg("obs studio helper", source=Source.DNF, summary="Helper"),
        _pkg(
            "obs-studio-plugin-extra-long-name-with-many-words",
            summary="Long prefix",
        ),
        _pkg(
            "fedora-extra-long-prefix-obs-plugin-extension",
            summary="Long substring",
        ),
    ]

    # Separator-normalized exact matches ("obs studio" == "obs-studio" / "obs_studio").
    sep_results = search_packages_detailed("OBS Studio", packages)
    assert [r.package.name for r in sep_results[:3]] == [
        "obs-studio",
        "obs_studio",
        "obs studio helper",
    ]
    assert sep_results[0].score == 100.0
    assert sep_results[1].score == 100.0

    # Long prefix and substring matches must survive even high min_score cutoffs.
    long_results = search_packages("obs", packages, min_score=95.0)
    long_names = [p.name for p in long_results]
    assert "obs-studio-plugin-extra-long-name-with-many-words" in long_names
    assert "fedora-extra-long-prefix-obs-plugin-extension" in long_names
    assert long_names.index("obs-studio-plugin-extra-long-name-with-many-words") < long_names.index(
        "fedora-extra-long-prefix-obs-plugin-extension"
    )


def test_source_priority_orders_without_removing_alternatives() -> None:
    packages = [
        _pkg("OBS Studio", source=Source.FLATPAK, summary="Streaming"),
        _pkg("OBS Studio", source=Source.DNF, summary="Streaming"),
        _pkg("vlc", source=Source.TARBALL, summary="Media player"),
    ]

    dnf_first = search_packages(
        "OBS Studio",
        packages,
        source_priority=(Source.DNF, Source.FLATPAK),
    )
    assert [(p.name, p.source) for p in dnf_first] == [
        ("OBS Studio", Source.DNF),
        ("OBS Studio", Source.FLATPAK),
    ]

    flatpak_first = search_packages(
        "OBS Studio",
        packages,
        source_priority=(Source.FLATPAK, Source.DNF),
    )
    assert [(p.name, p.source) for p in flatpak_first] == [
        ("OBS Studio", Source.FLATPAK),
        ("OBS Studio", Source.DNF),
    ]

    # Source absent from priority tuple (TARBALL) does not crash.
    with_absent = search_packages(
        "vlc",
        packages,
        source_priority=(Source.DNF, Source.FLATPAK),
    )
    assert [p.source for p in with_absent] == [Source.TARBALL]


def test_source_filtering_and_junk_exclusion() -> None:
    packages = [
        _pkg("htop", source=Source.DNF),
        _pkg("htop-devel", source=Source.DNF),
        _pkg("htop-libs", source=Source.DNF),
        _pkg("htop-debuginfo", source=Source.DNF),
        _pkg("htop-doc", source=Source.DNF),
        _pkg("Htop", source=Source.FLATPAK),
    ]

    assert [p.source for p in search_packages("htop", packages, sources={Source.FLATPAK})] == [
        Source.FLATPAK
    ]
    assert [p.source for p in search_packages("htop", packages, sources={Source.DNF})] == [
        Source.DNF
    ]
    assert search_packages("htop", packages, sources=set()) == []


def test_summary_fallback_strong_vs_weak_and_no_duplicates() -> None:
    packages = [
        _pkg("browser", summary="Generic browser"),
        _pkg("Epiphany", summary="Lightweight web browser for GNOME"),
        _pkg("Falkon", summary="Fast KDE web browser"),
    ]

    detailed = search_packages_detailed(
        "browser",
        packages,
        few_results_threshold=5,
    )
    assert isinstance(detailed[0], SearchResult)
    assert detailed[0].package.name == "browser"
    assert detailed[0].matched_on == "name"
    summary_names = [r.package.name for r in detailed[1:]]
    assert "Epiphany" in summary_names
    assert "Falkon" in summary_names
    assert all(r.matched_on == "summary" for r in detailed[1:])
    assert len({r.package for r in detailed}) == len(detailed)

    # When strong name matches >= few_results_threshold, summary fallback is not used.
    enough_names = [
        _pkg("browser-1"),
        _pkg("browser-2"),
        _pkg("browser-3"),
        _pkg("Epiphany", summary="Web browser"),
    ]
    no_fallback = search_packages_detailed(
        "browser",
        enough_names,
        few_results_threshold=3,
    )
    assert all(r.matched_on == "name" for r in no_fallback)
    assert all(r.package.name != "Epiphany" for r in no_fallback)

    # Weak fuzzy name matches must NOT suppress summary fallback, and summary must not outrank name matches.
    weak_fuzzy_catalogue = [
        _pkg("browsr-1", summary="Unrelated"),
        _pkg("browsr-2", summary="Unrelated"),
        _pkg("browsr-3", summary="Unrelated"),
        _pkg("Epiphany", summary="Lightweight web browser"),
    ]
    with_weak_fuzzy = search_packages_detailed(
        "browser",
        weak_fuzzy_catalogue,
        few_results_threshold=3,
    )
    matched_map = {r.package.name: r for r in with_weak_fuzzy}
    assert "Epiphany" in matched_map
    assert matched_map["Epiphany"].matched_on == "summary"
    name_indices = [i for i, r in enumerate(with_weak_fuzzy) if r.matched_on == "name"]
    summary_indices = [i for i, r in enumerate(with_weak_fuzzy) if r.matched_on == "summary"]
    assert max(name_indices) < min(summary_indices)


def test_summary_fallback_does_not_truncate_before_source_priority() -> None:
    packages = [
        _pkg(f"dnf-app-{i:03d}", source=Source.DNF, summary="Modern web browser")
        for i in range(120)
    ]
    packages.extend(
        [
            _pkg(f"flatpak-app-{i:03d}", source=Source.FLATPAK, summary="Modern web browser")
            for i in range(5)
        ]
    )

    results = search_packages(
        "browser",
        packages,
        source_priority=(Source.FLATPAK, Source.DNF),
        limit=10,
        few_results_threshold=5,
    )
    assert len(results) == 10
    assert [p.source for p in results[:5]] == [Source.FLATPAK] * 5
    assert [p.name for p in results[:5]] == [f"flatpak-app-{i:03d}" for i in range(5)]


def test_direct_input_duplicate_handling_preserves_cross_source() -> None:
    packages = [
        _pkg("firefox", source=Source.DNF, summary="", version="1.0"),
        _pkg("Firefox", source=Source.DNF, summary="Web browser", version="1.1"),
        _pkg("firefox", source=Source.FLATPAK, summary="Flatpak browser", version="2.0"),
    ]
    results = search_packages("firefox", packages)
    assert len(results) == 2
    assert results[0] == Package(
        name="Firefox",
        version="1.1",
        summary="Web browser",
        source=Source.DNF,
    )
    assert results[1].source == Source.FLATPAK


def test_empty_queries_limits_and_input_validation() -> None:
    packages = [_pkg("a1"), _pkg("a2"), _pkg("a3")]
    assert search_packages("", packages) == []
    assert search_packages("   ", packages) == []
    assert search_packages("---", packages) == []
    assert search_packages("a", []) == []
    assert len(search_packages("a", packages, limit=2)) == 2

    with pytest.raises(ValueError, match="query"):
        search_packages(None, packages)  # type: ignore[arg-type]

    for bad_limit in (0, -1, True, 1.5):
        with pytest.raises(ValueError, match="limit"):
            search_packages("a", packages, limit=bad_limit)  # type: ignore[arg-type]

    for bad_score in (-0.1, 100.1, True, math.nan, math.inf, -math.inf):
        with pytest.raises(ValueError, match="min_score"):
            search_packages("a", packages, min_score=bad_score)

    for bad_thresh in (-1, True, 1.5):
        with pytest.raises(ValueError, match="few_results_threshold"):
            search_packages("a", packages, few_results_threshold=bad_thresh)  # type: ignore[arg-type]

    for bad_sources in ("dnf", 123, [123], ["snap"]):
        with pytest.raises(ValueError):
            search_packages("a", packages, sources=bad_sources)  # type: ignore[arg-type]

    for bad_priority in (
        "dnf",
        (),
        (Source.DNF, Source.DNF),
        [123],
        ["snap"],
    ):
        with pytest.raises(ValueError):
            search_packages("a", packages, source_priority=bad_priority)  # type: ignore[arg-type]


def test_search_cache_never_calls_subprocesses_or_refreshes_stale_cache(
    monkeypatch, tmp_path: Path
) -> None:
    def fail_subprocess(*args, **kwargs):
        raise AssertionError("search_cache must never invoke subprocesses")

    monkeypatch.setattr("subprocess.run", fail_subprocess)
    monkeypatch.setattr("subprocess.Popen", fail_subprocess)

    missing = tmp_path / "missing.json"
    assert search_cache("firefox", cache_path=missing) == []

    corrupt = tmp_path / "corrupt.json"
    corrupt.write_text("{corrupt", encoding="utf-8")
    assert search_cache("firefox", cache_path=corrupt) == []

    cache_file = tmp_path / "packages.json"
    stale_time = datetime.now(timezone.utc) - timedelta(days=7)
    save_cache(
        [
            _pkg("firefox", Source.DNF, "Web browser"),
            _pkg("Firefox", Source.FLATPAK, "Web browser"),
            _pkg("htop", Source.DNF, "Process viewer"),
        ],
        cache_path=cache_file,
        updated_at=stale_time,
    )

    hits = search_cache("firefx", cache_path=cache_file)
    assert [(p.name, p.source) for p in hits] == [
        ("firefox", Source.DNF),
        ("Firefox", Source.FLATPAK),
    ]
    assert search_cache("   ", cache_path=cache_file) == []


def test_warm_search_benchmark_60k_packages(monkeypatch) -> None:
    """Verify warm in-memory search over 60,000 packages stays under 300 ms."""
    def fail_subprocess(*args, **kwargs):
        raise AssertionError("search_packages must never invoke subprocesses")

    monkeypatch.setattr("subprocess.run", fail_subprocess)
    monkeypatch.setattr("subprocess.Popen", fail_subprocess)

    catalogue = [
        Package(
            name=f"pkg-{i:05d}",
            version="1.0",
            summary=f"Synthetic utility package number {i}",
            source=Source.DNF if i % 2 == 0 else Source.FLATPAK,
        )
        for i in range(59_996)
    ]
    catalogue.extend(
        [
            _pkg("firefox", Source.DNF, "Mozilla Firefox Web browser"),
            _pkg("Firefox", Source.FLATPAK, "Mozilla Firefox Web browser"),
            _pkg("google-chrome", Source.DNF, "Google Chrome browser"),
            _pkg("Blender", Source.FLATPAK, "3D creation suite"),
        ]
    )

    start = time.perf_counter()
    results = search_packages("crome", catalogue)
    elapsed_ms = (time.perf_counter() - start) * 1000.0
    print(f"\n[benchmark] 60,000 packages warm search ('crome'): {elapsed_ms:.2f} ms")

    assert results
    assert results[0].name == "google-chrome"
    assert elapsed_ms < 300.0


def test_warm_search_benchmark_60k_summary_fallback_and_common_query() -> None:
    """Verify 60k warm search stays under 300 ms for summary fallback and common queries."""
    catalogue = [
        Package(
            name=f"app-tool-{i:05d}",
            version="1.0",
            summary=f"Fast lightweight utility application for Linux desktop #{i}",
            source=Source.DNF if i % 2 == 0 else Source.FLATPAK,
        )
        for i in range(59_998)
    ]
    catalogue.extend(
        [
            _pkg("Epiphany", Source.DNF, "Lightweight web browser for GNOME"),
            _pkg("Falkon", Source.FLATPAK, "Fast KDE web browser"),
        ]
    )

    start_summary = time.perf_counter()
    summary_results = search_packages("browser", catalogue)
    summary_ms = (time.perf_counter() - start_summary) * 1000.0
    print(
        f"\n[benchmark] 60,000 packages summary fallback ('browser'): {summary_ms:.2f} ms"
    )
    assert [p.name for p in summary_results] == ["Epiphany", "Falkon"]
    assert summary_ms < 300.0

    start_common = time.perf_counter()
    common_results = search_packages("app", catalogue)
    common_ms = (time.perf_counter() - start_common) * 1000.0
    print(
        f"\n[benchmark] 60,000 packages common query ('app'): {common_ms:.2f} ms"
    )
    assert len(common_results) == 50
    assert common_ms < 300.0
