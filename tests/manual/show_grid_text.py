"""Manual check: read the `grid{}` text DeviceBuilder produces.

Run it by hand, from anywhere:

    python tests/manual/show_grid_text.py

It prints one axis on its own, several axes together, lines declared out of
order and refined by a second call, the empty case, `grid{}` in its place in
`text()`, what `validate()` says about a region that reaches outside the grid,
and the message behind every rejection `add_grid_lines` can raise. Nothing is
asserted: the output is there to be read against nextnano++'s `grid{}`
reference.

Grid lines need no geometry, so most of this runs on an empty in-memory library.

Needs the `gds` extra. No nextnano installation and no solver run are involved.
"""

import gdstk

from nextnanopy.nnp.gds import DeviceBuilder

SQUARE_10 = [(0, 0), (10, 0), (10, 10), (0, 10)]


def rule(title):
    print(f"\n{'=' * 78}\n== {title}\n{'=' * 78}\n")


def device():
    return DeviceBuilder(gdstk.Library(unit=1e-9))


def show_one_axis():
    rule("one axis")
    dev = device()
    dev.add_grid_lines("x", [0, 50], spacing=2.5)
    print("add_grid_lines('x', [0, 50], spacing=2.5)")
    print("nextnano++ interpolates between consecutive lines, so two is the minimum\n")
    print(dev.grid_text())


def show_several_axes():
    rule("three axes, declared z first, emitted in x, y, z order")
    dev = device()
    dev.add_grid_lines("z", [0, 20], spacing=1.0)
    dev.add_grid_lines("y", [0, 30], spacing=2.0)
    dev.add_grid_lines("x", [0, 50], spacing=2.5)
    print(f"declared: {list(dev.grid)}\n")
    print(dev.grid_text())


def show_refinement():
    rule("a second call refines an axis; positions are sorted, not appended")
    dev = device()
    dev.add_grid_lines("x", [100, 0], spacing=5.0)
    dev.add_grid_lines("x", [45, 55], spacing=0.5)
    print("add_grid_lines('x', [100, 0], spacing=5.0)")
    print("add_grid_lines('x', [45, 55], spacing=0.5)")
    print(f"stored: {dev.grid['x']}\n")
    print(dev.grid_text())


def show_empty():
    rule("no grid lines added")
    print(f"grid_text() is {device().grid_text()!r}, not an empty block.")


def one_polygon_library():
    top = gdstk.Cell("top")
    top.add(gdstk.Polygon(SQUARE_10, layer=1, datatype=0))
    library = gdstk.Library(unit=1e-9)
    library.add(top)
    return library


def show_in_text():
    rule("grid{} comes first in text()")
    dev = DeviceBuilder(one_polygon_library())
    dev.add_grid_lines("x", [0, 10], spacing=0.5)
    dev.add_grid_lines("z", [0, 20], spacing=1.0)
    dev.add_contact("gate", barrier=0.75)
    dev.add_impurity("Si", energy=0.05, degeneracy=2)
    dev.add_region((0, 20), "GaAs", layers=[(1, 0)], contact="gate", doping=("Si", 1e18))
    print(dev.text())


def show_coverage():
    rule("validate(): a region outside the grid")
    dev = DeviceBuilder(one_polygon_library())
    dev.add_grid_lines("x", [0, 5], spacing=0.5)
    dev.add_grid_lines("y", [0, 10], spacing=0.5)
    dev.add_region((0, 20), "GaAs", layers=[(1, 0)], name="pad")
    print("The grid spans x = [0, 5] and y = [0, 10]; nothing is declared on z.")
    print("The region spans x = [0, 10], y = [0, 10] and z = [0, 20]:\n")
    for finding in dev.validate():
        print(f"-- {finding}")
    print("\nnextnano++ ignores whatever lies outside the domain, so this is a finding")
    print("rather than an error: the region is simply not simulated out there.")

    dev.add_grid_lines("x", [10], spacing=0.5)
    dev.add_grid_lines("z", [0, 20], spacing=1.0)
    print(f"\nwith x extended to 10 and a z grid added: validate() -> {dev.validate()}")


def show_rejections():
    rule("what add_grid_lines refuses")
    dev = device()
    dev.add_grid_lines("x", [0, 50], spacing=2.5)
    calls = (
        ("an unknown axis", dict(axis="w", positions=[0, 50], spacing=2.5)),
        ("no positions", dict(axis="x", positions=[], spacing=2.5)),
        ("a position that is not a number", dict(axis="x", positions=[0, "edge"], spacing=2.5)),
        ("a zero spacing", dict(axis="x", positions=[0, 50], spacing=0)),
        ("a negative spacing", dict(axis="x", positions=[0, 50], spacing=-2.5)),
        ("a conflicting spacing", dict(axis="x", positions=[50], spacing=0.5)),
    )
    for label, kwargs in calls:
        positions = kwargs.pop("positions")
        axis = kwargs.pop("axis")
        try:
            dev.add_grid_lines(axis, positions, **kwargs)
        except ValueError as error:
            print(f"-- {label}\n   ValueError: {error}\n")
        else:
            print(f"-- {label}\n   accepted\n")

    dev.add_grid_lines("x", [50, 75], spacing=2.5)
    print(f"the same spacing again, overlapping: no-op, lines are {dev.grid['x'].lines}")


def main():
    show_one_axis()
    show_several_axes()
    show_refinement()
    show_empty()
    show_in_text()
    show_coverage()
    show_rejections()


if __name__ == "__main__":
    main()
