from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import tempfile

from pakko.backends.base import Backend
from pakko.config import DEFAULT_CACHE_TTL_HOURS, DEFAULT_SOURCE_PRIORITY
from pakko.models import Package, Source
from pakko.paths import get_paths

ProgressCallback = Callable[[str], None]

_NON_APP_SUFFIXES = (
    "-devel",
    "-libs",
    "-debuginfo",
    "-doc",
)


@dataclass(frozen=True, slots=True)
class PackageCache:
    """In-memory representation of Pakko's local package catalogue cache."""

    updated_at: datetime
    packages: tuple[Package, ...]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _require_aware_datetime(dt: datetime, *, label: str) -> datetime:
    """Ensure dt is timezone-aware and normalize it to UTC."""
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"{label} must be timezone-aware")
    return dt.astimezone(timezone.utc)


def _validate_ttl_hours(ttl_hours: int) -> int:
    if isinstance(ttl_hours, bool) or not isinstance(ttl_hours, int):
        raise ValueError("ttl_hours must be an integer")
    if ttl_hours < 0:
        raise ValueError("ttl_hours must be non-negative")
    return ttl_hours


def _is_application_name(name: str) -> bool:
    return bool(name) and not name.endswith(_NON_APP_SUFFIXES)


def _dedupe_and_filter_packages(
    packages: Sequence[Package],
) -> tuple[Package, ...]:
    """Filter non-app suffixes and keep one deterministic entry per (source, name)."""
    selected: dict[tuple[Source, str], Package] = {}
    for pkg in packages:
        if not _is_application_name(pkg.name):
            continue

        normalized = Package(
            name=pkg.name,
            version=pkg.version,
            summary=pkg.summary,
            source=pkg.source,
        )
        key = (normalized.source, normalized.name.casefold())
        existing = selected.get(key)
        if existing is None:
            selected[key] = normalized
            continue

        if not existing.summary and normalized.summary:
            selected[key] = normalized
        elif (
            bool(existing.summary) == bool(normalized.summary)
            and not existing.version
            and normalized.version
        ):
            selected[key] = normalized

    ordered = sorted(
        selected.values(),
        key=lambda p: (p.name.casefold(), p.source.value, p.name),
    )
    return tuple(ordered)


def is_stale(
    cache: PackageCache,
    *,
    ttl_hours: int = DEFAULT_CACHE_TTL_HOURS,
    now: datetime | None = None,
) -> bool:
    """Return True when the cache is older than ttl_hours."""
    ttl = _validate_ttl_hours(ttl_hours)
    updated = _require_aware_datetime(cache.updated_at, label="cache.updated_at")
    current = (
        _require_aware_datetime(now, label="now") if now is not None else _utc_now()
    )
    if ttl == 0:
        return True
    return (current - updated) >= timedelta(hours=ttl)


def load_cache(cache_path: Path | None = None) -> PackageCache | None:
    """Load the package cache from disk, returning None if missing or corrupted."""
    path = cache_path if cache_path is not None else get_paths().cache_file
    if not path.exists():
        return None

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return None

        updated_raw = raw["updated_at"]
        packages_raw = raw["packages"]
        if not isinstance(updated_raw, str) or not isinstance(packages_raw, list):
            return None

        updated_at = datetime.fromisoformat(updated_raw)
        if updated_at.tzinfo is None or updated_at.utcoffset() is None:
            return None
        updated_at = updated_at.astimezone(timezone.utc)

        packages: list[Package] = []
        for item in packages_raw:
            if not isinstance(item, dict):
                return None
            name = item["name"]
            version = item["version"]
            summary = item["summary"]
            source_raw = item["source"]
            if (
                not isinstance(name, str)
                or not name.strip()
                or not isinstance(version, str)
                or not isinstance(summary, str)
                or not isinstance(source_raw, str)
            ):
                return None
            packages.append(
                Package(
                    name=name,
                    version=version,
                    summary=summary,
                    source=Source(source_raw),
                )
            )
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
        return None

    return PackageCache(updated_at=updated_at, packages=tuple(packages))


def save_cache(
    packages: Sequence[Package],
    cache_path: Path | None = None,
    *,
    source_priority: tuple[Source, ...] = DEFAULT_SOURCE_PRIORITY,
    updated_at: datetime | None = None,
) -> PackageCache:
    """Atomically write the filtered, deduplicated package catalogue to disk."""
    del source_priority  # Reserved for caller compatibility; ranking happens in search.py.
    path = cache_path if cache_path is not None else get_paths().cache_file
    path.parent.mkdir(parents=True, exist_ok=True)

    timestamp = (
        _require_aware_datetime(updated_at, label="updated_at")
        if updated_at is not None
        else _utc_now()
    )

    deduped = _dedupe_and_filter_packages(packages)
    payload = {
        "updated_at": timestamp.isoformat(),
        "packages": [
            {
                "name": pkg.name,
                "version": pkg.version,
                "summary": pkg.summary,
                "source": pkg.source.value,
            }
            for pkg in deduped
        ],
    }
    serialized = json.dumps(payload, separators=(",", ":"))

    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp_file:
            tmp_path = Path(tmp_file.name)
            tmp_file.write(serialized)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_path, path)
    except BaseException:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
        raise

    return PackageCache(updated_at=timestamp, packages=deduped)


def build_cache(
    backends: Sequence[Backend],
    *,
    source_priority: tuple[Source, ...] = DEFAULT_SOURCE_PRIORITY,
    on_progress: ProgressCallback | None = None,
) -> tuple[Package, ...]:
    """Collect package indexes from all backends via refresh_index()."""
    del source_priority  # Reserved for caller compatibility; ranking happens in search.py.
    collected: list[Package] = []
    for backend in backends:
        if on_progress is not None:
            on_progress(f"Indexing {backend.source.value}...")
        items = backend.refresh_index()
        collected.extend(items)
        if on_progress is not None:
            on_progress(f"Indexed {len(items)} packages from {backend.source.value}")

    return _dedupe_and_filter_packages(collected)


def refresh_cache(
    backends: Sequence[Backend],
    *,
    cache_path: Path | None = None,
    source_priority: tuple[Source, ...] = DEFAULT_SOURCE_PRIORITY,
    on_progress: ProgressCallback | None = None,
    updated_at: datetime | None = None,
) -> PackageCache:
    """Rebuild the catalogue from all backends and atomically save it."""
    timestamp = (
        _require_aware_datetime(updated_at, label="updated_at")
        if updated_at is not None
        else None
    )
    packages = build_cache(
        backends,
        source_priority=source_priority,
        on_progress=on_progress,
    )
    return save_cache(
        packages,
        cache_path=cache_path,
        source_priority=source_priority,
        updated_at=timestamp,
    )


def load_or_refresh_cache(
    backends: Sequence[Backend],
    *,
    cache_path: Path | None = None,
    ttl_hours: int = DEFAULT_CACHE_TTL_HOURS,
    source_priority: tuple[Source, ...] = DEFAULT_SOURCE_PRIORITY,
    on_progress: ProgressCallback | None = None,
    now: datetime | None = None,
) -> PackageCache:
    """Return a fresh cached catalogue or refresh it when missing/corrupted/stale."""
    ttl = _validate_ttl_hours(ttl_hours)
    current = (
        _require_aware_datetime(now, label="now") if now is not None else None
    )
    existing = load_cache(cache_path=cache_path)
    if existing is not None and not is_stale(existing, ttl_hours=ttl, now=current):
        return existing

    return refresh_cache(
        backends,
        cache_path=cache_path,
        source_priority=source_priority,
        on_progress=on_progress,
        updated_at=current,
    )
