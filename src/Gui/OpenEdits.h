// SPDX-License-Identifier: LGPL-2.1-or-later

/****************************************************************************
 *   This file is part of FreeCAD.                                          *
 *                                                                          *
 *   FreeCAD is free software: you can redistribute it and/or modify it     *
 *   under the terms of the GNU Lesser General Public License as            *
 *   published by the Free Software Foundation, either version 2.1 of the   *
 *   License, or (at your option) any later version.                        *
 *                                                                          *
 *   FreeCAD is distributed in the hope that it will be useful, but         *
 *   WITHOUT ANY WARRANTY; without even the implied warranty of             *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU       *
 *   Lesser General Public License for more details.                        *
 *                                                                          *
 *   You should have received a copy of the GNU Lesser General Public       *
 *   License along with FreeCAD. If not, see                                *
 *   <https://www.gnu.org/licenses/>.                                       *
 ***************************************************************************/

#ifndef GUI_OPENEDITS_H
#define GUI_OPENEDITS_H

#include <vector>

#include <QIcon>
#include <QObject>
#include <QPointer>
#include <QString>

#include <fastsignals/signal.h>
#include <FCGlobal.h>

namespace Gui
{

class Document;
class MDIView;
class ViewProvider;
class ViewProviderDocumentObject;

/** The edits open in any document, as the user meets them from another one
 * (docs/TaskPanelPerView.md sec 17, register 1123)
 */
namespace OpenEdits
{

/// \a icon with the mark of an open edit: a disc in the colour of the tree's
/// row in edit with a pencil in it, over the corner, large enough to be seen in
/// an icon of 16 pixels
GuiExport QIcon marked(const QIcon& icon);

/// Every edit open in \a gdoc, in whichever view it runs: the edits of its
/// objects, and the one it describes (which may be of an object of another
/// document, edited through a link)
GuiExport std::vector<ViewProviderDocumentObject*> of(Gui::Document* gdoc);

/// The view the edit of \a vp in \a gdoc runs in, else one of the document's
GuiExport MDIView* viewOf(Gui::Document* gdoc, const ViewProvider* vp);

/// Bring that view to the front; false when there is none
GuiExport bool goTo(Gui::Document* gdoc, const ViewProvider* vp);

/** End the edit of \a vp as OK in its task panel does, in its view, and come
 * back to the view in front now. Where the panel does not take OK the edit
 * goes on, and its view stays in front. An edit without a panel ends as End
 * edit ends it. Returns whether it has ended.
 */
GuiExport bool finish(Gui::Document* gdoc, const ViewProvider* vp);

/** Say \a said, which the edit of \a vp in \a gdoc stands in the way of, in a
 * box that stays until it is closed: with "Go there" and "Finish that edit".
 * Not modal, and nothing where the edit's view is the one in front -- there
 * its panel is in sight, and the caller's line in the status bar is enough --
 * or where a client of a served document asks. Returns whether it is shown.
 */
GuiExport bool sayInTheWay(const QString& title,
                           const QString& said,
                           Gui::Document* gdoc,
                           const ViewProvider* vp);

}  // namespace OpenEdits

/** The mark on the tab of a view an edit runs in: a pencil in its icon. One
 * for the program, made by the main window.
 */
class OpenEditMarks: public QObject
{
    Q_OBJECT

public:
    explicit OpenEditMarks(QObject* parent);
    ~OpenEditMarks() override;

private:
    /// Once the event is done: a session is still on record as it ends
    void later();
    void refresh();

    bool queued = false;
    std::vector<fastsignals::scoped_connection> connections;
};

}  // namespace Gui

#endif  // GUI_OPENEDITS_H
