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


def test_db_add_get_and_list(tmp_path: Path) -> None:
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
            )
        )

        assert added_dnf.id is not None
        assert added_dnf.installed_at != ""
        assert db.get(added_dnf.id) == added_dnf
        assert db.get_by_source(Source.FLATPAK, "org.blender.Blender") == added_flatpak
        assert db.get(9999) is None
        assert db.get_by_source(Source.DNF, "nonexistent") is None

        all_apps = db.list()
        assert [a.name for a in all_apps] == ["Blender", "Neovim"]
        assert db.list(source=Source.DNF) == [added_dnf]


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
        assert db.delete(app.id) is True
        assert db.get(app.id) is None
        assert db.delete(app.id) is False


def test_db_duplicate_record_raises(tmp_path: Path) -> None:
    db_file = tmp_path / "pakko.db"
    with Database(db_file) as db:
        db.add(InstalledApp(name="GIMP", source=Source.FLATPAK, source_id="org.gimp.GIMP"))
        with pytest.raises(DuplicateAppError):
            db.add(
                InstalledApp(
                    name="GIMP Duplicate",
                    source=Source.FLATPAK,
                    source_id="org.gimp.GIMP",
                )
            )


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
