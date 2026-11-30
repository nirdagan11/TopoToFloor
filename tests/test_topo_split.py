# -*- coding: utf-8 -*-
"""Offline tests for lib/topo_split.py. Run:  py -m unittest tests.test_topo_split  (from the project folder)."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "TopoToFloor.extension", "lib"))

import topo_split as ts   # noqa: E402

SQUARE = [(0, 0), (10, 0), (10, 10), (0, 10)]
BIG = 1000.0


def vcut(x):
    """Vertical cut line at x, extended far past the square."""
    return ((x, -BIG), (x, BIG))


def hcut(y):
    return ((-BIG, y), (BIG, y))


def total_area(zones):
    s = 0.0
    for z in zones:
        s += abs(ts.area2(z['outer'])) / 2.0
        for h in z['holes']:
            s -= abs(ts.area2(h)) / 2.0
    return s


class SplitTests(unittest.TestCase):

    def test_no_cut_gives_one_zone(self):
        zones = ts.split_region(SQUARE, [], [])
        self.assertEqual(len(zones), 1)
        self.assertAlmostEqual(total_area(zones), 100.0, places=6)

    def test_one_cut_in_half(self):
        zones = ts.split_region(SQUARE, [], [vcut(5)])
        self.assertEqual(len(zones), 2)
        areas = sorted(abs(ts.area2(z['outer'])) / 2.0 for z in zones)
        self.assertAlmostEqual(areas[0], 50.0, places=6)
        self.assertAlmostEqual(areas[1], 50.0, places=6)

    def test_two_cuts_make_four_zones(self):
        zones = ts.split_region(SQUARE, [], [vcut(3), hcut(6)])
        self.assertEqual(len(zones), 4)
        areas = sorted(round(abs(ts.area2(z['outer'])) / 2.0, 6) for z in zones)
        self.assertEqual(areas, [12.0, 18.0, 28.0, 42.0])
        self.assertAlmostEqual(total_area(zones), 100.0, places=6)

    def test_zones_are_counter_clockwise(self):
        zones = ts.split_region(SQUARE, [], [vcut(5)])
        for z in zones:
            self.assertGreater(ts.area2(z['outer']), 0)

    def test_hole_is_kept_in_its_zone(self):
        hole = [(2, 2), (4, 2), (4, 4), (2, 4)]         # 2x2 opening, left of the cut
        zones = ts.split_region(SQUARE, [hole], [vcut(6)])
        self.assertEqual(len(zones), 2)
        with_hole = [z for z in zones if len(z['holes']) == 1]
        self.assertEqual(len(with_hole), 1)
        # total = 100 - 4 (hole); left zone is x 0..6 minus hole = 56, right = 40
        self.assertAlmostEqual(total_area(zones), 96.0, places=6)
        left = [z for z in zones if len(z['holes']) == 1][0]
        self.assertAlmostEqual(abs(ts.area2(left['outer'])) / 2.0 - abs(ts.area2(left['holes'][0])) / 2.0,
                               56.0, places=6)

    def test_cut_through_hole_splits_around_it(self):
        hole = [(4, 4), (6, 4), (6, 6), (4, 6)]
        zones = ts.split_region(SQUARE, [hole], [vcut(5)])
        self.assertEqual(len(zones), 2)
        self.assertAlmostEqual(total_area(zones), 96.0, places=6)

    def test_l_shape_cut_across_notch(self):
        L = [(0, 0), (10, 0), (10, 4), (4, 4), (4, 10), (0, 10)]   # area = 64
        zones = ts.split_region(L, [], [hcut(2)])
        self.assertEqual(len(zones), 2)
        self.assertAlmostEqual(total_area(zones), 64.0, places=6)

    def test_short_cut_that_does_not_reach_edge_does_not_split(self):
        zones = ts.split_region(SQUARE, [], [((5, 2), (5, 8))])
        # a segment from the inside can only be kept as a line inside the zone:
        # no crossing with the outline -> the zone is not divided
        self.assertEqual(len(zones), 1)
        self.assertAlmostEqual(total_area(zones), 100.0, places=6)

    def test_cut_outside_region_is_ignored(self):
        zones = ts.split_region(SQUARE, [], [vcut(20)])
        self.assertEqual(len(zones), 1)


class SharedEdgeTests(unittest.TestCase):

    def test_neighbours_sample_identical_points_on_shared_edge(self):
        zones = ts.split_region(SQUARE, [], [vcut(5)])
        left = [z for z in zones if max(p[0] for p in z['outer']) < 5.01][0]
        right = [z for z in zones if min(p[0] for p in z['outer']) > 4.99][0]
        shared = [p for p in ts.loop_points(left['outer'], 0.7) if abs(p[0] - 5.0) < 1e-9]
        shared2 = [p for p in ts.loop_points(right['outer'], 0.7) if abs(p[0] - 5.0) < 1e-9]
        self.assertEqual(sorted(shared), sorted(shared2))
        self.assertGreater(len(shared), 2)

    def test_sample_edge_spacing(self):
        pts = ts.sample_edge((0, 0), (10, 0), 2.0)
        self.assertEqual(len(pts), 6)                  # 0,2,4,6,8,10
        self.assertAlmostEqual(pts[-1][0], 10.0, places=9)


def square_tris(x0, y0, x1, y1):
    """Two triangles covering the rectangle x0..x1, y0..y1."""
    a, b, c, d = (x0, y0), (x1, y0), (x1, y1), (x0, y1)
    return [(a, b, c), (a, c, d)]


class FootprintTests(unittest.TestCase):

    def test_footprint_inside_outline_clips_to_footprint(self):
        tris = square_tris(2, 2, 8, 8)                   # 6 x 6 = 36
        zones = ts.split_inside_footprint(SQUARE, [], [], tris)
        self.assertEqual(len(zones), 1)
        self.assertAlmostEqual(total_area(zones), 36.0, places=6)

    def test_footprint_touching_outline_edges(self):
        tris = square_tris(0, 0, 8, 10)                  # 8 x 10 = 80
        zones = ts.split_inside_footprint(SQUARE, [], [], tris)
        self.assertEqual(len(zones), 1)
        self.assertAlmostEqual(total_area(zones), 80.0, places=6)

    def test_beam_crossing_footprint_gives_two_zones(self):
        tris = square_tris(2, 2, 8, 8)
        zones = ts.split_inside_footprint(SQUARE, [], [vcut(5)], tris)
        self.assertEqual(len(zones), 2)
        self.assertAlmostEqual(total_area(zones), 36.0, places=6)
        for z in zones:
            self.assertAlmostEqual(abs(ts.area2(z['outer'])) / 2.0, 18.0, places=6)

    def test_beam_outside_footprint_changes_nothing(self):
        tris = square_tris(2, 2, 8, 8)
        zones = ts.split_inside_footprint(SQUARE, [], [vcut(1)], tris)
        self.assertEqual(len(zones), 1)
        self.assertAlmostEqual(total_area(zones), 36.0, places=6)

    def test_footprint_boundary_edges(self):
        tris = square_tris(2, 2, 8, 8)
        self.assertEqual(len(ts.footprint_segments(tris)), 4)


class MeshOutlineTests(unittest.TestCase):
    """A Toposolid base is a mesh of many triangles: the outline is the boundary
    of the mesh, not one face. Triangles are 2D (x, y) tuples."""

    def test_fan_of_four_triangles_gives_square_outline(self):
        c = (5.0, 5.0)
        corners = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
        tris = [(c, corners[i], corners[(i + 1) % 4]) for i in range(4)]
        res = ts.outline_from_triangles(tris)
        self.assertIsNotNone(res)
        outer, holes = res
        self.assertEqual(len(outer), 4)
        self.assertEqual(holes, [])
        self.assertAlmostEqual(abs(ts.area2(outer)) / 2.0, 100.0, places=6)

    def test_ring_of_triangles_gives_outer_and_hole(self):
        tris = [
            ((0, 0), (10, 0), (7, 3)), ((0, 0), (7, 3), (3, 3)),
            ((10, 0), (10, 10), (7, 7)), ((10, 0), (7, 7), (7, 3)),
            ((10, 10), (0, 10), (3, 7)), ((10, 10), (3, 7), (7, 7)),
            ((0, 10), (0, 0), (3, 3)), ((0, 10), (3, 3), (3, 7)),
        ]
        outer, holes = ts.outline_from_triangles(tris)
        self.assertEqual(len(holes), 1)
        self.assertAlmostEqual(abs(ts.area2(outer)) / 2.0, 100.0, places=6)
        self.assertAlmostEqual(abs(ts.area2(holes[0])) / 2.0, 16.0, places=6)

    def test_outline_does_not_depend_on_triangle_order_or_winding(self):
        c = (5.0, 5.0)
        corners = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
        tris = [(corners[(i + 1) % 4], c, corners[i]) for i in (2, 0, 3, 1)]
        outer, holes = ts.outline_from_triangles(tris)
        self.assertEqual(len(outer), 4)
        self.assertAlmostEqual(abs(ts.area2(outer)) / 2.0, 100.0, places=6)

    def test_weld_closes_a_hairline_gap_between_faces(self):
        # two triangles of a square; the shared corner differs by 1e-7 (a mesh gap)
        tris = [((0.0, 0.0), (10.0, 0.0), (10.0, 10.0)),
                ((0.0, 0.0), (10.0 + 1e-7, 10.0), (0.0, 10.0))]
        outer, holes = ts.outline_from_triangles(tris, weld_tol=1e-3)
        self.assertEqual(len(outer), 4)
        self.assertEqual(holes, [])
        self.assertAlmostEqual(abs(ts.area2(outer)) / 2.0, 100.0, places=4)

    def test_single_triangle_is_its_own_outline(self):
        outer, holes = ts.outline_from_triangles([((0, 0), (4, 0), (0, 3))])
        self.assertEqual(len(outer), 3)
        self.assertAlmostEqual(abs(ts.area2(outer)) / 2.0, 6.0, places=6)


class SnapTests(unittest.TestCase):
    """Outline points on or just outside the top surface take the nearest top height."""

    def setUp(self):
        # sloped triangle: z rises along x, 0 at x=0 to 10 at x=10
        self.T = ((0.0, 0.0, 0.0), (10.0, 0.0, 10.0), (0.0, 10.0, 0.0))

    def test_point_inside_gets_interpolated_height(self):
        self.assertAlmostEqual(ts.height_in_tri3(self.T, 5.0, 0.0), 5.0, places=9)
        self.assertEqual(ts.snap_height([self.T], 5.0, 0.0, 1.0), (5.0, 0.0))

    def test_point_just_outside_edge_snaps_to_edge_height(self):
        # 1e-5 beyond the sloped edge: strict test fails, snap returns the edge height
        self.assertIsNone(ts.height_in_tri3(self.T, 5.0 + 1e-5, 5.0 + 1e-5))
        z, d = ts.snap_height([self.T], 5.0 + 1e-5, 5.0 + 1e-5, 1.0)
        self.assertAlmostEqual(z, 5.0, places=4)
        self.assertLess(d, 1e-4)

    def test_corner_point_gets_corner_height(self):
        T = ((0.0, 0.0, 1.0), (10.0, 0.0, 3.0), (0.0, 10.0, 2.0))
        z, d = ts.snap_height([T], -1e-6, -1e-6, 1.0)
        self.assertAlmostEqual(z, 1.0, places=5)

    def test_projection_on_edge_interpolates_along_edge(self):
        T = ((0.0, 0.0, 0.0), (10.0, 0.0, 4.0), (0.0, 10.0, 0.0))
        z, d = ts.snap_height([T], 5.0, -1.0, 2.0)
        self.assertAlmostEqual(z, 2.0, places=9)
        self.assertAlmostEqual(d, 1.0, places=9)

    def test_nearest_triangle_wins(self):
        near = ((0.0, 0.0, 7.0), (1.0, 0.0, 7.0), (0.0, 1.0, 7.0))
        far = ((100.0, 100.0, 1.0), (101.0, 100.0, 1.0), (100.0, 101.0, 1.0))
        z, d = ts.snap_height([far, near], 2.0, 2.0, 10.0)
        self.assertAlmostEqual(z, 7.0, places=9)

    def test_point_far_away_is_not_snapped(self):
        self.assertIsNone(ts.snap_height([self.T], 50.0, 50.0, 1.0))


if __name__ == "__main__":
    unittest.main()
