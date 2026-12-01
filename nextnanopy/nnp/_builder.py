"""Render a device's accumulated state as nextnano++ input text.

Private: the functions here are what `DeviceBuilder`'s export methods delegate to,
and user code reaches them through those methods.

Notes
-----
Each function takes the builder and reads its registries duck-typed, without
importing the module the builder lives in -- that module imports this one, so the
reverse edge would make the pair circular.

`InputAssistant` is the only import, and it pulls in nothing but
`utils.formatting`. nnp's legacy shape classes emit the same syntax, but reach it
through the whole `GdsPolygonsRaw` stack, where the assistant does it in one call.
"""

from nextnanopy.nnp.assistants import InputAssistant

_ia = InputAssistant()


def contacts_text(device, block=True) -> str:
    """Return the `contacts{}` block, or an empty string if no contact is declared."""
    contacts = list(device.contacts.values())
    blocks = [_contact_text(contact) for contact in contacts]
    return _wrapped(_ia.contacts_block, blocks, block)


def impurities_text(device, block=True) -> str:
    """Return the `impurities{}` block, or an empty string if none is declared."""
    impurities = list(device.impurities.values())
    blocks = [_impurity_text(impurity) for impurity in impurities]
    return _wrapped(_ia.impurities_block, blocks, block)


def grid_text(device, block=True) -> str:
    """Return the `grid{}` block, or an empty string if no grid line was added."""
    grid = device.grid
    blocks = [_grid_axis_text(grid[axis]) for axis in ("x", "y", "z") if axis in grid]
    return _wrapped(_ia.grid_block, blocks, block)


def structure_text(device, block=True) -> str:
    """Return the `structure{}` block, or an empty string if no region was added."""
    blocks = [_region_text(region) for region in device.regions]
    return _wrapped(_ia.structure_block, blocks, block)


def _wrapped(enclose, blocks, block) -> str:
    """Join `blocks`, enclosed by `enclose` unless `block` is false. Empty stays empty."""
    if not blocks:
        return ""
    return enclose(*blocks) if block else _ia.lines(*blocks)


def text(device) -> str:
    """Return the device's blocks, in input-file order, separated by blank lines."""
    sections = (
        grid_text(device),
        impurities_text(device),
        contacts_text(device),
        structure_text(device),
    )
    return "\n\n".join(section for section in sections if section)


def _contact_text(contact):
    if contact.kind == "schottky":
        return _ia.contacts_schottky(contact.name, contact.bias, contact.barrier)
    if contact.kind == "fermi":
        return _ia.contacts_fermi(contact.name, contact.bias)
    if contact.kind == "ohmic":
        return _ia.contacts_ohmic(contact.name, contact.bias, shift=contact.shift)
    raise ValueError(f"{contact.kind!r} is not a nextnano++ contact kind")


def _impurity_text(impurity):
    if impurity.kind == "donor":
        return _ia.impurities_donor(impurity.name, impurity.energy, impurity.degeneracy)
    if impurity.kind == "acceptor":
        return _ia.impurities_acceptor(impurity.name, impurity.energy, impurity.degeneracy)
    raise ValueError(f"{impurity.kind!r} is not a nextnano++ impurity kind")


def _grid_axis_text(grid_axis):
    lines = sorted(grid_axis.lines.items())
    return _ia.grid_axis(*lines, axis=grid_axis.axis)


def _region_text(region):
    blocks = [
        _ia.region_polygonal_prism(
            axes=region.axes,
            vertexes=[(float(first), float(second)) for first, second in polygon],
            height=region.extent,
        )
        for polygon in region.polygons
    ]
    blocks.append(_material_text(region.material))
    if region.contact is not None:
        blocks.append(_ia.region_contact(region.contact))
    if region.doping is not None:
        blocks.append(_doping_text(region.doping))

    block = _ia.region_block(*blocks)
    if region.name is None:
        return block
    # nextnano++ region{} has no name keyword, so the builder's own label goes above it.
    return _ia.lines(f"{_ia.rc['comment']}{region.name}", block)


def _material_text(material):
    if isinstance(material, str):
        return _ia.region_binary(material)
    name, alloy_x = material
    return _ia.region_ternary_constant(name, alloy_x)


def _doping_text(doping):
    if doping == "remove":
        return _ia.region_doping_remove()
    name, conc = doping
    return _ia.region_doping_constant(name, conc)
