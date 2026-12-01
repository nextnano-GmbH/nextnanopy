"""Manual check: read the `structure{}` text DeviceBuilder produces.

Run it by hand, from anywhere:

    python tests/manual/show_structure_text.py

It prints a union region and a per-polygon one, both material forms, a contact
and a doping inside a region, an axis permutation, the orientation
normalization, the empty-registry case, `text()` with every section, the
`block=False` form of a section, and the message behind every rejection
`add_region` can raise. Nothing is asserted: the
output is there to be read against nextnano++'s `structure{}` reference.

The layout is built in memory, so no .gds file is involved: a square on layer
(1, 0), two squares on (2, 0), a triangle on (2, 5), and a square in a cell the
top cell references at (100, 0).

Needs the `gds` extra. No nextnano installation and no solver run are involved.
"""

import gdstk

from nextnanopy.nnp.gds import DeviceBuilder

SQUARE_10 = [(0, 0), (10, 0), (10, 10), (0, 10)]
SQUARE_20A = [(20, 0), (30, 0), (30, 10), (20, 10)]
SQUARE_20B = [(40, 0), (50, 0), (50, 10), (40, 10)]
TRIANGLE_25 = [(0, 20), (10, 20), (0, 30)]
TILE_SQUARE = [(0, 0), (5, 0), (5, 5), (0, 5)]


def rule(title):
    print(f"\n{'=' * 78}\n== {title}\n{'=' * 78}\n")


def library():
    tile = gdstk.Cell("tile")
    tile.add(gdstk.Polygon(TILE_SQUARE, layer=3, datatype=0))

    top = gdstk.Cell("top")
    top.add(gdstk.Polygon(SQUARE_10, layer=1, datatype=0))
    top.add(gdstk.Polygon(SQUARE_20A, layer=2, datatype=0))
    top.add(gdstk.Polygon(SQUARE_20B, layer=2, datatype=0))
    top.add(gdstk.Polygon(TRIANGLE_25, layer=2, datatype=5))
    top.add(gdstk.Reference(tile, origin=(100, 0)))

    lib = gdstk.Library(unit=1e-9)
    lib.add(top, tile)
    return lib


def device():
    return DeviceBuilder(library())


def show_one_region():
    rule("one region per call, holding every matched polygon")
    dev = device()
    dev.add_region((0, 20), "GaAs", layers=[(2, 0)], name="pads")
    print("add_region((0, 20), 'GaAs', layers=[(2, 0)], name='pads')")
    print("two polygons matched, so the region holds two prisms:\n")
    print(dev.structure_text())


def show_merge_false():
    rule("merge=False: one region per polygon")
    dev = device()
    dev.add_region((0, 20), "GaAs", layers=[(2, 0)], merge=False, name="pad")
    print(f"named {[region.name for region in dev.regions]}\n")
    print(dev.structure_text())


def show_materials():
    rule("the two material forms")
    for material in ("GaAs", ("AlGaAs", 0.3)):
        dev = device()
        dev.add_region((0, 20), material, layers=[(1, 0)])
        print(f"-- material={material!r}\n")
        print(dev.structure_text())
        print()


def show_contact_and_doping():
    rule("a contact and a doping inside a region")
    dev = device()
    dev.add_contact("gate", barrier=0.75)
    dev.add_impurity("Si", energy=0.05, degeneracy=2)
    dev.add_region((0, 20), "GaAs", layers=[(1, 0)], contact="gate", doping=("Si", 1e18))
    dev.add_region((20, 25), "AlAs", layers=[(2, 5)], doping="remove")
    print(dev.structure_text())


def show_axes():
    rule("axes: which way the prism is extruded")
    for axes in (("x", "y", "z"), ("y", "z", "x")):
        dev = device()
        dev.add_region((0, 20), "GaAs", layers=[(1, 0)], axes=axes)
        prism = dev.structure_text().split("vertex")[0]
        print(f"-- axes={axes}\n{prism}")


def show_orientation():
    rule("orientation is normalized to counterclockwise")
    texts = []
    for label, points in (("as drawn", SQUARE_10), ("reversed", SQUARE_10[::-1])):
        top = gdstk.Cell("top")
        top.add(gdstk.Polygon(points, layer=1, datatype=0))
        lib = gdstk.Library(unit=1e-9)
        lib.add(top)
        dev = DeviceBuilder(lib)
        dev.add_region((0, 20), "GaAs", layers=[(1, 0)])
        texts.append(dev.structure_text())
        print(f"-- {label}: {[tuple(v) for v in dev.regions[0].polygons[0]]}")
    print(f"\nthe emitted text is identical: {texts[0] == texts[1]}")


def show_cells_and_depth():
    rule("cells and depth")
    dev = device()
    dev.add_region((0, 20), "GaAs", cells="tile", depth=0)
    print("cells='tile', depth=0 -- the cell's own coordinates")
    print(f"   {[tuple(v) for v in dev.regions[0].polygons[0]]}")

    dev = device()
    dev.add_region((0, 20), "GaAs", layers=[(3, 0)])
    print("\nlayers=[(3, 0)] from the top cell -- the reference is resolved and placed")
    print(f"   {[tuple(v) for v in dev.regions[0].polygons[0]]}")


def show_empty():
    rule("no regions added")
    print(f"structure_text() is {device().structure_text()!r}, not an empty block.")


def show_text():
    rule("text(): the whole device, in input-file order")
    dev = device()
    dev.add_grid_lines("x", [0, 10], spacing=0.5)
    dev.add_grid_lines("y", [0, 10], spacing=0.5)
    dev.add_grid_lines("z", [0, 20], spacing=1.0)
    dev.add_contact("gate", barrier=0.75)
    dev.add_impurity("Si", energy=0.05, degeneracy=2)
    dev.add_region((0, 20), "GaAs", layers=[(1, 0)], contact="gate", doping=("Si", 1e18))
    print(dev.text())
    print(f"\nvalidate() -> {dev.validate()}")


def show_validate():
    rule("validate(): findings, not exceptions")
    dev = device()
    dev.add_grid_lines("x", [0, 110], spacing=5)
    dev.add_grid_lines("y", [0, 30], spacing=5)
    dev.add_grid_lines("z", [0, 20], spacing=5)
    dev.add_region((0, 20), "GaAs", layers=[(1, 0)], contact="gate", name="pad")
    dev.add_region((0, 20), "AlAs", layers=[(2, 5)], doping=("Si", 1e18))
    for finding in dev.validate():
        print(f"-- {finding}")
    print("\nThe export runs regardless, since the base input file may declare both.")
    print("See show_grid_text.py for the other kind of finding: a region outside the grid.")


def show_unwrapped():
    rule("block=False: the inner blocks, for an input file that has the block already")
    dev = device()
    dev.add_contact("gate", barrier=0.75)
    dev.add_region((0, 20), "GaAs", layers=[(1, 0)], contact="gate", name="gate")
    print("structure_text(block=False) -- no enclosing structure{ }, no indentation:\n")
    print(dev.structure_text(block=False))
    print("\ncontacts_text(block=False):\n")
    print(dev.contacts_text(block=False))
    print("\nEvery *_text method takes the flag; text() always encloses each section.")


def show_rejections():
    rule("what add_region refuses")
    dev = device()
    calls = (
        ("a filter that matches nothing", dict(extent=(0, 20), material="GaAs", layers=[(9, 0)])),
        ("a zero-length extent", dict(extent=(20, 20), material="GaAs", layers=[(1, 0)])),
        ("an extent that is not two numbers", dict(extent=(0, 10, 20), material="GaAs")),
        ("a bad axis name", dict(extent=(0, 20), material="GaAs", axes=("x", "y", "w"))),
        ("a material that is neither", dict(extent=(0, 20), material=0.3)),
        ("a doping that is neither", dict(extent=(0, 20), material="GaAs", doping="Si")),
        ("an unknown cell", dict(extent=(0, 20), material="GaAs", cells="nope")),
    )
    for label, kwargs in calls:
        extent = kwargs.pop("extent")
        material = kwargs.pop("material")
        try:
            dev.add_region(extent, material, **kwargs)
        except (ValueError, TypeError, KeyError) as error:
            print(f"-- {label}\n   {type(error).__name__}: {error}\n")
        else:
            print(f"-- {label}\n   accepted\n")


def main():
    show_one_region()
    show_merge_false()
    show_materials()
    show_contact_and_doping()
    show_axes()
    show_orientation()
    show_cells_and_depth()
    show_empty()
    show_text()
    show_validate()
    show_unwrapped()
    show_rejections()


if __name__ == "__main__":
    main()
