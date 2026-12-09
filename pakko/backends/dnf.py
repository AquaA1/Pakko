from pakko.backends._subprocess import OutputCallback, run_command, stream_command
from pakko.backends.base import Backend
from pakko.models import AppStatus, InstalledApp, Origin, Package, Source

_NON_APP_SUFFIXES = (
    "-devel",
    "-libs",
    "-debuginfo",
    "-doc",
)

_REPOQUERY_FORMAT = "%{name}\t%{evr}\t%{summary}\n"


def _is_application_package(name: str) -> bool:
    """Return True if a DNF package name is not a filtered non-app suffix."""
    if not name:
        return False
    return not name.endswith(_NON_APP_SUFFIXES)


def _resolve_package_name(source_id: str, name: str) -> str:
    """Return a validated DNF package name or raise ValueError."""
    pkg_name = source_id.strip() or name.strip()
    if not pkg_name:
        raise ValueError("DNF package name must not be empty")
    if pkg_name.startswith("-"):
        raise ValueError(f"Invalid DNF package name: {pkg_name!r}")
    return pkg_name


def parse_repoquery_packages(output: str) -> list[Package]:
    """Parse tab-separated `dnf repoquery` output into Package objects."""
    packages: list[Package] = []
    for raw_line in output.splitlines():
        line = raw_line.rstrip("\r\n")
        if not line.strip():
            continue

        parts = line.split("\t")
        if len(parts) < 2:
            continue

        name = parts[0].strip()
        version = parts[1].strip()
        summary = parts[2].strip() if len(parts) > 2 else ""

        if not _is_application_package(name):
            continue

        packages.append(
            Package(
                name=name,
                version=version,
                summary=summary,
                source=Source.DNF,
                source_id=name,
                description=summary,
            )
        )
    return packages


def parse_installed_output(output: str) -> list[InstalledApp]:
    """Parse tab-separated `dnf repoquery --userinstalled` output into InstalledApp objects."""
    apps: list[InstalledApp] = []
    for raw_line in output.splitlines():
        line = raw_line.rstrip("\r\n")
        if not line.strip():
            continue

        parts = line.split("\t")
        if len(parts) < 2:
            continue

        name = parts[0].strip()
        version = parts[1].strip()

        if not name:
            continue

        apps.append(
            InstalledApp(
                name=name,
                source=Source.DNF,
                source_id=name,
                version=version,
                origin=Origin.IMPORTED,
                status=AppStatus.OK,
            )
        )
    return apps


class DnfBackend(Backend):
    """DNF package backend using the `dnf` CLI (verified on dnf5)."""

    def __init__(
        self,
        *,
        binary: str = "dnf",
        query_timeout: float = 30.0,
        index_timeout: float = 120.0,
        install_timeout: float = 600.0,
    ) -> None:
        self.binary = binary
        self.query_timeout = query_timeout
        self.index_timeout = index_timeout
        self.install_timeout = install_timeout

    @property
    def source(self) -> Source:
        return Source.DNF

    def search(self, query: str) -> list[Package]:
        cleaned = query.strip()
        if not cleaned:
            return []
        if cleaned.startswith("-"):
            raise ValueError(f"Invalid DNF search query: {cleaned!r}")

        result = run_command(
            [
                self.binary,
                "repoquery",
                "--available",
                "-C",
                "-q",
                f"--queryformat={_REPOQUERY_FORMAT}",
                f"*{cleaned}*",
            ],
            timeout=self.query_timeout,
        )
        return parse_repoquery_packages(result.stdout)

    def list_installed(self) -> list[InstalledApp]:
        result = run_command(
            [
                self.binary,
                "repoquery",
                "--userinstalled",
                "-q",
                f"--queryformat={_REPOQUERY_FORMAT}",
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
        pkg_name = _resolve_package_name(package.source_id, package.name)
        stream_command(
            [self.binary, "install", "-y", pkg_name],
            timeout=self.install_timeout,
            on_output=on_output,
        )
        return InstalledApp(
            name=package.name,
            source=Source.DNF,
            source_id=pkg_name,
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
        pkg_name = _resolve_package_name(app.source_id, app.name)
        stream_command(
            [self.binary, "remove", "-y", "--no-autoremove", pkg_name],
            timeout=self.install_timeout,
            on_output=on_output,
        )

    def refresh_index(self) -> list[Package]:
        result = run_command(
            [
                self.binary,
                "repoquery",
                "--available",
                "-C",
                "-q",
                f"--queryformat={_REPOQUERY_FORMAT}",
            ],
            timeout=self.index_timeout,
        )
        return parse_repoquery_packages(result.stdout)
