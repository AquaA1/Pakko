# WORK.md — Pakko Development Progress

## 1. Project Overview & Current Status
- **Project**: Pakko — a full-screen Linux terminal software manager (TUI + thin CLI) for Fedora supporting `dnf`, `Flatpak`, and `tarball` adoption.
- **Authoritative Specification**: `PROJECT.md` (read-only).
- **Overall Status**: **Phase 3 Completed** (Phase 0–2.1 committed and pushed through `8234740`; Phase 3 DNF backend implemented and verified with 56/56 unit tests and read-only `dnf5 5.4.9.0` checks; awaiting authorization for Phase 4).

## 2. Current Development Phase
- **Completed Phase**: Phase 3 — dnf backend
- **Goal**: Second backend, same interface.
- **Completion Criteria** (from `PROJECT.md`):
  - Search, `list_installed` (`--userinstalled`), `install`, `remove`, index export for cache, and parser tested against saved sample output. — **PASS** (56/56 unit tests + read-only `dnf5 5.4.9.0` checks passed)
- **Next Authorized Phase**: Phase 4 — Cache and fuzzy search (Not Started; awaiting owner authorization).

## 3. Phase-Wise Progress

| Phase | Name | Status |
|---|---|---|
| Phase 0 | Skeleton | Completed |
| Phase 1 | Foundation contracts (the base) | Completed |
| Phase 2 | Flatpak backend | Completed |
| Phase 3 | dnf backend | Completed |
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

### Phase 2 — Flatpak Backend
- **Task 2.1 — `pakko/backends/_subprocess.py`**: **Completed**
  - Implemented reusable `run_command()` and `stream_command()` (no shell, argument lists, `threading.Timer` timeout enforcement, `CommandError`, `CommandNotFoundError`, `CommandTimeoutError`).
  - **Verification**: `tests/test_subprocess.py` (6/6 passed).
- **Task 2.2 — `pakko/backends/flatpak.py`**: **Completed**
  - Implemented `FlatpakBackend(Backend)` (`search()`, `list_installed()`, `install()`, `remove()`), `parse_search_output()`, and `parse_installed_output()`.
  - **Verification**: `tests/test_flatpak_backend.py` (8/8 passed) and read-only real `flatpak` checks (`Flatpak 1.18.6`).
- **Task 2.3 — Phase 2.1 subprocess & Flatpak hardening**: **Completed** (committed as `8234740a027a8660388583f47910265eb3e74e0a`, pushed to `origin/main`).

### Phase 3 — DNF Backend
- **Task 3.1 — Fedora & DNF environment inspection**: **Completed**
  - Verified Fedora 44 (`Fedora release 44 (Forty Four)`), `/usr/bin/dnf -> dnf5` (`dnf5 version 5.4.9.0`, `libdnf5 version 5.4.9.0`; `/usr/bin/dnf-3` also present).
- **Task 3.2 — `pakko/backends/dnf.py`**: **Completed**
  - Implemented `DnfBackend(Backend)` (`search()`, `list_installed()`, `install()`, `remove()`, `refresh_index()`), `parse_repoquery_packages()`, and `parse_installed_output()` reusing `run_command()` and `stream_command()`.
  - **Verification**: `tests/test_dnf_backend.py` (10/10 passed) and read-only `dnf5` integration checks (`search`: 2, `list_installed`: 424, `refresh_index`: 57,153).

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
| `WORK.md` | Updated | Recorded Phase 0–2 progress, tests, and verification results. |
| `pakko/backends/_subprocess.py` | Created / Hardened | Reusable subprocess runner (`run_command`, `stream_command`) with process-group lifecycle, lock-guarded timeout, input validation, and structured errors. |
| `pakko/backends/flatpak.py` | Modified (implemented & hardened) | `FlatpakBackend` (`search`, `list_installed`, `install`, `remove`) with tightened prefix matching and `app_id` validation. |
| `tests/test_subprocess.py` | Created / Expanded | 11 tests covering `run_command`, `stream_command`, process-group cleanup on timeout/callback/KeyboardInterrupt, timer-race safety, partial output, and empty args. |
| `tests/test_flatpak_backend.py` | Created / Expanded | 10 tests covering Flatpak parsing, duplicates, Unicode, minimal columns, prefix boundaries, ID validation, streaming, and error propagation. |
| `pakko/backends/dnf.py` | Modified (implemented) | `DnfBackend` implementing `search`, `list_installed`, `install`, `remove`, and `refresh_index` via `dnf repoquery`/`install`/`remove`. |
| `tests/test_dnf_backend.py` | Created | 10 unit tests for DNF parsing, suffix filtering, versions, Unicode, command construction, streaming, index export, and error propagation. |

*(Note: `PROJECT.md` was not modified.)*

## 6. Implementation Notes
- All Phase 1 modules use Python standard library only (`dataclasses`, `enum`, `pathlib`, `json`, `abc`, `collections.abc`, `datetime`, `sqlite3`).
- `apps` table enforces `UNIQUE (source, source_id)` and `CHECK` constraints on `source`, `origin`, and `status`.
- Core modules have zero imports from `pakko.tui`.
- **Flatpak commands used**:
  - Search: `flatpak search --columns=name,description,application,version,branch,remotes <query>`
  - List installed: `flatpak list --app --columns=name,application,version,branch,origin,installation`
  - Install: `flatpak install -y --noninteractive <app_id>`
  - Remove: `flatpak uninstall -y --noninteractive <app_id>`
- **Parser & timeout design**: Piped `flatpak` output is tab-separated (`\t`) without headers or truncation; `parse_search_output()` and `parse_installed_output()` skip malformed/empty lines and filter known runtime/theme prefixes (`org.freedesktop.Platform`, `org.gnome.Platform`, `org.kde.Platform`, `org.gtk.Gtk3theme.`, etc.). `stream_command()` uses a `threading.Timer` watchdog so silent hangs are killed at `timeout`.
- **DNF commands & parsing (`dnf5 5.4.9.0` on Fedora 44)**:
  - Search: `dnf repoquery --available -C -q --queryformat=%{name}\t%{evr}\t%{summary}\n *<query>*`
  - List installed: `dnf repoquery --userinstalled -q --queryformat=%{name}\t%{evr}\t%{summary}\n` (`origin=Origin.IMPORTED`)
  - Index export (`refresh_index`): `dnf repoquery --available -C -q --queryformat=%{name}\t%{evr}\t%{summary}\n`
  - Install: `dnf install -y <pkg_name>` (`origin=Origin.PAKKO`)
  - Remove: `dnf remove -y --no-autoremove <pkg_name>` (prevents automatic dependency removal)
  - Filters out `-devel`, `-libs`, `-debuginfo`, and `-doc` suffixes per `PROJECT.md`.

## 7. Tests & Verification Results
- `source .venv/bin/activate && pytest -v tests/test_dnf_backend.py` → exit `0` (`10 passed in 0.04s`).
- `source .venv/bin/activate && pytest -v` → exit `0` (`56 passed in 0.40s`):
  - `tests/test_backend_base.py`: 3 passed
  - `tests/test_config.py`: 6 passed
  - `tests/test_db.py`: 8 passed
  - `tests/test_dnf_backend.py`: 10 passed
  - `tests/test_flatpak_backend.py`: 10 passed
  - `tests/test_models.py`: 4 passed
  - `tests/test_paths.py`: 3 passed
  - `tests/test_subprocess.py`: 11 passed
  - `tests/test_version.py`: 1 passed
- `git diff --check` → exit `0` (no whitespace issues).
- Real read-only DNF checks (`dnf5 5.4.9.0` on Fedora 44):
  - `DnfBackend().search('htop')` → `2` packages (`htop`).
  - `DnfBackend().list_installed()` → `424` user-installed packages (`DankMaterialShell` first).
  - `DnfBackend().refresh_index()` → `57153` available non-junk packages.
- Real read-only Flatpak checks (`Flatpak 1.18.6`):
  - `FlatpakBackend().list_installed()` → `4` apps (`com.google.AndroidStudio`, `com.mattjakeman.ExtensionManager`, `com.obsproject.Studio`, `org.localsend.localsend_app`).
  - `FlatpakBackend().search('firefox')` → `19` packages (first: `org.mozilla.firefox`).
- `pakko --version` → exit `0` (`pakko 0.1.0`).
- `python -c "import pakko.models, pakko.paths, pakko.config, pakko.backends.base, pakko.db, pakko.cli; print('imports ok')"` → exit `0` (`imports ok`).
- `rg -n "tui" pakko/models.py pakko/paths.py pakko/config.py pakko/backends/base.py pakko/db.py` → no matches.

## 8. Known Issues & Limitations
- Real DNF `install`/`remove` require `sudo`/root privileges and were not executed against the host system (verified via mocked `stream_command` tests). `dnf5` also requires writable `/home/vanilla/.local/state` (fails inside a read-only home sandbox).
- `dnf repoquery --available` may return multiple versions/architectures for the same package name; deduplication belongs to Phase 4 (`cache.py` / `search.py`).
- Real `install`/`remove` execution against Flathub was not run in automated tests to avoid modifying the host system (verified via mocked `stream_command` tests). `pip install -e .` requires network access outside the sandbox when `setuptools` build-isolation dependencies are not cached locally.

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
- **Phase 1 Hardening Commit**: `1acb423f64ff536ea411e73ae4ef84a762d0c343` (`fix: harden Phase 1 foundation contracts`, pushed to `origin/main`)
- **Phase 2.1 Hardening Commit**: `8234740a027a8660388583f47910265eb3e74e0a` (`fix: harden subprocess lifecycle and Flatpak validation`, pushed to `origin/main`)
- **Phase 3 DNF Backend**: Committed on `main` (`feat: implement DNF backend`).

## 11. Immediate Next Steps
1. Await owner authorization to begin **Phase 4 — Cache and fuzzy search**.

## 12. AI Agent Handoff Notes (Phase 4)
- Phase 3 (`pakko/backends/dnf.py`) is implemented and verified on `dnf5 5.4.9.0`.
- Next phase is **Phase 4 — Cache and fuzzy search** (`pakko/cache.py`, `pakko/search.py`), which will consume `DnfBackend.refresh_index()`, deduplicate package names, and rank using `rapidfuzz` + `Config.source_priority`.
- Keep `PROJECT.md` read-only and preserve `TUI → Core` dependency direction.
