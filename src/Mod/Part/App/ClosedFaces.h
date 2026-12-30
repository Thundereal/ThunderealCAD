// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef PART_CLOSEDFACES_H
#define PART_CLOSEDFACES_H

#include <TopoDS_Shape.hxx>
#include <Mod/Part/PartGlobal.h>

namespace Part
{

/** The solid that faces enclose, which share their edges already.
 *
 * Takes as many steps as there are edges: it goes from face to face over the
 * edges they share, turns the faces to one side, and sews and checks nothing.
 * That is what a file's facets need, a hundred thousand of them (register
 * 1435); BRepBuilderAPI_Sewing and ShapeFix_Shell take many times as long.
 *
 * @param shape: its faces are taken, whichever way each is turned
 * @return the solid, or a compound of solids for faces that make several apart
 * from each other. Null where the faces do not close, where an edge has more
 * than two faces, where they cannot be turned to one side, or where a part may
 * lie within another.
 */
PartExport TopoDS_Shape solidOfClosedFaces(const TopoDS_Shape& shape);

}  // namespace Part

#endif  // PART_CLOSEDFACES_H
