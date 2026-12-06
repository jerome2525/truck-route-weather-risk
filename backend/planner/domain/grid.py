"""Heatmap grid along the trip corridor: pure Python.

We do not cover the whole map, only a band around the three routes, and we keep the number of points under
a cap so the weather calls and the single heatmap payload stay small. If the band needs too many cells, the
cells are made bigger until it fits.
"""
import math

import numpy as np

MILES_PER_DEG_LAT = 69.0


def corridor_grid(geometries, max_points, start_cell_deg=0.4):
    """Centres (lat, lng) of the grid cells touched by, or next to, any route.

    geometries: RouteGeometry objects. Each cell is `cell` degrees tall and about as wide in miles.
    The band is one cell wide on each side of every route.
    """
    mean_lat = float(np.mean([g.pts[:, 1].mean() for g in geometries]))
    cell = start_cell_deg
    for _ in range(60):
        lng_cell = cell / math.cos(math.radians(mean_lat))
        spacing = cell * MILES_PER_DEG_LAT / 2        # sample the lines finely enough to touch every cell
        cells = set()
        for g in geometries:
            for lat, lng in g.sample(spacing):
                i, j = math.floor(lat / cell), math.floor(lng / lng_cell)
                cells.update((i + di, j + dj) for di in (-1, 0, 1) for dj in (-1, 0, 1))
        if len(cells) <= max_points:
            return [((i + 0.5) * cell, (j + 0.5) * lng_cell) for i, j in sorted(cells)]
        cell *= 1.15
    raise ValueError('could not fit the heatmap grid under the point cap')
