from dataclasses import dataclass
from enum import Enum


class Source(str, Enum):
    """Supported software sources for Pakko v1."""

    DNF = "dnf"
    FLATPAK = "flatpak"
    TARBALL = "tarball"


class Origin(str, Enum):
    """How an application record entered Pakko's tracking database."""

    PAKKO = "pakko"
    IMPORTED = "imported"


class AppStatus(str, Enum):
    """Health status of a tracked application."""

    OK = "ok"
    MISSING = "missing"


@dataclass(frozen=True, slots=True)
class Package:
    """An available package from a cacheable or searchable source."""

    name: str
    version: str
    summary: str
    source: Source
    source_id: str = ""
    description: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("Package name must be a non-empty string")
        if not isinstance(self.source, Source):
            object.__setattr__(self, "source", Source(self.source))


@dataclass(slots=True)
class InstalledApp:
    """A tracked application stored in Pakko's SQLite database."""

    name: str
    source: Source
    source_id: str
    version: str = ""
    install_path: str = ""
    desktop_file: str = ""
    icon_path: str = ""
    origin: Origin = Origin.PAKKO
    installed_at: str = ""
    status: AppStatus = AppStatus.OK
    id: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError("InstalledApp name must be a non-empty string")
        if not isinstance(self.source_id, str) or not self.source_id.strip():
            raise ValueError("InstalledApp source_id must be a non-empty string")
        if not isinstance(self.source, Source):
            self.source = Source(self.source)
        if not isinstance(self.origin, Origin):
            self.origin = Origin(self.origin)
        if not isinstance(self.status, AppStatus):
            self.status = AppStatus(self.status)
