from pathlib import Path
import sqlite3

import pytest

from pakko.db import AppNotFoundError, Database, DuplicateAppError
from pakko.models import AppStatus, InstalledApp, Origin, Source


def test_db_initializes_apps_schema(tmp_path: Path) -> None:
    db_file = tmp_path / "data" / "pakko.db"
    with Database(db_file):
        pass

    assert db_file.exists()
    with sqlite3.connect(db_file) as conn:
        cols = [
            row[1] for row in conn.execute("PRAGMA table_info(apps)").fetchall()
        ]
    assert cols == [
        "id",
        "name",
        "source",
        "source_id",
        "version",
        "install_path",
        "desktop_file",
        "icon_path",
        "origin",
        "installed_at",
        "status",
    ]


def test_db_path_supports_str_and_default_home(monkeypatch, tmp_path: Path) -> None:
    str_path = str(tmp_path / "string_path.db")
    with Database(str_path) as db_str:
        assert db_str.db_path == Path(str_path)

    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    with Database() as db_default:
        assert db_default.db_path == tmp_path / ".local" / "share" / "pakko" / "pakko.db"
        assert db_default.db_path.exists()


def test_db_closes_connection_when_init_schema_fails(
    monkeypatch, tmp_path: Path
) -> None:
    closed = False
    real_connect = sqlite3.connect

    class TrackingConnection:
        def __init__(self, conn: sqlite3.Connection) -> None:
            self._conn = conn

        def __getattr__(self, item: str):
            return getattr(self._conn, item)

        def close(self) -> None:
            nonlocal closed
            closed = True
            self._conn.close()

    def fake_connect(path: Path):
        return TrackingConnection(real_connect(path))

    def broken_init(self) -> None:
        raise RuntimeError("schema boom")

    monkeypatch.setattr("pakko.db.sqlite3.connect", fake_connect)
    monkeypatch.setattr(Database, "init_schema", broken_init)

    with pytest.raises(RuntimeError, match="schema boom"):
        Database(tmp_path / "broken.db")

    assert closed is True


def test_db_add_get_and_list_filters(tmp_path: Path) -> None:
    db_file = tmp_path / "pakko.db"
    with Database(db_file) as db:
        added_dnf = db.add(
            InstalledApp(
                name="Neovim",
                source=Source.DNF,
                source_id="neovim",
                version="0.10.0",
            )
        )
        added_flatpak = db.add(
            InstalledApp(
                name="Blender",
                source=Source.FLATPAK,
                source_id="org.blender.Blender",
                version="4.2",
                origin=Origin.IMPORTED,
                status=AppStatus.MISSING,
            )
        )
        added_flatpak_ok = db.add(
            InstalledApp(
                name="GIMP",
                source=Source.FLATPAK,
                source_id="org.gimp.GIMP",
                version="2.10",
                status=AppStatus.OK,
            )
        )

        assert added_dnf.id is not None
        assert added_dnf.installed_at != ""
        assert db.get(added_dnf.id) == added_dnf
        assert db.get_by_source(Source.FLATPAK, "org.blender.Blender") == added_flatpak
        assert db.get(9999) is None
        assert db.get_by_source(Source.DNF, "nonexistent") is None

        all_apps = db.list()
        assert [a.name for a in all_apps] == ["Blender", "GIMP", "Neovim"]
        assert db.list(source=Source.DNF) == [added_dnf]
        assert db.list(source=Source.FLATPAK, status=AppStatus.MISSING) == [added_flatpak]
        assert db.list(source=Source.FLATPAK, status=AppStatus.OK) == [added_flatpak_ok]


def test_db_update_and_missing_update(tmp_path: Path) -> None:
    db_file = tmp_path / "pakko.db"
    with Database(db_file) as db:
        app = db.add(
            InstalledApp(
                name="Firefox",
                source=Source.DNF,
                source_id="firefox",
                version="129.0",
            )
        )
        app.version = "130.0"
        app.desktop_file = "/usr/share/applications/firefox.desktop"
        updated = db.update(app)
        assert updated.version == "130.0"

        fetched = db.get(app.id)  # type: ignore[arg-type]
        assert fetched is not None
        assert fetched.version == "130.0"
        assert fetched.desktop_file == "/usr/share/applications/firefox.desktop"

        with pytest.raises(AppNotFoundError):
            db.update(InstalledApp(name="Unsaved", source=Source.DNF, source_id="x"))

        with pytest.raises(AppNotFoundError):
            db.update(
                InstalledApp(id=9999, name="Ghost", source=Source.DNF, source_id="x")
            )


def test_db_delete_and_status_changes(tmp_path: Path) -> None:
    db_file = tmp_path / "pakko.db"
    with Database(db_file) as db:
        app = db.add(
            InstalledApp(
                name="Obsidian",
                source=Source.TARBALL,
                source_id="obsidian-1.6",
                install_path="/home/user/.local/share/pakko/adopted/obsidian",
            )
        )
        assert app.id is not None

        assert db.mark_missing(app.id) is True
        missing = db.get(app.id)
        assert missing is not None
        assert missing.status is AppStatus.MISSING
        assert db.list(status=AppStatus.MISSING) == [missing]

        assert db.mark_ok(app.id) is True
        ok_app = db.get(app.id)
        assert ok_app is not None
        assert ok_app.status is AppStatus.OK

        assert db.mark_missing(9999) is False
        assert db.mark_ok(9999) is False
        assert db.set_status(9999, AppStatus.MISSING) is False

        assert db.delete(app.id) is True
        assert db.get(app.id) is None
        assert db.delete(app.id) is False


def test_db_duplicate_and_non_unique_integrity_errors(tmp_path: Path) -> None:
    db_file = tmp_path / "pakko.db"
    with Database(db_file) as db:
        first = db.add(
            InstalledApp(name="GIMP", source=Source.FLATPAK, source_id="org.gimp.GIMP")
        )
        second = db.add(
            InstalledApp(name="Krita", source=Source.FLATPAK, source_id="org.kde.krita")
        )

        with pytest.raises(DuplicateAppError):
            db.add(
                InstalledApp(
                    name="GIMP Duplicate",
                    source=Source.FLATPAK,
                    source_id="org.gimp.GIMP",
                )
            )

        second.source_id = first.source_id
        with pytest.raises(DuplicateAppError):
            db.update(second)

        # Non-unique IntegrityError (NOT NULL violation) must not become DuplicateAppError
        bad_app = InstalledApp(name="Valid", source=Source.DNF, source_id="valid")
        bad_app.name = None  # type: ignore[assignment]
        with pytest.raises(sqlite3.IntegrityError) as exc_info:
            db.add(bad_app)
        assert not isinstance(exc_info.value, DuplicateAppError)


def test_db_persistence_across_connections(tmp_path: Path) -> None:
    db_file = tmp_path / "pakko.db"
    with Database(db_file) as db1:
        inserted = db1.add(
            InstalledApp(name="htop", source=Source.DNF, source_id="htop", version="3.3")
        )

    with Database(db_file) as db2:
        assert inserted.id is not None
        fetched = db2.get(inserted.id)
        assert fetched == inserted
