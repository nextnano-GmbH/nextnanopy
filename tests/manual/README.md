# Manual checks

Scripts to run by hand when the point is to look at what the code produces rather
than to assert something about it. They print; a human judges.

They are deliberately **not** collected by pytest: no filename here starts with
`test_`, and nothing in `tests/` imports them.

```bash
python tests/manual/show_contacts_text.py
python tests/manual/show_impurities_text.py
python tests/manual/show_structure_text.py
python tests/manual/show_grid_text.py
```

| script | what it shows |
| --- | --- |
| `show_contacts_text.py` | The `contacts{}` text `nextnanopy.nnp.gds.DeviceBuilder` produces: each kind on its own, several in one block, the empty registry, and every rejection `add_contact` can raise. |
| `show_impurities_text.py` | The same for `impurities{}` and `add_impurity` -- donors and acceptors only -- plus the two registries sharing a name. |
| `show_structure_text.py` | The `structure{}` text: union and per-polygon regions, both material forms, contacts and doping inside a region, axis permutation, orientation normalization, `text()` and `validate()`, the `block=False` form of a section, and every rejection `add_region` can raise. |
| `show_grid_text.py` | The `grid{}` text: one axis, three axes in x/y/z order, a refining second call, the empty case, `grid{}` in its place in `text()`, lines matched to every point of every region, a region reaching outside the grid, and every rejection `add_grid_lines` can raise. |

Needs the `gds` extra (`pip install -e ".[dev]"` covers it). No nextnano
installation is involved, and nothing here runs a solver.
