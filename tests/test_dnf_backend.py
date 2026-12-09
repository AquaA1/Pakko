import pytest

from pakko.backends._subprocess import (
    CommandError,
    CommandNotFoundError,
    CommandResult,
    CommandTimeoutError,
)
from pakko.backends.dnf import (
    DnfBackend,
    parse_installed_output,
    parse_repoquery_packages,
)
from pakko.models import AppStatus, InstalledApp, Origin, Package, Source

SAMPLE_SEARCH_OUTPUT = "\n".join(
    [
        "firefox\t150.0-1.fc44\tMozilla Firefox Web browser",
        "firefox-devel\t150.0-1.fc44\tFirefox development files",
        "firefox-libs\t150.0-1.fc44\tFirefox shared libraries",
        "firefox-debuginfo\t150.0-1.fc44\tDebug information for firefox",
        "firefox-doc\t150.0-1.fc44\tDocumentation for firefox",
        "htop\t3.4.1-3.fc44\tInteractive process viewer",
        "malformed-line-no-tabs",
        "\t1.0-1.fc44\tMissing package name",
    ]
)

SAMPLE_USERINSTALLED_OUTPUT = "\n".join(
    [
        "DankMaterialShell\t1.4.4-2.fc44\tDesktop shell for Wayland compositors",
        "NetworkManager\t1:1.56.1-2.fc44\tNetwork connection manager",
        "broken-line",
        "\t2.0\tMissing name",
    ]
)


def test_parse_repoquery_packages_filters_non_app_suffixes_and_malformed() -> None:
    packages = parse_repoquery_packages(SAMPLE_SEARCH_OUTPUT)
    assert [p.name for p in packages] == ["firefox", "htop"]
    assert packages[0] == Package(
        name="firefox",
        version="150.0-1.fc44",
        summary="Mozilla Firefox Web browser",
        source=Source.DNF,
        source_id="firefox",
        description="Mozilla Firefox Web browser",
    )


def test_parse_repoquery_packages_versions_unicode_and_minimal_columns() -> None:
    output = "\n".join(
        [
            "NetworkManager\t1:1.56.1-2.fc44\tNetwork — manager (v1)",
            "cafe-app\t\tCafé reader for Müller",
            "minimal-pkg\t2.0-1.fc44",
            "devhelp\t43.0-1.fc44\tAPI documentation browser",
        ]
    )
    packages = parse_repoquery_packages(output)
    assert [p.name for p in packages] == [
        "NetworkManager",
        "cafe-app",
        "minimal-pkg",
        "devhelp",
    ]
    assert packages[0].version == "1:1.56.1-2.fc44"
    assert packages[1].version == ""
    assert packages[1].summary == "Café reader for Müller"
    assert packages[2].summary == ""


def test_parse_installed_output() -> None:
    apps = parse_installed_output(SAMPLE_USERINSTALLED_OUTPUT)
    assert len(apps) == 2
    assert apps[0] == InstalledApp(
        name="DankMaterialShell",
        source=Source.DNF,
        source_id="DankMaterialShell",
        version="1.4.4-2.fc44",
        origin=Origin.IMPORTED,
        status=AppStatus.OK,
    )
    assert apps[1].version == "1:1.56.1-2.fc44"
    assert parse_installed_output("") == []


def test_dnf_search_empty_and_command_construction(monkeypatch) -> None:
    calls: list[list[str]] = []

    def fake_run(args, *, timeout=30.0):
        calls.append(list(args))
        return CommandResult(returncode=0, stdout=SAMPLE_SEARCH_OUTPUT)

    monkeypatch.setattr("pakko.backends.dnf.run_command", fake_run)
    backend = DnfBackend()

    assert backend.source is Source.DNF
    assert backend.search("   ") == []
    assert calls == []

    with pytest.raises(ValueError, match="Invalid DNF search query"):
        backend.search("--refresh")

    found = backend.search("firefox")
    assert [p.name for p in found] == ["firefox", "htop"]
    assert calls[0] == [
        "dnf",
        "repoquery",
        "--available",
        "-C",
        "-q",
        "--queryformat=%{name}\t%{evr}\t%{summary}\n",
        "*firefox*",
    ]

    monkeypatch.setattr(
        "pakko.backends.dnf.run_command",
        lambda *a, **kw: CommandResult(returncode=0, stdout=""),
    )
    assert backend.search("nothing") == []


def test_dnf_list_installed_and_refresh_index(monkeypatch) -> None:
    calls: list[tuple[list[str], float]] = []

    def fake_run(args, *, timeout=30.0):
        calls.append((list(args), timeout))
        if "--userinstalled" in args:
            return CommandResult(returncode=0, stdout=SAMPLE_USERINSTALLED_OUTPUT)
        return CommandResult(returncode=0, stdout=SAMPLE_SEARCH_OUTPUT)

    monkeypatch.setattr("pakko.backends.dnf.run_command", fake_run)
    backend = DnfBackend()

    installed = backend.list_installed()
    assert len(installed) == 2
    assert calls[0] == (
        [
            "dnf",
            "repoquery",
            "--userinstalled",
            "-q",
            "--queryformat=%{name}\t%{evr}\t%{summary}\n",
        ],
        30.0,
    )

    index = backend.refresh_index()
    assert [p.name for p in index] == ["firefox", "htop"]
    assert calls[1] == (
        [
            "dnf",
            "repoquery",
            "--available",
            "-C",
            "-q",
            "--queryformat=%{name}\t%{evr}\t%{summary}\n",
        ],
        120.0,
    )

    monkeypatch.setattr(
        "pakko.backends.dnf.run_command",
        lambda *a, **kw: CommandResult(returncode=0, stdout=""),
    )
    assert backend.refresh_index() == []


def test_dnf_install_and_remove_commands_and_streaming(monkeypatch) -> None:
    calls: list[list[str]] = []

    def fake_stream(args, *, timeout=600.0, on_output=None):
        calls.append(list(args))
        if on_output is not None:
            on_output("Installing...")
            on_output("Complete!")
        return CommandResult(returncode=0, stdout="Installing...\nComplete!\n")

    monkeypatch.setattr("pakko.backends.dnf.stream_command", fake_stream)
    backend = DnfBackend()

    pkg = Package(
        name="htop",
        version="3.4.1-3.fc44",
        summary="Interactive process viewer",
        source=Source.DNF,
        source_id="htop",
    )
    install_lines: list[str] = []
    installed_app = backend.install(pkg, on_output=install_lines.append)

    assert calls[0] == ["dnf", "install", "-y", "htop"]
    assert install_lines == ["Installing...", "Complete!"]
    assert installed_app == InstalledApp(
        name="htop",
        source=Source.DNF,
        source_id="htop",
        version="3.4.1-3.fc44",
        origin=Origin.PAKKO,
        status=AppStatus.OK,
    )

    remove_lines: list[str] = []
    backend.remove(installed_app, on_output=remove_lines.append)
    assert calls[1] == ["dnf", "remove", "-y", "--no-autoremove", "htop"]
    assert remove_lines == ["Installing...", "Complete!"]


def test_dnf_install_and_remove_reject_invalid_names(monkeypatch) -> None:
    def fail_if_called(*args, **kwargs):
        raise AssertionError("stream_command should not be called for invalid names")

    monkeypatch.setattr("pakko.backends.dnf.stream_command", fail_if_called)
    backend = DnfBackend()

    bad_pkg = Package(
        name="bad",
        version="1.0",
        summary="bad",
        source=Source.DNF,
        source_id="--allowerasing",
    )
    with pytest.raises(ValueError, match="Invalid DNF package name"):
        backend.install(bad_pkg)

    bad_app = InstalledApp(name="bad", source=Source.DNF, source_id="-y")
    with pytest.raises(ValueError, match="Invalid DNF package name"):
        backend.remove(bad_app)


@pytest.mark.parametrize(
    "exc",
    [
        CommandNotFoundError("not found", cmd=["dnf"]),
        CommandTimeoutError("timed out", cmd=["dnf"]),
        CommandError("failed", cmd=["dnf"], returncode=1, output="No match for argument"),
    ],
)
def test_dnf_error_propagation(monkeypatch, exc: Exception) -> None:
    def failing_run(*args, **kwargs):
        raise exc

    def failing_stream(*args, **kwargs):
        raise exc

    monkeypatch.setattr("pakko.backends.dnf.run_command", failing_run)
    monkeypatch.setattr("pakko.backends.dnf.stream_command", failing_stream)

    backend = DnfBackend()
    pkg = Package(
        name="htop",
        version="3.4.1-3.fc44",
        summary="Interactive process viewer",
        source=Source.DNF,
        source_id="htop",
    )
    app = InstalledApp(name="htop", source=Source.DNF, source_id="htop")

    with pytest.raises(type(exc)):
        backend.search("htop")
    with pytest.raises(type(exc)):
        backend.list_installed()
    with pytest.raises(type(exc)):
        backend.refresh_index()
    with pytest.raises(type(exc)):
        backend.install(pkg)
    with pytest.raises(type(exc)):
        backend.remove(app)
