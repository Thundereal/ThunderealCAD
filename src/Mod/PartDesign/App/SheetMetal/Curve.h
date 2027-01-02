// SPDX-License-Identifier: LGPL-2.1-or-later

/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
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

#pragma once

#include <vector>

#include <TopoDS_Edge.hxx>
#include <gp_Pnt.hxx>

namespace PartDesign::SheetMetal
{

/// An edge of a flat as a drawing file has it (Dxf.cpp, Svg.cpp)
struct FlatCurve
{
    enum class Kind
    {
        Line,
        Arc,
        Circle,
        Polyline
    };
    Kind kind = Kind::Line;
    /// A line's two ends; an arc's, counterclockwise seen from +Z from the
    /// first to the second; a polyline's points. A circle has none
    std::vector<gp_Pnt> points;
    /// An arc's and a circle's
    gp_Pnt center;
    double radius = 0;
    /// An arc of more than half a turn
    bool large = false;
};

/** What to write for an edge of a flat, which lies on XY
 *
 * Lines, arcs and circles as they are. A curve of another kind that lies on
 * a line, an arc or a circle, within 1e-5 mm all along, is written as that
 * (register 1696): what is drawn in the flat, folded and laid flat again, a
 * corner's relief, comes back as a spline through the same points. Any other
 * is a polyline that leaves it by 0.01 mm at most. Both are lengths, whatever
 * the edge's own; the ends are the edge's.
 */
FlatCurve flatCurve(const TopoDS_Edge& e);

}  // namespace PartDesign::SheetMetal
