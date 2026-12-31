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


#ifndef GUI_NOT_RESTORED_BOX_H
#define GUI_NOT_RESTORED_BOX_H

#include <vector>

#include <QStringList>

class QWidget;

namespace App
{
class Document;
struct NotRestored;
}

namespace Gui
{

/// Each of `left` as the user knows it, "Shape of Box", by the names the
/// property view shows
QStringList notRestoredNames(const App::Document& doc, const std::vector<App::NotRestored>& left);

/** What of a document could not be taken from where it was, a version or its
 * file (register 1282, 1296, 1304): `first` says that of the case, then come the
 * first five of `names`, and `last` ends it. The report view has all of them.
 */
void showNotRestored(QWidget* parent, const QString& title, const QString& first,
                     const QStringList& names, const QString& last);

/** Say it of documents that are opened, once for all that open together: of those the
 * user opens. One that a script opens has the report view, as nobody may be there to
 * close a box (register 1620).
 */
void watchLostValues();

/// While one lives, a document that is opened is opened by the user, but for one that a
/// script opens within. As in Application::open(), which says it for itself
class OpenedByUser
{
public:
    OpenedByUser();
    ~OpenedByUser();
    OpenedByUser(const OpenedByUser&) = delete;
    OpenedByUser& operator=(const OpenedByUser&) = delete;
    static bool active();
};

}  // namespace Gui

#endif  // GUI_NOT_RESTORED_BOX_H
