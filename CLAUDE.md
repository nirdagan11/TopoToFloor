# Instructions for Claude (and other coding agents) in this repository

## What this project is

A pyRevit extension (`TopoToFloor.extension`) that copies the top surface of Toposolids from a linked Revit model into Floor elements, with slope set through Slab Shape points. Pure-Python helper logic lives in `TopoToFloor.extension/lib/topo_split.py` so it can be tested without Revit.

## Rules

- **Never touch real Revit project files.** Models (`*.rvt`, `*.rfa`) are not in this repository and must not be opened, saved, or synced by automated steps. Revit work happens only on copies, and only after the user agrees to the test.
- The button script (`script.py`) runs under **IronPython 2.7** inside pyRevit. Do not use Python 3-only syntax (f-strings, `print` as a function without import, type hints) in files under `TopoToFloor.extension`.
- Keep `lib/topo_split.py` free of Revit imports, so `tests/` keeps running in CPython.
- Explain Revit behaviour in terms of the Revit API calls used. If the API call is unverified, say so in the code comments or the README.
- Report test results faithfully: if a test fails, show the failure, do not claim success.

## Tests

```powershell
py -m unittest tests.test_topo_split
```

Run from the repository root. All tests must pass before a commit that changes `lib/topo_split.py`.

## Installation

See [INSTALL.md](INSTALL.md) for the install order. The installed copy lives in `%APPDATA%\pyRevit\Extensions\TopoToFloor.extension`. After editing files here, the installed copy must be refreshed by copying the folder again, then reloading pyRevit.

## Branches and updates

Use the helper scripts in `scripts/`:

- `scripts\new-branch.ps1 -Name <short-name>`: checks that the working tree is clean, updates `main` from GitHub, creates a branch `<short-name>` from it, and pushes it with upstream tracking.
- `scripts\update-branch.ps1`: fetches GitHub and brings the current branch up to date with `origin/main` (rebase by default).

Do not commit to `main` directly. Do not force-push a shared branch.

## Commits

- Commit only files in this repository. Never commit `.rvt`, `.rfa`, `.bak`, or anything under `%APPDATA%`.
- Write short imperative commit messages, for example `Add beam splitting to floor zones`.
