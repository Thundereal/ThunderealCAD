# SPDX-License-Identifier: LGPL-2.1-or-later

"""A shape made by ifcopenshell as the IFC file has it: a closed shell is a solid (register 1435)

From 0.8.0 on ifcopenshell gives the faces of a shell (of an IfcFacetedBrep, a tessellated face set,
a surface model) as so many loose faces; up to 0.7 SEW_SHELLS had it sew them. Its "reorient-shells"
does that now, but it makes a solid of an open shell and of a surface model too, and takes longer
than all the rest of the import for a solid of many facets. The faces share their edges already, so
the solids are made here."""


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
    even if it is closed. The items of a mapped representation are in place of the mapped item."""

    surfaces = []
    for item in getattr(representation, "Items", None) or ():
        if item.is_a("IfcMappedItem"):
            surfaces.extend(are_surfaces(item.MappingSource.MappedRepresentation))
        elif item.is_a("IfcShellBasedSurfaceModel"):
            surfaces.extend([True] * len(item.SbsmBoundary))
        elif item.is_a("IfcFaceBasedSurfaceModel"):
            surfaces.extend([True] * len(item.FbsmFaces))
        else:
            # Of a tessellated face set, where it says so
            surfaces.append(getattr(item, "Closed", None) is False)
    return surfaces
