# WORK.md — Pakko Development Progress

## 1. Project Overview & Current Status
- **Project**: Pakko — a full-screen Linux terminal software manager (TUI + thin CLI) for Fedora supporting `dnf`, `Flatpak`, and `tarball` adoption.
- **Authoritative Specification**: `PROJECT.md` (read-only).
- **Overall Status**: **Phase 4 Completed** (Phase 0–4 committed and pushed to `origin/main`; Phase 4.2 `pakko/search.py` verified with 81/81 tests and 142.90–185.90 ms 60k-package benchmarks; ready for Phase 5).

## 2. Current Development Phase
- **Active Phase**: Phase 4 — Cache and fuzzy search (Completed; ready for Phase 5 — Services)
- **Goal**: Instant search across all sources.
- **Completion Criteria** (from `PROJECT.md`):
  - Search over the full cache returns in under 300 ms warm, typos like "crome" find Chrome, first-run index build shows progress. — **Verified (`142.90 ms` `'crome'`, `163.68 ms` summary fallback `'browser'`, `185.90 ms` common query `'app'` on 60,000 packages)**.

## 3. Phase-Wise Progress

| Phase | Name | Status |
|---|---|---|
| Phase 0 | Skeleton | Completed |
| Phase 1 | Foundation contracts (the base) | Completed |
| Phase 2 | Flatpak backend | Completed |
| Phase 3 | dnf backend | Completed |
| Phase 4 | Cache and fuzzy search | Completed |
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

### Phase 4 — Cache and Fuzzy Search
- **Task 4.1 — `pakko/cache.py` & `FlatpakBackend.refresh_index()`**: **Completed** (committed as `8ed091f5c3f7c7865deffab6ddb7626d719b7561`, pushed to `origin/main`).
- **Task 4.2 — `pakko/search.py` (fuzzy match, merge, rank, benchmark)**: **Completed**
  - Added `rapidfuzz` (`4.0.0`) to `pyproject.toml` dependencies and installed in `.venv`.
  - Implemented `SearchResult`, `search_packages_detailed()`, `search_packages()`, and `search_cache()` in `pakko/search.py` with package-aware punctuation normalization (`_normalize_package_text`, preserving `+` while normalizing `-_./:,` and whitespace), direct exact/prefix/substring tiering independent of `WRatio` cutoffs, 1-char `partial_ratio` false-positive guard, strong-match gating for summary fallback, `limit=None` summary extraction before `source_priority` ranking, direct-input `(source, normalized_name)` deduplication, and strict input validation (`NaN`/`inf`, empty/duplicate `source_priority`, non-iterable `sources`, non-string `query`).
  - **Verification**: `tests/test_search.py` (16/16 passed; 60,000-package warm search `'crome'` `142.90 ms`, summary fallback `'browser'` `163.68 ms`, common query `'app'` `185.90 ms`), full suite `pytest -v` (81/81 passed in 1.07s).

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
| `pakko/backends/flatpak.py` | Modified | Added `FlatpakBackend.refresh_index()`, `parse_remote_ls_output()`, and `.BaseApp` filtering. |
| `pakko/cache.py` | Modified (implemented) | Local package catalogue cache (`load_cache`, `save_cache`, `is_stale`, `build_cache`, `refresh_cache`, `load_or_refresh_cache`). |
| `tests/test_flatpak_backend.py` | Modified | Added `parse_remote_ls_output` and `FlatpakBackend.refresh_index` tests. |
| `tests/test_cache.py` | Created | 6 unit tests for cache build, load/save, TTL freshness, corrupt JSON, atomic writes, failure preservation, deduplication, and empty catalogues. |
| `pyproject.toml` | Modified | Added `rapidfuzz` runtime dependency per `PROJECT.md`. |
| `pakko/search.py` | Modified (implemented) | Local in-memory and cache-backed fuzzy search (`SearchResult`, `search_packages`, `search_packages_detailed`, `search_cache`). |
| `tests/test_search.py` | Created | 16 tests covering ranking tiers, punctuation-aware symbol packages, separator normalization, long prefix/substring matches, typos, source priority, filtering, summary fallback & truncation, direct-input deduplication, validation, stale-cache behavior, and 60k-package benchmarks. |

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
- `source .venv/bin/activate && pytest -v -s tests/test_search.py` → exit `0` (`16 passed in 0.70s`; 60,000-package warm search `'crome'`: `142.92 ms`, summary fallback `'browser'`: `160.10 ms`, common query `'app'`: `186.69 ms`).
- `source .venv/bin/activate && pytest -v` → exit `0` (`81 passed in 1.07s`):
  - `tests/test_backend_base.py`: 3 passed
  - `tests/test_cache.py`: 6 passed
  - `tests/test_config.py`: 6 passed
  - `tests/test_db.py`: 8 passed
  - `tests/test_dnf_backend.py`: 10 passed
  - `tests/test_flatpak_backend.py`: 13 passed
  - `tests/test_models.py`: 4 passed
  - `tests/test_paths.py`: 3 passed
  - `tests/test_search.py`: 16 passed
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
- `dnf repoquery --available` may return multiple versions/architectures for the same package name; deduplication is handled in `cache.py` and `search.py`.
- `search_cache()` reads and parses the local JSON cache on every call (intended as a convenience API); interactive callers like the TUI should load `PackageCache.packages` once and call `search_packages()` repeatedly in memory.
- Real `install`/`remove` execution against Flathub was not run in automated tests to avoid modifying the host system (verified via mocked `stream_command` tests). `pip install -e .` requires network access outside the sandbox when `setuptools` build-isolation dependencies are not cached locally.

## 9. Architectural Decisions
1. Used `str, Enum` for `Source`, `Origin`, and `AppStatus` for clean SQLite/JSON serialization and strict validation.
2. Used stdlib `json` in `config.py` (`config.json`) to avoid external config dependencies in Phase 1.
3. Enforced `UNIQUE (source, source_id)` in `apps` and raised explicit `DuplicateAppError` / `AppNotFoundError` exceptions.
4. Made `Database(db_path=...)` and `get_paths(home=...)` injectable so tests never touch the user's home directory.
5. **Flatpak application identity (Phase 5 orchestration decision)**: Cached Flatpak entries retain only the 4 `PROJECT.md` fields (`name`, `version`, `summary`, `source`). During Phase 5 (`services.py`), installation of a cached Flatpak `Package` (without `source_id`) will resolve the actual Flatpak application ID via `FlatpakBackend.refresh_index()`, failing clearly if zero or multiple ambiguous matches exist. Ordinary user-facing search must never call `backend.search()`.

## 10. Git Information
- **Branch**: `main`
- **Remote**: `origin` → `git@github.com:AquaA1/Pakko.git`
- **Phase 0 Commit**: `34dd2ed9aa3a1e99758c039cdf452afc984d9532` (`chore: initialize Pakko project skeleton`, pushed to `origin/main`)
- **Phase 1 Commit**: `4f3c0ff236a64d3f65d6bfb1a0c2933d1d98ba96` (`feat: implement Pakko foundation contracts`, pushed to `origin/main`)
- **Phase 1 Hardening Commit**: `1acb423f64ff536ea411e73ae4ef84a762d0c343` (`fix: harden Phase 1 foundation contracts`, pushed to `origin/main`)
- **Phase 2.1 Hardening Commit**: `8234740a027a8660388583f47910265eb3e74e0a` (`fix: harden subprocess lifecycle and Flatpak validation`, pushed to `origin/main`)
- **Phase 3 DNF Backend**: `2b071c9dcb9acdb962d4a69625881e69e892b4c5` (`feat: implement DNF backend`, pushed to `origin/main`).
- **Phase 4.1 Cache Infrastructure**: `8ed091f5c3f7c7865deffab6ddb7626d719b7561` (`feat: implement package cache and Flatpak index refresh`, pushed to `origin/main`).
- **Phase 4.2 Search Engine**: Included in Phase 4 completion commit (`feat: implement package cache and fuzzy search`) on `main`.

## 11. Immediate Next Steps
1. Authorize **Phase 5 — Services (install / remove with tracking)**.

## 12. AI Agent Handoff Notes (Phase 4)
- Phase 3 (`pakko/backends/dnf.py`) is implemented and verified on `dnf5 5.4.9.0`.
- Next phase is **Phase 4 — Cache and fuzzy search** (`pakko/cache.py`, `pakko/search.py`), which will consume `DnfBackend.refresh_index()`, deduplicate package names, and rank using `rapidfuzz` + `Config.source_priority`.
- Keep `PROJECT.md` read-only and preserve `TUI → Core` dependency direction.
