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


def contacts_text(device) -> str:
    """Return the `contacts{}` block, or an empty string if no contact is declared."""
    contacts = list(device.contacts.values())
    if not contacts:
        return ""
    return _ia.contacts_block(*[_contact_text(contact) for contact in contacts])


def _contact_text(contact):
    if contact.kind == "schottky":
        return _ia.contacts_schottky(
            contact.name, contact.bias, contact.barrier, steps=contact.steps
        )
    if contact.kind == "fermi":
        return _ia.contacts_fermi(contact.name, contact.bias, steps=contact.steps)
    if contact.kind == "ohmic":
        return _ia.contacts_ohmic(
            contact.name, contact.bias, shift=contact.shift, steps=contact.steps
        )
    raise ValueError(f"{contact.kind!r} is not a nextnano++ contact kind")
