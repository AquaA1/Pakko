import pytest

from pakko.backends._subprocess import (
    CommandError,
    CommandNotFoundError,
    CommandResult,
    CommandTimeoutError,
)
from pakko.backends.flatpak import (
    FlatpakBackend,
    parse_installed_output,
    parse_remote_ls_output,
    parse_search_output,
)
from pakko.models import AppStatus, InstalledApp, Origin, Package, Source

SAMPLE_SEARCH_OUTPUT = "\n".join(
    [
        "Firefox\tWeb Browser\torg.mozilla.firefox\t159.0.1\tstable\tfedora,flathub",
        "Add Water\tKeep Firefox in fashion\tdev.qwery.AddWater\t1.3\tstable\tflathub",
        "GNU IceCat\tGNU version of Firefox\torg.gnu.icecat\t\tstable\tfedora",
        "Nvidia\tVA-API implementation\torg.freedesktop.Platform.VAAPI.nvidia\t\t26.08\tflathub",
        "Mojave-light\tMojave-Style Theme\torg.gtk.Gtk3theme.Mojave-light\t0.1\t3.22\tflathub",
        "malformed-line-without-tabs",
        "\tMissing Name\torg.example.NoName\t1.0\tstable\tflathub",
        "Bad ID\tDesc\tnot_an_app_id\t1.0\tstable\tflathub",
    ]
)

SAMPLE_LIST_OUTPUT = "\n".join(
    [
        "Android Studio\tcom.google.AndroidStudio\t2026.2.2.9\tstable\tflathub\tsystem",
        "OBS Studio\tcom.obsproject.Studio\t33.0.1\tstable\tflathub\tsystem",
        "Freedesktop Platform\torg.freedesktop.Platform\t24.08\t24.08\tflathub\tsystem",
        "broken-line",
    ]
)


def test_parse_search_output_filters_runtimes_and_malformed_lines() -> None:
    packages = parse_search_output(SAMPLE_SEARCH_OUTPUT)
    assert [p.source_id for p in packages] == [
        "org.mozilla.firefox",
        "dev.qwery.AddWater",
        "org.gnu.icecat",
    ]
    assert packages[0] == Package(
        name="Firefox",
        version="159.0.1",
        summary="Web Browser",
        source=Source.FLATPAK,
        source_id="org.mozilla.firefox",
        description="Web Browser",
    )
    assert packages[2].version == ""


def test_parse_search_output_preserves_duplicates_unicode_and_minimal_columns() -> None:
    output = "\n".join(
        [
            "Firefox\tWeb Browser\torg.mozilla.firefox\t159.0.1\tstable\tfedora",
            "Firefox\tWeb Browser\torg.mozilla.firefox\t159.0.1\tstable\tflathub",
            "Café — Müller (v2)\t\torg.example.Cafe",
            "Platform Switcher\tSwitches themes\torg.gnome.PlatformSwitcher\t1.0\tstable\tflathub",
            "GNOME Platform\tRuntime\torg.gnome.Platform\t47\t47\tflathub",
        ]
    )
    packages = parse_search_output(output)
    assert [p.source_id for p in packages] == [
        "org.mozilla.firefox",
        "org.mozilla.firefox",
        "org.example.Cafe",
        "org.gnome.PlatformSwitcher",
    ]
    assert packages[2].name == "Café — Müller (v2)"
    assert packages[2].summary == ""
    assert packages[2].version == ""


def test_parse_search_output_empty_and_no_matches() -> None:
    assert parse_search_output("") == []
    assert parse_search_output("No matches found\n") == []


def test_parse_installed_output() -> None:
    apps = parse_installed_output(SAMPLE_LIST_OUTPUT)
    assert len(apps) == 2
    assert apps[0] == InstalledApp(
        name="Android Studio",
        source=Source.FLATPAK,
        source_id="com.google.AndroidStudio",
        version="2026.2.2.9",
        origin=Origin.IMPORTED,
        status=AppStatus.OK,
    )
    assert parse_installed_output("") == []

    minimal = parse_installed_output("Minimal App\torg.example.Minimal\n")
    assert minimal == [
        InstalledApp(
            name="Minimal App",
            source=Source.FLATPAK,
            source_id="org.example.Minimal",
            version="",
            origin=Origin.IMPORTED,
            status=AppStatus.OK,
        )
    ]


def test_flatpak_search_and_list_installed_commands(monkeypatch) -> None:
    calls: list[list[str]] = []

    def fake_run(args, *, timeout=30.0):
        calls.append(list(args))
        if "search" in args:
            return CommandResult(returncode=0, stdout=SAMPLE_SEARCH_OUTPUT)
        return CommandResult(returncode=0, stdout=SAMPLE_LIST_OUTPUT)

    monkeypatch.setattr("pakko.backends.flatpak.run_command", fake_run)
    backend = FlatpakBackend()

    assert backend.source is Source.FLATPAK
    assert backend.search("   ") == []
    assert calls == []

    found = backend.search("firefox")
    assert len(found) == 3
    assert calls[0] == [
        "flatpak",
        "search",
        "--columns=name,description,application,version,branch,remotes",
        "firefox",
    ]

    installed = backend.list_installed()
    assert len(installed) == 2
    assert calls[1] == [
        "flatpak",
        "list",
        "--app",
        "--columns=name,application,version,branch,origin,installation",
    ]


def test_flatpak_install_and_remove_commands_and_streaming(monkeypatch) -> None:
    calls: list[list[str]] = []

    def fake_stream(args, *, timeout=600.0, on_output=None):
        calls.append(list(args))
        if on_output is not None:
            on_output("Downloading...")
            on_output("Done.")
        return CommandResult(returncode=0, stdout="Downloading...\nDone.\n")

    monkeypatch.setattr("pakko.backends.flatpak.stream_command", fake_stream)
    backend = FlatpakBackend()

    pkg = Package(
        name="OBS Studio",
        version="33.0.1",
        summary="Streaming",
        source=Source.FLATPAK,
        source_id="com.obsproject.Studio",
    )
    output_lines: list[str] = []
    installed_app = backend.install(pkg, on_output=output_lines.append)

    assert calls[0] == [
        "flatpak",
        "install",
        "-y",
        "--noninteractive",
        "com.obsproject.Studio",
    ]
    assert output_lines == ["Downloading...", "Done."]
    assert installed_app == InstalledApp(
        name="OBS Studio",
        source=Source.FLATPAK,
        source_id="com.obsproject.Studio",
        version="33.0.1",
        origin=Origin.PAKKO,
        status=AppStatus.OK,
    )

    remove_lines: list[str] = []
    backend.remove(installed_app, on_output=remove_lines.append)
    assert calls[1] == [
        "flatpak",
        "uninstall",
        "-y",
        "--noninteractive",
        "com.obsproject.Studio",
    ]
    assert remove_lines == ["Downloading...", "Done."]


def test_flatpak_install_and_remove_reject_invalid_ids(monkeypatch) -> None:
    def fail_if_called(*args, **kwargs):
        raise AssertionError("stream_command should not be called for invalid IDs")

    monkeypatch.setattr("pakko.backends.flatpak.stream_command", fail_if_called)
    backend = FlatpakBackend()

    bad_pkg_flag = Package(
        name="Bad",
        version="1.0",
        summary="Bad",
        source=Source.FLATPAK,
        source_id="--assumeyes",
    )
    with pytest.raises(ValueError, match="Invalid Flatpak application ID"):
        backend.install(bad_pkg_flag)

    bad_app_flag = InstalledApp(
        name="Bad",
        source=Source.FLATPAK,
        source_id="-bad",
    )
    with pytest.raises(ValueError, match="Invalid Flatpak application ID"):
        backend.remove(bad_app_flag)

    class BlankIdObj:
        name = "   "
        source_id = "   "
        version = "1.0"

    with pytest.raises(ValueError, match="must not be empty"):
        backend.install(BlankIdObj())  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="must not be empty"):
        backend.remove(BlankIdObj())  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "exc",
    [
        CommandNotFoundError("not found", cmd=["flatpak"]),
        CommandTimeoutError("timed out", cmd=["flatpak"]),
        CommandError("failed", cmd=["flatpak"], returncode=1, output="error"),
    ],
)
def test_flatpak_error_propagation(monkeypatch, exc: Exception) -> None:
    def failing_run(*args, **kwargs):
        raise exc

    def failing_stream(*args, **kwargs):
        raise exc

    monkeypatch.setattr("pakko.backends.flatpak.run_command", failing_run)
    monkeypatch.setattr("pakko.backends.flatpak.stream_command", failing_stream)

    backend = FlatpakBackend()
    pkg = Package(
        name="OBS Studio",
        version="33.0.1",
        summary="Streaming",
        source=Source.FLATPAK,
        source_id="com.obsproject.Studio",
    )
    app = InstalledApp(
        name="OBS Studio",
        source=Source.FLATPAK,
        source_id="com.obsproject.Studio",
    )

    with pytest.raises(type(exc)):
        backend.search("obs")
    with pytest.raises(type(exc)):
        backend.list_installed()
    with pytest.raises(type(exc)):
        backend.refresh_index()
    with pytest.raises(type(exc)):
        backend.install(pkg)
    with pytest.raises(type(exc)):
        backend.remove(app)


SAMPLE_REMOTE_LS_OUTPUT = "\n".join(
    [
        "GNU IceCat\tGNU version of Firefox browser\torg.gnu.icecat\t\tstable\tfedora",
        "Firefox\tWeb Browser\torg.mozilla.firefox\t159.0.1\tstable\tfedora",
        "Firefox\tFast, Private & Safe Web Browser\torg.mozilla.firefox\t160.0\tstable\tflathub",
        "firefox application base\t\torg.mozilla.firefox.BaseApp\t\t22.08\tflathub",
        "Freedesktop Platform\tRuntime\torg.freedesktop.Platform\t24.08\t24.08\tflathub",
        "Add Water\tKeep Firefox in fashion\tdev.qwery.AddWater\t1.3\tstable\tflathub",
        "malformed-line",
    ]
)


def test_parse_remote_ls_output_dedupes_remotes_and_filters_baseapp() -> None:
    packages = parse_remote_ls_output(SAMPLE_REMOTE_LS_OUTPUT)
    assert [p.source_id for p in packages] == [
        "org.gnu.icecat",
        "org.mozilla.firefox",
        "dev.qwery.AddWater",
    ]
    # Flathub entry is deterministically preferred over fedora for duplicate app IDs.
    firefox = packages[1]
    assert firefox.version == "160.0"
    assert firefox.summary == "Fast, Private & Safe Web Browser"


def test_flatpak_refresh_index_command_and_empty(monkeypatch) -> None:
    calls: list[tuple[list[str], float]] = []

    def fake_run(args, *, timeout=30.0):
        calls.append((list(args), timeout))
        return CommandResult(returncode=0, stdout=SAMPLE_REMOTE_LS_OUTPUT)

    monkeypatch.setattr("pakko.backends.flatpak.run_command", fake_run)
    backend = FlatpakBackend()

    index = backend.refresh_index()
    assert len(index) == 3
    assert calls[0] == (
        [
            "flatpak",
            "remote-ls",
            "--app",
            "--cached",
            "--columns=name,description,application,version,branch,origin",
        ],
        120.0,
    )

    monkeypatch.setattr(
        "pakko.backends.flatpak.run_command",
        lambda *a, **kw: CommandResult(returncode=0, stdout=""),
    )
    assert backend.refresh_index() == []


def test_flatpak_refresh_index_handles_zero_exit_with_stderr_warning(monkeypatch) -> None:
    import subprocess

    def fake_subprocess_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=args[0],
            returncode=0,
            stdout=SAMPLE_REMOTE_LS_OUTPUT,
            stderr="error: Unable to load summary from remote fedora: timeout\n",
        )

    monkeypatch.setattr("pakko.backends._subprocess.subprocess.run", fake_subprocess_run)
    backend = FlatpakBackend()
    index = backend.refresh_index()
    assert [p.source_id for p in index] == [
        "org.gnu.icecat",
        "org.mozilla.firefox",
        "dev.qwery.AddWater",
    ]
