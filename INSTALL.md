# Installation order – TopoToFloor

Follow these steps in order. Test on a **copy** of your Revit model first, never on the live project.

## 1. Prerequisites

- Autodesk Revit **2024 or later**.
- **pyRevit** installed (default IronPython engine is used; no extra packages).
- Windows with write access to `%APPDATA%\pyRevit\Extensions\`.

## 2. Put the extension in place

Copy the whole folder `TopoToFloor.extension` (the one that contains `extension.json`, `TopoToFloor.tab`, and `lib`) to:

```
%APPDATA%\pyRevit\Extensions\TopoToFloor.extension
```

Do **not** copy only the `script.py` file. The button imports `lib\topo_split.py`, so the `lib` folder must sit next to `TopoToFloor.tab`.

Final layout:

```
%APPDATA%\pyRevit\Extensions\TopoToFloor.extension\
├── extension.json
├── lib\
│   └── topo_split.py
└── TopoToFloor.tab\
    └── Toposolid.panel\
        └── Toposolid to Floor.pushbutton\
            └── script.py
```

## 3. Load it in Revit

1. Open Revit (or close and reopen it if it was already open).
2. Open the **pyRevit** tab → **Reload** (or restart Revit).
3. The tab **TopoToFloor** appears with the panel **Toposolid** and the button **Toposolid to Floor**.

## 4. Check the install

- The button appears without errors in the pyRevit output window.
- If the button is missing, check that `extension.json` is directly inside `TopoToFloor.extension`, and that the folder names match exactly.

## 5. Run the offline tests (optional, needs Python 3 on Windows)

From the repository folder:

```powershell
py -m unittest tests.test_topo_split
```

All tests should pass. These tests check only the 2D split logic in `lib\topo_split.py`. They do not run Revit.

## 6. First run in Revit (on a copy)

Follow the test protocol in [README.md](README.md#test-protocol-run-on-a-copy-not-the-live-project), starting with the flat-top test.

## Updating an installed copy

When you change files in this repository, copy the updated `TopoToFloor.extension` folder over the installed one, then press **Reload** in pyRevit.
