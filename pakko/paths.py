from dataclasses import dataclass
from pathlib import Path

APP_DIR_NAME = "pakko"


@dataclass(frozen=True, slots=True)
class PakkoPaths:
    """Centralized filesystem paths for Pakko."""

    cache_dir: Path
    data_dir: Path
    config_dir: Path

    @property
    def db_path(self) -> Path:
        """SQLite tracking database path."""
        return self.data_dir / "pakko.db"

    @property
    def adopted_dir(self) -> Path:
        """Directory where adopted tarball applications are stored."""
        return self.data_dir / "adopted"

    @property
    def cache_file(self) -> Path:
        """Package index cache file path."""
        return self.cache_dir / "packages.json"

    @property
    def config_file(self) -> Path:
        """User settings file path."""
        return self.config_dir / "config.json"

    def ensure_dirs(self) -> None:
        """Create Pakko's cache, data, and config directories if missing."""
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.config_dir.mkdir(parents=True, exist_ok=True)


def get_paths(home: Path | None = None) -> PakkoPaths:
    """Return PakkoPaths rooted at the given home directory (or Path.home())."""
    base = home if home is not None else Path.home()
    return PakkoPaths(
        cache_dir=base / ".cache" / APP_DIR_NAME,
        data_dir=base / ".local" / "share" / APP_DIR_NAME,
        config_dir=base / ".config" / APP_DIR_NAME,
    )


DEFAULT_PATHS = get_paths()
DEFAULT_CACHE_DIR = DEFAULT_PATHS.cache_dir
DEFAULT_DATA_DIR = DEFAULT_PATHS.data_dir
DEFAULT_CONFIG_DIR = DEFAULT_PATHS.config_dir
DEFAULT_DB_PATH = DEFAULT_PATHS.db_path
DEFAULT_CONFIG_FILE = DEFAULT_PATHS.config_file
