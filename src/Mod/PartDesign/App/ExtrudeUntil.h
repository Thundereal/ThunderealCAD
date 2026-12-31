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

#ifndef PARTDESIGN_EXTRUDE_UNTIL_H
#define PARTDESIGN_EXTRUDE_UNTIL_H

#include <vector>

#include <gp_Dir.hxx>
#include <gp_Pnt.hxx>

#include <Mod/Part/App/TopoShape.h>

namespace PartDesign {

/** Tells whether an extrusion ends at the faces it is made up to
 *
 * Lines run along the extrusion from points spread over the profile. Where one
 * meets a face the extrusion must fill it up to the first it meets, and nowhere
 * behind. Only a clear line counts: it starts away from the profile's edges and
 * meets the face away from the face's edges and not at a flat angle. A line that
 * meets nothing says nothing, so no line at all is no objection.
 */
class ExtrusionEnd
{
public:
    ExtrusionEnd(const Part::TopoShape &profile, const Part::TopoShape &faces, const gp_Dir &dir);

    /// The extrusion by itself
    bool isRight(const Part::TopoShape &prism) const;
    /// The extrusion as what the base has lost
    bool isRight(const Part::TopoShape &base, const Part::TopoShape &result) const;

private:
    struct Line {
        gp_Pnt before;               ///< just before the first face it meets
        std::vector<gp_Pnt> behind;  ///< just behind it, and between and behind the others
    };
    std::vector<Line> lines;
};

/** The profile extruded beyond the faces, split by them, and of the pieces
 * those that stand on the profile
 *
 * Null where the faces do not cut such a piece off: it still reaches the far
 * end, or a face ends within it.
 */
Part::TopoShape extrudeAndSplit(const Part::TopoShape &profile,
                                const Part::TopoShape &faces,
                                const gp_Dir &dir,
                                const App::StringHasherRef &hasher);

/** Of many faces those that an extrusion of the profile can meet, each part of
 * the profile by itself
 *
 * All of them where one has no limits.
 */
std::vector<Part::TopoShape> facesInReach(const Part::TopoShape &profile,
                                          const Part::TopoShape &faces,
                                          const gp_Dir &dir);

} // namespace PartDesign

#endif // PARTDESIGN_EXTRUDE_UNTIL_H
