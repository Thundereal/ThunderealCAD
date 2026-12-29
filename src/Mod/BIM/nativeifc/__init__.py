"""Shared NativeIFC availability helpers."""

import ctypes
import glob
import importlib.util
import os
import sys

import FreeCAD

translate = FreeCAD.Qt.translate

_ifcopenshell_state = {"available": None, "reported_missing": False, "geometry": False}


def invalidate_ifcopenshell_cache():
    """Clears the cached ifcopenshell availability state."""

    _ifcopenshell_state["available"] = None
    _ifcopenshell_state["reported_missing"] = False


def has_ifcopenshell(report=False):
    """Returns True when ifcopenshell is importable in this runtime."""

    if _ifcopenshell_state["available"] is None:
        _ifcopenshell_state["available"] = importlib.util.find_spec("ifcopenshell") is not None

    if report and not _ifcopenshell_state["available"]:
        report_missing_ifcopenshell()

    return _ifcopenshell_state["available"]


def schema_libraries():
    """The libraries of ifcopenshell that have the classes of an IFC schema, one for each
    schema the package brings. They are in the "lib" folder that its Python part is under."""

    spec = importlib.util.find_spec("ifcopenshell")
    folder = os.path.dirname(spec.origin) if spec and spec.origin else ""
    while folder and folder != os.path.dirname(folder):
        found = glob.glob(os.path.join(glob.escape(folder), "ifcopenshell_parse_schema_*.dylib"))
        if found:
            return sorted(found)
        folder = os.path.dirname(folder)
    return []


def prepare_geometry():
    """To be called before the first use of ifcopenshell.geom, in every place that uses it.

    On macOS the first shape made of an IFC file ended the program ("missing symbol called",
    register 1429). The package is linked with a flat name space there: the library that maps a
    schema's geometry asks for the schema's classes without saying which library has them, and
    the one that has them came in through a plug-in, which keeps it out of that search. Loaded
    here for all to see, they are found. A package linked without the flat name space does not
    need this, and is not harmed by it.
    """

    if _ifcopenshell_state["geometry"]:
        return
    _ifcopenshell_state["geometry"] = True
    if sys.platform != "darwin":
        return
    for path in schema_libraries():
        try:
            ctypes.CDLL(path, ctypes.RTLD_GLOBAL)
        except OSError as error:
            FreeCAD.Console.PrintLog("IFC schema library not loaded: %s\n" % error)


def report_missing_ifcopenshell():
    """Reports the missing ifcopenshell dependency once per runtime."""

    if _ifcopenshell_state["reported_missing"]:
        return

    FreeCAD.Console.PrintError(
        translate(
            "BIM",
            "IfcOpenShell was not found on this system. IFC support is disabled",
        )
        + "\n"
    )
    _ifcopenshell_state["reported_missing"] = True
