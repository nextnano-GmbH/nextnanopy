"""Manual check: read the `contacts{}` text DeviceBuilder produces.

Run it by hand, from anywhere:

    python tests/manual/show_contacts_text.py

It prints each contact kind on its own, then several contacts in one block, the
empty-registry case, and the message behind every rejection `add_contact` can
raise. Nothing is asserted: the output is there to be read against nextnano++'s
`contacts{}` reference.

Contacts need no geometry, so the device is built on an empty in-memory library;
the first section shows the constructor against a real file as well.

Needs the `gds` extra. No nextnano installation and no solver run are involved.
"""

from pathlib import Path

import gdstk

from nextnanopy.nnp.gds import DeviceBuilder

GDS_FILE = Path(__file__).resolve().parents[1] / "gds" / "example0.gds"


def rule(title):
    print(f"\n{'=' * 78}\n== {title}\n{'=' * 78}\n")


def device():
    return DeviceBuilder(gdstk.Library(unit=1e-9))


def show_construction():
    rule("the bound library")
    print(f"DeviceBuilder({GDS_FILE.name!r})             unit = {DeviceBuilder(GDS_FILE).unit}")
    print(
        f"DeviceBuilder({GDS_FILE.name!r}, unit=1e-6)  "
        f"unit = {DeviceBuilder(GDS_FILE, unit=1e-6).unit}"
    )

    library = gdstk.Library(unit=1e-6)
    built = DeviceBuilder(library, unit=1e-9)
    print(f"DeviceBuilder(library, unit=1e-9)        unit = {built.unit}  (the library's own)")
    print(f"dev.library is library                   {built.library is library}")


def show_each_kind():
    rule("one contact at a time")
    calls = (
        ("schottky, single bias", dict(name="gate", kind="schottky", bias=0.0, barrier=0.75)),
        (
            "schottky, swept",
            dict(name="gate", kind="schottky", bias=[0.0, 0.5], barrier=0.75, steps=6),
        ),
        ("fermi", dict(name="lead", kind="fermi", bias=0.1)),
        ("fermi, swept", dict(name="lead", kind="fermi", bias=[0.0, 0.2], steps=4)),
        ("ohmic", dict(name="source", kind="ohmic", bias=0.0)),
        ("ohmic, with a shift", dict(name="source", kind="ohmic", bias=0.0, shift=0.05)),
    )
    for label, kwargs in calls:
        dev = device()
        dev.add_contact(**kwargs)
        print(f"-- {label}")
        print(f"   add_contact({', '.join(f'{k}={v!r}' for k, v in kwargs.items())})")
        print(f"   stored: {dev.contacts[kwargs['name']]}")
        print(dev.contacts_text())
        print()


def show_several():
    rule("several contacts in one block, in declaration order")
    dev = device()
    dev.add_contact("drain", kind="ohmic", bias=[0.0, 0.5], shift=0.05, steps=10)
    dev.add_contact("source", kind="ohmic", bias=0.0)
    dev.add_contact("gate", kind="schottky", bias=-1.0, barrier=0.75)
    dev.add_contact("back_gate", kind="fermi", bias=0.0)
    print(f"declared: {list(dev.contacts)}\n")
    print(dev.contacts_text())


def show_empty():
    rule("no contacts declared")
    print(f"contacts_text() is {device().contacts_text()!r}, not an empty contacts{{}} block,")
    print("so splicing it into an input file leaves nothing behind.")


def show_rejections():
    rule("what add_contact refuses")
    dev = device()
    dev.add_contact("gate", kind="schottky", bias=0.0, barrier=0.75)
    calls = (
        ("unknown kind", dict(name="g", kind="ideal", bias=0.0)),
        ("schottky without a barrier", dict(name="g", kind="schottky", bias=0.0)),
        ("barrier on a fermi contact", dict(name="g", kind="fermi", bias=0.0, barrier=0.75)),
        ("shift on a schottky contact", dict(name="g", bias=0.0, barrier=0.75, shift=0.05)),
        ("steps without a bias sweep", dict(name="g", bias=0.0, barrier=0.75, steps=3)),
        ("empty bias", dict(name="g", bias=[], barrier=0.75)),
        ("a conflicting redeclaration", dict(name="gate", bias=0.0, barrier=0.8)),
    )
    for label, kwargs in calls:
        try:
            dev.add_contact(**kwargs)
        except ValueError as error:
            print(f"-- {label}\n   ValueError: {error}\n")
        else:
            print(f"-- {label}\n   accepted\n")

    dev.add_contact("gate", kind="schottky", bias=0.0, barrier=0.75)
    print(f"declaring 'gate' again, identically: no-op, registry is {list(dev.contacts)}")


def main():
    show_construction()
    show_each_kind()
    show_several()
    show_empty()
    show_rejections()


if __name__ == "__main__":
    main()
