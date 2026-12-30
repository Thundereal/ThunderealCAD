# SPDX-License-Identifier: LGPL-2.1-or-later

"""A shape made by ifcopenshell as the IFC file has it: a closed shell is a solid (register 1435)

From 0.8.0 on ifcopenshell gives the faces of a shell (of an IfcFacetedBrep, a tessellated face set,
a surface model) as so many loose faces; up to 0.7 SEW_SHELLS had it sew them. Its "reorient-shells"
does that now, but it makes a solid of an open shell and of a surface model too, and takes longer
than all the rest of the import for a solid of many facets. The faces share their edges already, so
the solids are made here."""


import FreeCAD

translate = FreeCAD.Qt.translate

# The names a representation of a body goes by
BODIES = ("BODY", "BODY-FALLBACK", "FACETATION", "TESSELLATION")
# The items that make one part of a shape, or more
SHAPES = (
    "IfcSolidModel",
    "IfcBooleanResult",
    "IfcCsgPrimitive3D",
    "IfcTessellatedFaceSet",
    "IfcShellBasedSurfaceModel",
    "IfcFaceBasedSurfaceModel",
)


def get_shape(geometry, ifcfile):
    """The Part shape of a geometry of ifcopenshell, in metres"""

    import Part

    shape = Part.Shape()
    shape.importBrepFromString(geometry.brep_data, False)
    if shape.isNull():
        return shape
    # There is a part for each item of the representation, in their order
    parts = get_parts(shape)
    if not any(is_loose(part) for part in parts):
        return shape
    surfaces = are_surfaces(get_representation(geometry, ifcfile))
    if len(surfaces) != len(parts):
        surfaces = [bool(surfaces) and all(surfaces)] * len(parts)
    kept = [
        (not surface and is_loose(part) and Part.solidOfClosedFaces(part)) or part
        for part, surface in zip(parts, surfaces)
    ]
    if all(new is old for new, old in zip(kept, parts)):
        return shape
    return Part.makeCompound(kept)


def get_problem(shape, product):
    """What of a product's body is not in the shape read of it, None for no shape at all, in words
    for the user; "" where all is there. A product that has no body has no problem."""

    bodies = get_bodies(product)
    if not bodies:
        return ""
    if shape is None or shape.isNull() or not shape.countElement("Vertex"):
        if is_cut_away(product, bodies[0]):
            return translate("BIM", "its openings leave nothing of its shape")
        return translate("BIM", "its shape could not be read")
    parts = get_parts(shape)
    items = [item for body in bodies for item in get_items(body)]
    if len(bodies) > 1 or not all(is_any(item, SHAPES) for item in items):
        return ""
    if len(parts) < len(items):
        return translate("BIM", "a part of its shape could not be read")
    if len(parts) == len(items):
        for part, item in zip(parts, items):
            solid = is_any(item, ("IfcSolidModel", "IfcBooleanResult", "IfcCsgPrimitive3D"))
            solid = solid or getattr(item, "Closed", None)
            if solid and is_loose(part) and part.countElement("Face"):
                return translate("BIM", "a solid of it does not close and is read as faces")
    return ""


def get_mesh_problem(mesh, product):
    """As get_problem(), of the triangles of a geometry of ifcopenshell"""

    bodies = get_bodies(product)
    read = set(getattr(mesh, "item_ids", None) or ())  # 0.8.0 and later
    if len(bodies) == 1 and read:
        items = get_items(bodies[0])
        # (a surface model goes by its shells here)
        surfaces = ("IfcShellBasedSurfaceModel", "IfcFaceBasedSurfaceModel")
        whole = all(is_any(item, surfaces) or item.id() in read for item in items)
        if not whole and all(is_any(item, SHAPES) for item in items):
            return translate("BIM", "a part of its shape could not be read")
    return ""


def not_valid():
    """The words for a shape that an import leaves out, as it is not valid"""

    return translate("BIM", "its shape is not valid and is left out")


def is_cut_away(product, body):
    """True for a product that has a shape, and with its openings an empty one"""

    if not getattr(product, "HasOpenings", None):
        return False
    from ifcopenshell import geom

    settings = geom.settings()
    try:
        if geom.create_shape(settings, product, body).geometry.verts:
            return False
        if hasattr(settings, "DISABLE_OPENING_SUBTRACTIONS"):
            settings.set(settings.DISABLE_OPENING_SUBTRACTIONS, True)
        else:
            settings.set("disable-opening-subtractions", True)
        return bool(geom.create_shape(settings, product, body).geometry.verts)
    except RuntimeError:
        return False


def report(product, problem):
    """Tell the user of a problem of a product's shape"""

    FreeCAD.Console.PrintWarning(
        "IFC: '%s' (%s #%d): %s\n" % (product.Name or "", product.is_a(), product.id(), problem)
    )


def get_bodies(product):
    """The representations of a product that say what its body is, where it has any"""

    shape = getattr(product, "Representation", None)
    return [
        body
        for body in (shape.Representations if shape else ())
        if (body.RepresentationIdentifier or "Body").upper() in BODIES and body.Items
    ]


def get_items(representation):
    """The items of a representation, those of a mapped one in place of the mapped item"""

    items = []
    for item in getattr(representation, "Items", None) or ():
        if item.is_a("IfcMappedItem"):
            items.extend(get_items(item.MappingSource.MappedRepresentation))
        else:
            items.append(item)
    return items


def is_any(item, names):
    """True for an item of one of these classes, or of one made from them"""

    return any(item.is_a(name) for name in names)


def get_parts(shape):
    """The shapes a compound of compounds is made of; loose faces stay together in theirs"""

    if shape.ShapeType != "Compound":
        return [shape]
    children = shape.childShapes()
    if not children or children[0].ShapeType == "Face":
        return [shape]
    return [part for child in children for part in get_parts(child)]


def is_loose(part):
    """True for a compound of faces, the only one get_parts() gives"""

    return part.ShapeType == "Compound"


def get_representation(geometry, ifcfile):
    """The representation a geometry was made of: its id begins with the one of that"""

    try:
        return ifcfile.by_id(int(str(geometry.id).split("-")[0]))
    except (RuntimeError, ValueError):
        return None


def are_surfaces(representation):
    """For each part of a representation's shape: True where it is no solid by what the file says,
    even if it is closed"""

    surfaces = []
    for item in get_items(representation):
        if item.is_a("IfcShellBasedSurfaceModel"):
            surfaces.extend([True] * len(item.SbsmBoundary))
        elif item.is_a("IfcFaceBasedSurfaceModel"):
            surfaces.extend([True] * len(item.FbsmFaces))
        else:
            # Of a tessellated face set, where it says so
            surfaces.append(getattr(item, "Closed", None) is False)
    return surfaces
