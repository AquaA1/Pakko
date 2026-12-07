from datetime import datetime, timezone
from pathlib import Path
import sqlite3

from pakko.models import AppStatus, InstalledApp, Origin, Source
from pakko.paths import get_paths


class DatabaseError(Exception):
    """Base exception for Pakko database errors."""


class DuplicateAppError(DatabaseError):
    """Raised when inserting an app with an existing (source, source_id)."""


class AppNotFoundError(DatabaseError):
    """Raised when updating an app record that does not exist."""


_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS apps (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    source TEXT NOT NULL CHECK (source IN ('dnf', 'flatpak', 'tarball')),
    source_id TEXT NOT NULL,
    version TEXT NOT NULL DEFAULT '',
    install_path TEXT NOT NULL DEFAULT '',
    desktop_file TEXT NOT NULL DEFAULT '',
    icon_path TEXT NOT NULL DEFAULT '',
    origin TEXT NOT NULL DEFAULT 'pakko' CHECK (origin IN ('pakko', 'imported')),
    installed_at TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ok' CHECK (status IN ('ok', 'missing')),
    UNIQUE (source, source_id)
);
"""


def _is_unique_constraint_error(exc: sqlite3.IntegrityError) -> bool:
    """Return True only when IntegrityError was caused by a UNIQUE constraint."""
    error_name = getattr(exc, "sqlite_errorname", None)
    if error_name is not None:
        return error_name == "SQLITE_CONSTRAINT_UNIQUE"
    return "UNIQUE constraint failed" in str(exc)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _row_to_app(row: sqlite3.Row) -> InstalledApp:
    return InstalledApp(
        id=row["id"],
        name=row["name"],
        source=Source(row["source"]),
        source_id=row["source_id"],
        version=row["version"],
        install_path=row["install_path"],
        desktop_file=row["desktop_file"],
        icon_path=row["icon_path"],
        origin=Origin(row["origin"]),
        installed_at=row["installed_at"],
        status=AppStatus(row["status"]),
    )


class Database:
    """SQLite persistence layer for Pakko-tracked applications."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else get_paths().db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path)
        try:
            self._conn.row_factory = sqlite3.Row
            self.init_schema()
        except Exception:
            self._conn.close()
            raise

    def __enter__(self) -> "Database":
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        self.close()

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        self._conn.close()

    def init_schema(self) -> None:
        """Create the apps table if it does not already exist."""
        with self._conn:
            self._conn.executescript(_SCHEMA_SQL)

    def add(self, app: InstalledApp) -> InstalledApp:
        """Insert a new tracked app and return it with its assigned id."""
        installed_at = app.installed_at or _utc_now_iso()
        try:
            with self._conn:
                cursor = self._conn.execute(
                    """
                    INSERT INTO apps (
                        name, source, source_id, version, install_path,
                        desktop_file, icon_path, origin, installed_at, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        app.name,
                        app.source.value,
                        app.source_id,
                        app.version,
                        app.install_path,
                        app.desktop_file,
                        app.icon_path,
                        app.origin.value,
                        installed_at,
                        app.status.value,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            if _is_unique_constraint_error(exc):
                raise DuplicateAppError(
                    f"App already tracked for {app.source.value}:{app.source_id}"
                ) from exc
            raise

        return InstalledApp(
            id=cursor.lastrowid,
            name=app.name,
            source=app.source,
            source_id=app.source_id,
            version=app.version,
            install_path=app.install_path,
            desktop_file=app.desktop_file,
            icon_path=app.icon_path,
            origin=app.origin,
            installed_at=installed_at,
            status=app.status,
        )

    def get(self, app_id: int) -> InstalledApp | None:
        """Fetch a tracked app by primary key id."""
        row = self._conn.execute(
            "SELECT * FROM apps WHERE id = ?",
            (app_id,),
        ).fetchone()
        return _row_to_app(row) if row is not None else None

    def get_by_source(self, source: Source, source_id: str) -> InstalledApp | None:
        """Fetch a tracked app by (source, source_id)."""
        row = self._conn.execute(
            "SELECT * FROM apps WHERE source = ? AND source_id = ?",
            (source.value, source_id),
        ).fetchone()
        return _row_to_app(row) if row is not None else None

    def list(
        self,
        *,
        source: Source | None = None,
        status: AppStatus | None = None,
    ) -> list[InstalledApp]:
        """List tracked apps, optionally filtered by source and/or status."""
        clauses: list[str] = []
        params: list[str] = []
        if source is not None:
            clauses.append("source = ?")
            params.append(source.value)
        if status is not None:
            clauses.append("status = ?")
            params.append(status.value)

        query = "SELECT * FROM apps"
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY name COLLATE NOCASE ASC, id ASC"

        rows = self._conn.execute(query, params).fetchall()
        return [_row_to_app(row) for row in rows]

    def update(self, app: InstalledApp) -> InstalledApp:
        """Update an existing tracked app record by id."""
        if app.id is None:
            raise AppNotFoundError("Cannot update an InstalledApp without an id")

        try:
            with self._conn:
                cursor = self._conn.execute(
                    """
                    UPDATE apps
                    SET name = ?,
                        source = ?,
                        source_id = ?,
                        version = ?,
                        install_path = ?,
                        desktop_file = ?,
                        icon_path = ?,
                        origin = ?,
                        installed_at = ?,
                        status = ?
                    WHERE id = ?
                    """,
                    (
                        app.name,
                        app.source.value,
                        app.source_id,
                        app.version,
                        app.install_path,
                        app.desktop_file,
                        app.icon_path,
                        app.origin.value,
                        app.installed_at,
                        app.status.value,
                        app.id,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            if _is_unique_constraint_error(exc):
                raise DuplicateAppError(
                    f"App already tracked for {app.source.value}:{app.source_id}"
                ) from exc
            raise

        if cursor.rowcount == 0:
            raise AppNotFoundError(f"No tracked app found with id={app.id}")
        return app

    def delete(self, app_id: int) -> bool:
        """Delete a tracked app by id. Returns True if a record was removed."""
        with self._conn:
            cursor = self._conn.execute(
                "DELETE FROM apps WHERE id = ?",
                (app_id,),
            )
        return cursor.rowcount > 0

    def set_status(self, app_id: int, status: AppStatus) -> bool:
        """Set status ('ok' or 'missing') for an app id. Returns True if updated."""
        with self._conn:
            cursor = self._conn.execute(
                "UPDATE apps SET status = ? WHERE id = ?",
                (status.value, app_id),
            )
        return cursor.rowcount > 0

    def mark_missing(self, app_id: int) -> bool:
        """Mark a tracked app as missing."""
        return self.set_status(app_id, AppStatus.MISSING)

    def mark_ok(self, app_id: int) -> bool:
        """Mark a tracked app as ok."""
        return self.set_status(app_id, AppStatus.OK)
