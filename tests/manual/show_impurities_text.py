"""Manual check: read the `impurities{}` text DeviceBuilder produces.

Run it by hand, from anywhere:

    python tests/manual/show_impurities_text.py

It prints each impurity kind on its own, then several in one block, the
empty-registry case, and the message behind every rejection `add_impurity` can
raise. Nothing is asserted: the output is there to be read against nextnano++'s
`impurities{}` reference.

Impurities need no geometry, so the device is built on an empty in-memory library.

Needs the `gds` extra. No nextnano installation and no solver run are involved.
"""

import gdstk

from nextnanopy.nnp.gds import DeviceBuilder


def rule(title):
    print(f"\n{'=' * 78}\n== {title}\n{'=' * 78}\n")


def device():
    return DeviceBuilder(gdstk.Library(unit=1e-9))


def show_each_kind():
    rule("one impurity at a time")
    calls = (
        ("donor", dict(name="Si", kind="donor", energy=0.05, degeneracy=2)),
        ("acceptor", dict(name="C", kind="acceptor", energy=0.03, degeneracy=4)),
    )
    for label, kwargs in calls:
        dev = device()
        dev.add_impurity(**kwargs)
        print(f"-- {label}")
        print(f"   add_impurity({', '.join(f'{k}={v!r}' for k, v in kwargs.items())})")
        print(f"   stored: {dev.impurities[kwargs['name']]}")
        print(dev.impurities_text())
        print()


def show_several():
    rule("several impurities in one block, in declaration order")
    dev = device()
    dev.add_impurity("Si", kind="donor", energy=0.058, degeneracy=2)
    dev.add_impurity("Be", kind="acceptor", energy=0.028, degeneracy=4)
    print(f"declared: {list(dev.impurities)}\n")
    print(dev.impurities_text())


def show_empty():
    rule("no impurities declared")
    print(f"impurities_text() is {device().impurities_text()!r}, not an empty block,")
    print("so splicing it into an input file leaves nothing behind.")


def show_rejections():
    rule("what add_impurity refuses")
    dev = device()
    dev.add_impurity("Si", kind="donor", energy=0.05, degeneracy=2)
    calls = (
        ("unknown kind", dict(name="X", kind="dopant", energy=0.05, degeneracy=2)),
        ("charge, which the builder does not take", dict(name="X", kind="charge", energy=0.05)),
        ("donor without an energy", dict(name="X", kind="donor", degeneracy=2)),
        ("donor without a degeneracy", dict(name="X", kind="donor", energy=0.05)),
        ("a conflicting redeclaration", dict(name="Si", energy=0.06, degeneracy=2)),
    )
    for label, kwargs in calls:
        try:
            dev.add_impurity(**kwargs)
        except ValueError as error:
            print(f"-- {label}\n   ValueError: {error}\n")
        else:
            print(f"-- {label}\n   accepted\n")

    dev.add_impurity("Si", kind="donor", energy=0.05, degeneracy=2)
    print(f"declaring 'Si' again, identically: no-op, registry is {list(dev.impurities)}")


def show_shared_names():
    rule("a contact and an impurity may share a name")
    dev = device()
    dev.add_contact("Si", barrier=0.75)
    dev.add_impurity("Si", kind="donor", energy=0.05, degeneracy=2)
    print("The two registries are separate, so one name can appear in both:")
    print(f"  contacts   {list(dev.contacts)}")
    print(f"  impurities {list(dev.impurities)}")


def main():
    show_each_kind()
    show_several()
    show_empty()
    show_rejections()
    show_shared_names()


if __name__ == "__main__":
    main()
