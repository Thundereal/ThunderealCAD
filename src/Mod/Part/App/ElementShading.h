/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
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

#ifndef PART_ELEMENTSHADING_H
#define PART_ELEMENTSHADING_H

#include <Mod/Part/PartGlobal.h>

namespace App
{
class PropertyElementAppearance;
}

namespace Part
{

/** Change the looks of an object's faces over to PBR, or back to Phong
 *
 * The shading model is a list's and no look's: a look given to a list is
 * read in the model that list is in, and a metal written to a Phong one is
 * a metal no more. The object's own look, the faces held by number and the
 * ones held by name are three lists, so all three go over before a look of
 * the other model is written to any of them. Each face is converted to what
 * it was drawn with (App::AppearanceList::convertPBR). Edges and vertices,
 * which share the list of the names, keep their colours.
 */
PartExport void setFacesPBR(App::PropertyElementAppearance &store, bool pbr);

}  // namespace Part

#endif  // PART_ELEMENTSHADING_H
