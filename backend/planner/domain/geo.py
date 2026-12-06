"""Geometry helpers: pure numpy, no Django, no network."""
import math

import numpy as np

EARTH_RADIUS_MILES = 3958.7613


def haversine_miles(lat1, lon1, lat2, lon2):
    """Great-circle distance in miles (works on numbers or numpy arrays)."""
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dphi, dlmb = p2 - p1, np.radians(lon2) - np.radians(lon1)
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * np.arcsin(np.sqrt(a))


class RouteGeometry:
    """A route line with miles and travel time attached to every point.

    lonlat   list of [lng, lat] from the routing API
    miles    the routing API's own total distance (the line is scaled to match it)
    knots    [(point_index, seconds_since_departure), ...] from the routing API's own steps, so time at any
             mile comes from the route's real travel-time data and not from a straight-line guess
    """

    def __init__(self, lonlat, miles, knots):
        self.pts = np.asarray(lonlat, dtype=float)
        step = haversine_miles(self.pts[:-1, 1], self.pts[:-1, 0], self.pts[1:, 1], self.pts[1:, 0])
        cum = np.concatenate([[0.0], np.cumsum(step)])
        self.cum = cum * (miles / cum[-1]) if cum[-1] > 0 else cum
        self.total_miles = float(miles)
        idx = [min(i, len(self.pts) - 1) for i, _ in knots]
        self.knot_miles = self.cum[idx]
        self.knot_seconds = np.array([s for _, s in knots], dtype=float)

    def point_at(self, mile):
        """(lat, lng) at a distance along the route."""
        return (float(np.interp(mile, self.cum, self.pts[:, 1])),
                float(np.interp(mile, self.cum, self.pts[:, 0])))

    def seconds_at(self, mile):
        """Travel time from the start to this mile, interpolated between the routing API's steps."""
        return float(np.interp(mile, self.knot_miles, self.knot_seconds))

    def sample(self, spacing_miles):
        """Points every `spacing_miles` along the route (always includes the end)."""
        miles = np.arange(0.0, self.total_miles, spacing_miles)
        miles = np.append(miles, self.total_miles)
        return np.column_stack([np.interp(miles, self.cum, self.pts[:, 1]),
                                np.interp(miles, self.cum, self.pts[:, 0])])


def checkpoint_miles(total_miles, interval):
    """Miles of the checkpoints: every `interval` miles, then the destination.

    A regular checkpoint that would land within a mile of the destination is dropped (the destination
    replaces it), so we never show two markers on top of each other.
    """
    miles = [float(m) for m in range(interval, int(math.ceil(total_miles)), interval) if m < total_miles - 1.0]
    miles.append(float(total_miles))
    return miles


def simplify_line(coords, tolerance_deg=0.002):
    """Ramer-Douglas-Peucker: drop points within `tolerance_deg` (~0.14 mile) of the line between kept points.

    coords: list of [lng, lat]. First and last points are always kept. Used only for the shape we send to
    the map; checkpoints and mile markers use the full-resolution line.
    """
    pts = np.asarray(coords, dtype=float)
    n = len(pts)
    if n < 3:
        return pts.tolist()
    keep = np.zeros(n, dtype=bool)
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    while stack:
        a, b = stack.pop()
        if b <= a + 1:
            continue
        seg = pts[b] - pts[a]
        rel = pts[a + 1:b] - pts[a]
        length = np.hypot(*seg)
        if length == 0:
            dist = np.hypot(rel[:, 0], rel[:, 1])
        else:
            dist = np.abs(seg[0] * rel[:, 1] - seg[1] * rel[:, 0]) / length
        far = int(np.argmax(dist))
        if dist[far] > tolerance_deg:
            mid = a + 1 + far
            keep[mid] = True
            stack.extend([(a, mid), (mid, b)])
    return pts[keep].tolist()


def overlap_fraction(a, b, within_miles=2.0):
    """Share of points of line `a` that lie within `within_miles` of line `b` (both are (n, 2) lat/lng samples)."""
    d = haversine_miles(a[:, None, 0], a[:, None, 1], b[None, :, 0], b[None, :, 1])
    return float(np.mean(d.min(axis=1) <= within_miles))
