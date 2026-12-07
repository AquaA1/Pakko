from dataclasses import FrozenInstanceError

import pytest

from pakko.models import AppStatus, InstalledApp, Origin, Package, Source


def test_enums_have_expected_values() -> None:
    assert [s.value for s in Source] == ["dnf", "flatpak", "tarball"]
    assert [o.value for o in Origin] == ["pakko", "imported"]
    assert [st.value for st in AppStatus] == ["ok", "missing"]


def test_package_creation_and_coercion() -> None:
    pkg = Package(
        name="firefox",
        version="130.0",
        summary="Web browser",
        source="dnf",  # type: ignore[arg-type]
    )
    assert pkg.source is Source.DNF
    assert pkg.source_id == ""
    assert pkg.description == ""


def test_package_is_immutable_and_rejects_blank_name() -> None:
    pkg = Package(name="firefox", version="130.0", summary="Web browser", source=Source.DNF)
    with pytest.raises(FrozenInstanceError):
        pkg.name = "chrome"  # type: ignore[misc]

    for bad_name in ("", "   "):
        with pytest.raises(ValueError):
            Package(name=bad_name, version="1.0", summary="s", source=Source.DNF)


def test_installed_app_defaults_and_validation() -> None:
    app = InstalledApp(
        name="Firefox",
        source=Source.FLATPAK,
        source_id="org.mozilla.firefox",
    )
    assert app.origin is Origin.PAKKO
    assert app.status is AppStatus.OK
    assert app.id is None

    with pytest.raises(ValueError):
        InstalledApp(name="Bad", source="snap", source_id="bad")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        InstalledApp(name="Bad", source=Source.DNF, source_id="bad", origin="manual")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        InstalledApp(name="Bad", source=Source.DNF, source_id="bad", status="broken")  # type: ignore[arg-type]

    for blank in ("", "  "):
        with pytest.raises(ValueError):
            InstalledApp(name=blank, source=Source.DNF, source_id="valid")
        with pytest.raises(ValueError):
            InstalledApp(name="Valid", source=Source.DNF, source_id=blank)
