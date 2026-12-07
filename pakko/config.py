from dataclasses import dataclass
import json
from pathlib import Path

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
        normalized = tuple(
            s if isinstance(s, Source) else Source(s) for s in self.source_priority
        )
        object.__setattr__(self, "source_priority", normalized)
        if self.cache_ttl_hours < 0:
            raise ValueError("cache_ttl_hours must be non-negative")


def load_config(config_path: Path | None = None) -> Config:
    """Load configuration from JSON, falling back to defaults when missing."""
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
        source_priority=tuple(source_priority),
        cache_ttl_hours=int(cache_ttl_hours),
        theme=str(theme),
    )


def save_config(config: Config, config_path: Path | None = None) -> Path:
    """Persist configuration to JSON and return the written path."""
    path = config_path if config_path is not None else get_paths().config_file
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "source_priority": [source.value for source in config.source_priority],
        "cache_ttl_hours": config.cache_ttl_hours,
        "theme": config.theme,
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path
