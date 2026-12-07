# PROJECT.md: Pakko (source of truth)

> **RULES FOR AI AGENTS (read first)**
> 1. This file is READ-ONLY. Never edit it unless the owner explicitly says "update PROJECT.md".
> 2. Do not add features, sources, dependencies or phases that are not listed here.
> 3. Work on ONE phase at a time, only the phase the owner names. Do not jump ahead.
> 4. If the code and this file disagree, stop and ask the owner. Do not silently pick one.
> 5. Respect the Locked Decisions below. To change one, the owner must update this file first.
> 6. Core logic must never import the TUI. Dependencies point one way only: TUI -> core.

---

## 1. What Pakko is

A full-screen terminal app (TUI) for Linux that searches every software source at once (dnf, Flatpak, tarballs), installs from the best one, tracks where each app came from, and removes it cleanly with one keypress.

Pitch: one place for everything on your Linux, no matter how it got there.

## 2. Locked decisions

| Area | Decision |
|---|---|
| Language | Python 3.10+ |
| TUI | Textual (btop look, Claude Code style arrow-key navigation, popups via ModalScreen) |
| Fuzzy search | rapidfuzz, names first, descriptions only if few results |
| Storage | sqlite3 (built in) |
| V1 distro | Fedora only |
| V1 sources | dnf, Flatpak, tarball (adopt) |
| Interface | TUI is the main interface; a tiny CLI shares the same core |
| Sudo | Pakko never handles passwords. Use `app.suspend()` and let `sudo` prompt |
| Tracking | Pakko manages only what it installed, adopted or imported |
| Tarballs | Never auto-run anything. Install-script tarballs out of scope (warn) |
| Search speed | Search reads the cache only, never calls dnf/flatpak live. Target under 300 ms |

## 3. Paths

- `~/.cache/pakko/` package cache (safe to delete, rebuilt by refresh)
- `~/.local/share/pakko/` tracking DB and adopted apps (never auto-delete)
- `~/.config/pakko/` settings and theme

## 4. Architecture

```
pakko/
  models.py        # dataclasses: Package, InstalledApp, Source enum
  paths.py         # all path constants
  config.py        # settings, source priority
  db.py            # SQLite tracking
  cache.py         # package list cache
  search.py        # fuzzy match + merge + rank
  fetch.py         # import already installed apps
  services.py      # install / remove / adopt orchestration
  backends/
    base.py        # abstract interface
    dnf.py
    flatpak.py
    tarball.py
  cli.py           # scripting commands
  tui/
    app.py  panels.py  modals.py  styles.tcss  themes.py
tests/
```

Backend interface (every source implements it):
`search()`, `install()`, `remove()`, `list_installed()`, plus `refresh_index()` for cacheable sources.

## 5. Data model

`apps` table: id, name, source (dnf/flatpak/tarball), source_id, version, install_path, desktop_file, icon_path, origin (pakko/imported), installed_at, status (ok/missing).

Cache holds only: name, version, one-line summary, source. One entry per package name. Non-app packages (`-devel`, `-libs`, `-debuginfo`, `-doc`) filtered out.

---

## 6. Build phases

Each phase has a goal, deliverables and a "done when" check. Do not start a phase until the previous one is done.

### Phase 0: Skeleton
**Goal:** a project that installs and runs, doing nothing yet.
- `pyproject.toml`, package folder, `pakko --version`, pytest set up, git repo, empty module files per section 4
- **Done when:** `pip install -e .` works, `pakko --version` prints, `pytest` runs (even with zero tests).

### Phase 1: Foundation contracts (the base)
**Goal:** the shared types everything else depends on. No real logic yet.
- `models.py` (Package, InstalledApp, Source)
- `paths.py` and `config.py` (defaults, source priority dnf > flatpak)
- `backends/base.py` abstract interface
- `db.py` with schema creation, add / get / list / delete / mark-missing
- **Done when:** DB tests pass (create, insert, list, delete, status change) using a temp directory.

### Phase 2: Flatpak backend
**Goal:** first real backend, because it needs no sudo.
- search, list_installed, install, remove via the `flatpak` command, parsed into models
- Subprocess wrapper with timeouts and streamed output (reusable by dnf)
- **Done when:** can search Flathub, install and remove one real app from a test script. Parser tested against saved sample output.

### Phase 3: dnf backend
**Goal:** second backend, same interface.
- search, list_installed (`--userinstalled`), install, remove, index export for the cache
- **Done when:** same checks as Phase 2 on dnf. Parser tested against saved sample output.

### Phase 4: Cache and fuzzy search
**Goal:** instant search across all sources.
- `cache.py` build / load / staleness check (24 h) with progress callback
- `search.py` rapidfuzz match, merge, rank by score then source priority, junk filter, dedupe
- Benchmark test that records real timing
- **Done when:** search over the full cache returns in under 300 ms warm, typos like "crome" find Chrome, first-run index build shows progress.

### Phase 5: Services (install / remove with tracking)
**Goal:** the real operations, tied to the DB.
- `services.py`: install (on success only, save record), remove (use DB source, delete record), list
- Failure saves nothing; partial state is cleaned up
- **Done when:** install and remove work end to end for dnf and Flatpak with correct DB records, and failure paths are tested.

### Phase 6: Fetch (import existing apps)
**Goal:** `pakko fetch` fills the DB with apps already on the system.
- dnf userinstalled, Flatpak apps, `.desktop` scan with `rpm -qf` to separate apps from system packages
- Suggest manual installs from `~/.local/share/applications`, `/opt`, `~/Applications`
- Read-only on the system, idempotent, GUI-only by default, `--all` flag, `origin = imported`
- **Done when:** running twice adds nothing new, system packages like `bash` are excluded, results match a manual check.

### Phase 7: Tarball adopt
**Goal:** track and cleanly remove manual tarball apps.
- Extract to Pakko folder, find the executable (name match, `bin/`, top-level ELF, else ask), create `.desktop` and icon, record in DB
- Remove deletes folder, launcher, icon and record
- **Done when:** an adopted tarball launches from the app menu and removal leaves nothing behind.

### Phase 8: CLI
**Goal:** thin scripting layer over the core.
- `search`, `install`, `remove`, `list`, `adopt`, `fetch`, `refresh`
- **Done when:** every command works and calls the same services the TUI will use.

### Phase 9: TUI shell with fake data
**Goal:** get the look right before wiring anything.
- Layout: search, results, info, installed, sources, footer; rounded titled borders; focus highlight; themes; keybindings
- **Done when:** the layout looks right at several terminal sizes using fake data.

### Phase 10: TUI wired to the core
**Goal:** the real experience.
- Live search, arrow keys update the info panel, Enter opens the install popup (source picker, Install / Cancel, live log, progress bar, success / failure), remove confirm, fetch checklist, adopt screen, sudo via `app.suspend()`
- **Done when:** search, install, list and remove a dnf app and a Flatpak app work entirely from the TUI.

### Phase 11: Polish and release
**Goal:** something others can install.
- Sources bars and gradients with 256-color fallback, missing-app health check, error messages, first-run flow
- Tests for search and DB, README with demo GIF and benchmark numbers, `pipx` packaging, tag v1.0
- **Done when:** the v1 success criteria below are all true.

---

## 7. V1 success criteria

- Search under 300 ms from a warm cache
- Search, install, list, remove for dnf and Flatpak entirely from the TUI
- `pakko fetch` imports existing apps without changing the system
- A tarball can be adopted, launched, and removed with nothing left behind
- Core logic has automated tests
- Installable with `pipx install pakko`, README with demo GIF

## 8. Out of scope for v1

apt, pacman, Snap, AppImage, update-all, dependency view, other distros, auto-detection of every manual install, password handling inside Pakko.

## 9. Risks

| Risk | Mitigation |
|---|---|
| Tarballs have no standard layout | Heuristics, ask the user when unsure |
| Untrusted tarball code | Never auto-run, show trust warning |
| sudo inside a full-screen app | `app.suspend()` |
| Slow first run | Visible one-time index build |
| Stale cache | 24 h auto-refresh and manual refresh |
| Fetch lists system packages | `.desktop` plus `rpm -qf` filtering |
| Same app in dnf and Flatpak | Show both with a note |
| TUI over-scoping | Phase 9 ships 3 panels first, add the rest later |

## 10. Change log

- Initial version.
