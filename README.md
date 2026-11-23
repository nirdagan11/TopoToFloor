# TopoToFloor – pyRevit extension

Copies the **top surface** of Toposolid(s) from a **linked** Revit model into a **Floor** in the current model. The Floor follows the sloped surface through Slab Shape points (Modify Sub-Elements). Thickness and offset are set by you afterwards.

## Files

```
TopoToFloor.extension/
├── extension.json
└── TopoToFloor.tab/
    └── Toposolid.panel/
        └── Toposolid to Floor.pushbutton/
            └── script.py
```

A copy is installed at `%APPDATA%\pyRevit\Extensions\TopoToFloor.extension`.

## Install / update

1. Keep the folder `TopoToFloor.extension` in `%APPDATA%\pyRevit\Extensions\` (or any folder added as an extension path in pyRevit settings).
2. In Revit: pyRevit tab → **Reload** (or restart Revit). The tab **TopoToFloor** appears with the button **Toposolid to Floor**.

Requires Revit **2024 or later**. Works with pyRevit's default IronPython engine.

## How to use

1. Click **Toposolid to Floor**.
2. Pick one or more **Toposolids inside the linked model**, then press **Finish**.
3. Enter the **sampling tolerance** in mm (default 500).
4. Choose a **Floor type** from the list of types that exist in the current model. The new Floor uses that type. No existing Floor is needed or changed.
5. A summary reports, per Toposolid, how many top-surface points were found, how many were kept after sampling, and how many were added or rejected.
6. Set the Floor's **thickness** and **offset** yourself.

## What it does

- Triangulates the Toposolid's **upward-facing** faces (the top surface). Vertical sides and the base are skipped.
- Transforms the points with the link's total transform into the host model.
- **Samples** the points: one point per XY cell of size = tolerance. The tolerance is the maximum horizontal spacing, so smaller values follow the surface more closely but create more points.
- Uses the Toposolid's **flat base outline** as the Floor's boundary (holes become openings). The outline is placed on the nearest level at or below the lowest top point.
- Adds each sampled point to the Floor's **Slab Shape** (`SlabShapeEditor`), so the Floor takes the sloped shape. Points outside the outline are rejected by Revit and counted.
- All of it runs in **one transaction** (one undo step). Warnings are suppressed; errors are reported per Toposolid.

## Known limits (please review)

- **Unverified API path:** the Autodesk reference documents `SlabShapeEditor` for Toposolid and Floor, but a forum thread reports that Floor slab-shape points cannot be edited through the API. If Revit reports that the Floor's slab shape cannot be edited, this approach is blocked and an alternative is needed.
- The Floor is **not edited in place**. A new Floor is created.
- Sampling error: the top surface is approximated by the sampled points. Between points, Revit interpolates, so the surface can differ from the Toposolid by up to about the tolerance times the slope.
- Only the flat base outline is used as the boundary. Points on the top surface that lie outside it are lost.
- **Not yet run inside Revit.** Only the Python syntax has been checked. The API calls were checked against Autodesk's API reference, not against a live model.

## Test protocol (run on a copy, not the live project)

1. **Flat top:** a flat Toposolid at +3000 mm. Expect a flat Floor at +3000 mm after the slab shape is applied.
2. **Single slope:** a Toposolid that rises 1000 mm across 10 m. Expect the Floor's high and low corners to match the Toposolid's within the tolerance.
3. **Tolerance:** run the same Toposolid with 2000 mm and 250 mm. The summary should show more sampled points at 250 mm, and the surface error should shrink.
4. **Holes:** a Toposolid with a 1000×1000 mm inner loop. Expect an opening in the Floor.
5. **Rotated link:** rotate the link around Z and shift it. The Floor must line up with the linked Toposolid.
6. **Thickness does not affect the top:** a Toposolid 600 mm thick with a flat top at +3000 mm. The Floor's top must be at +3000 mm, not +3600 mm (the top is used, not the base).
7. **Delete original:** answer No → the original stays. Answer Yes → only the new Floor remains.
8. **Errors:** pick an unloaded link, or a wall in the link. Expect a clear message and no changes.
9. **Undo:** one Ctrl+Z after a run removes all the new Floors.
