import warnings
from collections import OrderedDict

import numpy as np

from nextnanopy.nnp.assistants import InputAssistant
from nextnanopy.shapes import GdsPolygonsRaw


class GdsPolygons(GdsPolygonsRaw):
    """GDSII polygons extruded into nextnano++ 3D region shapes.

    Loads 2D polygons from a GDSII layout file through the base `GdsPolygonsRaw`
    and turns each one into a 3D shape whose `text` is nextnano++ region syntax,
    ready to paste into a nextnano++ input file.

    Parameters
    ----------
    fullpath : str or pathlib.Path
        Path to the GDSII (`.gds`) file to load.
    unit : str, default='nm'
        Length unit the polygon coordinates are reported in; one of the keys of
        `nextnanopy.shapes.units_factor` ('nm', 'um', 'mm', 'm', 'si').
    by_spec_filter : list of tuple, default=None
        `(layer, datatype)` specs to keep. When None, every polygon of each cell
        is loaded regardless of layer.
    cells : list of str, default=None
        Names of the cells to read. When None, the library's top-level cells are used.

    Attributes
    ----------
    polygons_xy : list of numpy.ndarray
        One `(N, 2)` array of xy vertices per polygon, expressed in `unit`.
    labels : list
        One label per polygon; defaults to the polygon indices.
    nb_polygons : int
        Number of loaded polygons.
    unit : str
        Current length unit. Assigning a new value rescales `polygons_xy` in place.

    Notes
    -----
    nextnano++ only. The shapes produced here emit nextnano++ region syntax; the
    other products do not share it.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

    def get_obelisks(self, zi, zf):
        """Export each polygon into an `Obelisk` spanning `zi` to `zf`.

        Deprecated in favour of `get_polygonal_prisms`, which handles polygons with
        any number of vertices. This method is kept for compatibility.

        Parameters
        ----------
        zi : float
            Bottom z-coordinate of the extruded shapes, in `unit`.
        zf : float
            Top z-coordinate of the extruded shapes, in `unit`.

        Returns
        -------
        list of Obelisk
            One obelisk per edge of each polygon's corrected slice.

        Notes
        -----
        Emits a `DeprecationWarning`. It also reads `GdsPolygonsRaw.slices`, itself
        deprecated, which only treats polygons as four-vertex quadrilaterals;
        polygons with a different vertex count are not handled correctly.
        """
        warnings.warn(
            "The usage of get_obelisks is deprecated. Please, GdsPolygons.get_polygonal_prisms instead",
            DeprecationWarning,
            stacklevel=2,
        )
        shapes = []
        z = np.array([zi, zf] * 2)
        for si in self.slices:
            xs, ys = si.correct_xy()
            for x, y in zip(xs, ys, strict=True):
                kwargs = {
                    "base_x": x[:2],
                    "base_y": y[:2],
                    "base_z": z[:2],
                    "top_x": x[2:],
                    "top_y": y[2:],
                    "top_z": z[2:],
                }
                shapes.append(Obelisk(**kwargs))
        return shapes

    def get_polygonal_prisms(self, zi, zf):
        """Extrude each polygon into a `Polygonal_prism` spanning `zi` to `zf`.

        Parameters
        ----------
        zi : float
            Bottom z-coordinate of the extruded prisms, in `unit`.
        zf : float
            Top z-coordinate of the extruded prisms, in `unit`.

        Returns
        -------
        list of Polygonal_prism
            One prism per polygon, with the polygon as its base cross-section.

        Notes
        -----
        nextnano++ only. Unlike `get_obelisks`, polygons may have any number of
        vertices.
        """
        z = np.array([zi, zf])
        axes = ["x", "y", "z"]
        shapes = [Polygonal_prism(axes=axes, vertexes=xy, height=z) for xy in self.polygons_xy]
        return shapes


class Shape:
    def __init__(self):
        self._ia = InputAssistant()

    @property
    def text(self):
        return ""

    @property
    def preview(self):
        self._ia.preview(self.text, nums=False)


class Obelisk(Shape):
    def __init__(self, base_x, base_y, base_z, top_x, top_y, top_z):
        super().__init__()
        self.base_x = base_x
        self.base_y = base_y
        self.base_z = base_z
        self.top_x = top_x
        self.top_y = top_y
        self.top_z = top_z

    @property
    def text(self):
        return self._ia.region_obelisk(**self.kwargs)

    @property
    def kwargs(self):
        _kwargs = OrderedDict()
        keys = ["base_x", "base_y", "base_z", "top_x", "top_y", "top_z"]
        for key in keys:
            if key not in dir(self):
                raise KeyError(f"{key} is not defined in the attributes")
            else:
                _kwargs[key] = getattr(self, key)
        return _kwargs


class Polygonal_prism(Shape):
    def __init__(self, axes=("x", "y", "z"), vertexes=((10.5, 14.0),), height=(0, 10)):
        super().__init__()
        self.axes = axes
        self.vertexes = vertexes
        self.height = height

    @property
    def text(self):
        return self._ia.region_polygonal_prism(**self.kwargs)

    @property
    def kwargs(self):
        _kwargs = OrderedDict()
        keys = ["axes", "vertexes", "height"]
        for key in keys:
            if key not in dir(self):
                raise KeyError(f"{key} is not defined in the attributes")
            else:
                _kwargs[key] = getattr(self, key)
        return _kwargs
