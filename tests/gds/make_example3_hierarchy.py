"""Generate `example3_hierarchy.gds`, the fixture for `tests/test_gds.py`.

Run from the repository root:

    python tests/gds/make_example3_hierarchy.py

The library unit is 1 nm (the other fixtures use 1 um) and cell ``top`` holds
one polygon of its own plus three references to ``tile`` — a translation, a
90 degree rotation and an x reflection — so reference resolution, extraction
depth and layer filtering all have something to bite on.

Notes
-----
`timestamp` is pinned so that regenerating the file yields identical bytes.
Vertices are integers in nm; keep them that way, since `tests/test_gds.py`
asserts hand-computed transformed coordinates.
"""

import datetime
import math
from pathlib import Path

import gdstk

TRIANGLE = [(0, 0), (40, 0), (0, 20)]  # asymmetric: rotation and reflection show up
SQUARE = [(60, 0), (70, 0), (70, 10), (60, 10)]
TOP_RECTANGLE = [(0, 100), (200, 100), (200, 140), (0, 140)]


def build() -> gdstk.Library:
    """Build the library in memory."""
    lib = gdstk.Library(name="example3", unit=1e-9, precision=1e-12)

    tile = lib.new_cell("tile")
    tile.add(gdstk.Polygon(TRIANGLE, layer=1, datatype=0))
    tile.add(gdstk.Polygon(SQUARE, layer=2, datatype=5))

    top = lib.new_cell("top")
    top.add(gdstk.Polygon(TOP_RECTANGLE, layer=1, datatype=0))
    top.add(gdstk.Reference(tile, origin=(100, 0)))
    top.add(gdstk.Reference(tile, origin=(0, 200), rotation=math.pi / 2))
    top.add(gdstk.Reference(tile, origin=(0, -100), x_reflection=True))
    return lib


if __name__ == "__main__":
    fullpath = Path(__file__).parent / "example3_hierarchy.gds"
    build().write_gds(fullpath, timestamp=datetime.datetime(2026, 1, 1))
    print(f"wrote {fullpath}")
