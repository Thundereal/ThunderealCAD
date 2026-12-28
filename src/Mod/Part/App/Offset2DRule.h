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

#ifndef PART_OFFSET2DRULE_H
#define PART_OFFSET2DRULE_H

#include <App/PropertyStandard.h>

#include "TopoShape.h"

namespace Part
{

/** How a feature offsets several wires at once: its hidden _OffsetRule
 *
 * Until register 1326 wires offset together went by the way each of them runs,
 * some growing as others shrank. A file may hold such a result, and others may
 * be built on it.
 *
 *  1, Each:  every wire by itself (TopoShape::EachWire): any feature made now.
 *  0, Unset: a feature from a file that has no rule. At its next recompute with
 *            wires offset together it is made both ways. Where they are the
 *            same it goes on by Each; where they differ in size, by Older.
 *            Where the sizes agree, but the elements come in another order or
 *            by other names, nothing is wrong, and what is built on them would
 *            lose them: it is as it was, nothing is said, and the next
 *            recompute looks again.
 * -1, Older: as it was, and said: once at each recompute and on the object.
 *
 * The older way is not taken for wires with which it may end the program:
 * where any of them has an edge that is neither a line nor of a circle, or
 * closed ones lie beside open ones whose result stays open.
 *
 * One of these for each execute(): make() for each shape, then finish().
 */
class PartExport Offset2DRule
{
public:
    enum Rule : long
    {
        Older = -1,
        Unset = 0,
        Each = 1,
    };

    Offset2DRule(const App::DocumentObject& object, App::PropertyInteger& rule);

    TopoShape make(const TopoShape& source,
                   const App::StringHasherRef& hasher,
                   double offset,
                   TopoShape::JoinType join,
                   bool fill,
                   bool openResult,
                   bool intersection);

    /// Sets the rule that is found, and tells in the report view what there is
    /// to tell
    void finish();

    /// \a setting, one of the offset's, is about to be set: \a rule is Each
    /// from now on, within the change's undo step. To be called from
    /// onBeforeChange(), which hears also of a value set to what it is; that
    /// is no change of it, and tells onChanged() nothing. Not where it is
    /// computed: by an expression, or in a recompute.
    static void settingSet(App::DocumentObject& object,
                           const App::Property& setting,
                           App::PropertyInteger& rule);

    /// What is told of a feature by an older rule; nothing for another
    static const char* note(const App::PropertyInteger& rule);

private:
    const App::DocumentObject& object;
    App::PropertyInteger& rule;
    TopoShape::EachWire each;
    /// Made both ways, or the new way for want of a safe older one
    bool settled = false;
    bool differs = false;
    bool reordered = false;
    /// Some of it is made the older way
    bool older = false;
    bool unsafe = false;
};

}  // namespace Part

#endif  // PART_OFFSET2DRULE_H
