from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import pytest

from pakko.backends._subprocess import CommandError
from pakko.backends.base import Backend
from pakko.cache import (
    PackageCache,
    build_cache,
    is_stale,
    load_cache,
    load_or_refresh_cache,
    refresh_cache,
    save_cache,
)
from pakko.models import InstalledApp, Package, Source


class FakeBackend(Backend):
    def __init__(
        self,
        source: Source,
        packages: list[Package] | None = None,
        *,
        error: Exception | None = None,
    ) -> None:
        self._source = source
        self._packages = packages or []
        self._error = error
        self.refresh_calls = 0

    @property
    def source(self) -> Source:
        return self._source

    def search(self, query: str) -> list[Package]:
        raise AssertionError("cache must never call Backend.search()")

    def install(self, package: Package, *, on_output=None) -> InstalledApp:
        raise NotImplementedError

    def remove(self, app: InstalledApp, *, on_output=None) -> None:
        raise NotImplementedError

    def list_installed(self) -> list[InstalledApp]:
        return []

    def refresh_index(self) -> list[Package]:
        self.refresh_calls += 1
        if self._error is not None:
            raise self._error
        return list(self._packages)


def test_build_and_save_cache_preserves_cross_source_and_dedupes_within_source(
    tmp_path: Path,
) -> None:
    dnf_backend = FakeBackend(
        Source.DNF,
        [
            Package(name="htop", version="3.4.0", summary="", source=Source.DNF),
            Package(name="htop", version="3.4.1", summary="Process viewer", source=Source.DNF),
            Package(name="htop-devel", version="3.4.1", summary="Dev", source=Source.DNF),
            Package(name="htop-libs", version="3.4.1", summary="Libs", source=Source.DNF),
            Package(name="htop-debuginfo", version="3.4.1", summary="Dbg", source=Source.DNF),
            Package(name="htop-doc", version="3.4.1", summary="Doc", source=Source.DNF),
            Package(name="shared-app", version="1.0", summary="From DNF", source=Source.DNF),
        ],
    )
    flatpak_backend = FakeBackend(
        Source.FLATPAK,
        [
            Package(
                name="shared-app",
                version="2.0",
                summary="From Flatpak",
                source=Source.FLATPAK,
                source_id="org.example.SharedApp",
            ),
            Package(
                name="Blender",
                version="4.1",
                summary="3D suite",
                source=Source.FLATPAK,
                source_id="org.blender.Blender",
            ),
            Package(
                name="blender",
                version="4.2",
                summary="3D suite newer",
                source=Source.FLATPAK,
                source_id="org.blender.Blender",
            ),
        ],
    )

    progress: list[str] = []
    cache_file = tmp_path / "cache" / "packages.json"
    now = datetime(2026, 12, 17, 12, 0, tzinfo=timezone.utc)

    saved = refresh_cache(
        [flatpak_backend, dnf_backend],
        cache_path=cache_file,
        source_priority=(Source.DNF, Source.FLATPAK),
        on_progress=progress.append,
        updated_at=now,
    )

    assert [(p.name, p.source) for p in saved.packages] == [
        ("Blender", Source.FLATPAK),
        ("htop", Source.DNF),
        ("shared-app", Source.DNF),
        ("shared-app", Source.FLATPAK),
    ]
    # Same-source duplicate prefers non-empty summary deterministically.
    htop = next(p for p in saved.packages if p.name == "htop")
    assert htop.version == "3.4.1"
    assert htop.summary == "Process viewer"
    assert len(progress) == 4

    # Verify JSON contains only the 4 spec fields.
    raw = json.loads(cache_file.read_text(encoding="utf-8"))
    assert set(raw.keys()) == {"updated_at", "packages"}
    for item in raw["packages"]:
        assert set(item.keys()) == {"name", "version", "summary", "source"}

    loaded = load_cache(cache_file)
    assert loaded == saved


def test_load_cache_missing_and_corrupted(tmp_path: Path) -> None:
    missing = tmp_path / "missing.json"
    assert load_cache(missing) is None

    corrupted = tmp_path / "corrupt.json"
    corrupted.write_text("{not valid json", encoding="utf-8")
    assert load_cache(corrupted) is None

    bad_schema = tmp_path / "bad_schema.json"
    bad_schema.write_text('{"updated_at": "bad-date", "packages": []}', encoding="utf-8")
    assert load_cache(bad_schema) is None

    naive_ts = tmp_path / "naive_ts.json"
    naive_ts.write_text('{"updated_at": "2026-12-17T10:00:00", "packages": []}', encoding="utf-8")
    assert load_cache(naive_ts) is None

    now_iso = datetime.now(timezone.utc).isoformat()
    invalid_entries = [
        {"name": "x", "version": "1", "summary": "s", "source": "snap"},
        {"name": "   ", "version": "1", "summary": "s", "source": "dnf"},
        {"name": 123, "version": "1", "summary": "s", "source": "dnf"},
        {"name": "x", "version": 123, "summary": "s", "source": "dnf"},
        {"name": "x", "version": None, "summary": "s", "source": "dnf"},
        {"name": "x", "version": "1", "summary": 456, "source": "dnf"},
        {"name": "x", "version": "1", "summary": None, "source": "dnf"},
    ]
    for idx, bad_entry in enumerate(invalid_entries):
        bad_pkg = tmp_path / f"bad_pkg_{idx}.json"
        bad_pkg.write_text(
            json.dumps({"updated_at": now_iso, "packages": [bad_entry]}),
            encoding="utf-8",
        )
        assert load_cache(bad_pkg) is None


def test_freshness_ttl_validation_and_naive_datetimes(tmp_path: Path) -> None:
    cache_file = tmp_path / "packages.json"
    t0 = datetime(2026, 12, 17, 10, 0, tzinfo=timezone.utc)
    backend = FakeBackend(
        Source.DNF,
        [Package(name="vim", version="9.1", summary="Editor", source=Source.DNF)],
    )

    # Missing -> builds cache
    first = load_or_refresh_cache([backend], cache_path=cache_file, ttl_hours=24, now=t0)
    assert backend.refresh_calls == 1
    assert len(first.packages) == 1

    # Fresh (23h later) -> loads without calling backend
    fresh_now = t0 + timedelta(hours=23)
    assert not is_stale(first, ttl_hours=24, now=fresh_now)
    second = load_or_refresh_cache(
        [backend], cache_path=cache_file, ttl_hours=24, now=fresh_now
    )
    assert backend.refresh_calls == 1
    assert second == first

    # Stale (24h later) -> refreshes
    stale_now = t0 + timedelta(hours=24)
    assert is_stale(first, ttl_hours=24, now=stale_now)
    third = load_or_refresh_cache(
        [backend], cache_path=cache_file, ttl_hours=24, now=stale_now
    )
    assert backend.refresh_calls == 2
    assert third.updated_at == stale_now

    # ttl_hours = 0 is always stale
    assert is_stale(third, ttl_hours=0, now=stale_now)

    # Negative and bool ttl_hours are rejected explicitly
    for bad_ttl in (-1, True, False):
        with pytest.raises(ValueError, match="ttl_hours"):
            is_stale(third, ttl_hours=bad_ttl, now=stale_now)
        with pytest.raises(ValueError, match="ttl_hours"):
            load_or_refresh_cache([backend], cache_path=cache_file, ttl_hours=bad_ttl)

    # Naive datetimes are rejected explicitly
    naive = datetime(2026, 12, 17, 10, 0)
    with pytest.raises(ValueError, match="timezone-aware"):
        is_stale(third, now=naive)
    with pytest.raises(ValueError, match="timezone-aware"):
        is_stale(PackageCache(updated_at=naive, packages=()), now=stale_now)
    with pytest.raises(ValueError, match="timezone-aware"):
        save_cache([], cache_path=cache_file, updated_at=naive)
    with pytest.raises(ValueError, match="timezone-aware"):
        refresh_cache([backend], cache_path=cache_file, updated_at=naive)
    with pytest.raises(ValueError, match="timezone-aware"):
        load_or_refresh_cache([backend], cache_path=cache_file, now=naive)


def test_failed_refresh_does_not_overwrite_existing_cache(tmp_path: Path) -> None:
    cache_file = tmp_path / "packages.json"
    t0 = datetime(2026, 12, 17, 10, 0, tzinfo=timezone.utc)
    save_cache(
        [Package(name="htop", version="3.4", summary="Top", source=Source.DNF)],
        cache_path=cache_file,
        updated_at=t0,
    )

    good_backend = FakeBackend(
        Source.DNF,
        [Package(name="vim", version="9.1", summary="Editor", source=Source.DNF)],
    )
    failing_backend = FakeBackend(
        Source.FLATPAK,
        error=CommandError("flatpak failed", cmd=["flatpak"], returncode=1),
    )

    with pytest.raises(CommandError, match="flatpak failed"):
        refresh_cache([good_backend, failing_backend], cache_path=cache_file)

    preserved = load_cache(cache_file)
    assert preserved is not None
    assert [p.name for p in preserved.packages] == ["htop"]


def test_atomic_save_cache_cleans_up_temp_file_on_failure(
    monkeypatch, tmp_path: Path
) -> None:
    cache_file = tmp_path / "packages.json"
    t0 = datetime(2026, 12, 17, 10, 0, tzinfo=timezone.utc)
    save_cache(
        [Package(name="htop", version="3.4", summary="Top", source=Source.DNF)],
        cache_path=cache_file,
        updated_at=t0,
    )

    def failing_replace(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr("pakko.cache.os.replace", failing_replace)

    with pytest.raises(OSError, match="disk full"):
        save_cache(
            [Package(name="vim", version="9.1", summary="Editor", source=Source.DNF)],
            cache_path=cache_file,
        )

    assert [p.name for p in load_cache(cache_file).packages] == ["htop"]  # type: ignore[union-attr]
    assert [p.name for p in tmp_path.iterdir()] == ["packages.json"]


def test_empty_catalogue_roundtrip(tmp_path: Path) -> None:
    cache_file = tmp_path / "packages.json"
    backend = FakeBackend(Source.DNF, [])
    saved = refresh_cache([backend], cache_path=cache_file)
    assert saved.packages == ()
    loaded = load_cache(cache_file)
    assert loaded == saved
    assert isinstance(build_cache([]), tuple)
