"""Build nextnano++ device input from a GDSII layout.

`DeviceBuilder` binds one GDSII library and accumulates a device from it as plain
data -- numbers, strings and, for a region, vertex arrays. nextnano++ syntax appears
only when an export method is called; `nextnanopy.nnp._builder` turns the
accumulated state into text.

Extraction itself is not here: `nextnanopy.gds` loads a library and selects polygons
from it, and this module is a nextnano++ front end over those functions.

Notes
-----
This API is provisional and may change without the usual deprecation period.

nextnano++ only. The emitted text is a fragment to splice into an input file, never
a complete one: there is no `global{}` block and no solver settings.

`gdstk` is an optional dependency, so importing this module requires the `gds`
extra; `import nextnanopy` does not.
"""

import bisect
from dataclasses import dataclass, field

import gdstk
import numpy as np

from nextnanopy.gds import get_polygons, load_library
from nextnanopy.nnp import _builder

_AXES = ("x", "y", "z")
# Slack when matching grid positions and when comparing a region's span against the
# grid's, both in the builder's unit.
# Converting a layout's coordinates perturbs them in the last bits of the mantissa,
# so a vertex meant to sit exactly on the outermost grid line can land just past it.
_GRID_TOLERANCE = 1e-6
_CONTACT_KINDS = ("schottky", "fermi", "ohmic")
# TODO: nextnano++ also has impurities{ charge{} }, a fixed charge with a sign
# instead of an ionization energy. Left out until it is clear whether a device
# built from a layout has any use for it.
_IMPURITY_KINDS = ("donor", "acceptor")


@dataclass
class ContactSpec:
    """One contact declaration, in nextnano++'s terms.

    Notes
    -----
    A `None` field means the kind has no such parameter -- `barrier` on anything
    but a schottky contact, `shift` on anything but an ohmic one. A parameter the
    kind does take is resolved to a value here, so the writer emits the spec as it
    stands.
    """

    name: str
    kind: str
    bias: float | list
    barrier: float | None
    shift: float | None


@dataclass
class ImpuritySpec:
    """One impurity declaration, in nextnano++'s terms."""

    name: str
    kind: str
    energy: float
    degeneracy: float


@dataclass
class RegionSpec:
    """One region declaration: its geometry, already extracted, and what fills it."""

    polygons: list = field(default_factory=list)
    extent: tuple = (0.0, 0.0)
    axes: tuple = ("x", "y", "z")
    material: str | tuple = ""
    contact: str | None = None
    doping: tuple | str | None = None
    name: str | None = None


@dataclass
class GridAxis:
    """The grid lines on one axis, as a position-to-spacing mapping."""

    axis: str
    lines: dict = field(default_factory=dict)


def _as_ccw(points) -> np.ndarray:
    """Return `points` as an (N, 2) float array wound counterclockwise, closing vertex dropped."""
    vertices = np.asarray(points, dtype=float)
    if len(vertices) > 1 and np.array_equal(vertices[0], vertices[-1]):
        vertices = vertices[:-1]
    x, y = vertices[:, 0], vertices[:, 1]
    twice_signed_area = np.dot(x, np.roll(y, -1)) - np.dot(np.roll(x, -1), y)
    if twice_signed_area < 0:
        vertices = vertices[::-1]
    return vertices


def _span(region, axis) -> tuple:
    """Return how far `region` reaches along `axis`, as (low, high)."""
    column = region.axes.index(axis)
    if column == 2:
        return (float(region.extent[0]), float(region.extent[1]))
    lows = [float(polygon[:, column].min()) for polygon in region.polygons]
    highs = [float(polygon[:, column].max()) for polygon in region.polygons]
    return (min(lows), max(highs))


def _checked_spacing(spacing):
    if spacing is None or float(spacing) <= 0:
        raise ValueError(f"spacing must be positive, not {spacing!r}")
    return spacing


def _checked_grid_axes(axes) -> tuple:
    axes = tuple(axes)
    if not axes or len(set(axes)) != len(axes) or any(axis not in _AXES for axis in axes):
        raise ValueError(f"axes must be one or more distinct axes out of {_AXES}, not {axes!r}")
    return axes


def _checked_extent(extent) -> tuple:
    try:
        lo, hi = sorted(extent, key=float)
    except (TypeError, ValueError) as error:
        raise ValueError(f"extent must be two numbers, not {extent!r}") from error
    if float(lo) == float(hi):
        raise ValueError(f"extent must have a non-zero length, not {extent!r}")
    return (lo, hi)


def _checked_axes(axes) -> tuple:
    axes = tuple(axes)
    if sorted(axes) != ["x", "y", "z"]:
        raise ValueError(f"axes must be a permutation of ('x', 'y', 'z'), not {axes!r}")
    return axes


def _checked_material(material):
    if isinstance(material, str):
        return material
    if isinstance(material, (tuple, list)) and len(material) == 2:
        return tuple(material)
    raise TypeError(f"material must be a name or an (alloy, fraction) pair, not {material!r}")


def _checked_doping(doping):
    if doping is None:
        return None
    if isinstance(doping, str):
        if doping != "remove":
            raise TypeError(f'the only doping string is "remove", not {doping!r}')
        return doping
    if isinstance(doping, (tuple, list)) and len(doping) == 2:
        return tuple(doping)
    raise TypeError(f'doping must be an (impurity, concentration) pair or "remove", not {doping!r}')


class DeviceBuilder:
    """Accumulate a nextnano++ device defined by a GDSII layout.

    Parameters
    ----------
    library : str or pathlib.Path or gdstk.Library
        The layout to take geometry from: a path to a GDSII file, which is read
        with `nextnanopy.gds.load_library`, or an already-loaded library, which is
        used as it is.
    unit : float, default=1e-9
        The size of one coordinate unit in metres, used when `library` is a path.
        The default puts the geometry in nm.

    Attributes
    ----------
    library : gdstk.Library
        The bound library. The very object that was passed, when one was passed.
    unit : float
        The coordinate unit of `library`, in metres. Every length handed to the
        builder and every length it emits is in this unit.
    contacts : dict of str to ContactSpec
        The declared contacts, keyed by name, in declaration order. A copy:
        changing it does not reach the builder.
    impurities : dict of str to ImpuritySpec
        The declared impurities, keyed by name, in declaration order. A copy,
        like `contacts`.
    regions : list of RegionSpec
        The regions, in the order they were added. A copy, like `contacts`.
    grid : dict of str to GridAxis
        The grid lines, keyed by axis, for the axes that have any. A copy, like
        `contacts`.

    Notes
    -----
    This API is provisional and may change without the usual deprecation period.

    The library is mandatory. The builder is a GDS front end, not a general
    geometry accumulator, so geometry from elsewhere goes into a `gdstk.Library`
    built in memory, which is then passed here.

    `unit` is ignored when a `gdstk.Library` is passed -- that library's own unit
    wins. The builder converts no coordinate anywhere.

    Geometry is never passed in: a region selects polygons from the bound library
    by filter, and a filter that matches nothing raises rather than yielding an
    empty region.

    Regions are emitted in the order they were added, which matters: nextnano++
    lets a later region overwrite an earlier one where they overlap, while doping
    accumulates instead.

    Vertex orientation is normalized to counterclockwise unconditionally, so a
    layout drawn clockwise and the same one drawn counterclockwise produce
    identical text.

    Examples
    --------
    >>> dev = DeviceBuilder("chip.gds")
    >>> dev.add_contact("gate", kind="schottky", bias=0.0, barrier=0.75)
    >>> print(dev.contacts_text())  # doctest: +SKIP
    """

    def __init__(self, library, unit: float = 1e-9):
        if isinstance(library, gdstk.Library):
            self._library = library
        else:
            self._library = load_library(library, unit=unit)
        self._contacts: dict[str, ContactSpec] = {}
        self._impurities: dict[str, ImpuritySpec] = {}
        self._regions: list[RegionSpec] = []
        self._grid: dict[str, GridAxis] = {}

    @property
    def library(self) -> gdstk.Library:
        return self._library

    @property
    def unit(self) -> float:
        return self._library.unit

    @property
    def contacts(self) -> dict[str, ContactSpec]:
        return dict(self._contacts)

    @property
    def impurities(self) -> dict[str, ImpuritySpec]:
        return dict(self._impurities)

    @property
    def regions(self) -> list[RegionSpec]:
        return list(self._regions)

    @property
    def grid(self) -> dict[str, GridAxis]:
        return {axis: GridAxis(axis, dict(spec.lines)) for axis, spec in self._grid.items()}

    def add_contact(self, name, kind="schottky", *, bias=0.0, barrier=None, shift=None):
        """Declare a contact, to be referred to by name elsewhere in the device.

        Parameters
        ----------
        name : str
            The contact's name.
        kind : str, default="schottky"
            One of ``"schottky"``, ``"fermi"`` or ``"ohmic"``.
        bias : float or list of float, default=0.0
            The applied bias, or the biases to step through. An empty list is
            rejected.
        barrier : float, default=None
            Schottky barrier height, in eV. Required for ``"schottky"`` and
            rejected for the other kinds.
        shift : float, default=None
            Fermi-level shift, accepted for ``"ohmic"`` only. Omitting it on an
            ohmic contact declares a shift of 0.

        Raises
        ------
        ValueError
            - `kind` is not one of the three kinds.
            - `barrier` is missing for ``"schottky"``, or given for another kind.
            - `shift` is given for a kind other than ``"ohmic"``.
            - `bias` is an empty list.
            - `name` is already declared with different parameters.

        Notes
        -----
        The parameter names and the set of kinds follow nextnano++'s `contacts{}`
        blocks.

        Declaring the same name twice with identical parameters is a no-op, so a
        loop that re-declares a shared contact per region costs nothing.
        """
        if kind not in _CONTACT_KINDS:
            raise ValueError(f"kind must be one of {_CONTACT_KINDS}, not {kind!r}")
        if kind == "schottky" and barrier is None:
            raise ValueError("a schottky contact needs a barrier")
        if kind != "schottky" and barrier is not None:
            raise ValueError(f"barrier is a schottky parameter, not a {kind} one")
        if kind != "ohmic" and shift is not None:
            raise ValueError(f"shift is an ohmic parameter, not a {kind} one")
        if isinstance(bias, (list, tuple)) and len(bias) == 0:
            raise ValueError("bias must be a number or a non-empty list of numbers")

        # The parameters a kind does take are resolved here rather than at export, so
        # that None in the spec means "this kind has no such parameter" and two
        # declarations that differ only in spelling out a default compare equal.
        if kind == "ohmic" and shift is None:
            shift = 0
        self._declare(self._contacts, ContactSpec(name, kind, bias, barrier, shift), "contact")

    def add_impurity(self, name, kind="donor", *, energy=None, degeneracy=None):
        """Declare an impurity, to be referred to by name by a region's doping.

        Parameters
        ----------
        name : str
            The impurity's name, as a region's doping refers to it.
        kind : str, default="donor"
            Either ``"donor"`` or ``"acceptor"``.
        energy : float, default=None
            Ionization energy, in eV. Required.
        degeneracy : float, default=None
            Degeneracy of the dopant level. Required.

        Raises
        ------
        ValueError
            - `kind` is neither of the two kinds.
            - `energy` or `degeneracy` is missing.
            - `name` is already declared with different parameters.

        Notes
        -----
        The parameter names and the set of kinds follow nextnano++'s
        `impurities{}` blocks. `energy` and `degeneracy` have no default here
        because neither has one there.

        Nothing here checks that a region's doping names an impurity a dopant can
        be, only that the name is declared: whether nextnano++ accepts a given
        impurity as a doping target is its own business.
        """
        if kind not in _IMPURITY_KINDS:
            raise ValueError(f"kind must be one of {_IMPURITY_KINDS}, not {kind!r}")
        for label, value in (("an energy", energy), ("a degeneracy", degeneracy)):
            if value is None:
                raise ValueError(f"{kind} impurities need {label}")

        self._declare(self._impurities, ImpuritySpec(name, kind, energy, degeneracy), "impurity")

    def add_region(
        self,
        extent,
        material,
        *,
        layers=None,
        cells=None,
        depth=None,
        merge=True,
        contact=None,
        doping=None,
        name=None,
        axes=("x", "y", "z"),
    ):
        """Add a region: polygons from the bound library, extruded along the third axis.

        Parameters
        ----------
        extent : tuple of float
            Where the prism starts and ends along `axes[2]`, in the library's
            unit. Sorted, so the two orders are equivalent.
        material : str or tuple
            A binary's name, such as ``"GaAs"``, or an ``(alloy, fraction)`` pair,
            such as ``("AlGaAs", 0.3)``, for a ternary of constant composition.
        layers : iterable of (int, int), default=None
            The (layer, datatype) specs to keep. Omitted, every polygon the cell
            filter yields is kept.
        cells : str or iterable of str, default=None
            The cell to take polygons from, or several. Omitted, every top-level
            cell is used.
        depth : int, default=None
            How many levels of cell references to resolve. Omitted, the whole
            hierarchy is resolved; 0 stops at the selected cells' own polygons.
        merge : bool, default=True
            True puts every matched polygon in one region, which is what a
            multi-polygon electrode wants. False gives each polygon a region of
            its own, all with the same material, contact and doping.
        contact : str, default=None
            The name of a contact this region is attached to.
        doping : tuple or str, default=None
            An ``(impurity, concentration)`` pair, or ``"remove"`` to strip the
            doping an earlier region left here.
        name : str, default=None
            A label for the region. nextnano++ has no name keyword for a
            `region{}`, so it is emitted as a comment above the block.
        axes : tuple of str, default=("x", "y", "z")
            Which axes the polygon vertices and the extent map onto: the first two
            carry the vertices, the third the extent.

        Raises
        ------
        ValueError
            - The filter matches no polygon.
            - `extent` is not two numbers, or has zero length.
            - `axes` is not a permutation of ``("x", "y", "z")``.
        TypeError
            - `material` is neither a name nor a pair.
            - `doping` is neither a pair nor ``"remove"``.
        KeyError
            - `cells` names a cell the library does not hold. Raised by gdstk.

        Notes
        -----
        The polygons are resolved here, not at export: what is stored is a plain
        float array per polygon, so nothing in the region refers back to the
        library afterwards and editing the library later changes nothing.

        With `merge=False` and a `name`, the regions are named `f"{name}_{i}"` in
        extraction order. Without a `name` they stay unnamed.
        """
        extent = _checked_extent(extent)
        axes = _checked_axes(axes)
        material = _checked_material(material)
        doping = _checked_doping(doping)

        polygons = get_polygons(self._library, cells=cells, layers=layers, depth=depth)
        if not polygons:
            available = sorted(tuple(spec) for spec in self._library.layers_and_datatypes())
            raise ValueError(
                f"no polygons matched layers={layers!r} in cells={cells!r}; "
                f"the library has {available}"
            )
        vertices = [_as_ccw(polygon.points) for polygon in polygons]

        if merge:
            self._regions.append(
                RegionSpec(vertices, extent, axes, material, contact, doping, name)
            )
            return
        for index, polygon in enumerate(vertices):
            part = None if name is None else f"{name}_{index}"
            self._regions.append(
                RegionSpec([polygon], extent, axes, material, contact, doping, part)
            )

    def add_grid_lines(self, axis, positions, *, spacing):
        """Put grid lines at given positions on one axis, all with the same spacing.

        Parameters
        ----------
        axis : str
            One of ``"x"``, ``"y"`` or ``"z"``.
        positions : iterable of float
            Where the lines go, in the library's unit. Order does not matter; the
            lines are emitted sorted by position.
        spacing : float
            The grid spacing at those positions, in the library's unit. Must be
            positive.

        Raises
        ------
        ValueError
            - `axis` is not one of the three axes.
            - `positions` is empty, or holds something that is not a number.
            - `spacing` is not positive.
            - A position is already declared on this axis with another spacing.

        Notes
        -----
        nextnano++ interpolates the spacing between consecutive lines, so two
        lines per axis are the minimum that says anything, and the lines of one
        axis need not line up with another's.

        Declaring a position twice with the same spacing is a no-op, so calls
        whose position lists overlap are safe as long as they agree. Changing a
        position's spacing is not: it raises, rather than letting the later call
        win silently.

        A position within 1e-6 of a line already declared on this axis is taken
        to be that line, rather than adding a second one beside it. The slack
        matters for positions computed from a layout, where converting
        coordinates perturbs them in the last bits of the mantissa.
        """
        if axis not in _AXES:
            raise ValueError(f"axis must be one of {_AXES}, not {axis!r}")
        _checked_spacing(spacing)
        positions = list(positions)
        if not positions:
            raise ValueError("positions must hold at least one position")
        for position in positions:
            try:
                float(position)
            except (TypeError, ValueError) as error:
                raise ValueError(f"positions must be numbers, not {position!r}") from error
        self._add_lines(axis, positions, spacing)

    def add_grid_lines_from_regions(self, *, spacing, axes=_AXES):
        """Put a grid line at every point of every region added so far.

        Parameters
        ----------
        spacing : float
            The grid spacing at those positions, in the library's unit. Must be
            positive.
        axes : iterable of str, default=("x", "y", "z")
            Which axes to put lines on, as one or more distinct names out of
            ``"x"``, ``"y"`` and ``"z"``. The default covers all three.

        Raises
        ------
        ValueError
            - No region has been added yet.
            - `axes` is empty, repeats an axis, or names something other than an
              axis.
            - `spacing` is not positive.
            - A position is already declared on one of these axes with another
              spacing.

        Notes
        -----
        A region's points on its two in-plane axes are its polygons' vertices;
        on the axis it is extruded along they are the two ends of its extent. A
        region added with a permuted `axes` therefore contributes its extent to
        whichever axis it was extruded along, not to z.

        This reads the regions as they stand. A region added afterwards gets no
        lines of its own, so call this last, or again.

        One line per vertex: a polygon that approximates a curve has a vertex
        every few nanometres and will put a grid line at each of them, which is
        rarely what a simulation wants. Pick the axes deliberately, and check
        `len(dev.grid[axis].lines)` on anything that was not drawn as a
        rectangle.
        """
        _checked_spacing(spacing)
        axes = _checked_grid_axes(axes)
        if not self._regions:
            raise ValueError(
                "no region has been added yet, and the positions come from the regions"
            )
        for axis in axes:
            positions = []
            for region in self._regions:
                column = region.axes.index(axis)
                if column == 2:
                    positions.extend(float(end) for end in region.extent)
                else:
                    positions.extend(
                        float(value) for polygon in region.polygons for value in polygon[:, column]
                    )
            self._add_lines(axis, positions, spacing)

    def _add_lines(self, axis, positions, spacing):
        """Declare `positions` on `axis`, merging each into a line already within tolerance."""
        # Built into a copy and committed at the end, so a conflict half way through
        # the positions leaves the axis as it was rather than half updated.
        lines = dict(self._grid[axis].lines) if axis in self._grid else {}
        declared_positions = sorted(lines)
        for position in positions:
            index = bisect.bisect_left(declared_positions, position - _GRID_TOLERANCE)
            if (
                index < len(declared_positions)
                and declared_positions[index] <= position + _GRID_TOLERANCE
            ):
                position = declared_positions[index]
            declared = lines.get(position)
            if declared is not None and declared != spacing:
                raise ValueError(
                    f"the {axis} grid already has a line at {position} with spacing "
                    f"{declared}, which conflicts with {spacing}"
                )
            if position not in lines:
                bisect.insort(declared_positions, position)
            lines[position] = spacing
        self._grid[axis] = GridAxis(axis, lines)

    def validate(self) -> list[str]:
        """Return a finding per name a region refers to, or part of a region, that is not covered.

        Returns
        -------
        list of str
            One line per unresolved contact or impurity name and one per axis on
            which a region reaches outside the grid, each naming the region it
            came from. Empty when every name resolves and every region fits.

        Notes
        -----
        Findings are returned, never raised, and export works regardless. A name
        the builder does not declare is perfectly legitimate when the input file
        the emitted text is spliced into declares it, and nextnano++ ignores the
        part of a region that lies outside the simulation domain rather than
        refusing it -- the region is simply not simulated there, which is worth
        reporting but is the caller's decision to make.

        The simulation domain on an axis is the span between that axis's first
        and last grid line, so an axis with no grid line covers nothing. The
        comparison allows a tolerance of 1e-6 in the builder's unit, since a
        vertex meant to sit exactly on the outermost line can land a fraction
        past it once the layout's coordinates have been converted.
        """
        findings = []
        for index, region in enumerate(self._regions):
            where = f"region {region.name!r}" if region.name is not None else f"region {index}"
            if region.contact is not None and region.contact not in self._contacts:
                findings.append(
                    f"{where} is attached to contact {region.contact!r}, "
                    "which this builder does not declare"
                )
            if isinstance(region.doping, tuple) and region.doping[0] not in self._impurities:
                findings.append(
                    f"{where} is doped with impurity {region.doping[0]!r}, "
                    "which this builder does not declare"
                )
            findings.extend(self._uncovered(region, where))
        return findings

    def _uncovered(self, region, where) -> list[str]:
        """Return a finding per axis on which `region` reaches outside the grid."""
        findings = []
        for axis in _AXES:
            low, high = _span(region, axis)
            lines = self._grid[axis].lines if axis in self._grid else {}
            if not lines:
                findings.append(
                    f"{where} spans {axis} = [{low}, {high}], which no {axis} grid line covers"
                )
                continue
            first, last = min(lines), max(lines)
            if low < first - _GRID_TOLERANCE or high > last + _GRID_TOLERANCE:
                findings.append(
                    f"{where} spans {axis} = [{low}, {high}], which reaches outside the "
                    f"{axis} grid [{first}, {last}]"
                )
        return findings

    def contacts_text(self, *, block: bool = True) -> str:
        """Return the declared contacts as nextnano++ input text.

        Parameters
        ----------
        block : bool, default=True
            True returns the whole `contacts{}` block. False returns the blocks
            inside it, joined and unindented, for splicing into a `contacts{}`
            block the input file already has.

        Notes
        -----
        A fragment to splice into an input file: the contacts and nothing else.
        It is an empty string when no contact is declared, whatever `block` says,
        rather than an empty block.
        """
        return _builder.contacts_text(self, block=block)

    def impurities_text(self, *, block: bool = True) -> str:
        """Return the declared impurities as nextnano++ input text.

        Parameters
        ----------
        block : bool, default=True
            True returns the whole `impurities{}` block. False returns the blocks
            inside it, joined and unindented, for splicing into a `impurities{}`
            block the input file already has.

        Notes
        -----
        A fragment to splice into an input file: the impurities and nothing else.
        It is an empty string when no impurity is declared, whatever `block` says,
        rather than an empty block.
        """
        return _builder.impurities_text(self, block=block)

    def structure_text(self, *, block: bool = True) -> str:
        """Return the added regions as nextnano++ input text.

        Parameters
        ----------
        block : bool, default=True
            True returns the whole `structure{}` block. False returns the blocks
            inside it, joined and unindented, for splicing into a `structure{}`
            block the input file already has.

        Notes
        -----
        A fragment to splice into an input file: the regions and nothing else. It
        is an empty string when no region was added, whatever `block` says, rather
        than an empty block.
        """
        return _builder.structure_text(self, block=block)

    def grid_text(self, *, block: bool = True) -> str:
        """Return the declared grid lines as nextnano++ input text.

        Parameters
        ----------
        block : bool, default=True
            True returns the whole `grid{}` block. False returns the blocks
            inside it, joined and unindented, for splicing into a `grid{}`
            block the input file already has.

        Notes
        -----
        A fragment to splice into an input file: the grid and nothing else. It is
        an empty string when no grid line was added, whatever `block` says, rather
        than an empty block.

        The axis blocks come out in x, y, z order whatever order they were
        declared in, and each axis's lines sorted by position.
        """
        return _builder.grid_text(self, block=block)

    def text(self) -> str:
        """Return the whole device as nextnano++ input text.

        Notes
        -----
        A fragment to splice into an input file, never a complete one: the grid,
        impurities, contacts and structure blocks in that order, separated by
        blank lines, with any absent section left out. There is no `global{}`
        block and no solver settings, so the result does not run on its own.

        Every section is enclosed in its own block. Splicing into an input file
        that already has one of them means calling that section's own method with
        `block=False` instead.
        """
        return _builder.text(self)

    def _declare(self, registry, spec, what):
        """Put `spec` in `registry` under its name, rejecting a conflicting redeclaration."""
        declared = registry.get(spec.name)
        if declared is not None and declared != spec:
            raise ValueError(
                f"{what} {spec.name!r} is already declared as {declared}, "
                f"which conflicts with {spec}"
            )
        registry[spec.name] = spec
