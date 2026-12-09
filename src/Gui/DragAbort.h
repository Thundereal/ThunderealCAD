/***************************************************************************
 *   Copyright (c) 2026 FreeCAD contributors                               *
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

#ifndef GUI_DRAGABORT_H
#define GUI_DRAGABORT_H

#include <functional>
#include <string>

#include <QObject>
#include <QPointer>

#include <FCGlobal.h>

namespace Gui
{

/** Esc, or a press of another mouse button, aborts a mouse drag -- the same
 * way everywhere in the application (docs/DragAbort.md).
 *
 * A drag registers when it begins and unregisters when it ends:
 * @code
 *   m_dragToken = DragAbort::begin({Qt::LeftButton, true,
 *                                   [this] { putBack(); }, "Move section line", this});
 *   ...
 *   DragAbort::end(m_dragToken);   // at the release, after committing
 * @endcode
 * While a drag is registered an event filter on the application takes Esc
 * -- its shortcut override, its key press, auto-repeat and release, for any
 * receiver, so no Esc shortcut fires -- and, where otherButtonsAbort holds,
 * the press of any mouse button but the drag's own; either calls abort()
 * once. abort() puts the dragged thing back as it was at the press and
 * ends the owner's drag state without committing (for a QGraphicsItem:
 * also letting go of the scene's mouse grabber).
 *
 * After an abort, until no mouse button is held, every mouse event, wheel
 * event, context menu event and Esc is taken, for any receiver: the rest of
 * the gesture does nothing. A context menu that comes with the last
 * release (Windows) is taken too. Then the filter goes, and the next Esc or
 * click means what it always meant. With no drag registered there is no
 * filter.
 *
 * One drag at a time: a begin() while another is registered aborts that
 * one first. The registration also ends, the drag left as it is and
 * abort() not called, when its owner is destroyed; and the drag is aborted
 * when the application goes inactive (its button's release is not seen
 * then).
 */
class GuiExport DragAbort: public QObject
{
    Q_OBJECT

public:
    using Token = quint64;

    struct Drag
    {
        /// the button that drags; its release ends what an abort leaves
        Qt::MouseButton button = Qt::LeftButton;
        /// false where another button is part of the gesture (navigation):
        /// then only Esc aborts
        bool otherButtonsAbort = true;
        /// puts the dragged thing back as at the press, commits nothing
        std::function<void()> abort;
        /// for the log
        std::string name;
        /// the registration ends with it, abort() not called
        QPointer<QObject> owner;
    };

    /// registers a drag that has begun; 0 if none is taken (no
    /// QApplication, or no abort())
    static Token begin(Drag drag);
    /// the drag ended: a no-op for a token that is not the registered
    /// drag's, so it can be called from both the end and the abort path
    static void end(Token token);

    /// whether a drag is registered
    static bool dragging();
    /// whether the filter is installed: a drag registered, or the rest of
    /// an aborted drag's gesture being taken
    static bool watching();
    /// drags aborted since the start, for tests
    static int aborted();

protected:
    bool eventFilter(QObject* watched, QEvent* event) override;

private:
    DragAbort();
    static DragAbort& instance();
    void install();
    void uninstall();
    void abortNow();
    void close();
    bool takeRest(QEvent* event);

    enum class State
    {
        Idle,       ///< nothing registered, no filter
        Dragging,   ///< a drag registered
        Taking,     ///< aborted: the rest of the gesture is taken
        Closing,    ///< every button up: a context menu that follows is taken
    };
    State m_state = State::Idle;
    Drag m_drag;
    Token m_token = 0;
    Qt::MouseButtons m_buttons;
    Token m_next = 0;
    int m_aborted = 0;
    bool m_installed = false;
};

}  // namespace Gui

#endif  // GUI_DRAGABORT_H
