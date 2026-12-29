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


#ifndef PMIGUI_ACTIVEDATUM_H
#define PMIGUI_ACTIVEDATUM_H

namespace App
{
class Document;
}
namespace PMI
{
class Datum;
}

namespace PMIGui
{

/// The active object of a 3D view the next datum targets go to
static const char PMIDATUMKEY[] = "pmidatum";

/** The datum the next targets are of (register 1386), one in a document: the
 * one a datum target just made is of, or one the user made active from its
 * menu. Marked in the tree as an active PMI view is, and said in the panel.
 * It ends with the panel: forgotten, it would take the spots meant for another
 * datum. Neither saved nor a step.
 */
namespace ActiveDatum
{
/// The active datum of \a doc, or null
PMI::Datum* of(const App::Document* doc);
/// \a datum active in place of the one that was
void set(PMI::Datum* datum);
void letGo(const App::Document* doc);
/// The number of its next target: the largest there is and one
int next(const PMI::Datum* datum);
}  // namespace ActiveDatum

}  // namespace PMIGui

#endif  // PMIGUI_ACTIVEDATUM_H
