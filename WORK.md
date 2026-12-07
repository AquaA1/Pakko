# WORK.md — Pakko Development Progress

## 1. Project Overview & Current Status
- **Project**: Pakko — a full-screen Linux terminal software manager (TUI + thin CLI) for Fedora supporting `dnf`, `Flatpak`, and `tarball` adoption.
- **Authoritative Specification**: `PROJECT.md` (read-only).
- **Overall Status**: **Phase 1 Completed & Hardened** (Phase 0 committed at `34dd2ed`; Phase 1 committed at `4f3c0ff`; Phase 1 hardening patch verified with 25/25 tests passing; awaiting authorization for Phase 2).

## 2. Current Development Phase
- **Completed Phase**: Phase 1 — Foundation contracts (the base)
- **Goal**: The shared types everything else depends on. No real logic yet.
- **Completion Criteria** (from `PROJECT.md`):
  - DB tests pass (create, insert, list, delete, status change) using a temp directory. — **PASS**
- **Next Authorized Phase**: Phase 2 — Flatpak backend (Not Started; awaiting owner authorization).

## 3. Phase-Wise Progress

| Phase | Name | Status |
|---|---|---|
| Phase 0 | Skeleton | Completed |
| Phase 1 | Foundation contracts (the base) | Completed |
| Phase 2 | Flatpak backend | Not Started |
| Phase 3 | dnf backend | Not Started |
| Phase 4 | Cache and fuzzy search | Not Started |
| Phase 5 | Services (install / remove with tracking) | Not Started |
| Phase 6 | Fetch (import existing apps) | Not Started |
| Phase 7 | Tarball adopt | Not Started |
| Phase 8 | CLI | Not Started |
| Phase 9 | TUI shell with fake data | Not Started |
| Phase 10 | TUI wired to the core | Not Started |
| Phase 11 | Polish and release | Not Started |

## 4. Task Checklist

### Phase 0 — Skeleton
- **Task 0.1–0.5**: **Completed** (committed as `34dd2ed9aa3a1e99758c039cdf452afc984d9532`, pushed to `origin/main`).

### Phase 1 — Foundation Contracts
- **Task 1.1 — `pakko/models.py`**: **Completed**
  - Implemented `Source`, `Origin`, `AppStatus` (`str, Enum`), `Package`, and `InstalledApp` dataclasses with enum coercion/validation.
  - **Verification**: `tests/test_models.py` (4/4 passed).
- **Task 1.2 — `pakko/paths.py`**: **Completed**
  - Implemented `PakkoPaths` and `get_paths(home: Path | None = None)` for `~/.cache/pakko/`, `~/.local/share/pakko/`, `~/.config/pakko/`, and derived file paths.
  - **Verification**: `tests/test_paths.py` (3/3 passed).
- **Task 1.3 — `pakko/config.py`**: **Completed**
  - Implemented `Config` (`source_priority=(Source.DNF, Source.FLATPAK)`, `cache_ttl_hours=24`, `theme="default"`), `load_config()`, and `save_config()` using stdlib `json`.
  - **Verification**: `tests/test_config.py` (6/6 passed).
- **Task 1.4 — `pakko/backends/base.py`**: **Completed**
  - Implemented `Backend(ABC)` with `source`, `search()`, `install()`, `remove()`, `list_installed()`, and default `refresh_index()`.
  - **Verification**: `tests/test_backend_base.py` (3/3 passed).
- **Task 1.5 — `pakko/db.py`**: **Completed**
  - Implemented `Database` over built-in `sqlite3` with `apps` schema, `UNIQUE (source, source_id)`, parameterized queries, `add()`, `get()`, `get_by_source()`, `list()`, `update()`, `delete()`, `set_status()`, `mark_missing()`, `mark_ok()`, `DuplicateAppError`, and `AppNotFoundError`.
  - **Verification**: `tests/test_db.py` (8/8 passed).
- **Task 1.6 — Phase 1 hardening patch**: **Completed**
  - Narrowed `sqlite3.IntegrityError` handling in `Database.add()`/`Database.update()` to classify only `SQLITE_CONSTRAINT_UNIQUE` (with Python 3.10 fallback) as `DuplicateAppError`, and closed DB connection if `init_schema()` fails.
  - Tightened `Config` / `load_config()` validation (rejected `bool` TTL, non-list/tuple or empty `source_priority`, blank `theme`) and made `save_config()` atomic (`NamedTemporaryFile` + `os.fsync` + `os.replace`).
  - Added non-empty/non-whitespace validation for `Package.name`, `InstalledApp.name`, and `InstalledApp.source_id`.
  - **Verification**: `source .venv/bin/activate && pytest -v` (25/25 passed in 0.07s).

## 5. Files Changed & Reasons

| File | Action | Reason |
|---|---|---|
| `pakko/models.py` | Modified (implemented) | Shared `Source`, `Origin`, `AppStatus`, `Package`, and `InstalledApp` models. |
| `pakko/paths.py` | Modified (implemented) | Centralized testable filesystem paths (`PakkoPaths`, `get_paths()`). |
| `pakko/config.py` | Modified (implemented) | JSON-backed `Config`, `load_config()`, `save_config()`, and `dnf > flatpak` defaults. |
| `pakko/backends/base.py` | Modified (implemented) | Abstract `Backend` contract for all package sources. |
| `pakko/db.py` | Modified (implemented) | SQLite `apps` table and CRUD/status operations with injectable DB path. |
| `tests/test_models.py` | Created | Unit tests for enums, dataclasses, defaults, and validation. |
| `tests/test_paths.py` | Created | Unit tests for path resolution with `tmp_path` and mocked `Path.home()`. |
| `tests/test_config.py` | Created | Unit tests for config defaults, JSON round-trip, and validation errors. |
| `tests/test_backend_base.py` | Created | Contract tests for `Backend` ABC and default `refresh_index()`. |
| `tests/test_db.py` | Created | Unit tests for DB schema, CRUD, status changes, duplicates, missing IDs, and persistence. |
| `WORK.md` | Updated | Recorded Phase 0 checkpoint commit and Phase 1 implementation and verification. |

*(Note: `PROJECT.md` was not modified.)*

## 6. Implementation Notes
- All Phase 1 modules use Python standard library only (`dataclasses`, `enum`, `pathlib`, `json`, `abc`, `collections.abc`, `datetime`, `sqlite3`).
- `apps` table enforces `UNIQUE (source, source_id)` and `CHECK` constraints on `source`, `origin`, and `status`.
- Core modules have zero imports from `pakko.tui`.

## 7. Tests & Verification Results
- `source .venv/bin/activate && pytest -v` → exit `0` (`25 passed in 0.07s`):
  - `tests/test_backend_base.py`: 3 passed
  - `tests/test_config.py`: 6 passed
  - `tests/test_db.py`: 8 passed
  - `tests/test_models.py`: 4 passed
  - `tests/test_paths.py`: 3 passed
  - `tests/test_version.py`: 1 passed
- `pakko --version` → exit `0` (`pakko 0.1.0`).
- `python -c "import pakko.models, pakko.paths, pakko.config, pakko.backends.base, pakko.db, pakko.cli; print('imports ok')"` → exit `0` (`imports ok`).
- `rg -n "tui" pakko/models.py pakko/paths.py pakko/config.py pakko/backends/base.py pakko/db.py` → no matches.

## 8. Known Issues & Limitations
- None blocking. `pip install -e .` requires network access outside the sandbox when `setuptools` build-isolation dependencies are not cached locally.

## 9. Architectural Decisions
1. Used `str, Enum` for `Source`, `Origin`, and `AppStatus` for clean SQLite/JSON serialization and strict validation.
2. Used stdlib `json` in `config.py` (`config.json`) to avoid external config dependencies in Phase 1.
3. Enforced `UNIQUE (source, source_id)` in `apps` and raised explicit `DuplicateAppError` / `AppNotFoundError` exceptions.
4. Made `Database(db_path=...)` and `get_paths(home=...)` injectable so tests never touch the user's home directory.

## 10. Git Information
- **Branch**: `main`
- **Remote**: `origin` → `git@github.com:AquaA1/Pakko.git`
- **Phase 0 Commit**: `34dd2ed9aa3a1e99758c039cdf452afc984d9532` (`chore: initialize Pakko project skeleton`, pushed to `origin/main`)
- **Phase 1 Commit**: `4f3c0ff236a64d3f65d6bfb1a0c2933d1d98ba96` (`feat: implement Pakko foundation contracts`, pushed to `origin/main`)
- **Phase 1 Hardening Commit**: Pending commit/push (`fix: harden Phase 1 foundation contracts`).

## 11. Immediate Next Steps
1. Await owner authorization to begin **Phase 2 — Flatpak backend**.

## 12. AI Agent Handoff Notes (Phase 2)
- Phase 1 foundation contracts (`models.py`, `paths.py`, `config.py`, `backends/base.py`, `db.py`) are complete and verified.
- Next phase is **Phase 2 — Flatpak backend** (`pakko/backends/flatpak.py`, reusable subprocess wrapper with timeouts and streamed output, parser tests with saved sample output, and Flathub search/install/remove verification).
- Keep `PROJECT.md` read-only and preserve `TUI → Core` dependency direction.
