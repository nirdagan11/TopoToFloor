# -*- coding: utf-8 -*-
__title__   = "Toposolid\nto Floor\n(active model)"
__version__ = "Version = 3.0 (active model)"
__doc__     = u"""Version = 3.0 (active model)
_____________________________________________________________________
Description:
Copies the TOP surface of Toposolid(s) from the ACTIVE model into Floors
in the current model. Same as the linked-model button, but the Toposolid
is picked in the current model (not inside a link). The outline is split
by the selected beams, and each zone becomes its own Floor with the same
sloped top. Points on a shared cut line get the same height in both
neighbouring Floors. Thickness and offset are set by the user afterwards.
_____________________________________________________________________
How-to:
-> Click the button
-> Pick one or more Toposolids in the current model (Finish)
-> Pick the beams (Structural Framing) that split the floor (Finish)
   (no beams = one Floor)
-> Enter the sampling tolerance (mm)
-> Choose a Floor type from the list of types in this model
_____________________________________________________________________
Notes:
- Beams are extended past the outline, so each beam cuts the whole floor.
- Tolerance = size of the sampling cell in mm.
"""

# ╦╔╦╗╔═╗╔═╗╦═╗╔╦╗╔═╗
# ║║║║╠═╝║ ║╠╦╝ ║ ╚═╗
# ╩╩ ╩╩  ╚═╝╩╚═ ╩ ╚═╝ IMPORTS
#==================================================
import math

from Autodesk.Revit.DB           import *
from Autodesk.Revit.UI.Selection import ObjectType, ISelectionFilter
from Autodesk.Revit.Exceptions   import OperationCanceledException
from pyrevit                     import forms

# .NET Imports
import clr
clr.AddReference("System")
from System.Collections.Generic import List

# Pure 2D helpers (lib\topo_split.py)
from topo_split import split_region, loop_points, in_region, area2, snap_height, outline_from_triangles

# ╦  ╦╔═╗╦═╗╦╔═╗╔╗ ╦  ╔═╗╔═╗
# ╚╗╔╝╠═╣╠╦╝║╠═╣╠╩╗║  ║╣ ╚═╗
#  ╚╝ ╩ ╩╩╚═╩╩ ╩╚═╝╩═╝╚═╝╚═╝ VARIABLES
#==================================================
uidoc = __revit__.ActiveUIDocument
doc   = uidoc.Document #type: Document
TOL   = 0.001          # ft (Revit internal units)
DEFAULT_TOL_MM = 500.0
EXT_FT = 5000.0        # beams are extended this far past the outline (ft)
INDEX_CELL_FT = 30.0   # bucket size for the Toposolid triangle lookup (ft)
OUTLINE_WELD_MM = 2.0  # base mesh vertices closer than this are the same point (mm)
MAX_SNAP_MM = 1000.0   # outline points outside the top surface take the height of the
                       # nearest top point if they are this close (mm); farther ones are skipped


# ╔═╗╦ ╦╔╗╔╔═╗╔╦╗╦╔═╗╔╗╔╔═╗
# ╠╣ ║ ║║║║║   ║ ║║ ║║║║╚═╗
# ╚  ╚═╝╝╚╝╚═╝ ╩ ╩╚═╝╝╚╝╚═╝
def full_error(ex):
    """Error text for both .NET and IronPython exceptions, with the traceback
    so the failing line is visible. Must be called inside an except block."""
    try:
        head = ex.Message
    except Exception:          # IronPython errors raise a MissingMemberException here
        head = repr(ex)
    try:
        tb = traceback.format_exc().decode("utf-8", "replace")
    except Exception:
        tb = u""
    return u"{}: {}\n{}".format(type(ex).__name__, head, tb)


def mm_to_ft(mm):
    return UnitUtils.ConvertToInternalUnits(mm, UnitTypeId.Millimeters)


def collect_solids(geo, out):
    """Recursively collect Solids from a GeometryElement (handles instances)."""
    for g in geo:
        if isinstance(g, Solid):
            out.append(g)
        elif isinstance(g, GeometryInstance):
            collect_solids(g.GetInstanceGeometry(), out)
        elif isinstance(g, GeometryElement):
            collect_solids(g, out)
    return out


def get_toposolid_solids(topo):
    opt = Options()
    opt.DetailLevel = ViewDetailLevel.Fine
    geo = topo.get_Geometry(opt)
    if geo is None:
        return []
    return [s for s in collect_solids(geo, []) if s.Volume > 0]


def bottom_triangles(solids, xf):
    """All downward-facing triangles of the Toposolid base, in host XY.
    The base is a mesh of many faces at different heights (not one flat face),
    so the outline is built from all of them (see topo_split.outline_from_triangles)."""
    tris = []
    for solid in solids:
        for face in solid.Faces:
            bb = face.GetBoundingBox()
            mid = UV((bb.Min.U + bb.Max.U) / 2.0, (bb.Min.V + bb.Max.V) / 2.0)
            if xf.OfVector(face.ComputeNormal(mid)).Z > -0.5:
                continue
            mesh = face.Triangulate()
            if mesh is None:
                continue
            verts = mesh.Vertices
            for i in range(mesh.NumTriangles):
                tri = mesh.get_Triangle(i)
                pts = []
                for k in range(3):
                    h = xf.OfPoint(verts[int(tri.get_Index(k))])
                    pts.append((h.X, h.Y))
                tris.append(tuple(pts))
    return tris


def beam_cuts(beams):
    """Each beam as a long segment (both ends pushed EXT_FT past its ends)."""
    cuts = []
    for b in beams:
        lc = b.Location
        if not isinstance(lc, LocationCurve):
            continue
        c = lc.Curve
        p = c.GetEndPoint(0)
        q = c.GetEndPoint(1)
        dx, dy = q.X - p.X, q.Y - p.Y
        L = math.hypot(dx, dy)
        if L < TOL:
            continue
        ux, uy = dx / L, dy / L
        cuts.append(((p.X - ux * EXT_FT, p.Y - uy * EXT_FT),
                     (q.X + ux * EXT_FT, q.Y + uy * EXT_FT)))
    return cuts


def top_triangles(solids, xf):
    """Triangles of the Toposolid TOP faces only, in host coordinates.
    A face is chosen by its normal (Z >= 0.5), not by triangle winding: vertical side
    faces also have triangles whose winding looks upward, and their bottom vertices
    (base height) were taken as the top height at the outline (tested with revit-mcp)."""
    tris = []
    for solid in solids:
        for face in solid.Faces:
            bb = face.GetBoundingBox()
            mid = UV((bb.Min.U + bb.Max.U) / 2.0, (bb.Min.V + bb.Max.V) / 2.0)
            if xf.OfVector(face.ComputeNormal(mid)).Z < 0.5:
                continue
            mesh = face.Triangulate()
            if mesh is None:
                continue
            verts = mesh.Vertices
            for i in range(mesh.NumTriangles):
                tri = mesh.get_Triangle(i)
                a = xf.OfPoint(verts[int(tri.get_Index(0))])
                b = xf.OfPoint(verts[int(tri.get_Index(1))])
                c = xf.OfPoint(verts[int(tri.get_Index(2))])
                tris.append((a, b, c))
    return tris


def build_index(tris):
    """Bucket the triangles by XY so a height lookup does not scan them all."""
    grid = {}
    for T in tris:
        xs = [p.X for p in T]
        ys = [p.Y for p in T]
        for i in range(int(math.floor(min(xs) / INDEX_CELL_FT)), int(math.floor(max(xs) / INDEX_CELL_FT)) + 1):
            for j in range(int(math.floor(min(ys) / INDEX_CELL_FT)), int(math.floor(max(ys) / INDEX_CELL_FT)) + 1):
                grid.setdefault((i, j), []).append(T)
    return grid


def tri_z(T, x, y):
    a, b, c = T
    d = (b.Y - c.Y) * (a.X - c.X) + (c.X - b.X) * (a.Y - c.Y)
    if abs(d) < 1e-12:
        return None
    l1 = ((b.Y - c.Y) * (x - c.X) + (c.X - b.X) * (y - c.Y)) / d
    l2 = ((c.Y - a.Y) * (x - c.X) + (a.X - c.X) * (y - c.Y)) / d
    l3 = 1.0 - l1 - l2
    eps = -1e-9
    if l1 < eps or l2 < eps or l3 < eps:
        return None
    return l1 * a.Z + l2 * b.Z + l3 * c.Z


def top_z(grid, x, y):
    """Height of the Toposolid top at (x, y), or None outside it."""
    key = (int(math.floor(x / INDEX_CELL_FT)), int(math.floor(y / INDEX_CELL_FT)))
    for T in grid.get(key, []):
        z = tri_z(T, x, y)
        if z is not None:
            return z
    return None


def snap_top_z(grid, x, y, max_ft):
    """Height of the nearest Toposolid top point within max_ft (XY), or None.
    Returns (height, distance_ft). Used for outline points that sit on, or a
    hair outside, the edge of the top surface."""
    cx = int(math.floor(x / INDEX_CELL_FT))
    cy = int(math.floor(y / INDEX_CELL_FT))
    r = int(math.ceil(max_ft / INDEX_CELL_FT)) + 1
    cands = []
    seen = set()
    for i in range(cx - r, cx + r + 1):
        for j in range(cy - r, cy + r + 1):
            for T in grid.get((i, j), []):
                k = id(T)
                if k in seen:
                    continue
                seen.add(k)
                cands.append(tuple((p.X, p.Y, p.Z) for p in T))
    return snap_height(cands, x, y, max_ft)


def decimate(points, cell):
    """Keep one point per XY sampling cell. Cell size = tolerance."""
    cells = {}
    for p in points:
        key = (int(math.floor(p.X / cell)), int(math.floor(p.Y / cell)))
        if key not in cells:
            cells[key] = p
    return list(cells.values())


def nearest_level(levels, z):
    """Highest level at or below z. Falls back to the lowest level."""
    below = [l for l in levels if l.Elevation <= z + TOL]
    if below:
        return below[-1]
    return levels[0] if levels else None


def make_loop(pts, z):
    """Closed CurveLoop through 2D points at height z."""
    cl = CurveLoop()
    n = len(pts)
    for i in range(n):
        a = pts[i]
        b = pts[(i + 1) % n]
        cl.Append(Line.CreateBound(XYZ(a[0], a[1], z), XYZ(b[0], b[1], z)))
    return cl


def create_zone_floor(zone, samples, grid, cell, level, floor_type_id):
    """One Floor for one zone. Slab-shape points: the top surface inside the zone,
    plus points along the zone's edges (shared with neighbours, same heights)."""
    pts = []
    for p in samples:
        if in_region((p.X, p.Y), zone['outer'], zone['holes']):
            pts.append((p.X, p.Y, p.Z))
    skipped = 0
    snapped = 0
    snap_max_ft = 0.0
    for loop in [zone['outer']] + zone['holes']:
        for (x, y) in loop_points(loop, cell):
            zz = top_z(grid, x, y)
            if zz is None:
                hit = snap_top_z(grid, x, y, mm_to_ft(MAX_SNAP_MM))
                if hit is None:
                    skipped += 1
                    continue
                zz, dist = hit
                snapped += 1
                snap_max_ft = max(snap_max_ft, dist)
            pts.append((x, y, zz))

    loops = List[CurveLoop]()
    loops.Add(make_loop(zone['outer'], level.Elevation))
    for h in zone['holes']:
        loops.Add(make_loop(h, level.Elevation))

    floor = Floor.Create(doc, loops, floor_type_id, level.Id)
    if floor is None:
        raise Exception(u"Floor לא נוצר")
    doc.Regenerate()

    editor = floor.GetSlabShapeEditor()
    editor.Enable()
    doc.Regenerate()
    if not editor.IsEnabled:
        # Tested: Enable() does nothing for structural floor types.
        doc.Delete(floor.Id)
        raise Exception(u"העורך של Slab Shape לא נפתח ל-Floor מסוג זה. בחר Floor אדריכלי (לא מבני).")

    # Revit API: SlabShapeEditor.DrawPoint(XYZ). AddPoint is not in the Revit 2024 API
    # (checked with revit-mcp: DrawPoint keeps the given Z, AddPoint does not exist).
    added, rejected = 0, 0
    first_err = None
    for (x, y, zz) in pts:
        try:
            editor.DrawPoint(XYZ(x, y, zz))
            added += 1
        except Exception as ex:
            rejected += 1
            if first_err is None:
                first_err = full_error(ex).split(u"\n")[0]
    doc.Regenerate()
    if pts and added == 0:
        # Nothing was placed: the floor would stay flat at the default height. Remove it and report.
        doc.Delete(floor.Id)
        raise Exception(u"לא נוספה אף נקודת Slab Shape (הגובה לא הועבר):\n" + (first_err or u""))
    return floor, len(pts), added, rejected, skipped, snapped, snap_max_ft * 304.8, first_err


def build_zones_for_topo(levels, topo, xf, beams, floor_type_id, cell):
    """Split one Toposolid's outline by the beams and create the zone Floors."""
    solids = get_toposolid_solids(topo)
    if not solids:
        raise Exception(u"ל-Toposolid אין גאומטריה")
    base_tris = bottom_triangles(solids, xf)
    outline = outline_from_triangles(base_tris,
                                     weld_tol=mm_to_ft(OUTLINE_WELD_MM),
                                     min_hole_area=mm_to_ft(1000.0) ** 2)
    if outline is None:
        raise Exception(u"לא נמצא קו מתאר לבסיס ה-Toposolid")
    outer, holes = outline
    zones = split_region(outer, holes, beam_cuts(beams))
    if not zones:
        raise Exception(u"החלוקה לא יצרה אזורים")

    tris = top_triangles(solids, xf)
    if not tris:
        raise Exception(u"לא נמצאו נקודות על המשטח העליון")
    grid = build_index(tris)
    verts = [p for T in tris for p in T]
    samples = decimate(verts, cell)

    level = nearest_level(levels, min(p.Z for p in verts))
    if level is None:
        raise Exception(u"לא נמצאו Levels במודל")

    return zones, grid, samples, level


# ╔═╗╦  ╔═╗╔═╗╔═╗╔═╗╔═╗
# ║  ║  ╠═╣╚═╗╚═╗║╣ ╚═╗
# ╚═╝╩═╝╩ ╩╚═╝╚═╝╚═╝╚═╝ CLASSES
#==================================================
class TypeChoice(object):
    """Wrapper so the type list shows a plain Name (no .Name read on Revit objects)."""
    def __init__(self, name, ft):
        self.Name = name
        self.ft = ft


class BeamFilter(ISelectionFilter):
    def AllowElement(self, element):
        cat = element.Category
        return cat is not None and cat.Id.IntegerValue == int(BuiltInCategory.OST_StructuralFraming)

    def AllowReference(self, reference, point):
        return False


class ToposolidFilter(ISelectionFilter):
    """Only Toposolid elements of the active model can be picked."""
    def AllowElement(self, element):
        return isinstance(element, Toposolid)

    def AllowReference(self, reference, point):
        return False


class WarningSwallower(IFailuresPreprocessor):
    def PreprocessFailures(self, failuresAccessor):
        for failure in failuresAccessor.GetFailureMessages():
            if failure.GetSeverity() == FailureSeverity.Warning:
                failuresAccessor.DeleteWarning(failure)
        return FailureProcessingResult.Continue


# ╔╦╗╔═╗╦╔╗╔
# ║║║╠═╣║║║║
# ╩ ╩╩ ╩╩╝╚╝ MAIN
#==================================================
def main():
    sel = uidoc.Selection

    # 1) Toposolid(s) in the ACTIVE model
    forms.alert(u"בחר TOPOSOLID להעתקה\n\n"
                u"בחר את ה-Toposolid במודל הנוכחי (לא בתוך לינק), "
                u"ואז לחץ Finish.",
                title=u"TopoToFloor")
    try:
        topo_refs = sel.PickObjects(ObjectType.Element, ToposolidFilter(),
                                    u"בחר TOPOSOLID להעתקה (במודל הנוכחי), ואז Finish")
    except OperationCanceledException:
        return

    # 2) Adjacent beams that split the floor (optional)
    forms.alert(u"בחר קורות סמוכות\n\n"
                u"בחר את הקורות במודל הנוכחי שמחלקות את הרצפה (Structural Framing), "
                u"ואז לחץ Finish.\n\n"
                u"אם לא תבחר קורות, תיווצר רצפה אחת בלי חלוקה.",
                title=u"TopoToFloor")
    try:
        beam_refs = sel.PickObjects(ObjectType.Element, BeamFilter(),
                                    u"בחר קורות סמוכות (Structural Framing), ואז Finish")
    except OperationCanceledException:
        return
    beams = [doc.GetElement(r.ElementId) for r in beam_refs]

    # 3) Sampling tolerance
    tol_text = forms.ask_for_string(default=str(int(DEFAULT_TOL_MM)),
                                    prompt=u"טולרנס דגימה (מ\"מ) - גודל תא הדגימה",
                                    title=u"TopoToFloor")
    if not tol_text:
        return
    try:
        tol_mm = float(tol_text)
        if tol_mm <= 0:
            raise ValueError()
    except ValueError:
        forms.alert(u"טולרנס לא תקין: {}".format(tol_text))
        return
    cell = mm_to_ft(tol_mm)

    # 4) Floor type from the types that exist in this model
    choices = []
    for ft in FilteredElementCollector(doc).OfClass(FloorType):
        p = ft.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM)
        name = p.AsString() if p is not None else None
        choices.append(TypeChoice(name or u"Type {}".format(ft.Id.Value), ft))
    if not choices:
        forms.alert(u"לא נמצאו סוגי Floor במודל")
        return
    choices.sort(key=lambda c: c.Name)
    chosen = forms.SelectFromList.show(choices, name_attr="Name",
                                       multiselect=False,
                                       title=u"בחר סוג Floor",
                                       button_name=u"בחר")
    if not chosen:
        return
    floor_type_id = chosen.ft.Id

    # 5) Each picked Toposolid is already in host coordinates: identity transform
    jobs     = []
    messages = []
    for ref in topo_refs:
        topo = doc.GetElement(ref.ElementId)
        if not isinstance(topo, Toposolid):
            messages.append(u"הפריט שנבחר אינו Toposolid")
            continue
        jobs.append((topo, Transform.Identity))

    if not jobs:
        forms.alert(u"לא נבחר Toposolid תקין.\n\n" + u"\n".join(messages))
        return

    levels = sorted(FilteredElementCollector(doc).OfClass(Level),
                    key=lambda l: l.Elevation)

    # 6) Split and create the Floors (one transaction = one undo step)
    report = []
    created = 0
    with Transaction(doc, u"Toposolid to Floor") as t:
        t.Start()
        failOpt = t.GetFailureHandlingOptions()
        failOpt.SetFailuresPreprocessor(WarningSwallower())
        t.SetFailureHandlingOptions(failOpt)

        for topo, xf in jobs:
            try:
                zones, grid, samples, level = build_zones_for_topo(
                    levels, topo, xf, beams, floor_type_id, cell)
                report.append(u"Toposolid {}: אזורים {}, נקודות עליון {}".format(
                    topo.Id.Value, len(zones), len(samples)))
                for i, zone in enumerate(zones):
                    try:
                        floor, n_pts, n_add, n_rej, n_skip, n_snap, snap_mm, first_err = create_zone_floor(
                            zone, samples, grid, cell, level, floor_type_id)
                        created += 1
                        report.append(u"  אזור {}: נוספו {}, נדחו {}, הודבקו לקצה {} (מרחק מקסימלי {:.0f} מ\"מ), נשארו בלי גובה {}".format(
                            i + 1, n_add, n_rej, n_snap, snap_mm, n_skip))
                        if first_err:
                            report.append(u"    שגיאה ראשונה בנקודה שנדחתה: " + first_err)
                    except Exception as ex:
                        messages.append(u"Toposolid {} אזור {}: {}".format(
                            topo.Id.Value, i + 1, full_error(ex)))
            except Exception as ex:
                messages.append(u"Toposolid {}: {}".format(topo.Id.Value, full_error(ex)))

        t.Commit()

    # 7) Report
    msg = u"נוצרו {} Floor(s).".format(created)
    if report:
        msg += u"\n\n" + u"\n".join(report)
    if messages:
        msg += u"\n\nהערות / שגיאות:\n" + u"\n".join(messages)
    forms.alert(msg)


try:
    main()
except Exception as ex:
    forms.alert(u"שגיאה:\n" + full_error(ex))
