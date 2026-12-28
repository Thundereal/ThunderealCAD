// SPDX-License-Identifier: LGPL-2.1-or-later

/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder)                            *
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This library is free software; you can redistribute it and/or         *
 *   modify it under the terms of the GNU Library General Public           *
 *   License as published by the Free Software Foundation; either          *
 *   version 2 of the License, or (at your option) any later version.      *
 *                                                                         *
 *   This library  is distributed in the hope that it will be useful,      *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with this library; see the file COPYING.LIB. If not,    *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,         *
 *   Suite 330, Boston, MA  02111-1307, USA                                *
 *                                                                         *
 ***************************************************************************/

#ifndef PART_MAKEOFFSETWIRES_H
#define PART_MAKEOFFSETWIRES_H

#include <memory>
#include <vector>

#include <BRepBuilderAPI_MakeShape.hxx>
#include <BRepTools_History.hxx>
#include <GeomAbs_JoinType.hxx>
#include <TopTools_DataMapOfShapeListOfInteger.hxx>
#include <TopTools_IndexedMapOfShape.hxx>
#include <TopoDS_Wire.hxx>
#include <gp_Pln.hxx>

#include <Mod/Part/PartGlobal.h>

namespace Part
{

/** The 2D offset of several wires of one plane at once (register 1326)
 *
 * A positive offset grows the region the closed wires bound, a negative one
 * shrinks it, whichever way each wire runs: an outline goes the one way, a
 * hole in it the other, an island in that hole as the outline again.
 *
 * Each wire is offset by itself, and what comes of them is joined by a flat
 * boolean only where it meets. OCCT's own offset of several wires is not
 * used. It goes by the way each wire runs; and those that move into the space
 * between them it takes as holes of one endless face, whose medial axis it
 * computes jointly. With an ellipse or a spline among them that ends the
 * program for one layout in seven, and it joins circles that grow into one
 * another wrongly, also where every wire runs as it should.
 *
 * An open wire's offset is the closed outline round it. It adds to a region
 * that grows, and is cut out of one that shrinks where the wire lies in it.
 * With open results asked for it stays an open wire beside the others.
 *
 * Generated() tells for an edge or vertex of a source wire what came of it,
 * as OCCT's does, so the elements get the same names.
 */
class PartExport MakeOffsetWires: public BRepBuilderAPI_MakeShape
{
public:
    MakeOffsetWires(const gp_Pln& plane, GeomAbs_JoinType join, bool openResult);
    ~MakeOffsetWires() override;
    // Said for Windows, where a class that is exported gets both made
    MakeOffsetWires(const MakeOffsetWires&) = delete;
    MakeOffsetWires& operator=(const MakeOffsetWires&) = delete;

    void addWire(const TopoDS_Wire& wire);
    /// Throws Base::CADKernelError where a wire cannot be offset by itself.
    /// Not done, with no exception, where nothing is left.
    void perform(double offset);

    /// How many of the wires left nothing: shrunk away, or covered by another
    int swallowed() const
    {
        return mySwallowed;
    }

    const TopTools_ListOfShape& Generated(const TopoDS_Shape& shape) override;
    const TopTools_ListOfShape& Modified(const TopoDS_Shape& shape) override;
    Standard_Boolean IsDeleted(const TopoDS_Shape& shape) override;

private:
    struct Item;

    void place(double offset);
    void offsetAlone(Item& item);
    std::vector<std::vector<size_t>> meeting() const;
    std::vector<TopoDS_Shape> join(const std::vector<size_t>& set);

    gp_Pln myPlane;
    GeomAbs_JoinType myJoin;
    bool myOpenResult;
    int mySwallowed = 0;
    std::vector<std::unique_ptr<Item>> myItems;
    std::vector<Handle(BRepTools_History)> myHistories;
    TopTools_DataMapOfShapeListOfInteger myOwners;
    TopTools_IndexedMapOfShape myElements;
};

}  // namespace Part

#endif  // PART_MAKEOFFSETWIRES_H
