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


#ifndef GUI_TREEITEMTEXT_H
#define GUI_TREEITEMTEXT_H

#include <QString>

#include <FCGlobal.h>

namespace Gui
{

class ViewProviderDocumentObject;

/** A view provider whose line in the tree has a text of its own while the
 * user has not named the object: a datum target reads A1, by its datum's
 * letter and its number (register 1387). The Label is left as it is.
 */
class GuiExport TreeItemText
{
public:
    virtual ~TreeItemText();

    /// The line's text; empty for the Label
    virtual QString treeItemText() const = 0;

    /// The text the lines of \a vp have
    static QString of(const ViewProviderDocumentObject& vp);
    /// It is another now: the lines are written again
    static void changed(const ViewProviderDocumentObject& vp);
};

}  // namespace Gui

#endif  // GUI_TREEITEMTEXT_H
