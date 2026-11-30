# -*- coding: utf-8 -*-
"""2D planar split of a floor outline by straight cut lines.

Pure Python, no Revit imports: runs in pyRevit (IronPython 2.7) and in CPython,
so it can be tested offline before it touches a model.

Coordinates are plain (x, y) tuples in model units (feet in Revit).
"""
import math

TOL_KEY = 7          # rounding used to merge equal points (decimal places)


# ─────────────────────────── basic geometry ───────────────────────────

def area2(poly):
    """Twice the signed area. Positive = counter-clockwise."""
    s = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return s


def point_in_poly(pt, poly):
    """Ray casting. Points exactly on an edge are not guaranteed either way."""
    x, y = pt
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y):
            xint = xi + (y - yi) * (xj - xi) / (yj - yi)
            if x < xint:
                inside = not inside
        j = i
    return inside


def in_region(pt, outer, holes):
    """Inside the outer loop and outside every hole."""
    if not point_in_poly(pt, outer):
        return False
    for h in holes:
        if point_in_poly(pt, h):
            return False
    return True


def seg_hit(p1, p2, p3, p4):
    """Parameters (t on p1-p2, u on p3-p4) where the two segments cross, or None."""
    x1, y1 = p1
    x2, y2 = p2
    x3, y3 = p3
    x4, y4 = p4
    d = (x2 - x1) * (y4 - y3) - (y2 - y1) * (x4 - x3)
    if abs(d) < 1e-14:
        return None                       # parallel: no crossing point
    t = ((x3 - x1) * (y4 - y3) - (y3 - y1) * (x4 - x3)) / d
    u = ((x3 - x1) * (y2 - y1) - (y3 - y1) * (x2 - x1)) / d
    if -1e-9 <= t <= 1 + 1e-9 and -1e-9 <= u <= 1 + 1e-9:
        return t, u
    return None


def _clean(loop):
    """Drop consecutive duplicate points and a repeated closing point."""
    out = []
    for p in loop:
        p = (float(p[0]), float(p[1]))
        if not out or (abs(out[-1][0] - p[0]) > 1e-12 or abs(out[-1][1] - p[1]) > 1e-12):
            out.append(p)
    if len(out) > 1 and abs(out[0][0] - out[-1][0]) < 1e-12 and abs(out[0][1] - out[-1][1]) < 1e-12:
        out.pop()
    return out


def _left_point(pts):
    """A point just inside the face that lies on the left of the first dart."""
    (x1, y1), (x2, y2) = pts[0], pts[1]
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy)
    eps = min(1e-4, 0.01 * L)
    return ((x1 + x2) / 2.0 - dy / L * eps, (y1 + y2) / 2.0 + dx / L * eps)


# ─────────────────────────── the split ───────────────────────────

def split_region(outer, holes, cuts):
    """Split a region (outer loop with holes) by straight cut segments.

    outer : list of (x, y)           the outline
    holes : list of loops            openings in the outline
    cuts  : list of ((x, y), (x, y)) cut segments, already extended past the outline

    Returns a list of zones. Each zone is {'outer': [(x, y), ...], 'holes': [[...], ...]}.
    Cut segments that leave the region are discarded, so a cut that does not
    reach the outline only splits where it crosses the region.
    """
    outer = _clean(outer)
    holes = [_clean(h) for h in holes]

    # 1) every segment: outline edges and cut segments
    segs = []
    for loop in [outer] + holes:
        n = len(loop)
        for i in range(n):
            segs.append((loop[i], loop[(i + 1) % n], False))
    for a, b in cuts:
        segs.append(((float(a[0]), float(a[1])), (float(b[0]), float(b[1])), True))

    # 2) crossing points on every segment
    splits = [[(0.0, segs[i][0]), (1.0, segs[i][1])] for i in range(len(segs))]
    for i in range(len(segs)):
        p1, p2, c1 = segs[i]
        for j in range(i + 1, len(segs)):
            p3, p4, c2 = segs[j]
            if not (c1 or c2):
                continue                  # two outline edges never cross each other
            hit = seg_hit(p1, p2, p3, p4)
            if hit is None:
                continue
            t, u = hit
            pt = (p1[0] + t * (p2[0] - p1[0]), p1[1] + t * (p2[1] - p1[1]))
            splits[i].append((t, pt))
            splits[j].append((u, pt))

    # 3) graph nodes and edges
    node_of = {}
    coords = []

    def nid(pt):
        key = (round(pt[0], TOL_KEY), round(pt[1], TOL_KEY))
        if key not in node_of:
            node_of[key] = len(coords)
            coords.append(pt)
        return node_of[key]

    edges = set()
    for i in range(len(segs)):
        p1, p2, is_cut = segs[i]
        pts = sorted(splits[i], key=lambda s: s[0])
        prev = None
        for t, pt in pts:
            cur = nid(pt)
            if prev is not None and cur != prev:
                if is_cut:
                    a, b = coords[prev], coords[cur]
                    mid = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0)
                    if not in_region(mid, outer, holes):
                        prev = cur
                        continue          # piece of the cut outside the region
                edges.add((min(prev, cur), max(prev, cur)))
            prev = cur

    # 4) faces: walk the planar graph keeping the face on the left
    adj = {}
    for a, b in edges:
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    for v in adj:
        ox, oy = coords[v]
        adj[v].sort(key=lambda w: math.atan2(coords[w][1] - oy, coords[w][0] - ox))

    visited = set()
    cycles = []
    for a in adj:
        for b in adj[a]:
            if (a, b) in visited:
                continue
            cyc = []
            u, v = a, b
            while (u, v) not in visited:
                visited.add((u, v))
                cyc.append(u)
                nb = adj[v]
                idx = nb.index(u)
                w = nb[(idx - 1) % len(nb)]          # next neighbour clockwise from u
                u, v = v, w
            cycles.append([coords[c] for c in cyc])

    positive, negative = [], []
    for pts in cycles:
        a2 = area2(pts)
        if abs(a2) < 1e-12:
            continue
        if a2 > 0:
            positive.append(pts)          # bounded face, counter-clockwise
        else:
            negative.append(pts)          # hole boundary of a face, or outside

    # 5) zones = bounded faces inside the region
    zones = []
    for pts in positive:
        if in_region(_left_point(pts), outer, holes):
            zones.append({'outer': pts, 'holes': []})

    # 6) a clockwise cycle belongs to the zone on its left (that zone's hole)
    for pts in negative:
        lp = _left_point(pts)
        for z in zones:
            if point_in_poly(lp, z['outer']):
                z['holes'].append(pts)
                break

    return zones


# ─────────────────────────── sampling ───────────────────────────

def _t_on_segment(q, p1, p2, tol=1e-7):
    """Parameter t in (0, 1) if point q lies on segment p1-p2 (not at its ends), else None."""
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    L2 = dx * dx + dy * dy
    if L2 < 1e-18:
        return None
    t = ((q[0] - p1[0]) * dx + (q[1] - p1[1]) * dy) / L2
    if t <= 1e-9 or t >= 1 - 1e-9:
        return None
    px, py = p1[0] + t * dx, p1[1] + t * dy
    if (px - q[0]) ** 2 + (py - q[1]) ** 2 > tol * tol:
        return None
    return t


def footprint_segments(triangles):
    """Boundary of the union of 2D triangles: edges used by exactly one triangle."""
    count = {}
    first = {}
    for tri in triangles:
        a, b, c = tri
        for p, q in ((a, b), (b, c), (c, a)):
            kp = (round(p[0], TOL_KEY), round(p[1], TOL_KEY))
            kq = (round(q[0], TOL_KEY), round(q[1], TOL_KEY))
            k = (min(kp, kq), max(kp, kq))
            count[k] = count.get(k, 0) + 1
            if k not in first:
                first[k] = (p, q)
    return [first[k] for k in count if count[k] == 1]


def _key(p):
    return (round(p[0], TOL_KEY), round(p[1], TOL_KEY))


def weld_segments(segs, tol):
    """Merge segment endpoints closer than tol, and drop duplicate and zero-length
    segments. Mesh edges from neighbouring faces often differ by a few micrometres."""
    if tol <= 0:
        return segs
    reps = []
    grid = {}

    def rep_of(p):
        gx = int(math.floor(p[0] / tol))
        gy = int(math.floor(p[1] / tol))
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                for k in grid.get((gx + i, gy + j), []):
                    q = reps[k]
                    if math.hypot(q[0] - p[0], q[1] - p[1]) <= tol:
                        return q
        reps.append(p)
        grid.setdefault((gx, gy), []).append(len(reps) - 1)
        return p

    out = []
    seen = set()
    for a, b in segs:
        a, b = rep_of(a), rep_of(b)
        if a == b:
            continue
        k = tuple(sorted([_key(a), _key(b)]))
        if k in seen:
            continue
        seen.add(k)
        out.append((a, b))
    return out


def prune_spurs(segs):
    """Remove dangling segments (a point used by one segment only), repeatedly.
    A spur would make a loop touch itself."""
    segs = list(segs)
    while True:
        deg = {}
        for a, b in segs:
            deg[_key(a)] = deg.get(_key(a), 0) + 1
            deg[_key(b)] = deg.get(_key(b), 0) + 1
        kept = [(a, b) for a, b in segs if deg[_key(a)] > 1 and deg[_key(b)] > 1]
        if len(kept) == len(segs):
            return segs
        segs = kept


def boundary_cycles(segs):
    """Closed walks around the planar graph of segments, keeping the face on one side.
    Each walk leaves a point by the next segment around it, so a point where two parts
    of the boundary touch does not send the walk into the wrong part."""
    adj = {}
    coords = {}
    for a, b in segs:
        ka, kb = _key(a), _key(b)
        coords[ka] = a
        coords[kb] = b
        adj.setdefault(ka, []).append(kb)
        adj.setdefault(kb, []).append(ka)
    for v in adj:
        ox, oy = coords[v]
        adj[v].sort(key=lambda w: math.atan2(coords[w][1] - oy, coords[w][0] - ox))
    visited = set()
    cycles = []
    for a in adj:
        for b in adj[a]:
            if (a, b) in visited:
                continue
            cyc = []
            u, v = a, b
            while (u, v) not in visited:
                visited.add((u, v))
                cyc.append(coords[u])
                nb = adj[v]
                w = nb[(nb.index(u) - 1) % len(nb)]
                u, v = v, w
            if len(cyc) >= 3:
                cycles.append(cyc)
    return cycles


def outline_from_triangles(triangles, weld_tol=0.0, min_hole_area=0.0):
    """Outline and holes of a Toposolid base given as 2D triangles (a mesh, not one face).
    weld_tol: endpoints closer than this are the same point (model units).
    min_hole_area: clockwise loops inside the outline smaller than this are ignored.
    Returns (outer, holes) with the outer loop counter-clockwise, or None."""
    segs = prune_spurs(weld_segments(footprint_segments(triangles), weld_tol))
    cycles = [c for c in boundary_cycles(segs) if abs(area2(c)) > 1e-12]
    outers = [c for c in cycles if area2(c) < 0]          # clockwise walks
    if not outers:
        return None
    outer_walk = max(outers, key=lambda c: abs(area2(c)))
    outer = list(reversed(outer_walk))                     # counter-clockwise
    holes = []
    for c in outers:
        if c is outer_walk:
            continue
        if abs(area2(c)) / 2.0 >= min_hole_area and point_in_poly(c[0], outer):
            holes.append(list(reversed(c)))
    return outer, holes


def point_in_triangles(pt, triangles):
    """True if pt is inside (or on) any of the 2D triangles."""
    x, y = pt
    for (a, b, c) in triangles:
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-14:
            continue
        l1 = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / d
        l2 = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / d
        l3 = 1.0 - l1 - l2
        if l1 >= -1e-9 and l2 >= -1e-9 and l3 >= -1e-9:
            return True
    return False


def drop_short(loop, min_edge):
    """Remove points closer than min_edge to the previous kept point.
    Revit refuses curves shorter than its tolerance, so near-duplicate points
    (e.g. a cut crossing an outline corner) are merged."""
    if min_edge <= 0 or len(loop) < 4:
        return loop
    out = [loop[0]]
    for p in loop[1:]:
        q = out[-1]
        if math.hypot(p[0] - q[0], p[1] - q[1]) >= min_edge:
            out.append(p)
    while len(out) > 3 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) < min_edge:
        out.pop()
    return out


def split_inside_footprint(outer, holes, cuts, triangles, min_area=0.0, min_edge=0.0):
    """Split by the cuts AND the footprint boundary, then keep only the zones
    whose area lies inside the footprint (where the Toposolid top exists).
    Zones smaller than min_area (same units as the outline squared) are dropped:
    they are the millimetre-wide slivers between the top edge and the outline.
    triangles: list of ((x, y), (x, y), (x, y)) covering the top surface."""
    fp = footprint_segments(triangles)
    zones = split_region(outer, holes, list(cuts) + fp)
    kept = []
    for z in zones:
        if abs(area2(z['outer'])) / 2.0 < min_area:
            continue
        if point_in_triangles(_left_point(z['outer']), triangles):
            z['outer'] = drop_short(z['outer'], min_edge)
            z['holes'] = [drop_short(h, min_edge) for h in z['holes']]
            kept.append(z)
    return kept


def sample_edge(a, b, spacing):
    """Points along a->b every `spacing`, both ends included.
    Canonical direction (lower point first), so two zones sharing an edge get
    exactly the same points."""
    if b < a:
        a, b = b, a
    L = math.hypot(b[0] - a[0], b[1] - a[1])
    n = max(1, int(math.ceil(L / spacing)))
    return [(a[0] + (b[0] - a[0]) * k / float(n), a[1] + (b[1] - a[1]) * k / float(n))
            for k in range(n + 1)]


def closest_on_segment3(p, q, x, y):
    """(distance in XY, height) of the point on 3D segment p-q closest to (x, y).
    p and q are (x, y, z) tuples."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 < 1e-24 else ((x - p[0]) * dx + (y - p[1]) * dy) / L2
    t = max(0.0, min(1.0, t))
    px, py = p[0] + t * dx, p[1] + t * dy
    return math.hypot(x - px, y - py), p[2] + t * (q[2] - p[2])


def height_in_tri3(T, x, y, eps=-1e-9):
    """Height of 3D triangle T (three (x, y, z) tuples) at (x, y), or None outside it."""
    (ax, ay, az), (bx, by, bz), (cx, cy, cz) = T
    d = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
    if abs(d) < 1e-12:
        return None
    l1 = ((by - cy) * (x - cx) + (cx - bx) * (y - cy)) / d
    l2 = ((cy - ay) * (x - cx) + (ax - cx) * (y - cy)) / d
    l3 = 1.0 - l1 - l2
    if l1 < eps or l2 < eps or l3 < eps:
        return None
    return l1 * az + l2 * bz + l3 * cz


def closest_on_tri3(T, x, y):
    """(distance in XY, height) of the point on triangle T closest to (x, y)."""
    z = height_in_tri3(T, x, y)
    if z is not None:
        return 0.0, z
    a, b, c = T
    best = None
    for p, q in ((a, b), (b, c), (c, a)):
        hit = closest_on_segment3(p, q, x, y)
        if best is None or hit[0] < best[0]:
            best = hit
    return best


def snap_height(tris, x, y, max_dist):
    """Height of the nearest point of the triangles (three (x, y, z) tuples each)
    to (x, y), if it lies within max_dist in XY. Returns (height, distance) or None.
    Used for outline points that sit on, or just outside, the edge of the top surface."""
    best = None
    for T in tris:
        d, z = closest_on_tri3(T, x, y)
        if best is None or d < best[1]:
            best = (z, d)
    if best is None or best[1] > max_dist:
        return None
    return best


def loop_points(loop, spacing):
    """All sampled points on a closed loop (duplicates removed by key)."""
    out = []
    seen = set()
    n = len(loop)
    for i in range(n):
        for p in sample_edge(loop[i], loop[(i + 1) % n], spacing):
            k = (round(p[0], TOL_KEY), round(p[1], TOL_KEY))
            if k not in seen:
                seen.add(k)
                out.append(p)
    return out
