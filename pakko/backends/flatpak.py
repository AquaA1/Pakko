from pakko.backends._subprocess import OutputCallback, run_command, stream_command
from pakko.backends.base import Backend
from pakko.models import AppStatus, InstalledApp, Origin, Package, Source

_NON_APP_ID_PREFIXES = (
    "org.freedesktop.Platform",
    "org.freedesktop.Sdk",
    "org.gnome.Platform",
    "org.gnome.Sdk",
    "org.kde.Platform",
    "org.kde.Sdk",
    "org.gtk.Gtk3theme",
    "org.kde.KStyle",
    "org.kde.WaylandDecoration",
)


def _is_application_id(app_id: str) -> bool:
    """Return True if app_id looks like a Flatpak application ID rather than a runtime."""
    if not app_id or "." not in app_id:
        return False
    return not any(
        app_id == prefix or app_id.startswith(prefix + ".")
        for prefix in _NON_APP_ID_PREFIXES
    )


def _resolve_app_id(source_id: str, name: str) -> str:
    """Return a validated Flatpak application ID or raise ValueError."""
    app_id = source_id.strip() or name.strip()
    if not app_id:
        raise ValueError("Flatpak application ID must not be empty")
    if app_id.startswith("-"):
        raise ValueError(f"Invalid Flatpak application ID: {app_id!r}")
    return app_id


def parse_search_output(output: str) -> list[Package]:
    """Parse tab-separated `flatpak search` output into Package objects."""
    packages: list[Package] = []
    for raw_line in output.splitlines():
        line = raw_line.rstrip("\r\n")
        if not line.strip():
            continue

        parts = line.split("\t")
        if len(parts) < 3:
            continue

        name = parts[0].strip()
        description = parts[1].strip()
        app_id = parts[2].strip()
        version = parts[3].strip() if len(parts) > 3 else ""

        if not name or not _is_application_id(app_id):
            continue

        packages.append(
            Package(
                name=name,
                version=version,
                summary=description,
                source=Source.FLATPAK,
                source_id=app_id,
                description=description,
            )
        )
    return packages


def parse_installed_output(output: str) -> list[InstalledApp]:
    """Parse tab-separated `flatpak list --app` output into InstalledApp objects."""
    apps: list[InstalledApp] = []
    for raw_line in output.splitlines():
        line = raw_line.rstrip("\r\n")
        if not line.strip():
            continue

        parts = line.split("\t")
        if len(parts) < 2:
            continue

        name = parts[0].strip()
        app_id = parts[1].strip()
        version = parts[2].strip() if len(parts) > 2 else ""

        if not name or not _is_application_id(app_id):
            continue

        apps.append(
            InstalledApp(
                name=name,
                source=Source.FLATPAK,
                source_id=app_id,
                version=version,
                origin=Origin.IMPORTED,
                status=AppStatus.OK,
            )
        )
    return apps


class FlatpakBackend(Backend):
    """Flatpak package backend using the `flatpak` CLI."""

    def __init__(
        self,
        *,
        binary: str = "flatpak",
        query_timeout: float = 30.0,
        install_timeout: float = 600.0,
    ) -> None:
        self.binary = binary
        self.query_timeout = query_timeout
        self.install_timeout = install_timeout

    @property
    def source(self) -> Source:
        return Source.FLATPAK

    def search(self, query: str) -> list[Package]:
        cleaned = query.strip()
        if not cleaned:
            return []

        result = run_command(
            [
                self.binary,
                "search",
                "--columns=name,description,application,version,branch,remotes",
                cleaned,
            ],
            timeout=self.query_timeout,
        )
        return parse_search_output(result.stdout)

    def list_installed(self) -> list[InstalledApp]:
        result = run_command(
            [
                self.binary,
                "list",
                "--app",
                "--columns=name,application,version,branch,origin,installation",
            ],
            timeout=self.query_timeout,
        )
        return parse_installed_output(result.stdout)

    def install(
        self,
        package: Package,
        *,
        on_output: OutputCallback | None = None,
    ) -> InstalledApp:
        app_id = _resolve_app_id(package.source_id, package.name)
        stream_command(
            [self.binary, "install", "-y", "--noninteractive", app_id],
            timeout=self.install_timeout,
            on_output=on_output,
        )
        return InstalledApp(
            name=package.name,
            source=Source.FLATPAK,
            source_id=app_id,
            version=package.version,
            origin=Origin.PAKKO,
            status=AppStatus.OK,
        )

    def remove(
        self,
        app: InstalledApp,
        *,
        on_output: OutputCallback | None = None,
    ) -> None:
        app_id = _resolve_app_id(app.source_id, app.name)
        stream_command(
            [self.binary, "uninstall", "-y", "--noninteractive", app_id],
            timeout=self.install_timeout,
            on_output=on_output,
        )
