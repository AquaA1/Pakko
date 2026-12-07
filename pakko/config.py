from dataclasses import dataclass
import json
import os
from pathlib import Path
import tempfile

from pakko.models import Source
from pakko.paths import get_paths

DEFAULT_SOURCE_PRIORITY: tuple[Source, ...] = (Source.DNF, Source.FLATPAK)
DEFAULT_CACHE_TTL_HOURS = 24
DEFAULT_THEME = "default"


@dataclass(frozen=True, slots=True)
class Config:
    """User configuration for Pakko."""

    source_priority: tuple[Source, ...] = DEFAULT_SOURCE_PRIORITY
    cache_ttl_hours: int = DEFAULT_CACHE_TTL_HOURS
    theme: str = DEFAULT_THEME

    def __post_init__(self) -> None:
        if not isinstance(self.source_priority, (list, tuple)):
            raise ValueError("source_priority must be a list or tuple of sources")
        if not self.source_priority:
            raise ValueError("source_priority must not be empty")
        normalized = tuple(
            s if isinstance(s, Source) else Source(s) for s in self.source_priority
        )
        object.__setattr__(self, "source_priority", normalized)

        if isinstance(self.cache_ttl_hours, bool) or not isinstance(
            self.cache_ttl_hours, int
        ):
            raise ValueError("cache_ttl_hours must be an integer")
        if self.cache_ttl_hours < 0:
            raise ValueError("cache_ttl_hours must be non-negative")

        if not isinstance(self.theme, str) or not self.theme.strip():
            raise ValueError("theme must be a non-empty string")


def load_config(config_path: Path | None = None) -> Config:
    """Load configuration from JSON, falling back to defaults when missing.

    Raises json.JSONDecodeError for malformed JSON and ValueError for invalid
    configuration structure or field values.
    """
    path = config_path if config_path is not None else get_paths().config_file
    if not path.exists():
        return Config()

    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Configuration file must contain a JSON object")

    source_priority = raw.get("source_priority", DEFAULT_SOURCE_PRIORITY)
    cache_ttl_hours = raw.get("cache_ttl_hours", DEFAULT_CACHE_TTL_HOURS)
    theme = raw.get("theme", DEFAULT_THEME)

    return Config(
        source_priority=source_priority,  # type: ignore[arg-type]
        cache_ttl_hours=cache_ttl_hours,  # type: ignore[arg-type]
        theme=theme,  # type: ignore[arg-type]
    )


def save_config(config: Config, config_path: Path | None = None) -> Path:
    """Atomically persist configuration to JSON and return the written path."""
    path = config_path if config_path is not None else get_paths().config_file
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "source_priority": [source.value for source in config.source_priority],
        "cache_ttl_hours": config.cache_ttl_hours,
        "theme": config.theme,
    }
    serialized = json.dumps(payload, indent=2) + "\n"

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

    return path
