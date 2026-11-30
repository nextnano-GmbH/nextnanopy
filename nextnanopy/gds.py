"""Load GDSII layouts and extract their polygons as native gdstk objects.

This module is the single extraction path shared by `nextnanopy.shapes` and the
nextnano++ device builder: load a file once, then take as many polygon
selections from it as needed. Nothing here wraps gdstk — a loaded library is a
`gdstk.Library` and an extracted polygon is a `gdstk.Polygon`, with all of
their own attributes and methods available.

Notes
-----
This API is provisional and may change without the usual deprecation period.

`gdstk` is an optional dependency, so importing this module requires the `gds`
extra; `import nextnanopy` does not.
"""

from collections.abc import Iterable
from pathlib import Path

import gdstk


def load_library(fullpath: str | Path, unit: float = 1e-9) -> gdstk.Library:
    """Read a GDSII file and convert it to a working unit.

    Parameters
    ----------
    fullpath : str or pathlib.Path
        The GDSII file to read.
    unit : float
        The size of one coordinate unit, in metres, that the loaded geometry is
        converted to (default: 1e-9, i.e. coordinates in nm). Use 1e-6 for um
        or 1 for metres. Values of zero or less leave the file's own unit in
        place.

    Returns
    -------
    gdstk.Library
        The library, with `unit` as its coordinate unit. The cell hierarchy is
        untouched: references are resolved later, by `get_polygons`.

    Raises
    ------
    OSError
        If the file cannot be opened.
    TypeError
        If `unit` is not a number. The legacy unit names of
        `nextnanopy.shapes` (``"nm"``, ``"um"``, ...) are not accepted here.

    Notes
    -----
    The conversion is gdstk's own, and it rescales coordinates rather than
    rounding them to a grid, so the database precision in metres is preserved.
    Coordinates may differ from a hand-written multiplication by the file's unit
    in the last bits of the mantissa.
    """
    return gdstk.read_gds(fullpath, unit=unit)


def get_polygons(
    library: gdstk.Library,
    cells: str | Iterable[str] | None = None,
    layers: Iterable[tuple[int, int]] | None = None,
    depth: int | None = None,
) -> list[gdstk.Polygon]:
    """Extract polygons from a library, resolving cell references.

    Parameters
    ----------
    library : gdstk.Library
        A library, typically from `load_library`.
    cells : str or iterable of str, optional
        The cell to extract from, or several cells whose polygons are
        concatenated in the order given. By default, every top-level cell is
        used, in the library's own order.
    layers : iterable of (int, int), optional
        Keep only polygons whose (layer, datatype) appears in this iterable. By
        default, every polygon is kept.
    depth : int, optional
        How many levels of cell references to resolve. By default the whole
        hierarchy is resolved; 0 yields only the selected cells' own polygons.

    Returns
    -------
    list of gdstk.Polygon
        Copies, in the order the cells and their contents define them.
        Coordinates are in the library's unit.

    Raises
    ------
    KeyError
        If a requested cell name is not in the library.

    Notes
    -----
    The polygons are copies and the library is never modified, not even for a
    cell's own polygons, so their `points` may be edited freely and repeated
    extractions are independent of each other.

    Resolving references flattens them, which loses the name of the cell a
    polygon was defined in: only `points`, `layer` and `datatype` are
    meaningful on the result. Pass `depth=0` and a cell name to read a single
    cell's own geometry in its local coordinates.

    `layers` filters after extraction, which keeps the polygons in document
    order; gdstk's own layer argument would group them by layer instead.
    """
    if cells is None:
        selected = library.top_level()
    elif isinstance(cells, str):
        selected = [library[cells]]
    else:
        selected = [library[name] for name in cells]

    polygons = []
    for cell in selected:
        polygons.extend(cell.get_polygons(depth=depth))

    if layers is not None:
        specs = {tuple(spec) for spec in layers}
        polygons = [pol for pol in polygons if (pol.layer, pol.datatype) in specs]
    return polygons
