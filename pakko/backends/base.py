from abc import ABC, abstractmethod
from collections.abc import Callable

from pakko.models import InstalledApp, Package, Source

OutputCallback = Callable[[str], None]


class Backend(ABC):
    """Abstract interface implemented by every Pakko package source."""

    @property
    @abstractmethod
    def source(self) -> Source:
        """Return the Source enum value handled by this backend."""

    @abstractmethod
    def search(self, query: str) -> list[Package]:
        """Search available packages matching the query."""

    @abstractmethod
    def install(
        self,
        package: Package,
        *,
        on_output: OutputCallback | None = None,
    ) -> InstalledApp:
        """Install a package and return its tracked InstalledApp record."""

    @abstractmethod
    def remove(
        self,
        app: InstalledApp,
        *,
        on_output: OutputCallback | None = None,
    ) -> None:
        """Remove an installed application."""

    @abstractmethod
    def list_installed(self) -> list[InstalledApp]:
        """List applications currently installed from this source."""

    def refresh_index(self) -> list[Package]:
        """Export all available packages for caching.

        Non-cacheable backends inherit this default empty implementation.
        """
        return []
