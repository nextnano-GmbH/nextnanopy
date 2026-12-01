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

from dataclasses import dataclass

import gdstk

from nextnanopy.gds import load_library
from nextnanopy.nnp import _builder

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

    Notes
    -----
    This API is provisional and may change without the usual deprecation period.

    The library is mandatory. The builder is a GDS front end, not a general
    geometry accumulator, so geometry from elsewhere goes into a `gdstk.Library`
    built in memory, which is then passed here.

    `unit` is ignored when a `gdstk.Library` is passed -- that library's own unit
    wins. The builder converts no coordinate anywhere.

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

    def contacts_text(self) -> str:
        """Return the declared contacts as nextnano++ input text.

        Notes
        -----
        A fragment to splice into an input file: the contacts block and nothing
        else. It is an empty string when no contact is declared, rather than an
        empty block.
        """
        return _builder.contacts_text(self)

    def impurities_text(self) -> str:
        """Return the declared impurities as nextnano++ input text.

        Notes
        -----
        A fragment to splice into an input file: the impurities block and nothing
        else. It is an empty string when no impurity is declared, rather than an
        empty block.
        """
        return _builder.impurities_text(self)

    def _declare(self, registry, spec, what):
        """Put `spec` in `registry` under its name, rejecting a conflicting redeclaration."""
        declared = registry.get(spec.name)
        if declared is not None and declared != spec:
            raise ValueError(
                f"{what} {spec.name!r} is already declared as {declared}, "
                f"which conflicts with {spec}"
            )
        registry[spec.name] = spec
