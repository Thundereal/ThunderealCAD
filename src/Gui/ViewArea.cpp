/***************************************************************************
 *   Copyright (c) 2026 realthunder <realthunder.dev@gmail.com>            *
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

#include "PreCompiled.h"

#ifndef _PreComp_
# include <cctype>
# include <cmath>
# include <map>
# include <string>
# include <QApplication>
# include <QCloseEvent>
# include <QElapsedTimer>
# include <QContextMenuEvent>
# include <QHelpEvent>
# include <QKeyEvent>
# include <QLabel>
# include <QPixmap>
# include <QMdiSubWindow>
# include <QMenu>
# include <QMouseEvent>
# include <QTimer>
# include <QPainter>
# include <QPainterPath>
# include <QAbstractScrollArea>
# include <QScrollBar>
# include <QSplitter>
# include <QToolTip>
# include <QVBoxLayout>
#endif

#include <App/Document.h>
#include <App/DocumentObject.h>
#include <Base/Tools.h>
#include <Base/Console.h>

#include "ViewArea.h"
#include "ViewAreaCanvas.h"
#include "ViewWorkbench.h"

#include "Application.h"
#include "Command.h"
#include "Document.h"
#include "InputHint.h"
#include "InputHintWidget.h"
#include "MainWindow.h"
#include "TaskView/TaskPanelHost.h"
#include "OpenViewParams.h"
#include "OverlayManager.h"
#include "OverlayScrollBars.h"
#include "OverlayWidgets.h"
#include "TaskView/TaskPanelHost.h"
#include "View3DInventor.h"
#include "ViewPlacement.h"
#include "ViewProviderDocumentObject.h"
#include "Widgets.h"

using namespace Gui;

namespace {

/** The ground of a piece of cell chrome that is shown -- the menu button
 * under the cursor, a corner zone: the accent colour of the drag frames
 * (OverlayDragFrame::accentColor) with a white rim, to be drawn on in
 * white. The chrome lies over whatever the cell shows, and a ground in
 * the window's colour with strokes in the accent could not be told from
 * a light grey or a white view -- a drawing page, a spreadsheet, a light
 * 3D background. Filled, it stands out on a light ground by its face and
 * on a dark or a like-coloured one by its rim.
 */
void paintChromeGround(QPainter &p, const QWidget *widget, int alpha = 255)
{
    QColor face = Gui::OverlayDragFrame::accentColor(widget);
    face.setAlpha(alpha);
    p.setPen(QPen(QColor(255, 255, 255, alpha), 1));
    p.setBrush(face);
    p.drawRoundedRect(QRectF(widget->rect()).adjusted(0.5, 0.5, -0.5, -0.5), 3, 3);
}

/// The least a splitter gives a widget along its axis (defined with the
/// frames of a border drag, below).
int leastExtent(const QWidget *w, bool horiz);

/// True while \a ev is the Escape key going down, or asking whether it
/// is a shortcut.
bool isEscape(const QEvent *ev)
{
    return (ev->type() == QEvent::KeyPress || ev->type() == QEvent::ShortcutOverride)
        && static_cast<const QKeyEvent*>(ev)->key() == Qt::Key_Escape;
}

/** How a drag of the left button learns of its end, from the application's
 * events while it lasts (docs/HandsOnQueue.md entry 119). Qt tells a widget
 * nothing when the grab its press gave it ends, and the release need not
 * reach it: a filter of the application's may take it on the way -- an
 * overlay passed it on to the view under a see-through panel -- and the
 * drag went on, its frames on the screen. The filter of a drag, installed
 * at its press, is asked before every one installed earlier.
 *
 * Returns Release for the left button's release, whichever widget it is
 * for; Lost for a mouse event that finds the left button up, a release
 * that never came; Nothing otherwise.
 */
enum class DragEnd { Nothing, Release, Lost };
DragEnd dragEndOf(const QEvent *ev)
{
    switch (ev->type()) {
    case QEvent::MouseButtonRelease:
        return static_cast<const QMouseEvent*>(ev)->button() == Qt::LeftButton
            ? DragEnd::Release : DragEnd::Nothing;
    case QEvent::MouseMove:
    case QEvent::MouseButtonPress:
    case QEvent::MouseButtonDblClick:
        return (static_cast<const QMouseEvent*>(ev)->buttons() & Qt::LeftButton)
            ? DragEnd::Nothing : DragEnd::Lost;
    default:
        return DragEnd::Nothing;
    }
}

/// The keys that run a command now, the user's own where they changed them, or
/// nothing
QString keysOf(const char *command)
{
    auto cmd = Application::Instance->commandManager().getCommandByName(command);
    return cmd ? QKeySequence(cmd->getShortcut()).toString(QKeySequence::NativeText) : QString();
}

/** \a tip, and below it what does the same by a key: the name of each command
 * that has one, and the key in force (register 964). Asked as the tip is shown.
 */
void showTipWithKeys(QWidget *widget, const QHelpEvent *ev,
                     const std::vector<const char*> &commands)
{
    QStringList keys;
    for (const char *name : commands) {
        const QString key = keysOf(name);
        if (key.isEmpty())
            continue;
        auto cmd = Application::Instance->commandManager().getCommandByName(name);
        keys.append(QCoreApplication::translate(cmd->className(), cmd->getMenuText())
                    + QStringLiteral(": ") + key);
    }
    QString tip = widget->toolTip();
    if (!keys.isEmpty())
        tip += QStringLiteral("\n\n") + keys.join(QLatin1Char('\n'));
    QToolTip::showText(ev->globalPos(), tip, widget);
}

/** What the view in \a cell shows, in the words of the cell's menu: the label
 * of the page or the spreadsheet, "3D view" for a 3D view. The view's title for
 * any other, without the mark of a changed document.
 */
QString shownIn(const ViewAreaCell *cell)
{
    MDIView *view = cell ? cell->childView() : nullptr;
    if (!view)
        return {};
    if (qobject_cast<View3DInventor*>(view))
        return ViewAreaCell::tr("3D view");
    // Such a view carries its object's name as its own (showCellMenu())
    if (auto doc = view->getGuiDocument()) {
        const QByteArray name = view->objectName().toUtf8();
        auto obj = name.isEmpty() ? nullptr : doc->getDocument()->getObject(name.constData());
        if (obj)
            return QString::fromUtf8(obj->Label.getValue());
    }
    QString title = view->windowTitle();
    title.remove(QLatin1String("[*]"));
    return title.trimmed();
}

} // namespace

namespace Gui {

/** The per-cell menu button (docs/SplitViews.md sec 5.4/5.5).
 *
 * A small grip in the cell's top-left corner opening the cell
 * management + content menu. Subtle until hovered, so it does not
 * compete with the scene; it is the discoverable counterpart of the
 * invisible corner action zones. While the cursor is on it, it is as wide as
 * the name of what the cell shows takes, and says it (register 962).
 */
class ViewAreaMenuButton : public QWidget
{
public:
    static constexpr int Size = 16;

    explicit ViewAreaMenuButton(ViewAreaCell *cell)
        : QWidget(cell)
        , _cell(cell)
    {
        // No Q_OBJECT here (the class lives in this .cpp), so the
        // object name is what tests and stylesheets can find it by.
        setObjectName(QStringLiteral("ViewAreaMenuButton"));
        ToolTip::leaveToWidget(this);   // showTipWithKeys()
        setCursor(Qt::ArrowCursor);
        setToolTip(QObject::tr("Click to choose what this view shows,\n"
                               "or to split, maximize or close it."));
    }

    /// Its place at rest, and how wide it may be there while it says what the
    /// cell shows: ViewAreaCell::placeChrome()
    void place(const QRect &home, int room)
    {
        _home = home;
        _room = room;
        fit();
    }
    /// As wide as it has to be now. The cell shows something else, or it was
    /// given another name
    void fit()
    {
        _shown = _hover ? shownIn(_cell) : QString();
        QRect at = _home;
        if (!_shown.isEmpty()) {
            const QFontMetrics fm(font());
            const int margins = Size + 2 * Gap;
            // A pixel more than the name is said to take: letters of broken
            // widths are summed up rounded, and the name would not fit
            const int whole = margins + fm.horizontalAdvance(_shown) + 1;
            const int width = qMin(whole, _room);
            if (width <= margins + fm.averageCharWidth()) {
                _shown.clear();  // no room for a name
            }
            else {
                // "..." only where there is no room for all of it
                if (width < whole)
                    _shown = fm.elidedText(_shown, Qt::ElideRight, width - margins);
                at.setSize(QSize(width, qMax(_home.height(), fm.height() + 2)));
            }
        }
        setProperty("shownLabel", _shown);
        setGeometry(at);
        update();
    }

protected:
    bool event(QEvent *ev) override
    {
        if (ev->type() == QEvent::ToolTip) {
            showTipWithKeys(this, static_cast<QHelpEvent*>(ev),
                            {"Std_ViewSplitRight", "Std_ViewSplitLeft", "Std_ViewSplitDown",
                             "Std_ViewSplitUp", "Std_ViewSplitMaximize", "Std_ViewSplitClose"});
            return true;
        }
        return QWidget::event(ev);
    }
    void mousePressEvent(QMouseEvent *ev) override
    {
        if (ev->button() != Qt::LeftButton)
            return QWidget::mousePressEvent(ev);
        ev->accept();
        _cell->showCellMenu(mapToGlobal(QPoint(0, height())));
    }
    void enterEvent(QEnterEvent *ev) override
    {
        QWidget::enterEvent(ev);
        _hover = true;
        // The corner zones are invisible until touched, so a user who
        // never guesses they are there never finds them. Reaching the
        // one piece of visible cell chrome shows both of them.
        _cell->showZoneHint(true);
        raise();
        fit();
    }
    void leaveEvent(QEvent *ev) override
    {
        QWidget::leaveEvent(ev);
        _hover = false;
        _cell->showZoneHint(false);
        fit();
    }
    void paintEvent(QPaintEvent *) override
    {
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing);
        // Hovered, on a ground of its own like the corner zones; at rest
        // it stays the faint mark that does not compete with the scene.
        if (_hover)
            paintChromeGround(p, this);
        QColor c = _hover ? QColor(Qt::white) : palette().color(QPalette::WindowText);
        if (!_hover)
            c.setAlpha(90);
        QPen pen(c);
        pen.setWidth(2);
        p.setPen(pen);
        const int m = 4;
        const int top = (height() - Size) / 2;
        for (int i = 0; i < 3; ++i) {
            int y = top + m + i * (Size - 2 * m) / 2;
            p.drawLine(m, y, Size - m, y);
        }
        if (!_shown.isEmpty()) {
            p.drawText(QRect(Size + Gap, 0, width() - Size - Gap, height()),
                       Qt::AlignVCenter | Qt::AlignLeft, _shown);
        }
    }

private:
    /// Between the three lines and the name, and after it
    static constexpr int Gap = 4;
    ViewAreaCell *_cell;
    bool _hover = false;
    QRect _home;
    int _room = 0;
    QString _shown;
};

/** The active cell's border, drawn as a widget rather than as paint on
 * the cell itself.
 *
 * The cell's own paintEvent cannot show this. Its layout has zero
 * margins and the child view fills it, so the border was painted
 * UNDERNEATH the child and never seen on widget composition; and on the
 * unified canvas the GL sibling covers the cell's backing store as well
 * (docs/SplitViews.md sec 13.4). A raised child widget is drawn over
 * both -- measured, sec 16.1 -- which makes this the one implementation
 * that serves the canvas and widget composition alike.
 *
 * Masked to the border ring, so although it is sized to the whole cell
 * it overlaps the GL surface by only the pixels it draws.
 */
class ViewAreaHighlight : public QWidget
{
public:
    static constexpr int Width = 2;

    explicit ViewAreaHighlight(ViewAreaCell *cell)
        : QWidget(cell)
        , _cell(cell)
    {
        // No Q_OBJECT here (the class lives in this .cpp), so the object
        // name is what tests can find it by -- as for the menu button.
        setObjectName(QStringLiteral("ViewAreaHighlight"));
        setAttribute(Qt::WA_TransparentForMouseEvents);
        setAttribute(Qt::WA_NoSystemBackground);
        setFocusPolicy(Qt::NoFocus);
    }

    /// Re-fit to the cell and re-cut the ring mask. Call on every cell
    /// resize; the mask is in local coordinates, so it does not survive
    /// a size change.
    void refit()
    {
        setGeometry(_cell->rect());
        setMask(QRegion(rect())
                - QRegion(rect().adjusted(Width, Width, -Width, -Width)));
    }

protected:
    void paintEvent(QPaintEvent *) override
    {
        ViewArea *area = _cell->area();
        if (!area || area->activeCell() != _cell || area->cellCount() < 2)
            return;
        // Subtle, and seen: the accent the drag frames have, not quite
        // opaque, two pixels. One pixel of the palette's highlight could
        // not be told from the border between cells under a dark theme.
        QPainter p(this);
        QColor accent = OverlayDragFrame::accentColor(this);
        accent.setAlpha(190);
        QPen pen(accent);
        pen.setWidth(Width);
        pen.setJoinStyle(Qt::MiterJoin);
        p.setPen(pen);
        p.drawRect(QRectF(rect()).adjusted(Width / 2.0, Width / 2.0, -Width / 2.0, -Width / 2.0));
    }

private:
    ViewAreaCell *_cell;
};

} // namespace Gui

namespace {

/** The frames of a drag under way (ViewArea::showDragFrames).
 *
 * One widget over the whole container, raised, masked to the frames it
 * draws so that it overlaps the 3D surfaces underneath by no more than
 * that. Each frame says what becomes of the place it covers:
 *   - a cell that stays, at the size it will have: a frame, the look
 *     of the overlay's drag frame (OverlayDragFrame::paintFrame) -- the
 *     accent colour, see-through, inside a white border;
 *   - the cell a split makes: the same frame, and a plus;
 *   - a cell that is closed -- a join's neighbor, the cell a border is
 *     pushed past its minimum: a red frame, crossed out, and the face of
 *     the frame of the cell that stays is left off it.
 * A split that is refused shows no frame at all: the cursor says so
 * (ViewAreaZone::armSplit).
 * What it shows is also set as dynamic properties -- "operation",
 * "frames" (rectangles) and "kinds" (words) -- which is how a test reads
 * a class that lives in this file.
 */
class ViewAreaDragFrames : public QWidget
{
public:
    explicit ViewAreaDragFrames(ViewArea *area)
        : QWidget(area)
    {
        setObjectName(QStringLiteral("ViewAreaDragFrames"));
        setAttribute(Qt::WA_TransparentForMouseEvents);
        setAttribute(Qt::WA_NoSystemBackground);
        setFocusPolicy(Qt::NoFocus);
        hide();
    }

    void setFrames(const char *operation, const QList<ViewArea::DragFrame> &list)
    {
        frames = list;
        static const char *words[] = {"kept", "fresh", "going", "refused"};
        QVariantList rects;
        QStringList kinds;
        QRegion region;
        for (const auto &frame : frames) {
            rects.append(frame.rect);
            kinds.append(QString::fromLatin1(words[frame.kind]));
            region += frame.rect;
        }
        setProperty("operation", QString::fromLatin1(operation));
        setProperty("frames", rects);
        setProperty("kinds", kinds);
        if (frames.isEmpty()) {
            hide();
            return;
        }
        setGeometry(parentWidget()->rect());
        setMask(region);
        show();
        raise();
        update();
    }

protected:
    void paintEvent(QPaintEvent *) override
    {
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing);
        const QColor accent = Gui::OverlayDragFrame::accentColor(this);
        for (const auto &frame : frames) {
            const QRect r = frame.rect.adjusted(1, 1, -1, -1);
            const QPointF c(r.center());
            const double s = qMin(qMin(r.width(), r.height()) / 6.0, 28.0);
            switch (frame.kind) {
            case ViewArea::DragFrame::Kept:
            case ViewArea::DragFrame::Fresh: {
                // Over a cell that goes the red frame is the one that
                // speaks: two faces one on the other are neither colour.
                QRegion own(frame.rect);
                for (const auto &other : frames) {
                    if (other.kind == ViewArea::DragFrame::Going)
                        own -= other.rect;
                }
                p.save();
                p.setClipRegion(own);
                Gui::OverlayDragFrame::paintFrame(p, frame.rect, accent);
                p.restore();
                if (frame.kind == ViewArea::DragFrame::Fresh) {
                    p.setRenderHint(QPainter::Antialiasing);
                    p.setPen(QPen(QColor(255, 255, 255, 220), 3));
                    p.drawLine(c - QPointF(s, 0), c + QPointF(s, 0));
                    p.drawLine(c - QPointF(0, s), c + QPointF(0, s));
                }
                break;
            }
            // A cell that is closed, and (not shown any more, see
            // armSplit) a split that is refused: red, crossed out. "I
            // feel this hints more like a close" -- it was the refusal's
            // look, and a stop sign the closing cell's.
            case ViewArea::DragFrame::Going:
            case ViewArea::DragFrame::Refused: {
                const QColor red(200, 40, 40);
                QColor fill = red;
                fill.setAlpha(70);
                p.setPen(QPen(red, 2));
                p.setBrush(fill);
                p.drawRect(r);
                p.setPen(QPen(red, 3));
                p.drawLine(c - QPointF(s, s), c + QPointF(s, s));
                p.drawLine(c - QPointF(s, -s), c + QPointF(s, -s));
                break;
            }
            }
        }
    }

private:
    QList<ViewArea::DragFrame> frames;
};

/// A panel cell is being put beside a cell, or taken away. The cell is
/// re-parented for it, which takes the keyboard from whatever in it had
/// it and hands it back; neither is the user going to another cell, and
/// onFocusChanged must not read it so -- a view would be deactivated and
/// activated again, and its dialogs told, for a panel that only changed
/// its place. One flag for every container, like focusIsMoving: the focus
/// is the application's.
bool pairChanging = false;

/// The pair \a cell stands in with its panel cell, or null
/// (docs/TaskPanelPerView.md sec 15.4)
ViewAreaSplitter *pairOf(const QWidget *cell)
{
    auto sp = cell ? qobject_cast<ViewAreaSplitter*>(cell->parentWidget()) : nullptr;
    return sp && sp->panelPair ? sp : nullptr;
}

/// What stands in the splitter tree for \a cell: its pair when it has a
/// panel cell beside it, else the cell itself
QWidget *slotOf(ViewAreaCell *cell)
{
    if (ViewAreaSplitter *pair = pairOf(cell))
        return pair;
    return cell;
}

/// The cell \a slot stands for: itself, or the one in the pair. Null for
/// a splitter of the tree proper.
ViewAreaCell *cellOfSlot(QWidget *slot)
{
    if (auto cell = qobject_cast<ViewAreaCell*>(slot))
        return cell;
    auto sp = qobject_cast<ViewAreaSplitter*>(slot);
    if (!sp || !sp->panelPair)
        return nullptr;
    for (int i = 0; i < sp->count(); ++i) {
        if (auto cell = qobject_cast<ViewAreaCell*>(sp->widget(i)))
            return cell;
    }
    return nullptr;
}

/// Splitter handle with a small management menu.
class ViewAreaSplitterHandle : public QSplitterHandle
{
public:
    ViewAreaSplitterHandle(Qt::Orientation orientation, QSplitter *parent)
        : QSplitterHandle(orientation, parent)
    {
        auto own = qobject_cast<ViewAreaSplitter*>(parent);
        ToolTip::leaveToWidget(this);   // showTipWithKeys()
        // what each drag does: mouseMoveEvent(), contextMenuEvent()
        setToolTip(own && own->panelPair
            ? QObject::tr("Drag to resize the task panel.\n"
                          "Esc cancels while dragging.")
            : QObject::tr("Drag to resize the views. Drag all the way across a view, or across a\n"
                          "whole row or column, to close it.\n"
                          "Right-click to close the view, row or column on either side.\n"
                          "Esc cancels while dragging."));
    }

protected:
    bool event(QEvent *ev) override
    {
        auto own = qobject_cast<ViewAreaSplitter*>(splitter());
        if (ev->type() == QEvent::ToolTip && !(own && own->panelPair)) {
            showTipWithKeys(this, static_cast<QHelpEvent*>(ev), {"Std_ViewSplitClose"});
            return true;
        }
        return QSplitterHandle::event(ev);
    }
    // A drag of the border is shown, not carried out: frames over every
    // cell it changes, at the sizes they will have, and the border moves
    // when the button is released (docs/SplitViews.md sec 5.4). Qt's own
    // choice is between moving it at every mouse move -- a resize of
    // each 3D view per move -- and a rubber band that says nothing
    // about the cells.
    void mousePressEvent(QMouseEvent *ev) override
    {
        if (_dragging) {
            // Any other button while the left one is held gives the drag
            // up; only the release of the left button carries it out.
            cancelDrag();
            _swallowMenu = (ev->button() == Qt::RightButton);
            ev->accept();
            return;
        }
        if (ev->button() != Qt::LeftButton || !ViewArea::areaOf(splitter()))
            return QSplitterHandle::mousePressEvent(ev);
        const QPoint local = ev->position().toPoint();
        _grab = (orientation() == Qt::Horizontal) ? local.x() : local.y();
        _pos = (orientation() == Qt::Horizontal) ? x() : y();
        _dragging = true;
        _swallowMenu = false;
        // Escape goes to whatever has the keyboard, not to this handle
        qApp->installEventFilter(this);
        ev->accept();
    }
    /// Give the drag up: the frames go, the border stays where it was.
    void cancelDrag()
    {
        if (!_dragging)
            return;
        _dragging = false;
        _closing = nullptr;
        _closingSlot = nullptr;
        qApp->removeEventFilter(this);
        if (ViewArea *area = ViewArea::areaOf(splitter()))
            area->hideDragFrames();
    }
    bool eventFilter(QObject *watched, QEvent *ev) override
    {
        if (_dragging) {
            if (isEscape(ev)) {
                if (ev->type() == QEvent::KeyPress)
                    cancelDrag();
                ev->accept();
                return true;
            }
            // Another application coming to the front, or anything else
            // that takes the mouse away, ends the drag without a release
            // ever arriving here: the frames would stay on the screen.
            if (ev->type() == QEvent::ApplicationDeactivate
                    || (ev->type() == QEvent::WindowDeactivate && watched == window()))
                cancelDrag();
            // The left button let go, wherever the release is going: the
            // drag is carried out here and now, and a release for this
            // handle is taken, not left to a filter after this one
            switch (dragEndOf(ev)) {
            case DragEnd::Release: {
                const bool mine = (watched == this);
                mouseReleaseEvent(static_cast<QMouseEvent*>(ev));
                // (this handle may be gone: a closed cell takes it along)
                return mine;
            }
            case DragEnd::Lost:
                cancelDrag();
                break;
            default:
                break;
            }
        }
        return QSplitterHandle::eventFilter(watched, ev);
    }
    void mouseMoveEvent(QMouseEvent *ev) override
    {
        if (!_dragging)
            return QSplitterHandle::mouseMoveEvent(ev);
        const QPoint p = splitter()->mapFromGlobal(ev->globalPosition().toPoint());
        const bool horiz = (orientation() == Qt::Horizontal);
        int pos = (horiz ? p.x() : p.y()) - _grab;
        _pos = closestLegalPosition(pos);
        _closing = nullptr;
        _closingSlot = nullptr;
        ViewArea *area = ViewArea::areaOf(splitter());
        if (!area) {
            ev->accept();
            return;
        }
        const int idx = splitter()->indexOf(this);  // handle i sits after widget i-1
        // A border takes room from the widget next to it and from no
        // other. QSplitter's own range goes on past that one's minimum
        // and pushes the next border along, each widget down to its least
        // in turn -- "when dragging the splitter, do not move the other
        // splitter in case the next view size limit is reached. change it
        // to view close action when size limit reached".
        {
            QWidget *prev = splitter()->widget(idx - 1);
            QWidget *next = splitter()->widget(idx);
            if (prev && next) {
                const int now = horiz ? x() : y();
                const int lo = now - qMax(0, (horiz ? prev->width() : prev->height())
                                             - leastExtent(prev, horiz));
                const int hi = now + qMax(0, (horiz ? next->width() : next->height())
                                             - leastExtent(next, horiz));
                _pos = qBound(lo, _pos, hi);
            }
        }
        // Dragged on past what the cell next to it can give -- it is at
        // the minimum cell size -- the drag means closing that cell, and
        // says so as a join does: the frame of what takes its room, and
        // the cell crossed out. A few pixels past the limit are still the
        // limit, or the two would flicker there.
        if (qAbs(pos - _pos) > CloseSlack) {
            const bool before = pos < _pos;
            QWidget *taker = splitter()->widget(before ? idx : idx - 1);
            _closing = qobject_cast<ViewAreaCell*>(splitter()->widget(before ? idx - 1 : idx));
            if (_closing && taker) {
                ViewArea::DragFrame gone;
                gone.rect = QRect(_closing->mapTo(area, QPoint(0, 0)), _closing->size());
                gone.kind = ViewArea::DragFrame::Going;
                gone.axis = orientation();
                gone.after = !before;
                ViewArea::DragFrame kept;
                kept.rect = QRect(taker->mapTo(area, QPoint(0, 0)), taker->size())
                                .united(gone.rect);
                area->showDragFrames("close", {kept, gone});
                ev->accept();
                return;
            }
            // a whole column (or row) across the border: all of it goes,
            // the widget on this side taking its room -- the user,
            // 2026-12-12 (439)
            QWidget *slot = splitter()->widget(before ? idx - 1 : idx);
            auto column = qobject_cast<ViewAreaSplitter*>(slot);
            if (!_closing && column && !column->panelPair && taker) {
                QList<ViewArea::DragFrame> frames;
                ViewArea::DragFrame kept;
                kept.rect = QRect(taker->mapTo(area, QPoint(0, 0)), taker->size())
                                .united(QRect(slot->mapTo(area, QPoint(0, 0)), slot->size()));
                frames.append(kept);
                for (auto cell : area->cellsIn(slot)) {
                    ViewArea::DragFrame gone;
                    gone.rect = QRect(cell->mapTo(area, QPoint(0, 0)), cell->size());
                    gone.kind = ViewArea::DragFrame::Going;
                    gone.axis = orientation();
                    gone.after = !before;
                    frames.append(gone);
                }
                _closingSlot = slot;
                _closingBefore = before;
                area->showDragFrames("close", frames);
                ev->accept();
                return;
            }
        }
        area->showDragFrames("resize", area->resizeFrames(splitter(), idx, _pos));
        ev->accept();
    }
    void mouseReleaseEvent(QMouseEvent *ev) override
    {
        if (!_dragging || ev->button() != Qt::LeftButton)
            return QSplitterHandle::mouseReleaseEvent(ev);
        const int pos = _pos;
        QPointer<ViewAreaCell> closing = _closing;
        QPointer<QWidget> closingSlot = _closingSlot;
        const bool closingBefore = _closingBefore;
        const Qt::Orientation axis = orientation();
        ViewArea *area = ViewArea::areaOf(splitter());
        cancelDrag();
        ev->accept();
        if (closingSlot && area) {
            // the room to the widget across the border (439)
            area->closeSlot(closingSlot, axis, closingBefore);
            return;
        }
        if (!closing || !area) {
            moveSplitter(pos);
            return;
        }
        // The room of the cell that goes is for the widget across the
        // border, which is what the frames said -- not to be shared out
        // among everything left in the splitter. Its sizes are worked out
        // before, and set after if the splitter is still there: closing a
        // cell may delete this handle, and the splitter with it when one
        // widget is left.
        QPointer<QSplitter> sp(splitter());
        QList<int> sizes = sp->sizes();
        const int gone = sp->indexOf(closing);
        const int idx = sp->indexOf(this);
        const int taker = (gone == idx) ? idx - 1 : idx;
        if (gone >= 0 && taker >= 0 && taker < sizes.size() && gone < sizes.size()) {
            sizes[taker] += sizes[gone] + sp->handleWidth();
            sizes.removeAt(gone);
        }
        else {
            sizes.clear();
        }
        if (area->closeCell(closing) && sp && !sizes.isEmpty() && sp->count() == sizes.size())
            sp->setSizes(sizes);
    }
    void enterEvent(QEnterEvent *ev) override
    {
        QSplitterHandle::enterEvent(ev);
        if (ViewArea *area = ViewArea::areaOf(splitter()))
            area->showZoneHintAt(this, true);
    }
    void leaveEvent(QEvent *ev) override
    {
        QSplitterHandle::leaveEvent(ev);
        if (ViewArea *area = ViewArea::areaOf(splitter()))
            area->showZoneHintAt(this, false);
    }
    void contextMenuEvent(QContextMenuEvent *ev) override
    {
        if (_swallowMenu) {
            // the right click that gave a drag up is not a call for the menu
            _swallowMenu = false;
            ev->accept();
            return;
        }
        auto sp = splitter();
        ViewArea *area = ViewArea::areaOf(sp);
        // The handle between a cell and its panel cell closes nothing
        auto own = qobject_cast<ViewAreaSplitter*>(sp);
        if (!area || (own && own->panelPair))
            return QSplitterHandle::contextMenuEvent(ev);
        int idx = sp->indexOf(this);  // handle i sits after widget i-1
        QWidget *beforeSlot = sp->widget(idx - 1);
        QWidget *behindSlot = sp->widget(idx);
        bool horiz = (orientation() == Qt::Horizontal);
        // a side that is a whole column or row closes as one (439)
        auto isGroup = [](QWidget *w) {
            auto s = qobject_cast<ViewAreaSplitter*>(w);
            return s && !s->panelPair;
        };
        const bool beforeGroup = isGroup(beforeSlot);
        const bool behindGroup = isGroup(behindSlot);

        QMenu menu;
        QAction *closeBefore = menu.addAction(
            horiz ? (beforeGroup ? QObject::tr("Close left column") : QObject::tr("Close left view"))
                  : (beforeGroup ? QObject::tr("Close top row") : QObject::tr("Close top view")));
        closeBefore->setEnabled(beforeSlot && (beforeGroup || cellOfSlot(beforeSlot)));
        QAction *closeBehind = menu.addAction(
            horiz ? (behindGroup ? QObject::tr("Close right column") : QObject::tr("Close right view"))
                  : (behindGroup ? QObject::tr("Close bottom row") : QObject::tr("Close bottom view")));
        closeBehind->setEnabled(behindSlot && (behindGroup || cellOfSlot(behindSlot)));
        QPointer<QWidget> beforeP(beforeSlot), behindP(behindSlot);
        QAction *picked = menu.exec(ev->globalPos());
        // the room of what is closed to the widget across this border only,
        // as a border dragged into it gives it (434, 439)
        if (picked == closeBefore && beforeP)
            area->closeSlot(beforeP, orientation(), true);
        else if (picked == closeBehind && behindP)
            area->closeSlot(behindP, orientation(), false);
        ev->accept();
    }

private:
    bool _dragging = false;
    bool _swallowMenu = false;  // the right click that cancelled a drag
    int _grab = 0;  // where in the handle it was taken
    int _pos = 0;   // where the border will go, in the splitter
    /// How far past the limit a drag goes before it means closing a cell
    static constexpr int CloseSlack = 12;
    /// The cell the release will close, the border pushed past its minimum
    QPointer<ViewAreaCell> _closing;
    /// Or the whole column or row it will close, and on which side (439)
    QPointer<QWidget> _closingSlot;
    bool _closingBefore = false;
};

} // anonymous namespace

// ----------------------------------------------------------------------------
// ViewAreaSplitter
// ----------------------------------------------------------------------------

/// setSizes with a sum below the splitter's extent distributes the
/// missing space EQUALLY, skewing every ratio toward even -- permille
/// lists and sizes recorded at another window size both hit it. Scale
/// to the current total first (when there is one).
static void applySizesScaled(QSplitter *sp, const QList<int> &sizes)
{
    int sum = 0;
    for (int v : sizes)
        sum += v;
    if (sum <= 0)
        return;
    int total = 0;
    for (int v : sp->sizes())
        total += v;
    if (total <= 0) {
        sp->setSizes(sizes);
        return;
    }
    QList<int> scaled;
    for (int v : sizes)
        scaled.append(int(qint64(v) * total / sum));
    sp->setSizes(scaled);
}

ViewAreaSplitter::ViewAreaSplitter(Qt::Orientation orientation, QWidget *parent)
    : QSplitter(orientation, parent)
{
    setChildrenCollapsible(false);
    // Thinner than the style's or the stylesheet's splitter (5 to 7
    // pixels): a border between views, still wide enough to take and to
    // right-click for its menu.
    setHandleWidth(HandleWidth);
}

QSplitterHandle *ViewAreaSplitter::createHandle()
{
    return new ViewAreaSplitterHandle(orientation(), this);
}

void ViewAreaSplitter::resizeEvent(QResizeEvent *ev)
{
    QSplitter::resizeEvent(ev);
    // The first REAL geometry is where a pre-show setSizes has just
    // been mangled (see initialSizes): re-apply the intended shares,
    // scaled to what the splitter actually got. Only a VISIBLE resize
    // with a real extent counts -- hidden widgets get default-size
    // resizes whose consumption would throw the shares away.
    if (!initialSizes.isEmpty() && isVisible()) {
        int total = 0;
        const QList<int> live = sizes();
        for (int v : live)
            total += v;
        if (total > 0) {
            QList<int> pending = initialSizes;
            initialSizes.clear();
            applySizesScaled(this, pending);
        }
    }
}

// ----------------------------------------------------------------------------
// ViewAreaCell
// ----------------------------------------------------------------------------

ViewAreaCell::ViewAreaCell(ViewArea *area)
    : QWidget(nullptr)
    , _area(area)
{
    auto lay = new QVBoxLayout(this);
    lay->setContentsMargins(0, 0, 0, 0);
    lay->setSpacing(0);
    _zoneTopRight = new ViewAreaZone(this, ViewAreaZone::TopRight);
    _zoneBottomLeft = new ViewAreaZone(this, ViewAreaZone::BottomLeft);
    _menuButton = new ViewAreaMenuButton(this);
    _highlight = new ViewAreaHighlight(this);
    // The menu button and the corner handles keep clear of what is laid
    // over the cell (placeChrome)
    connect(OverlayManager::instance(), &OverlayManager::coverChanged,
            this, &ViewAreaCell::placeChrome);
}

ViewAreaCell::~ViewAreaCell()
{
    // A task panel's host is a child as well, and lies over the view: as it is
    // deleted the overlay manager says that what covers the views has changed,
    // and placeChrome() would go by members that are gone
    disconnect(OverlayManager::instance(), nullptr, this, nullptr);

    // The hosted view is a Qt child, and ~QWidget deletes children only
    // after this body and the member destructors have run.  The
    // destroyed-lambda hostView connects then still finds `self` alive
    // (the QObject half of the cell dies last) and stores nullptr into
    // `_child` -- a QPointer whose destructor has already released its
    // weak reference.  That second release frees Qt's refcount block
    // under the dying view, which QObject::~QObject then writes into
    // ("shared QObject was deleted directly", and a corrupted heap at
    // the next malloc).  Take the view down while the member is alive.
    if (MDIView *view = _child) {
        _child = nullptr;
        delete view;
    }
}

QSize ViewAreaCell::minimumSizeHint() const
{
    const int least = static_cast<int>(OpenViewParams::getMinimumCellSize());
    if (least <= 0)
        return {24, 24};
    return {qMin(least, 400), qMin(least, 300)};
}

void ViewAreaCell::updateHighlight()
{
    // Re-fit as well as repaint: the mask is in local coordinates and a
    // resize this cell never saw would leave it cut for the old size.
    _highlight->refit();
    _highlight->update();
}

TaskView::TaskPanelHost *ViewAreaCell::taskHost() const
{
    if (auto host = TaskView::TaskPanelHost::hostIn(this))
        return host;
    // Beside the cell rather than over it (sec 15.4)
    if (auto panel = _area ? _area->panelCellOf(this) : nullptr)
        return TaskView::TaskPanelHost::hostIn(panel);
    return nullptr;
}

void ViewAreaCell::showZoneHint(bool on)
{
    _zoneTopRight->setHint(on);
    _zoneBottomLeft->setHint(on);
}

void ViewAreaCell::hostView(MDIView *view)
{
    assert(!_child);
    if (!view)
        return;
    _child = view;
    view->setParent(this);
    layout()->addWidget(view);
    view->show();

    // The connections MainWindow::addWindow makes for top level views;
    // an embedded view still reports to the status bar, and it still
    // hears window-state changes of the other MDI views -- that relay
    // is what arms View3DInventor's stop-spin timer when another tab
    // maximizes over this one (a spinning view nobody can see would
    // keep burning frames without it).
    QObject::connect(view, &MDIView::message,
                     getMainWindow(), &MainWindow::showMessage);
    QObject::connect(getMainWindow(), &MainWindow::windowStateChanged,
                     view, &MDIView::windowStateChanged);
    // The title of a page or a spreadsheet follows its label
    QObject::connect(view, &QWidget::windowTitleChanged,
                     _menuButton, [button = _menuButton]() { button->fit(); });
    // Qt-level destruction of the child (e.g. the document is closing
    // and deleteSelf ran) collapses the cell.
    //
    // In two steps, because this signal arrives from inside the dying
    // view's own destructor. The collapse runs childViewGone ->
    // collapseCell -> setActiveCell -> MainWindow::setActiveWindow, so
    // doing it here would re-enter MDI activation while a view is
    // half-destroyed -- which is what `89808fae97` had to sever
    // MainWindow's connections in ~MDIView to survive. Severing the
    // connections closed the crash; deferring the collapse removes the
    // re-entrancy that made it possible.
    //
    // The back-pointer is still cleared SYNCHRONOUSLY: between now and
    // the queued call the cell must not hold a pointer to a view that
    // is being deleted, or anything reading childView() in that window
    // reads freed memory.
    QPointer<ViewAreaCell> self(this);
    ViewArea *area = _area;
    QObject::connect(view, &QObject::destroyed, area, [area, self]() {
        if (!self)
            return;
        self->_child = nullptr;
        QMetaObject::invokeMethod(area, [area, self]() {
            // childViewGone re-checks everything that can have changed
            // in the meantime: _closing, the cell still being in the
            // splitter tree, and the cell count. A cell detached by
            // closeCell or collapseCell in the gap needs nothing.
            if (self)
                area->childViewGone(self);
        }, Qt::QueuedConnection);
    });
    _highlight->raise();
    _zoneTopRight->raise();
    _zoneBottomLeft->raise();
    _menuButton->raise();
    placeChrome();
    update();
}

void ViewAreaCell::resizeEvent(QResizeEvent *ev)
{
    QWidget::resizeEvent(ev);
    placeChrome();
    _highlight->refit();
    _highlight->update();
}

void ViewAreaCell::placeChrome()
{
    const int z = ViewAreaZone::Size;
    // A view that scrolls -- a drawing page, a spreadsheet -- has its bars
    // along the right and the bottom edge, which is where the two corner
    // zones are: on top of a bar's arrow a zone can neither be seen well
    // nor the arrow be reached. Each steps aside by the bar it would lie
    // on. Not for bars laid over the view (Gui::OverlayScrollBars), shown
    // only while it scrolls: the zones keep their corners and those bars
    // stop short of them (below), or a zone would hop each time they show.
    int right = 0;
    int bottom = 0;
    QVector<OverlayScrollBars*> overlaid;
    if (_child) {
        const QRect topRight(width() - z, 0, z, z);
        const QRect bottomLeft(0, height() - z, z, z);
        const auto areas = _child->findChildren<QAbstractScrollArea*>();
        for (QAbstractScrollArea *a : areas) {
            if (auto laid = OverlayScrollBars::of(a))
                overlaid.push_back(laid);
        }
        auto isOverlaid = [&overlaid](QScrollBar *bar) {
            for (OverlayScrollBars *laid : overlaid) {
                if (laid->bar(bar->orientation()) == bar)
                    return true;
            }
            return false;
        };
        const auto bars = _child->findChildren<QScrollBar*>();
        for (QScrollBar *bar : bars) {
            if (isOverlaid(bar))
                continue;
            // told when one comes or goes (eventFilter); once is enough,
            // Qt keeps a filter installed twice only once
            bar->installEventFilter(this);
            if (!bar->isVisibleTo(this))
                continue;
            const QRect at(bar->mapTo(this, QPoint(0, 0)), bar->size());
            // only a bar the zone's corner would lie on: a view's bars
            // need not run into the cell's corners (a spreadsheet's stand
            // in from the edge and begin below its header)
            if (bar->orientation() == Qt::Vertical) {
                if (at.intersects(topRight) && at.width() < width() / 2)
                    right = qMax(right, width() - at.left());
            }
            else if (at.intersects(bottomLeft) && at.height() < height() / 2) {
                bottom = qMax(bottom, height() - at.top());
            }
        }
    }
    QRect topRight(width() - z - right, 0, z, z);
    QRect bottomLeft(0, height() - z - bottom, z, z);
    QRect menu(0, 0, ViewAreaMenuButton::Size, ViewAreaMenuButton::Size);

    // What is laid over the cell -- an overlaid dock, a task panel shown
    // over its view -- hides what is in the corner under it and takes its
    // clicks. The menu button and the two handles each slide to just past
    // what covers them, along an edge they are on, as the navigation cube
    // does, and come back when it goes (docs/HandsOnQueue.md entry 83).
    // Each is looked at by itself. None moves unless the part of the cell
    // that is clear is at least two of it wide and high: less is not worth
    // going to, and with that much two of them never meet. One that would
    // end over another stays where it was.
    const QRegion covered = OverlayManager::instance()->covered(this);
    if (!covered.isEmpty()) {
        const QRect clear = (QRegion(rect()) - covered).boundingRect();
        QVector<QRect> placed;
        auto slide = [&](const QRect &home, bool atRight, bool atBottom) {
            const int size = home.width();
            QRect at = home;
            if (clear.width() >= 2 * size && clear.height() >= 2 * size) {
                for (int turn = 0; turn < 4; ++turn) {
                    QRect hit;
                    for (const QRect &r : covered) {
                        if (r.intersects(at)) {
                            hit = r;
                            break;
                        }
                    }
                    if (hit.isNull())
                        break;
                    const int toX = atRight ? hit.left() - size : hit.right() + 1;
                    const int toY = atBottom ? hit.top() - size : hit.bottom() + 1;
                    const bool okX = toX >= 0 && toX <= width() - size;
                    const bool okY = toY >= 0 && toY <= height() - size;
                    if (okX && (!okY || qAbs(toX - at.x()) <= qAbs(toY - at.y())))
                        at.moveLeft(toX);
                    else if (okY)
                        at.moveTop(toY);
                    else
                        break;
                }
                if (covered.intersects(at))
                    at = home;
            }
            for (const QRect &other : placed) {
                if (other.intersects(at)) {
                    at = home;
                    break;
                }
            }
            placed.push_back(at);
            return at;
        };
        menu = slide(menu, false, false);
        topRight = slide(topRight, true, false);
        bottomLeft = slide(bottomLeft, false, true);
    }
    _zoneTopRight->setGeometry(topRight);
    _zoneBottomLeft->setGeometry(bottomLeft);
    // the room the menu button has to say what the cell shows: up to the zone in
    // the other corner, or to what covers the cell beside it
    int end = topRight.top() < menu.bottom() ? topRight.left() : width();
    for (const QRect &r : covered) {
        if (r.left() > menu.right() && r.top() <= menu.bottom() && r.bottom() >= menu.top())
            end = qMin(end, r.left());
    }
    _menuButton->place(menu, end - menu.left());
    for (OverlayScrollBars *laid : overlaid) {
        auto a = qobject_cast<QAbstractScrollArea*>(laid->parent());
        if (!a)
            continue;
        QRegion keep;
        for (const QRect &r : {topRight, bottomLeft, menu})
            keep += QRect(a->mapFrom(this, r.topLeft()), r.size());
        laid->keepClear(keep);
    }
}

bool ViewAreaCell::eventFilter(QObject *watched, QEvent *ev)
{
    switch (ev->type()) {
    case QEvent::Show:
    case QEvent::Hide:
    case QEvent::Resize:
    case QEvent::Move:
        if (qobject_cast<QScrollBar*>(watched)) {
            // after the view has laid the bar out, not in the middle of it
            QTimer::singleShot(0, this, &ViewAreaCell::placeChrome);
        }
        break;
    default:
        break;
    }
    return QWidget::eventFilter(watched, ev);
}

void ViewAreaCell::enterEvent(QEnterEvent *ev)
{
    QWidget::enterEvent(ev);
    // a view makes its scroll bars when it pleases: look again whenever
    // the cursor comes in, which is before a zone can be reached
    placeChrome();
}

MDIView *ViewAreaCell::releaseView()
{
    MDIView *view = _child;
    if (!view)
        return nullptr;
    // A canvas-drawn cell holds the view hidden, out of the layout and
    // on the shared backend; hand all of that back before it leaves.
    if (_area && _area->canvas())
        _area->canvas()->releaseCell(this);
    // Cleared first: the reparenting below delivers ChildRemoved, which
    // must read as an intentional release, not the child being torn away.
    _child = nullptr;
    // its bars laid over it run to its corners again
    for (QAbstractScrollArea *a : view->findChildren<QAbstractScrollArea*>()) {
        if (auto laid = OverlayScrollBars::of(a))
            laid->keepClear(QRegion());
    }
    QObject::disconnect(view, nullptr, _area, nullptr);
    QObject::disconnect(view, &MDIView::message,
                        getMainWindow(), &MainWindow::showMessage);
    QObject::disconnect(getMainWindow(), &MainWindow::windowStateChanged,
                        view, &MDIView::windowStateChanged);
    QObject::disconnect(view, nullptr, _menuButton, nullptr);
    layout()->removeWidget(view);
    view->setParent(nullptr);
    return view;
}

void ViewAreaCell::childEvent(QChildEvent *ev)
{
    QWidget::childEvent(ev);
    // The hosted view can be reparented away without dying -- e.g.
    // MDIView::setCurrentViewMode(TopLevel) pulls it out as a window of
    // its own. An empty tile serves nobody; give its space back.
    if (ev->removed() && _child && ev->child() == _child) {
        _child = nullptr;
        if (_area)
            _area->childViewGone(this);
    }
}

void ViewAreaCell::paintEvent(QPaintEvent *ev)
{
    // The active-cell border is NOT drawn here: the child view fills the
    // cell and is painted over it, so nothing drawn on the cell itself
    // is ever seen. ViewAreaHighlight, a raised child, carries it.
    QWidget::paintEvent(ev);
}

void ViewAreaCell::showCellMenu(const QPoint &globalPos)
{
    ViewArea *area = _area;
    if (!area)
        return;
    QMenu menu;
    QPointer<ViewAreaCell> self(this);

    // Content selector first (docs/SplitViews.md sec 5.5): the 3D
    // view, then one entry per object-provided view -- objects whose
    // view is already materialized wherever it lives, plus TechDraw
    // pages and spreadsheets by type, open or not.
    Gui::Document *doc = area->getGuiDocument();
    MDIView *child = _child;
    QAction *act3d = nullptr;
    // The object views that are open, by the object each one is of. Read
    // off the views, which carry their object's name as their own, and
    // NOT by asking every view provider for its view: a spreadsheet's
    // answers by making one, so that opening this menu opened a
    // spreadsheet -- into the nearest non-3D cell, closing what was
    // there -- and every TechDraw view object answers with its page's,
    // which listed dimensions and details as if a cell could show them.
    std::map<std::string, MDIView*> objectViews;
    if (doc) {
        for (auto view : doc->getMDIViews()) {
            if (qobject_cast<View3DInventor*>(view) || qobject_cast<ViewArea*>(view))
                continue;
            const QByteArray name = view->objectName().toUtf8();
            if (!name.isEmpty() && doc->getDocument()->getObject(name.constData()))
                objectViews.emplace(name.constData(), view);
        }
        act3d = menu.addAction(tr("3D view"));
        act3d->setCheckable(true);
        act3d->setChecked(qobject_cast<View3DInventor*>(child) != nullptr);
        // The kinds of object that have a view of their own to show, open
        // or not: by NAME, so that Gui links to neither module, and a
        // module not loaded has no objects to list anyway.
        std::vector<Base::Type> viewTypes;
        for (const char *typeName : {"TechDraw::DrawPage", "Spreadsheet::Sheet"}) {
            const Base::Type type = Base::Type::fromName(typeName);
            if (type != Base::Type::badType())
                viewTypes.push_back(type);
        }
        for (auto obj : doc->getDocument()->getObjects()) {
            auto vp = dynamic_cast<ViewProviderDocumentObject*>(
                    Application::Instance->getViewProvider(obj));
            if (!vp)
                continue;
            auto found = objectViews.find(obj->getNameInDocument());
            MDIView *objView = found == objectViews.end() ? nullptr : found->second;
            bool typed = false;
            for (const auto &type : viewTypes)
                typed = typed || obj->getTypeId().isDerivedFrom(type);
            if (!objView && !typed)
                continue;
            QAction *act = menu.addAction(
                    QString::fromUtf8(obj->Label.getValue()));
            act->setCheckable(true);
            act->setChecked(objView && objView == child);
            act->setData(QString::fromUtf8(obj->getNameInDocument()));
        }
        menu.addSeparator();
    }

    QAction *splitH = menu.addAction(tr("Split horizontal"));
    QAction *splitV = menu.addAction(tr("Split vertical"));
    QAction *maximize = menu.addAction(area->maximizedCell() == this
            ? tr("Restore layout") : tr("Maximize view"));
    maximize->setEnabled(area->cellCount() > 1
            || area->maximizedCell() == this);
    QAction *close = menu.addAction(tr("Close view"));
    close->setEnabled(area->cellCount() > 1);
    // The key of each, told beside it as in any menu; "Split horizontal" is the
    // split with the new view on the right, "vertical" the one with it below
    for (auto [action, command] : {std::pair {splitH, "Std_ViewSplitRight"},
                                   std::pair {splitV, "Std_ViewSplitDown"},
                                   std::pair {maximize, "Std_ViewSplitMaximize"},
                                   std::pair {close, "Std_ViewSplitClose"}}) {
        const QString keys = keysOf(command);
        if (!keys.isEmpty())
            action->setText(action->text() + QLatin1Char('\t') + keys);
    }

    QAction *picked = menu.exec(globalPos);
    if (!picked || !self)
        return;
    if (picked == splitH) {
        area->splitCell(this, Qt::Horizontal);
    }
    else if (picked == splitV) {
        area->splitCell(this, Qt::Vertical);
    }
    else if (picked == maximize) {
        area->toggleMaximizeCell(area->maximizedCell() ? area->maximizedCell()
                                                       : this);
    }
    else if (picked == close) {
        area->closeCell(this);
    }
    else if (picked == act3d) {
        if (qobject_cast<View3DInventor*>(childView()) || !doc)
            return;
        // Clone a 3D view the user already has -- a sibling cell's
        // first (its camera is this area's context), else any of the
        // document's -- or create a bare one when there is none.
        MDIView *fresh = nullptr;
        for (auto cell : area->cells()) {
            if (cell != this
                    && qobject_cast<View3DInventor*>(cell->childView())) {
                fresh = area->cloneChildFor(cell);
                break;
            }
        }
        if (!fresh) {
            for (auto view : doc->getMDIViews()) {
                if (auto view3d = qobject_cast<View3DInventor*>(view)) {
                    if (auto host = ViewArea::areaOf(view3d)) {
                        if (auto cell = host->cellOf(view3d)) {
                            fresh = host->cloneChildFor(cell);
                            break;
                        }
                    }
                }
            }
        }
        if (!fresh)
            fresh = doc->createView3D();
        if (fresh)
            area->setCellView(this, fresh);
    }
    else if (doc && picked->data().isValid()) {
        // An object entry: materialize its view (plain visibility
        // semantics for view-bearing objects) and host it here --
        // the Std_ViewCellShowObject behavior without the selection.
        QByteArray objName = picked->data().toString().toUtf8();
        auto obj = doc->getDocument()->getObject(objName.constData());
        if (!obj)
            return;
        auto vp = dynamic_cast<ViewProviderDocumentObject*>(
                Application::Instance->getViewProvider(obj));
        if (!vp)
            return;
        auto found = objectViews.find(objName.constData());
        MDIView *view = found == objectViews.end() ? nullptr : found->second;
        if (!view) {
            // Not open yet: opened for THIS cell. Left to the placement
            // policy it went into the last non-3D cell instead, and the
            // cell asked could not have it any more.
            ViewPlacement::IntoCell here(area, this);
            view = vp->getOrCreateMDIView();
        }
        if (!view || view == childView())
            return;
        if (!area->setCellView(this, view)) {
            // It sits in another cell, which keeps it: go there
            getMainWindow()->setActiveWindow(view);
        }
    }
}

// ----------------------------------------------------------------------------
// ViewAreaPanelCell
// ----------------------------------------------------------------------------

ViewAreaPanelCell::ViewAreaPanelCell(ViewAreaCell *cell)
    : QWidget(nullptr)
    , _cell(cell)
{
    setObjectName(QStringLiteral("viewAreaPanelCell"));
    auto lay = new QVBoxLayout(this);
    lay->setContentsMargins(0, 0, 0, 0);
    lay->setSpacing(0);
    // Its own ground: on the unified canvas the cells paint none, and
    // the picture would show through a panel that is not over it
    setAutoFillBackground(true);
    // What panelCell() bounds a size by, so that the handle stops where
    // the size would be put back to
    setMinimumSize(MinExtent, MinExtent / 2);
}

// ----------------------------------------------------------------------------
// ViewAreaZone
// ----------------------------------------------------------------------------

ViewAreaZone::ViewAreaZone(ViewAreaCell *cell, Corner corner)
    : QWidget(cell)
    , _cell(cell)
    , _corner(corner)
{
    setCursor(Qt::CrossCursor);
    setMouseTracking(true);
    ToolTip::leaveToWidget(this);   // showTipWithKeys()
    // what each drag does: mouseMoveEvent(). Shown after the usual delay and
    // taken away by the press, as every tool tip is
    setToolTip(tr("Drag into this view to split it, or all the way across to close it.\n"
                  "Drag into the view beside it to add a view there, or all the way across\n"
                  "to close that view, or the whole row or column there.\n"
                  "Esc cancels while dragging."));
}

bool ViewAreaZone::event(QEvent *ev)
{
    if (ev->type() == QEvent::ToolTip) {
        // the two splits this corner makes (armSplit()), and the close
        if (_corner == TopRight)
            showTipWithKeys(this, static_cast<QHelpEvent*>(ev),
                            {"Std_ViewSplitRight", "Std_ViewSplitUp", "Std_ViewSplitClose"});
        else
            showTipWithKeys(this, static_cast<QHelpEvent*>(ev),
                            {"Std_ViewSplitLeft", "Std_ViewSplitDown", "Std_ViewSplitClose"});
        return true;
    }
    return QWidget::event(ev);
}

void ViewAreaZone::mousePressEvent(QMouseEvent *ev)
{
    if (_dragging) {
        // Any other button while the left one is held gives the drag up;
        // only the release of the left button carries it out.
        cancelDrag();
        ev->accept();
        return;
    }
    if (ev->button() != Qt::LeftButton)
        return QWidget::mousePressEvent(ev);
    _dragging = true;
    _pressGlobal = ev->globalPosition().toPoint();
    // Escape goes to whatever has the keyboard, not to this zone
    qApp->installEventFilter(this);
    showAction();
    ev->accept();
}

void ViewAreaZone::cancelDrag()
{
    if (_dragging)
        endDrag();
}

bool ViewAreaZone::eventFilter(QObject *watched, QEvent *ev)
{
    if (_dragging) {
        if (isEscape(ev)) {
            if (ev->type() == QEvent::KeyPress)
                cancelDrag();
            ev->accept();
            return true;
        }
        // Another application coming to the front, or anything else that
        // takes the mouse away, ends the drag without a release ever
        // arriving here: the frames would stay on the screen.
        if (ev->type() == QEvent::ApplicationDeactivate
                || (ev->type() == QEvent::WindowDeactivate && watched == window()))
            cancelDrag();
        // The left button let go, wherever the release is going (as the
        // border's drag above)
        switch (dragEndOf(ev)) {
        case DragEnd::Release: {
            const bool mine = (watched == this);
            mouseReleaseEvent(static_cast<QMouseEvent*>(ev));
            return mine;
        }
        case DragEnd::Lost:
            cancelDrag();
            break;
        default:
            break;
        }
    }
    return QWidget::eventFilter(watched, ev);
}

void ViewAreaZone::contextMenuEvent(QContextMenuEvent *ev)
{
    // A zone has no menu, and the right click that gave a drag up is not
    // a call for the menu of whatever the zone lies on.
    ev->accept();
}

void ViewAreaZone::mouseMoveEvent(QMouseEvent *ev)
{
    if (!_dragging)
        return QWidget::mouseMoveEvent(ev);
    // whatever the move armed, the cursor and the hint say it after it
    struct ShowAfter {
        ViewAreaZone *zone;
        ~ShowAfter() { zone->showAction(); }
    } showAfter{this};
    QPoint g = ev->globalPosition().toPoint();

    // Nothing is split, joined or resized while the button is down: the
    // drag is shown as frames over the cells it will change, and
    // carried out at the release (docs/SplitViews.md sec 5.4).
    QPoint d = g - _pressGlobal;
    ViewArea *area = _cell->area();
    QRect cellRect(_cell->mapToGlobal(QPoint(0, 0)), _cell->size());
    if (cellRect.contains(g)) {
        // Back inside always cancels an armed join, even right at the
        // press point where the split threshold below is not met -- and an
        // outward split of a neighbour (429)
        disarmJoin();
        disarmOutSplit();
        // ... and back at the press point cancels an armed split.
        if (d.manhattanLength() < 12) {
            disarmSplit();
            return;
        }
        // Inward drag: a split along the dominant axis, the new border
        // under the cursor.
        armSplit(g, d);
    }
    else {
        disarmSplit();
        // Outward drag: arm a join that consumes the neighbor the
        // cursor entered; dragging back disarms.
        Qt::Orientation axis;
        bool after;
        if (g.x() > cellRect.right()) {
            axis = Qt::Horizontal; after = true;
        }
        else if (g.x() < cellRect.left()) {
            axis = Qt::Horizontal; after = false;
        }
        else if (g.y() > cellRect.bottom()) {
            axis = Qt::Vertical; after = true;
        }
        else {
            axis = Qt::Vertical; after = false;
        }
        ViewAreaCell *target = area->joinTargetFor(_cell, axis, after);
        // Into a neighbour: a new view carved from it next to this one, its
        // border under the cursor; dragged on past where the neighbour would
        // keep the minimum cell size, the drag closes the neighbour (the
        // join below) -- the user, 2026-12-12 (register 429)
        // A neighbour split itself has no one view sharing this border: the
        // new view is carved from the one beside the border at the pointer's
        // place along it, and only a view sharing the border is closed past
        // its minimum
        // -- wherever the pointer went past it: never a view behind (443)
        ViewAreaCell *under = target ? target : area->borderCellFor(_cell, axis, after, g);
        if (under && armOutSplit(under, axis, after, g)) {
            disarmJoin();
            return;
        }
        disarmOutSplit();
        // past the minimum of a neighbour that is a whole column (or row):
        // all of it closes (439)
        QWidget *column = target ? nullptr : area->neighbourSlotFor(_cell, axis, after);
        if (column && under && column->isAncestorOf(under)) {
            if (column != _joinSlot) {
                disarmJoin();
                armJoinSlot(column, axis, after);
            }
            return;
        }
        if (_joinSlot)
            disarmJoin();
        if (target != _joinTarget) {
            disarmJoin();
            if (target)
                armJoin(target, axis, after);
        }
    }
}

bool ViewAreaZone::armOutSplit(ViewAreaCell *target, Qt::Orientation axis, bool after,
                               const QPoint &global)
{
    ViewArea *area = _cell->area();
    constexpr int closeSlack = 12;
    const int least = qMax(static_cast<int>(OpenViewParams::getMinimumCellSize()), 24);
    const QPoint local = target->mapFromGlobal(global);
    const bool horiz = axis == Qt::Horizontal;
    const int extent = horiz ? target->width() : target->height();
    const int at = horiz ? local.x() : local.y();
    // the new view on the neighbour's side next to this view: its leading
    // side when the neighbour is after this one
    const bool newFirst = after;
    const int keeps = newFirst ? extent - at : at;
    if (keeps < least - closeSlack) {
        disarmOutSplit();
        return false;  // the neighbour's close
    }
    _splitOrientation = axis;
    _splitNewFirst = newFirst;
    const auto frames = area->splitFrames(target, axis, global, &_splitAt, newFirst);
    const bool refused = (frames.size() == 1);
    if (refused) {
        area->hideDragFrames();
        if (!_outRefused || _outTarget != target) {
            setCursor(Qt::ForbiddenCursor);
            area->reportRefusedSplit(target, false);
        }
    }
    else {
        if (_outRefused)
            setCursor(Qt::CrossCursor);
        area->showDragFrames("split", frames);
    }
    _outTarget = target;
    _outRefused = refused;
    return true;
}

void ViewAreaZone::disarmOutSplit()
{
    if (_outTarget)
        _cell->area()->hideDragFrames();
    if (_outRefused)
        setCursor(Qt::CrossCursor);
    _outTarget = nullptr;
    _outRefused = false;
}

void ViewAreaZone::mouseReleaseEvent(QMouseEvent *ev)
{
    if (!_dragging)
        return QWidget::mouseReleaseEvent(ev);
    if (ev->button() != Qt::LeftButton) {
        ev->accept();
        return;
    }
    ViewAreaCell *target = _joinTarget;
    QPointer<QWidget> joinSlot = _joinSlot;
    QPointer<QWidget> closeSlot = _closeSlot;
    const Qt::Orientation joinAxis = _joinAxis;
    const bool joinAfter = _joinAfter;
    ViewAreaCell *outTarget = _outRefused ? nullptr : _outTarget.data();
    ViewArea *area = _cell->area();
    // a refused split has said so in the status bar, when the cursor turned
    const bool closeSelf = _splitArmed && _closeArmed;
    const bool split = _splitArmed && !_splitRefused && !_closeArmed;
    const Qt::Orientation orientation = _splitOrientation;
    const int at = _splitAt;
    const bool newFirst = _splitNewFirst;
    ViewAreaCell *cell = _cell;
    endDrag();
    if (target) {
        // its room to this view only, the one beside it on this side (434)
        area->closeCell(target, joinAxis, !joinAfter);
    }
    else if (joinSlot) {
        // a whole column or row, its room to this view (439)
        area->closeSlot(joinSlot, joinAxis, !joinAfter);
    }
    else if (outTarget) {
        // the new view a copy of the one dragged from, not of the one it
        // is carved out of
        MDIView *fresh = area->cloneChildFor(cell);
        if (!area->splitCell(outTarget, orientation, fresh, at, newFirst) && fresh)
            fresh->deleteLater();
    }
    else if (closeSelf) {
        // this zone goes with its cell: nothing of it is used after this.
        // Its room to the view beside the handle only: the bottom-left
        // handle has the view on its left, or the one below; the top-right
        // one the view on its right, or the one above (434)
        const bool heirAfter = (_corner == BottomLeft) == (orientation == Qt::Vertical);
        if (closeSlot)
            area->closeSlot(closeSlot, orientation, heirAfter);  // its whole column (439)
        else
            area->closeCell(cell, orientation, heirAfter);
        ev->accept();
        return;
    }
    else if (split) {
        area->splitCell(_cell, orientation, nullptr, at, newFirst);
    }
    ev->accept();
}

void ViewAreaZone::armJoin(ViewAreaCell *target, Qt::Orientation axis, bool after)
{
    _joinTarget = target;
    _joinAxis = axis;
    _joinAfter = after;
    // The cell that stays, over the room it will have, which takes in
    // the cell that goes; and that one, which is drawn red and crossed
    // out.
    ViewArea *area = _cell->area();
    const QRect source(_cell->mapTo(area, QPoint(0, 0)), _cell->size());
    const QRect going(target->mapTo(area, QPoint(0, 0)), target->size());
    ViewArea::DragFrame kept;
    kept.rect = source.united(going);
    ViewArea::DragFrame gone;
    gone.rect = going;
    gone.kind = ViewArea::DragFrame::Going;
    gone.axis = axis;
    gone.after = after;
    area->showDragFrames("join", {kept, gone});
}

void ViewAreaZone::disarmJoin()
{
    if (_joinTarget || _joinSlot)
        _cell->area()->hideDragFrames();
    _joinTarget = nullptr;
    _joinSlot = nullptr;
}

void ViewAreaZone::armJoinSlot(QWidget *slot, Qt::Orientation axis, bool after)
{
    // A neighbour that is a whole row or column: past its minimum, all of
    // it goes, this view taking its room -- the user, 2026-12-12 (439)
    _joinSlot = slot;
    _joinAxis = axis;
    _joinAfter = after;
    ViewArea *area = _cell->area();
    const QRect source(_cell->mapTo(area, QPoint(0, 0)), _cell->size());
    const QRect whole(slot->mapTo(area, QPoint(0, 0)), slot->size());
    QList<ViewArea::DragFrame> frames;
    ViewArea::DragFrame kept;
    kept.rect = source.united(whole);
    frames.append(kept);
    for (auto cell : area->cellsIn(slot)) {
        ViewArea::DragFrame gone;
        gone.rect = QRect(cell->mapTo(area, QPoint(0, 0)), cell->size());
        gone.kind = ViewArea::DragFrame::Going;
        gone.axis = axis;
        gone.after = after;
        frames.append(gone);
    }
    area->showDragFrames("join", frames);
}

void ViewAreaZone::armSplit(const QPoint &global, const QPoint &delta)
{
    ViewArea *area = _cell->area();
    _splitArmed = true;
    _splitOrientation = (qAbs(delta.x()) >= qAbs(delta.y()))
        ? Qt::Horizontal : Qt::Vertical;
    // The new view comes out of the corner the drag started from: from
    // the top right, dragged left it is on the right, dragged down on
    // top; from the bottom left, dragged right it is on the left,
    // dragged up at the bottom.
    _splitNewFirst = (_corner == TopRight) == (_splitOrientation == Qt::Vertical);
    // Dragged on past where the view would keep the minimum cell size --
    // a few pixels past, or the two would flicker there, as the border's
    // close has it -- the drag means closing this view: red, crossed out,
    // as a cell a border is dragged into; released, it closes and the view
    // beside it takes its room. Not the last view of the area. A view too
    // small to split says so first; past the same point it closes too
    // (register 419, the user 2026-12-12)
    {
        constexpr int closeSlack = 12;
        const int least = qMax(static_cast<int>(OpenViewParams::getMinimumCellSize()), 24);
        const QPoint local = _cell->mapFromGlobal(global);
        const bool horiz = _splitOrientation == Qt::Horizontal;
        const int extent = horiz ? _cell->width() : _cell->height();
        const int at = horiz ? local.x() : local.y();
        // what the view that is there keeps: the side away from the new one
        const int keeps = _splitNewFirst ? extent - at : at;
        const bool closing = area->cellCount() > 1 && keeps < least - closeSlack;
        if (closing) {
            // Dragged across the column (or row) it is in, the whole of it
            // closes; along it, this view alone -- the user, 2026-12-12
            // (439). Never the last row or column of the area.
            QWidget *column = area->crossSlotFor(_cell, _splitOrientation);
            if (!_closeArmed || column != _closeSlot.data() || _closeAxis != _splitOrientation) {
                QList<ViewArea::DragFrame> frames;
                const std::vector<ViewAreaCell*> going = column
                    ? area->cellsIn(column) : std::vector<ViewAreaCell*>{_cell};
                for (auto cell : going) {
                    ViewArea::DragFrame gone;
                    gone.rect = QRect(cell->mapTo(area, QPoint(0, 0)), cell->size());
                    gone.kind = ViewArea::DragFrame::Going;
                    gone.axis = _splitOrientation;
                    gone.after = !_splitNewFirst;
                    frames.append(gone);
                }
                area->showDragFrames("close", frames);
                if (_splitRefused)
                    setCursor(Qt::CrossCursor);
                _splitRefused = false;
            }
            _closeSlot = column;
            _closeAxis = _splitOrientation;
            _closeArmed = true;
            return;
        }
        if (_closeArmed)
            area->hideDragFrames();
        _closeArmed = false;
        _closeSlot = nullptr;
    }
    const auto frames = area->splitFrames(_cell, _splitOrientation, global, &_splitAt,
                                          _splitNewFirst);
    const bool refused = (frames.size() == 1);
    if (refused) {
        // A split that cannot be: no frame, the forbidden cursor, and the
        // reason said the moment the cursor turns -- at every turn from
        // the splitting cursor to this one, so once for a drag that stays
        // refused. (It was a red frame, crossed out; that look now means
        // a cell that is closed.)
        area->hideDragFrames();
        if (!_splitRefused) {
            setCursor(Qt::ForbiddenCursor);
            // The status bar only, never the report view: a drag's first
            // pixels can pick the axis a short view refuses, so a split
            // drag often starts refused -- the user: "too intrusive ... an
            // unnecessary error message" -- and a warning opens the report
            // view, which mid-drag moved the cells under the cursor and
            // ended the drag (register 419, the user 2026-12-12)
            area->reportRefusedSplit(_cell, false);
        }
    }
    else {
        if (_splitRefused)
            setCursor(Qt::CrossCursor);
        area->showDragFrames("split", frames);
    }
    _splitRefused = refused;
}

void ViewAreaZone::disarmSplit()
{
    if (_splitArmed)
        _cell->area()->hideDragFrames();
    if (_splitRefused)
        setCursor(Qt::CrossCursor);
    _splitArmed = false;
    _splitRefused = false;
    _closeArmed = false;
    _closeSlot = nullptr;
}

void ViewAreaZone::endDrag()
{
    disarmJoin();
    disarmOutSplit();
    disarmSplit();
    _dragging = false;
    qApp->removeEventFilter(this);
    showAction();
}

namespace {
/// The cursor of a drag that closes a view: a red cross, the look of the
/// frame of the view that goes
const QCursor &closeCursor()
{
    static const QCursor cursor = [] {
        QPixmap pix(32, 32);
        pix.fill(Qt::transparent);
        QPainter p(&pix);
        p.setRenderHint(QPainter::Antialiasing);
        const QLineF a(8, 8, 24, 24), b(24, 8, 8, 24);
        p.setPen(QPen(Qt::white, 7, Qt::SolidLine, Qt::RoundCap));
        p.drawLine(a);
        p.drawLine(b);
        p.setPen(QPen(QColor(200, 40, 40), 4, Qt::SolidLine, Qt::RoundCap));
        p.drawLine(a);
        p.drawLine(b);
        p.end();
        return QCursor(pix, 16, 16);
    }();
    return cursor;
}

QString viewName(ViewAreaCell *cell)
{
    MDIView *view = cell ? cell->childView() : nullptr;
    if (!view)
        return {};
    QString title = view->windowTitle();
    title.remove(QLatin1String("[*]"));
    return title.trimmed();
}
} // namespace

void ViewAreaZone::showAction()
{
    // What letting go does now, on the cursor and in the status bar's hint
    // area -- never the report view or a pop-up during a drag -- the user,
    // 2026-12-12 (register 433). A refusal's reason is in the status bar
    // already (reportRefusedSplit); the hint says nothing is made.
    using UserInput = InputHint::UserInput;
    if (!_dragging) {
        setCursor(Qt::CrossCursor);
        if (_hintLabel && !_hintShown.isEmpty())
            _hintLabel->setText(_hintsBefore);
        _hintLabel = nullptr;
        _hintShown.clear();
        return;
    }
    const QCursor split(_splitOrientation == Qt::Horizontal ? Qt::SplitHCursor
                                                            : Qt::SplitVCursor);
    QCursor cursor(Qt::CrossCursor);
    QString release;
    QString key;
    auto closing = [&](ViewAreaCell *cell) {
        cursor = closeCursor();
        const QString name = viewName(cell);
        release = name.isEmpty() ? tr("%1 release to close this view")
                                 : tr("%1 release to close \"%2\"").replace(
                                       QLatin1String("%2"), name);
        key = QStringLiteral("close:") + name;
    };
    auto closingSlot = [&](QWidget *slot, Qt::Orientation axis) {
        cursor = closeCursor();
        const int n = static_cast<int>(_cell->area()->cellsIn(slot).size());
        release = axis == Qt::Horizontal ? tr("%1 release to close the column (%2 views)")
                                         : tr("%1 release to close the row (%2 views)");
        release.replace(QLatin1String("%2"), QString::number(n));
        key = QStringLiteral("close-slot:%1").arg(reinterpret_cast<quintptr>(slot));
    };
    if (_joinTarget) {
        closing(_joinTarget);
    }
    else if (_joinSlot) {
        closingSlot(_joinSlot, _joinAxis);
    }
    else if (_outTarget) {
        if (_outRefused) {
            cursor = QCursor(Qt::ForbiddenCursor);
            release = tr("%1 release: nothing is made, the view is too small to split");
            key = QStringLiteral("refused");
        }
        else {
            cursor = split;
            release = tr("%1 release to add a view here");
            key = QStringLiteral("add");
        }
    }
    else if (_splitArmed && _closeArmed) {
        if (_closeSlot)
            closingSlot(_closeSlot, _closeAxis);
        else
            closing(_cell);
    }
    else if (_splitArmed && _splitRefused) {
        cursor = QCursor(Qt::ForbiddenCursor);
        release = tr("%1 release: nothing is made, the view is too small to split");
        key = QStringLiteral("refused");
    }
    else if (_splitArmed) {
        cursor = split;
        release = tr("%1 release to split this view");
        key = QStringLiteral("split");
    }
    else {
        release = tr("%1 drag into this view to split it, or into the view beside it to "
                     "add a view there");
        key = QStringLiteral("start");
    }
    if (cursor.shape() != this->cursor().shape() || key != _hintShown)
        setCursor(cursor);
    if (key == _hintShown)
        return;
    MainWindow *mw = getMainWindow();
    if (!mw)
        return;
    if (!_hintLabel) {
        // by its class: the status bar names its items its own way
        _hintLabel = mw->findChild<InputHintWidget*>();
        _hintsBefore = _hintLabel ? _hintLabel->text() : QString();
    }
    _hintShown = key;
    const UserInput button = key == QLatin1String("start") ? UserInput::MouseMoveLeft
                                                            : UserInput::MouseLeft;
    mw->showHints({{release, {button}}, {tr("%1 cancel"), {UserInput::KeyEscape}}});
}

void ViewAreaZone::setHint(bool on)
{
    if (_hint == on)
        return;
    _hint = on;
    update();
}

void ViewAreaZone::enterEvent(QEnterEvent *ev)
{
    QWidget::enterEvent(ev);
    _hover = true;
    update();
}

void ViewAreaZone::leaveEvent(QEvent *ev)
{
    QWidget::leaveEvent(ev);
    _hover = false;
    update();
}

void ViewAreaZone::paintEvent(QPaintEvent *)
{
    if (!_hover && !_hint)
        return;  // invisible until hovered, like Blender's action zones
    QPainter p(this);
    p.setRenderHint(QPainter::Antialiasing);
    // On a ground of its own: a few strokes straight onto whatever the
    // cell shows cannot be seen over a busy or a like-coloured view.
    // A pointed-out zone is fainter than one under the cursor.
    const int alpha = _hover ? 255 : 150;
    paintChromeGround(p, this, alpha);
    QPen pen(QColor(255, 255, 255, alpha));
    pen.setWidth(2);
    p.setPen(pen);
    // Diagonal grip strokes facing the cell interior.
    const int s = Size;
    if (_corner == TopRight) {
        p.drawLine(2, 2, s - 3, s - 3);
        p.drawLine(s / 2, 2, s - 3, s / 2);
    }
    else {
        p.drawLine(2, 2, s - 3, s - 3);
        p.drawLine(2, s / 2, s / 2, s - 3);
    }
}

// ----------------------------------------------------------------------------
// ViewArea
// ----------------------------------------------------------------------------

PROPERTY_SOURCE_ABSTRACT(Gui::ViewArea, Gui::MDIView)

ViewArea::ViewArea(Gui::Document* pcDocument, QWidget* parent, Qt::WindowFlags wflags)
    : MDIView(pcDocument, parent, wflags)
{
    _rootSplitter = new ViewAreaSplitter(Qt::Horizontal, this);
    setCentralWidget(_rootSplitter);

    auto cell = new ViewAreaCell(this);
    _rootSplitter->addWidget(cell);
    _activeCell = cell;

    connect(qApp, &QApplication::focusChanged, this, &ViewArea::onFocusChanged);
}

ViewArea::~ViewArea()
{
    _closing = true;
    // Before the cells go: releasing a claim puts a hidden child view
    // back in its cell's layout and hands its viewer its own backend.
    if (_canvas) {
        _canvas->releaseAll(false);
        delete _canvas;
        _canvas = nullptr;
    }
}

const char *ViewArea::getName() const
{
    return "ViewArea";
}

ViewArea *ViewArea::areaOf(const QWidget *w)
{
    for (const QWidget *p = w; p; p = p->parentWidget()) {
        if (auto area = qobject_cast<ViewArea*>(const_cast<QWidget*>(p)))
            return area;
    }
    return nullptr;
}

void ViewArea::stealFromMdiArea(MDIView *view)
{
    auto sub = qobject_cast<QMdiSubWindow*>(view->parentWidget());
    if (!sub)
        return;
    // Undo the addWindow plumbing; hostView re-establishes what an
    // embedded view needs. removeWindow also detaches the sub window
    // from the MDI area without deleting the view.
    getMainWindow()->removeWindow(view, false);
    sub->setWidget(nullptr);
    view->setParent(nullptr);
    sub->deleteLater();
}

ViewArea *ViewArea::wrap(MDIView *view)
{
    if (!view || !qobject_cast<QMdiSubWindow*>(view->parentWidget()))
        return nullptr;

    auto mw = getMainWindow();
    bool wasActive = (mw->activeWindow() == view);

    auto area = new ViewArea(view->getGuiDocument(), mw);
    area->setWindowTitle(view->windowTitle());
    area->setWindowIcon(view->windowIcon());

    stealFromMdiArea(view);
    area->activeCell()->hostView(view);
    mw->addWindow(area);
    if (wasActive)
        mw->setActiveWindow(view);
    return area;
}

bool ViewArea::setCellView(ViewAreaCell *cell, MDIView *view)
{
    if (!cell || cell->area() != this || !view)
        return false;
    if (cell->childView() == view)
        return true;
    if (areaOf(view))
        return false;  // embedded in a cell already (here or elsewhere)
    if (_maximizedCell)
        toggleMaximizeCell(_maximizedCell);

    if (MDIView *old = cell->childView()) {
        if (!old->close())
            return false;
        // The old view is on its way out (delete-on-close); detach it
        // from the cell so the newcomer takes its place immediately.
        cell->releaseView();
    }
    stealFromMdiArea(view);
    cell->hostView(view);
    setActiveCell(cell);
    syncCanvas();
    return true;
}

void ViewArea::showZoneHintAt(const QSplitterHandle *handle, bool on)
{
    QRect h;
    bool horiz = true;
    if (on && handle) {
        h = QRect(handle->mapToGlobal(QPoint(0, 0)), handle->size());
        horiz = handle->orientation() == Qt::Horizontal;
    }
    for (ViewAreaCell *cell : cells()) {
        bool borders = false;
        if (!h.isNull() && cell->isVisible()) {
            const QRect r(cell->mapToGlobal(QPoint(0, 0)), cell->size());
            // Two conditions, because a handle in a nested tree runs
            // past cells it does not touch: the cell must overlap the
            // handle ALONG its length, and one of its edges ACROSS the
            // handle must be the handle's own. Testing only the first
            // lights up the whole subtree; only the second lights up
            // every cell in the row.
            const bool along = horiz
                ? (r.top() <= h.bottom() && r.bottom() >= h.top())
                : (r.left() <= h.right() && r.right() >= h.left());
            const int slack = 2;  // frame width and rounding
            const bool edge = horiz
                ? (qAbs(r.right() + 1 - h.left()) <= slack
                   || qAbs(r.left() - h.right() - 1) <= slack)
                : (qAbs(r.bottom() + 1 - h.top()) <= slack
                   || qAbs(r.top() - h.bottom() - 1) <= slack);
            borders = along && edge;
        }
        cell->showZoneHint(borders);
    }
}

ViewAreaCell *ViewArea::cellOf(const MDIView *view) const
{
    if (!view)
        return nullptr;
    for (const QWidget *p = view->parentWidget(); p; p = p->parentWidget()) {
        if (auto cell = qobject_cast<ViewAreaCell*>(const_cast<QWidget*>(p)))
            return cell->area() == this ? cell : nullptr;
    }
    return nullptr;
}

std::vector<ViewAreaCell*> ViewArea::cells() const
{
    std::vector<ViewAreaCell*> res;
    for (auto cell : findChildren<ViewAreaCell*>()) {
        if (cell->area() == this)
            res.push_back(cell);
    }
    return res;
}

int ViewArea::cellCount() const
{
    int n = 0;
    for (auto cell : findChildren<ViewAreaCell*>()) {
        if (cell->area() == this)
            ++n;
    }
    return n;
}

ViewAreaCell *ViewArea::lastUsedCell(
        const std::function<bool(MDIView*)> &pred) const
{
    ViewAreaCell *best = nullptr;
    int bestStamp = -1;
    for (auto cell : cells()) {
        if (!pred(cell->childView()))
            continue;
        if (cell->_mruStamp > bestStamp) {
            best = cell;
            bestStamp = cell->_mruStamp;
        }
    }
    return best;
}

bool ViewArea::activateCellOf(MDIView *view)
{
    auto cell = cellOf(view);
    if (!cell)
        return false;
    setActiveCell(cell);
    return true;
}

void ViewArea::noteActiveView(MDIView *view)
{
    if (_closing)
        return;
    if (auto cell = cellOf(view))
        setActiveCell(cell, false);
}

MDIView *ViewArea::cloneChildFor(ViewAreaCell *cell)
{
    MDIView *child = cell->childView();
    if (!child)
        return nullptr;
    if (auto view3d = qobject_cast<View3DInventor*>(child)) {
        Gui::Document *doc = view3d->getGuiDocument();
        if (!doc)
            return nullptr;
        MDIView *clone = doc->cloneView(view3d, /*transferEdit*/ false);
        if (!clone)
            return nullptr;
        const char *camera = nullptr;
        if (view3d->onMsg("GetCamera", &camera) && camera) {
            std::string cmd;
            if (doc->saveCameraSettings(camera, &cmd)) {
                const char *dummy = nullptr;
                clone->onMsg(cmd.c_str(), &dummy);
            }
        }
        return clone;
    }
    // A view there is only one of -- a drawing page, a spreadsheet: the
    // new cell cannot show it a second time, and a split that did nothing
    // and said nothing was what that came to. It gets a 3D view of the
    // same document instead, at the camera of the one the document has.
    if (Gui::Document *doc = child->getGuiDocument()) {
        // createView3D is written for a document's first view and marks
        // the document unmodified; a split is not a save
        const bool modified = doc->isModified();
        MDIView *view = doc->createView3D();
        if (modified)
            doc->setModified(true);
        return view;
    }
    return nullptr;
}

ViewAreaCell *ViewArea::splitCell(ViewAreaCell *cell, Qt::Orientation orientation,
                                  MDIView *newChild, int share, bool newFirst)
{
    if (!cell || cell->area() != this)
        return nullptr;
    // Asked of the cell as it stands: one maximized is judged at the
    // size it has on screen, its own share being unknown until the
    // layout it comes back to has been done.
    if (!canSplitCell(cell, orientation, true))
        return nullptr;
    if (_maximizedCell) {
        toggleMaximizeCell(_maximizedCell);
        share = -1;  // measured on the maximized cell
    }
    MDIView *child = newChild ? newChild : cloneChildFor(cell);
    if (!child)
        return nullptr;

    // A cell with a panel cell beside it is split as the pair: the new
    // cell goes outside, and the panel stays beside its own view
    QWidget *slot = slotOf(cell);
    auto splitter = qobject_cast<QSplitter*>(slot->parentWidget());
    assert(splitter);
    auto newCell = new ViewAreaCell(this);
    int idx = splitter->indexOf(slot);
    // What the cell keeps and what the new one gets, of the cell's
    // extent less the border that comes between them.
    auto shares = [share](int extent) {
        const int room = qMax(extent - ViewAreaSplitter::HandleWidth, 2);
        const int first = share < 0 ? room - room / 2 : qBound(1, share, room - 1);
        return QList<int>{first, room - first};
    };

    if (splitter->count() < 2 || splitter->orientation() == orientation) {
        // Same direction (or a splitter that has not committed to one
        // yet): insert as a sibling, dividing the split cell's share.
        if (splitter->count() < 2)
            splitter->setOrientation(orientation);
        QList<int> sizes = splitter->sizes();
        splitter->insertWidget(newFirst ? idx : idx + 1, newCell);
        if (idx < sizes.size()) {
            const QList<int> two = shares(sizes[idx]);
            sizes[idx] = two[0];
            sizes.insert(idx + 1, two[1]);
            splitter->setSizes(sizes);
        }
    }
    else {
        // Crossing direction: nest a new splitter in the cell's place.
        QList<int> sizes = splitter->sizes();
        auto nested = new ViewAreaSplitter(orientation);
        const QList<int> two = shares(orientation == Qt::Horizontal ? slot->width()
                                                                    : slot->height());
        // insertWidget, then the slot moved into the nested splitter:
        // replaceWidget would take the slot out of the window on its way
        // there (see collapseCell on what that costs a 3D view).
        splitter->insertWidget(idx, nested);
        if (newFirst)
            nested->addWidget(newCell);
        nested->addWidget(slot);
        slot->show();
        if (!newFirst)
            nested->addWidget(newCell);
        nested->show();
        splitter->setSizes(sizes);
        nested->setSizes(two);
        // ... and once more when the nested splitter has its real place:
        // sizes set before that are handed out again in equal shares
        // (see ViewAreaSplitter::initialSizes).
        if (share >= 0 && (nested->width() <= 0 || nested->height() <= 0
                           || !nested->isVisible()))
            nested->initialSizes = two;
    }

    newCell->hostView(child);
    setActiveCell(cell, false);
    syncCanvas();
    return newCell;
}

bool ViewArea::canSplitCell(const ViewAreaCell *cell, Qt::Orientation orientation,
                            bool report) const
{
    if (!cell)
        return false;
    const int least = static_cast<int>(OpenViewParams::getMinimumCellSize());
    // No geometry yet -- a layout coming back with its document, a
    // container not shown: there is nothing to measure, and a saved
    // layout is not refused for the size of the window it returns to.
    if (least <= 0 || !cell->isVisible() || cell->width() <= 0 || cell->height() <= 0)
        return true;
    const bool horiz = (orientation == Qt::Horizontal);
    const int along = horiz ? cell->width() : cell->height();
    const int across = horiz ? cell->height() : cell->width();
    // Both halves, and the side the new cell inherits: "any existing (or
    // the new) view" is not to fall below the limit.
    if ((along - ViewAreaSplitter::HandleWidth) / 2 >= least && across >= least)
        return true;
    if (report)
        reportRefusedSplit(cell);
    return false;
}

void ViewArea::reportRefusedSplit(const ViewAreaCell *cell, bool inReport) const
{
    if (!cell)
        return;
    // Said each time, where the one who asked looks: the status bar, and
    // the report view as a warning -- the program declining, nothing gone
    // wrong, as Delete refused in an edit is (405).
    // A split refused by a command, the menu or a corner drag is not
    // greyed beforehand -- a rule no one can see needs words, as Delete
    // refused in an edit says why (register 405; this, register 413).
    const int least = static_cast<int>(OpenViewParams::getMinimumCellSize());
    const QString text = QObject::tr("The view is too small to split: each part would be under "
                                     "%1 x %1 (Minimum size of a split view, in the preferences).")
                             .arg(least);
    if (inReport)
        Base::Console().Warning("%s\n", text.toUtf8().constData());
    getMainWindow()->showMessage(text, 5000);
}

QList<ViewArea::DragFrame> ViewArea::splitFrames(ViewAreaCell *cell,
                                                 Qt::Orientation orientation,
                                                 const QPoint &global, int *at,
                                                 bool newFirst) const
{
    QList<DragFrame> frames;
    if (!cell || cell->area() != this)
        return frames;
    auto self = const_cast<ViewArea*>(this);
    const QRect place(cell->mapTo(self, QPoint(0, 0)), cell->size());
    DragFrame kept;
    kept.rect = place;
    if (!canSplitCell(cell, orientation)) {
        kept.kind = DragFrame::Refused;
        frames.append(kept);
        return frames;
    }
    const bool horiz = (orientation == Qt::Horizontal);
    const int handle = ViewAreaSplitter::HandleWidth;
    const int extent = horiz ? place.width() : place.height();
    // The border follows the cursor as far as the minimum cell size
    // lets it; with no minimum set, as far as a cell can still be seen.
    const int least = qMax(static_cast<int>(OpenViewParams::getMinimumCellSize()), 24);
    const QPoint local = cell->mapFromGlobal(global);
    int lo = least;
    int hi = extent - handle - least;
    if (hi < lo)
        lo = hi = (extent - handle) / 2;
    const int border = qBound(lo, horiz ? local.x() : local.y(), hi);
    if (at)
        *at = border;
    DragFrame fresh;
    fresh.kind = DragFrame::Fresh;
    // the first of the two up to the border, the second after it
    QRect first = place;
    QRect second;
    if (horiz) {
        first.setWidth(border);
        second = QRect(place.left() + border + handle, place.top(),
                       extent - border - handle, place.height());
    }
    else {
        first.setHeight(border);
        second = QRect(place.left(), place.top() + border + handle,
                       place.width(), extent - border - handle);
    }
    kept.rect = newFirst ? second : first;
    fresh.rect = newFirst ? first : second;
    frames.append(kept);
    frames.append(fresh);
    return frames;
}

namespace {

/// The least a splitter gives a widget along its axis (QSplitter's own
/// notion, near enough for a preview: a set minimum, else the hint).
int leastExtent(const QWidget *w, bool horiz)
{
    const QSize set = w->minimumSize();
    const QSize hint = w->minimumSizeHint();
    const int least = horiz ? (set.width() > 0 ? set.width() : hint.width())
                            : (set.height() > 0 ? set.height() : hint.height());
    return qMax(least, 0);
}

/// The frames of every cell under \a w once \a w has the place \a place
/// (in the container's coordinates): a cell that changes gets one; a
/// nested splitter hands the change on -- to all its children across
/// its axis, in proportion along it, as QSplitter does on a resize.
void collectFrames(ViewArea *area, QWidget *w, const QRect &place,
                   QList<ViewArea::DragFrame> &frames)
{
    if (auto cell = qobject_cast<ViewAreaCell*>(w)) {
        const QRect now(cell->mapTo(area, QPoint(0, 0)), cell->size());
        if (place != now) {
            ViewArea::DragFrame frame;
            frame.rect = place;
            frames.append(frame);
        }
        return;
    }
    auto sp = qobject_cast<QSplitter*>(w);
    if (!sp)
        return;
    const bool horiz = (sp->orientation() == Qt::Horizontal);
    QList<QWidget*> shown;
    for (int i = 0; i < sp->count(); ++i) {
        if (!sp->widget(i)->isHidden())
            shown.append(sp->widget(i));
    }
    if (shown.isEmpty())
        return;
    const int handles = sp->handleWidth() * (shown.size() - 1);
    const int before = (horiz ? sp->width() : sp->height()) - handles;
    const int after = (horiz ? place.width() : place.height()) - handles;
    const double scale = before > 0 ? double(after) / before : 1.0;
    int at = 0;
    int left = after;
    for (int i = 0; i < shown.size(); ++i) {
        QWidget *child = shown[i];
        // Changed across its axis only, the splitter keeps every child's
        // share to the pixel; along it, the last takes what rounding left.
        int extent = (after == before || i < shown.size() - 1)
            ? qRound((horiz ? child->width() : child->height()) * scale) : left;
        left -= extent;
        const QRect r = horiz
            ? QRect(place.left() + at, place.top(), extent, place.height())
            : QRect(place.left(), place.top() + at, place.width(), extent);
        collectFrames(area, child, r, frames);
        at += extent + sp->handleWidth();
    }
}

} // anonymous namespace

QList<ViewArea::DragFrame> ViewArea::resizeFrames(const QSplitter *sp, int index,
                                                  int pos) const
{
    QList<DragFrame> frames;
    if (!sp || index <= 0 || index >= sp->count())
        return frames;
    const bool horiz = (sp->orientation() == Qt::Horizontal);
    const int n = sp->count();
    const QSplitterHandle *handle = sp->handle(index);
    const int delta = pos - (horiz ? handle->x() : handle->y());
    if (delta == 0)
        return frames;

    QList<int> extent;
    QList<int> least;
    for (int i = 0; i < n; ++i) {
        const QWidget *w = sp->widget(i);
        const bool hidden = w->isHidden();
        extent.append(hidden ? 0 : (horiz ? w->width() : w->height()));
        least.append(hidden ? 0 : leastExtent(w, horiz));
    }
    // The side the border moves into gives way from the border outwards,
    // each widget down to its least before the next one is pushed; what
    // they give, the widget on the other side of the border takes.
    const int want = qAbs(delta);
    int given = 0;
    const int step = delta > 0 ? 1 : -1;
    for (int i = (delta > 0 ? index : index - 1); i >= 0 && i < n && given < want; i += step) {
        const int give = qMin(want - given, qMax(extent[i] - least[i], 0));
        extent[i] -= give;
        given += give;
    }
    extent[delta > 0 ? index - 1 : index] += given;

    auto self = const_cast<ViewArea*>(this);
    int at = -1;
    for (int i = 0; i < n; ++i) {
        QWidget *w = sp->widget(i);
        if (w->isHidden())
            continue;
        const QRect now = w->geometry();
        if (at < 0)
            at = horiz ? now.left() : now.top();
        QRect then = now;
        if (horiz) {
            then.moveLeft(at);
            then.setWidth(extent[i]);
        }
        else {
            then.moveTop(at);
            then.setHeight(extent[i]);
        }
        at += extent[i] + sp->handleWidth();
        if (then != now)
            collectFrames(self, w, QRect(sp->mapTo(self, then.topLeft()), then.size()), frames);
    }
    return frames;
}

void ViewArea::showDragFrames(const char *operation, const QList<DragFrame> &frames)
{
    if (frames.isEmpty() && !_dragFrames)
        return;
    if (!_dragFrames)
        _dragFrames = new ViewAreaDragFrames(this);
    static_cast<ViewAreaDragFrames*>(_dragFrames.data())->setFrames(operation, frames);
}

ViewAreaCell *ViewArea::joinTargetFor(ViewAreaCell *cell, Qt::Orientation axis,
                                      bool after) const
{
    if (!cell || cell->area() != this)
        return nullptr;
    QWidget *slot = slotOf(const_cast<ViewAreaCell*>(cell));
    auto sp = qobject_cast<QSplitter*>(slot->parentWidget());
    if (!sp || sp->orientation() != axis || sp->count() < 2)
        return nullptr;
    int idx = sp->indexOf(slot) + (after ? 1 : -1);
    if (idx < 0 || idx >= sp->count())
        return nullptr;
    // Leaf only: a nested splitter neighbor does not share its full
    // border with this one cell (Blender's aligned-edge rule). A cell
    // with its panel cell is a leaf.
    return cellOfSlot(sp->widget(idx));
}

void ViewArea::toggleMaximizeCell(ViewAreaCell *cell)
{
    if (_maximizedCell) {
        for (auto sub : findChildren<ViewAreaCell*>()) {
            if (sub->area() == this)
                sub->show();
        }
        for (auto sp : findChildren<QSplitter*>())
            sp->show();
        for (auto &state : _maximizeRestore) {
            if (!state.splitter)
                continue;
            state.splitter->restoreState(state.state);
            // The plain sizes beat the opaque blob when both exist: a
            // state captured before the splitter was laid out (the
            // restored-maximize-on-reopen path) restores to equal
            // shares, while the recorded sizes carry the layout.
            applySizesScaled(state.splitter, state.sizes);
        }
        _maximizeRestore.clear();
        _maximizedCell = nullptr;
        syncCanvas();
        return;
    }
    if (!cell || cell->area() != this || cellCount() < 2)
        return;

    _maximizeRestore.clear();
    for (auto sp : findChildren<QSplitter*>()) {  // includes the root
        // Intended shares beat live ones while a restored layout has
        // not been laid out yet (initialSizes still pending): sizes()
        // then reads the equal-distribution defaults, and both the
        // un-maximize and a save-while-maximized would keep THOSE.
        QList<int> sizes = sp->sizes();
        if (auto vsp = qobject_cast<ViewAreaSplitter*>(sp)) {
            if (!vsp->initialSizes.isEmpty())
                sizes = vsp->initialSizes;
        }
        _maximizeRestore.push_back({sp, sp->saveState(), sizes});
    }

    // Along the path from the cell to the root, hide every sibling; the
    // splitters give hidden widgets no space, so the cell takes it all.
    // From its pair when it has a panel cell: the panel stays with it.
    QWidget *w = slotOf(cell);
    while (w && w != this) {
        QWidget *parent = w->parentWidget();
        if (auto sp = qobject_cast<QSplitter*>(parent)) {
            for (int i = 0; i < sp->count(); ++i) {
                if (sp->widget(i) != w)
                    sp->widget(i)->hide();
            }
        }
        w = parent;
    }
    _maximizedCell = cell;
    setActiveCell(cell);
    // One visible tile: the canvas has nothing to share and stands
    // down, giving the maximized cell its own widget composition back.
    syncCanvas();
}

void ViewArea::setPendingMaximize(ViewAreaCell *cell)
{
    _pendingMaximize = cell;
    // Already sized (the container was added and laid out before the
    // caller armed this): fire now; otherwise the first real resize
    // does.
    if (width() > 0 && height() > 0)
        armPendingMaximize();
}

void ViewArea::armPendingMaximize()
{
    if (!_pendingMaximize)
        return;
    auto cell = _pendingMaximize;
    _pendingMaximize = nullptr;
    QPointer<ViewArea> self(this);
    QPointer<ViewAreaCell> cellPtr(cell);
    // One tick later: the splitters consume their pending layout
    // sizes DURING the current layout pass, and the maximize capture
    // must read the realized values, not the defaults.
    QTimer::singleShot(0, this, [self, cellPtr]() {
        if (self && cellPtr && !self->maximizedCell())
            self->toggleMaximizeCell(cellPtr);
    });
}

void ViewArea::resizeEvent(QResizeEvent *ev)
{
    MDIView::resizeEvent(ev);
    if (width() > 0 && height() > 0)
        armPendingMaximize();
    syncCanvas();
}

void ViewArea::syncCanvas()
{
    if (_closing)
        return;
    // Another cell, one less or one maximized: what is beside the active view is another
    ViewWorkbench::later();
    if (!ViewAreaCanvas::wanted()) {
        // Turned off (or the render engine went away): give every cell
        // back its own widget composition and drop the shared backend.
        if (_canvas) {
            _canvas->releaseAll();
            delete _canvas;
            _canvas = nullptr;
        }
        return;
    }
    if (!_canvas)
        _canvas = new ViewAreaCanvas(this);
    // The canvas is the ground the splitter tree stands on: same rect,
    // bottom of the stack, with the claimed cells painting no
    // background of their own so it shows through.
    _canvas->setGeometry(_rootSplitter->geometry());
    _canvas->sync();
}

void ViewArea::setCanvasActiveCell(ViewAreaCell *cell)
{
    setActiveCell(cell);
}

QList<int> ViewArea::preMaximizeSizes(const QSplitter *sp) const
{
    if (!_maximizedCell)
        return {};
    for (const auto &state : _maximizeRestore) {
        if (state.splitter == sp)
            return state.sizes;
    }
    return {};
}

bool ViewArea::closeCell(ViewAreaCell *cell)
{
    if (!cell || cell->area() != this)
        return false;
    if (_maximizedCell)
        toggleMaximizeCell(_maximizedCell);
    if (cellCount() <= 1)
        return close();

    if (MDIView *child = cell->childView()) {
        if (!child->close())
            return false;
    }
    collapseCell(cell);
    return true;
}

bool ViewArea::closeCell(ViewAreaCell *cell, Qt::Orientation axis, bool heirAfter)
{
    if (!cell || cell->area() != this)
        return false;
    if (_maximizedCell)
        toggleMaximizeCell(_maximizedCell);
    // A splitter left with more than one other slot shares out the room of
    // the one taken away; the user wants one view to take it: the view
    // dragged from, or the view beside the handle -- 2026-12-12 (434)
    QWidget *slot = slotOf(cell);
    QPointer<QSplitter> sp = qobject_cast<QSplitter*>(slot->parentWidget());
    int idx = -1;
    int heir = -1;
    QList<int> sizes;
    if (sp && sp->orientation() == axis && sp->count() > 2) {
        idx = sp->indexOf(slot);
        int pick = idx + (heirAfter ? 1 : -1);
        if (pick < 0 || pick >= sp->count())
            pick = idx + (heirAfter ? -1 : 1);
        if (pick >= 0 && pick < sp->count()) {
            heir = pick;
            sizes = sp->sizes();
        }
    }
    if (!closeCell(cell))
        return false;
    if (heir >= 0 && sp && sp->count() == sizes.size() - 1) {
        sizes[heir] += sizes[idx] + sp->handleWidth();
        sizes.removeAt(idx);
        sp->setSizes(sizes);
        syncCanvas();
    }
    return true;
}

std::vector<ViewAreaCell*> ViewArea::cellsIn(QWidget *slot) const
{
    std::vector<ViewAreaCell*> res;
    if (!slot)
        return res;
    if (ViewAreaCell *cell = cellOfSlot(slot)) {
        res.push_back(cell);
        return res;
    }
    for (auto cell : cells()) {
        if (slot->isAncestorOf(cell))
            res.push_back(cell);
    }
    return res;
}

bool ViewArea::closeSlot(QWidget *slot, Qt::Orientation axis, bool heirAfter)
{
    if (!slot)
        return false;
    if (ViewAreaCell *cell = cellOfSlot(slot))
        return closeCell(cell, axis, heirAfter);
    if (slot == _rootSplitter || !isAncestorOf(slot))
        return false;  // never the last row or column
    if (_maximizedCell)
        toggleMaximizeCell(_maximizedCell);
    // A whole row or column: each of its views asked in turn, the ones that
    // agree closing -- the user, 2026-12-12: "Close the rest, keep it" (439)
    QPointer<QSplitter> sp = qobject_cast<QSplitter*>(slot->parentWidget());
    int idx = -1;
    int heir = -1;
    QList<int> sizes;
    if (sp && sp->orientation() == axis && sp->count() > 1) {
        idx = sp->indexOf(slot);
        int pick = idx + (heirAfter ? 1 : -1);
        if (pick < 0 || pick >= sp->count())
            pick = idx + (heirAfter ? -1 : 1);
        if (pick >= 0 && pick < sp->count()) {
            heir = pick;
            sizes = sp->sizes();
        }
    }
    std::vector<QPointer<ViewAreaCell>> going;
    for (auto cell : cellsIn(slot))
        going.emplace_back(cell);
    bool all = true;
    QStringList stayed;
    for (auto &cell : going) {
        if (cell && !closeCell(cell)) {
            all = false;
            MDIView *view = cell ? cell->childView() : nullptr;
            QString title = view ? view->windowTitle() : QString();
            title.remove(QLatin1String("[*]"));
            stayed << title.trimmed();
        }
    }
    // The views that agreed are gone, the one that refused keeps the room
    // they left; said once, in the status bar (439)
    if (!stayed.isEmpty()) {
        if (auto mw = getMainWindow())
            mw->showMessage(tr("Not closed: %1 -- it was asked and stayed open")
                                .arg(stayed.join(QLatin1String(", "))), 5000);
    }
    if (all && heir >= 0 && sp && sp->count() == sizes.size() - 1) {
        sizes[heir] += sizes[idx] + sp->handleWidth();
        sizes.removeAt(idx);
        sp->setSizes(sizes);
        syncCanvas();
    }
    return all;
}

QWidget *ViewArea::neighbourSlotFor(ViewAreaCell *cell, Qt::Orientation axis, bool after) const
{
    if (!cell || cell->area() != this)
        return nullptr;
    QWidget *slot = slotOf(cell);
    auto sp = qobject_cast<QSplitter*>(slot->parentWidget());
    if (!sp || sp->orientation() != axis)
        return nullptr;
    const int idx = sp->indexOf(slot) + (after ? 1 : -1);
    if (idx < 0 || idx >= sp->count())
        return nullptr;
    return sp->widget(idx);
}

QWidget *ViewArea::crossSlotFor(ViewAreaCell *cell, Qt::Orientation axis) const
{
    if (!cell || cell->area() != this)
        return nullptr;
    QWidget *slot = slotOf(cell);
    auto sp = qobject_cast<QSplitter*>(slot->parentWidget());
    if (!sp || sp->orientation() == axis || sp == _rootSplitter)
        return nullptr;
    auto outer = qobject_cast<QSplitter*>(sp->parentWidget());
    if (!outer || outer->orientation() != axis)
        return nullptr;
    return sp;
}

ViewAreaCell *ViewArea::borderCellFor(ViewAreaCell *cell, Qt::Orientation axis, bool after,
                                      const QPoint &global) const
{
    if (!cell || cell->area() != this)
        return nullptr;
    // what stands across the border: the next of the first row (or
    // column) along the axis that has one on that side
    QWidget *w = slotOf(cell);
    QWidget *beside = nullptr;
    while (!beside && w && w != _rootSplitter) {
        auto sp = qobject_cast<QSplitter*>(w->parentWidget());
        if (!sp)
            return nullptr;
        if (sp->orientation() == axis) {
            const int idx = sp->indexOf(w) + (after ? 1 : -1);
            if (idx >= 0 && idx < sp->count())
                beside = sp->widget(idx);
        }
        w = sp;
    }
    if (!beside)
        return nullptr;
    const bool horiz = axis == Qt::Horizontal;
    const QRect own(cell->mapToGlobal(QPoint(0, 0)), cell->size());
    const QRect side(beside->mapToGlobal(QPoint(0, 0)), beside->size());
    // the pointer's place along the border, kept on this view's side of it
    const int along = horiz ? qBound(own.top(), global.y(), own.bottom())
                            : qBound(own.left(), global.x(), own.right());
    const int edge = horiz ? (after ? side.left() : side.right())
                           : (after ? side.top() : side.bottom());
    // of those at that place, the nearest the border (a panel beside a
    // view may stand between)
    ViewAreaCell *best = nullptr;
    int bestGap = 0;
    for (auto c : cellsIn(beside)) {
        if (!c->isVisible())
            continue;
        const QRect r(c->mapToGlobal(QPoint(0, 0)), c->size());
        const bool spans = horiz ? (r.top() <= along && along <= r.bottom())
                                 : (r.left() <= along && along <= r.right());
        if (!spans)
            continue;
        const int gap = qAbs((horiz ? (after ? r.left() : r.right())
                                        : (after ? r.top() : r.bottom())) - edge);
        if (!best || gap < bestGap) {
            best = c;
            bestGap = gap;
        }
    }
    return best;
}

ViewAreaPanelCell *ViewArea::panelCellOf(const ViewAreaCell *cell) const
{
    ViewAreaSplitter *pair = pairOf(cell);
    if (!pair)
        return nullptr;
    for (int i = 0; i < pair->count(); ++i) {
        if (auto panel = qobject_cast<ViewAreaPanelCell*>(pair->widget(i)))
            return panel;
    }
    return nullptr;
}

ViewAreaPanelCell *ViewArea::panelCell(ViewAreaCell *cell, Qt::Edge side, int extent)
{
    if (!cell || cell->area() != this)
        return nullptr;
    const Qt::Orientation o = (side == Qt::LeftEdge || side == Qt::RightEdge)
        ? Qt::Horizontal : Qt::Vertical;
    const bool first = (side == Qt::LeftEdge || side == Qt::TopEdge);

    // Re-parenting takes the keyboard from whatever in the cell had it
    QPointer<QWidget> focus = QApplication::focusWidget();
    if (focus && !cell->isAncestorOf(focus))
        focus = nullptr;
    Base::StateLocker changing(pairChanging);

    ViewAreaSplitter *pair = pairOf(cell);
    ViewAreaPanelCell *panel = panelCellOf(cell);
    QSplitter *outer = nullptr;
    // What there is to share when the pair has no geometry of its own yet
    int total = (o == Qt::Horizontal) ? cell->width() : cell->height();
    if (!pair) {
        outer = qobject_cast<QSplitter*>(cell->parentWidget());
        if (!outer)
            return nullptr;
        const int idx = outer->indexOf(cell);
        const QList<int> sizes = outer->sizes();
        pair = new ViewAreaSplitter(o);
        pair->panelPair = true;
        pair->setObjectName(QStringLiteral("viewAreaPanelPair"));
        pair->slotBefore = sizes;
        outer->replaceWidget(idx, pair);
        panel = new ViewAreaPanelCell(cell);
        if (first) {
            pair->addWidget(panel);
            pair->addWidget(cell);
        }
        else {
            pair->addWidget(cell);
            pair->addWidget(panel);
        }
        cell->show();  // replaceWidget hides the widget it takes out
        pair->show();
    }
    else {
        if (!panel)
            return nullptr;
        outer = qobject_cast<QSplitter*>(pair->parentWidget());
        // Somebody moved the borders since the pair stood: what they are
        // now is what the neighbours go back to
        if (outer && outer->sizes() != pair->slotAfter)
            pair->slotBefore = outer->sizes();
        const bool turned = pair->orientation() != o;
        if (extent <= 0 && !turned)
            extent = (o == Qt::Horizontal) ? panel->width() : panel->height();
        pair->setOrientation(o);
        const int want = first ? 0 : 1;
        if (pair->indexOf(panel) != want)
            pair->insertWidget(want, panel);
    }
    // The slot as it was, or as near to it as the two can be put: on
    // another side they may need less of it than they took
    if (outer) {
        outer->setSizes(pair->slotBefore);
        if (outer->isVisible()) {
            const int has = (o == Qt::Horizontal) ? pair->width() : pair->height();
            if (has > 0)
                total = has;
        }
    }
    if (extent <= 0)
        extent = total / 3;

    // The panel keeps its size when the pair is resized; the view takes
    // what is left
    pair->setStretchFactor(pair->indexOf(panel), 0);
    pair->setStretchFactor(pair->indexOf(cell), 1);
    if (total > 0) {
        // No more than leaves the view what it asks for at the least
        const QSize needs = cell->minimumSizeHint().expandedTo(cell->minimumSize());
        const int viewLeast = (o == Qt::Horizontal) ? needs.width() : needs.height();
        const int least = (o == Qt::Horizontal) ? ViewAreaPanelCell::MinExtent
                                                : ViewAreaPanelCell::MinExtent / 2;
        const int most = total - pair->handleWidth() - viewLeast;
        extent = qBound(least, extent, qMax(least, most));
        extent = qMin(extent, total);
        const int rest = qMax(0, total - pair->handleWidth() - extent);
        pair->setSizes(first ? QList<int>{extent, rest} : QList<int>{rest, extent});
    }
    if (outer)
        pair->slotAfter = outer->sizes();

    if (focus && focus != QApplication::focusWidget())
        focus->setFocus();
    syncCanvas();
    return panel;
}

void ViewArea::removePanelCell(ViewAreaCell *cell)
{
    ViewAreaSplitter *pair = pairOf(cell);
    if (!pair)
        return;
    auto outer = qobject_cast<QSplitter*>(pair->parentWidget());
    if (!outer)
        return;
    QPointer<QWidget> focus = QApplication::focusWidget();
    if (focus && !cell->isAncestorOf(focus))
        focus = nullptr;
    Base::StateLocker changing(pairChanging);
    const int idx = outer->indexOf(pair);
    // The neighbours have back what the pair took from them, unless the
    // borders were moved while it stood
    QList<int> sizes = outer->sizes();
    if (sizes == pair->slotAfter && pair->slotBefore.size() == sizes.size())
        sizes = pair->slotBefore;
    outer->replaceWidget(idx, cell);
    cell->show();
    // With the panel cell, and whatever is in it
    pair->setParent(nullptr);
    pair->deleteLater();
    outer->setSizes(sizes);
    if (focus && focus != QApplication::focusWidget())
        focus->setFocus();
    syncCanvas();
}

bool ViewArea::removeView(MDIView *view)
{
    ViewAreaCell *cell = cellOf(view);
    if (!cell)
        return false;
    // The container is going down and takes its cells and their views
    // with it (~ViewAreaCell).
    if (_closing)
        return true;
    if (_maximizedCell)
        toggleMaximizeCell(_maximizedCell);
    // Out of the cell first: releaseView drops the `destroyed`
    // connection that would collapse the cell later, and the collapse
    // is done here instead, so that the active view is a live one again
    // by the time the caller goes on -- as it is after an MDI tab was
    // removed. A view left active for one more turn of the event loop
    // is one whose view provider may already be freed.
    const bool wasActive = (getMainWindow()->activeWindow() == view);
    cell->releaseView();
    view->hide();
    view->deleteLater();
    if (cellCount() > 1) {
        childViewGone(cell);
    }
    else {
        // The last cell stays, empty, with its menu to fill it again.
        // Closing the container instead (what childViewGone does when a
        // last child is destroyed) closes the last view of its document
        // and with that the document -- for a page that was only hidden.
        cell->update();
        if (wasActive)
            getMainWindow()->setActiveWindow(this);
    }
    return true;
}

void ViewArea::collapseCell(ViewAreaCell *cell)
{
    // The panel cell beside it goes first: the cell is in the tree's own
    // splitter again, which is what the rest of this takes it out of
    removePanelCell(cell);
    auto splitter = qobject_cast<QSplitter*>(cell->parentWidget());
    if (!splitter)
        return;
    bool wasActive = (_activeCell == cell);
    cell->setParent(nullptr);
    cell->deleteLater();

    // Un-nest splitters left with a single child.
    QSplitter *s = splitter;
    while (s != _rootSplitter && s->count() == 1) {
        auto parent = qobject_cast<QSplitter*>(s->parentWidget());
        if (!parent)
            break;
        QWidget *lone = s->widget(0);
        int idx = parent->indexOf(s);
        QList<int> sizes = parent->sizes();
        // Not QSplitter::replaceWidget(): it takes the widget it replaces
        // out of the window FIRST, and here that is `s` with the lone cell
        // still inside it. A QOpenGLWidget that leaves its window drops
        // the texture the window composes it from, and one that is
        // already initialized gets it back only at its next resize -- so
        // the view that took the closed cell's room was drawn, correctly,
        // into a framebuffer nothing put on the screen: black until the
        // user resized it (docs/HandsOnQueue.md entry 60). Moved straight
        // into the parent the cell never leaves the window.
        parent->insertWidget(idx, lone);
        lone->show();
        s->hide();
        s->setParent(nullptr);
        s->deleteLater();
        parent->setSizes(sizes);
        s = parent;
    }

    if (wasActive) {
        auto all = cells();
        setActiveCell(all.empty() ? nullptr : all.front());
    }
    syncCanvas();
}

void ViewArea::childViewGone(ViewAreaCell *cell)
{
    if (_closing || !cell)
        return;
    cell->_child = nullptr;
    // Only collapse a cell that is still part of the splitter tree; a
    // cell already detached by closeCell/collapseCell needs nothing.
    if (!cell->parentWidget())
        return;
    if (cellCount() <= 1) {
        // Losing the last child closes the container.
        _closing = true;
        deleteSelf();
        return;
    }
    collapseCell(cell);
}

namespace {
/// Whether a cell is being made active because the keyboard focus moved
/// into it (onFocusChanged). The focus is the application's, one at a
/// time, so this is one flag for every container.
bool focusIsMoving = false;
} // namespace

void ViewArea::setActiveCell(ViewAreaCell *cell, bool activateWindow)
{
    if (_activeCell != cell) {
        auto old = _activeCell;
        _activeCell = cell;
        if (cell)
            cell->_mruStamp = ++_mruCounter;
        // The border lives on a child widget, so updating the cell
        // alone would repaint everything except the thing that changed.
        if (old)
            old->updateHighlight();
        if (cell)
            cell->updateHighlight();
        // The unified canvas feeds its backend from the ACTIVE cell, so
        // the Coin residue -- draggers above all -- lands where the
        // user is working (docs/SplitViews.md sec 13).
        if (_canvas)
            _canvas->sync();
        // The keyboard goes with it when it was in another cell. Left
        // there, the keys go to a view that is no longer the one worked
        // in, and a click back into that cell moves no focus -- which is
        // what makes a cell the active one (onFocusChanged): after "create
        // new view" the first view could not be clicked back into.
        // Not for a cell made active BY the focus: it has the keyboard
        // already, and this runs inside that change of focus.
        // The window is asked, and not the program, which has none while
        // another window is the active one: this window keeps in mind who had
        // the keyboard, gives it back as it becomes active again, and the
        // other cell was the active one by that (register 1210).
        QWidget *focus = focusIsMoving ? nullptr : window()->focusWidget();
        if (cell && cell->childView() && focus && isAncestorOf(focus)
                && !cell->isAncestorOf(focus))
            cell->childView()->setFocus();
    }
    if (activateWindow && cell && cell->childView())
        getMainWindow()->setActiveWindow(cell->childView());
}

int ViewArea::_focusHolds = 0;

ViewArea::FocusHold::FocusHold()
{
    if (_focusHolds++ == 0)
        _focus = QApplication::focusWidget();
}

ViewArea::FocusHold::~FocusHold()
{
    // Given back while still held: the cell it is in is the active one
    // still, and must not be made so again
    if (_focusHolds == 1 && _focus && _focus != QApplication::focusWidget()
            && _focus->isVisible() && _focus->isEnabled()
            && _focus->focusPolicy() != Qt::NoFocus)
        _focus->setFocus(Qt::OtherFocusReason);
    --_focusHolds;
}

void ViewArea::onFocusChanged(QWidget *old, QWidget *now)
{
    Q_UNUSED(old);
    if (_closing || pairChanging || _focusHolds > 0 || !now || !isAncestorOf(now))
        return;
    // A focus in a task panel host is its view's, wherever the host stands:
    // over its view in the view's cell, or in a panel cell of its own beside
    // it (docs/TaskPanelPerView.md sec 15.4), which holds no view
    if (auto host = TaskView::TaskPanelHost::hostAround(now)) {
        if (MDIView *view = host->view()) {
            now = view;
        }
    }
    for (QWidget *w = now; w && w != this; w = w->parentWidget()) {
        if (auto cell = qobject_cast<ViewAreaCell*>(w)) {
            if (cell->area() == this && cell->childView()) {
                const bool was = focusIsMoving;
                focusIsMoving = true;
                setActiveCell(cell);
                focusIsMoving = was;
            }
            break;
        }
    }
}

static std::string layoutNode(const QWidget *w, const ViewArea *area,
        const std::function<std::string(MDIView*)> &leafToken)
{
    if (auto cell = qobject_cast<const ViewAreaCell*>(const_cast<QWidget*>(w))) {
        if (cell->childView())
            return leafToken(cell->childView());
        return {};
    }
    auto sp = qobject_cast<const QSplitter*>(w);
    if (!sp)
        return {};
    std::vector<std::string> parts;
    std::vector<int> sizes;
    // While a cell is maximized the live sizes are degenerate (the
    // hidden siblings report nothing); the recorded pre-maximize
    // sizes are the layout worth keeping.
    QList<int> spSizes = area ? area->preMaximizeSizes(sp) : QList<int>();
    if (spSizes.isEmpty())
        spSizes = const_cast<QSplitter*>(sp)->sizes();
    int total = 0;
    for (int i = 0; i < sp->count(); ++i) {
        std::string sub = layoutNode(sp->widget(i), area, leafToken);
        if (sub.empty())
            continue;
        int px = (i < spSizes.size()) ? spSizes[i] : 1;
        parts.push_back(std::move(sub));
        sizes.push_back(px);
        total += px;
    }
    if (parts.empty())
        return {};
    if (parts.size() == 1)
        return parts.front();
    std::string res(sp->orientation() == Qt::Horizontal ? "H{" : "V{");
    for (size_t i = 0; i < sizes.size(); ++i) {
        // permille, floored at 50 so a save while a cell is collapsed
        // (e.g. maximized) does not restore it invisible
        int f = total > 0 ? (sizes[i] * 1000 + total / 2) / total : 0;
        res += std::to_string(std::max(f, 50));
        res += (i + 1 < sizes.size()) ? "," : "|";
    }
    for (size_t i = 0; i < parts.size(); ++i) {
        res += parts[i];
        if (i + 1 < parts.size())
            res += ",";
    }
    res += "}";
    return res;
}

std::string ViewArea::layoutString(
        const std::function<std::string(MDIView*)> &leafToken) const
{
    return layoutNode(_rootSplitter->count() == 1
            ? _rootSplitter->widget(0) : (QWidget*)_rootSplitter, this,
            leafToken);
}

namespace {

/// Recursive-descent parser for the layoutString format.
struct LayoutParser
{
    const std::string &s;
    size_t pos = 0;
    ViewArea *area;
    const std::function<Gui::MDIView*(const std::string&)> &resolve;

    // Build the node at pos into a widget (a cell or a splitter);
    // returns null when nothing under it resolved.
    QWidget *node(std::function<ViewAreaCell*()> makeCell)
    {
        if (pos >= s.size())
            return nullptr;
        if (s[pos] == 'H' || s[pos] == 'V') {
            Qt::Orientation o = (s[pos] == 'H') ? Qt::Horizontal : Qt::Vertical;
            ++pos;
            if (pos >= s.size() || s[pos] != '{')
                return nullptr;
            ++pos;
            std::vector<int> sizes;
            int cur = 0;
            while (pos < s.size() && s[pos] != '|') {
                if (s[pos] == ',') {
                    sizes.push_back(cur);
                    cur = 0;
                }
                else if (isdigit(static_cast<unsigned char>(s[pos])))
                    cur = cur * 10 + (s[pos] - '0');
                ++pos;
            }
            sizes.push_back(cur);
            if (pos < s.size())
                ++pos;  // '|'
            auto sp = new ViewAreaSplitter(o);
            std::vector<int> childSizes;
            size_t childIdx = 0;
            while (pos < s.size() && s[pos] != '}') {
                QWidget *sub = node(makeCell);
                if (sub) {
                    sp->addWidget(sub);
                    childSizes.push_back(childIdx < sizes.size()
                            ? sizes[childIdx] : 100);
                }
                ++childIdx;
                if (pos < s.size() && s[pos] == ',')
                    ++pos;
            }
            if (pos < s.size())
                ++pos;  // '}'
            if (sp->count() == 0) {
                delete sp;
                return nullptr;
            }
            if (sp->count() == 1) {
                QWidget *lone = sp->widget(0);
                lone->setParent(nullptr);
                delete sp;
                return lone;
            }
            QList<int> qsizes;
            for (int v : childSizes)
                qsizes.append(std::max(v, 1));
            sp->setSizes(qsizes);
            sp->initialSizes = qsizes;
            return sp;
        }
        // leaf token: up to , } or end
        size_t start = pos;
        while (pos < s.size() && s[pos] != ',' && s[pos] != '}')
            ++pos;
        std::string token = s.substr(start, pos - start);
        Gui::MDIView *view = token.empty() ? nullptr : resolve(token);
        if (!view)
            return nullptr;
        ViewArea::detachViewForHosting(view);
        ViewAreaCell *cell = makeCell();
        cell->hostView(view);
        return cell;
    }
};

} // anonymous namespace

bool ViewArea::applyLayout(const std::string &layout,
        const std::function<MDIView*(const std::string&)> &tokenToView)
{
    LayoutParser parser{layout, 0, this, tokenToView};
    QWidget *tree = parser.node([this]() { return new ViewAreaCell(this); });
    if (!tree)
        return false;
    // Replace the fresh container's single empty cell.
    while (_rootSplitter->count()) {
        QWidget *w = _rootSplitter->widget(0);
        w->setParent(nullptr);
        w->deleteLater();
    }
    if (auto sp = qobject_cast<ViewAreaSplitter*>(tree)) {
        // Adopt the parsed tree's root as the container root. The
        // sizes come from what the parser ASKED for -- a never-shown
        // splitter answers sizes() with its defaults, which flattened
        // every restored root to equal shares.
        QList<int> sizes = sp->initialSizes.isEmpty() ? sp->sizes()
                                                      : sp->initialSizes;
        _rootSplitter->setOrientation(sp->orientation());
        while (sp->count()) {
            QWidget *w = sp->widget(0);
            w->setParent(nullptr);
            _rootSplitter->addWidget(w);
            w->show();
        }
        delete sp;
        // Realized already (a live re-apply): scaled now. Fresh (the
        // restore path): the first real resize applies it.
        _rootSplitter->initialSizes = sizes;
        applySizesScaled(_rootSplitter, sizes);
    }
    else
        _rootSplitter->addWidget(tree);
    auto all = cells();
    setActiveCell(all.empty() ? nullptr : all.front(), false);
    return true;
}

void ViewArea::detachViewForHosting(MDIView *view)
{
    if (!view)
        return;
    if (auto area = areaOf(view)) {
        if (auto cell = area->cellOf(view))
            cell->releaseView();
        return;
    }
    stealFromMdiArea(view);
}

MDIView *ViewArea::activeSubView()
{
    if (_activeCell && _activeCell->childView())
        return _activeCell->childView()->activeSubView();
    for (auto cell : cells()) {
        if (cell->childView())
            return cell->childView()->activeSubView();
    }
    return this;
}

bool ViewArea::onMsg(const char* pMsg, const char** ppReturn)
{
    // Camera messages are per-cell; the document's camera persistence
    // talks to the child views directly (docs/SplitViews.md sec 5.2).
    if (strcmp(pMsg, "GetCamera") == 0 || strncmp(pMsg, "SetCamera", 9) == 0)
        return false;
    MDIView *view = activeSubView();
    if (view && view != this)
        return view->onMsg(pMsg, ppReturn);
    return MDIView::onMsg(pMsg, ppReturn);
}

bool ViewArea::onHasMsg(const char* pMsg) const
{
    if (strcmp(pMsg, "GetCamera") == 0 || strncmp(pMsg, "SetCamera", 9) == 0)
        return false;
    MDIView *view = const_cast<ViewArea*>(this)->activeSubView();
    if (view && view != this)
        return view->onHasMsg(pMsg);
    return MDIView::onHasMsg(pMsg);
}

bool ViewArea::canClose()
{
    if (_closing)
        return true;
    // Closing the container closes every cell. If the document has no
    // bound view outside this container this is the document's last
    // view closing, and the document must get asked -- the container
    // level mirror of MDIView::canClose.
    Gui::Document *doc = getGuiDocument();
    if (doc) {
        bool outside = false;
        for (auto view : doc->getMDIViews()) {
            if (view != this && areaOf(view) != this) {
                outside = true;
                break;
            }
        }
        if (!outside)
            return doc->canClose(true, true);
    }
    return true;
}

void ViewArea::closeEvent(QCloseEvent *e)
{
    MDIView::closeEvent(e);
    // Accepted means the container is going away (delete on close); the
    // deletion is deferred, and the children may be torn down first by
    // the document. No cell collapsing on a dying container.
    if (e->isAccepted()) {
        _closing = true;
        // The views in the cells go with it without being closed one by
        // one: each is said to be closing here, while it is whole
        // (MDIView::closeEvent said it of the active one).
        if (Application::Instance) {
            for (ViewAreaCell *cell : cells()) {
                if (MDIView *child = cell->childView())
                    Application::Instance->viewClosed(child);
            }
        }
    }
}

void ViewArea::deleteSelf()
{
    _closing = true;
    MDIView::deleteSelf();
    // MDIView::deleteSelf closes the QMdiSubWindow shell, but a close
    // only hides it: the TAB it holds in the MDI tab bar lives until
    // the DEFERRED delete runs, which a nested event loop postpones
    // indefinitely -- a dead container tab lingering after its last
    // view moved elsewhere. Detach the shell now, the way
    // MainWindow::removeWindow does.
    if (auto sub = qobject_cast<QMdiSubWindow*>(parentWidget())) {
        if (sub->parent()) {
            // A maximized shell shows itself again once out of the area,
            // as a top-level window covering the main one (see
            // MainWindow::removeWindow). The show happens inside setParent
            // (hiding first does not stop it), and for that moment the
            // shell was a real top-level window that took the focus from
            // whatever had it; it is going, so it never reaches the screen.
            sub->setAttribute(Qt::WA_DontShowOnScreen);
            sub->setParent(nullptr);
            sub->hide();
        }
    }
}

void ViewArea::viewAll()
{
    MDIView *view = activeSubView();
    if (view && view != this)
        view->viewAll();
}

void ViewArea::onUpdate()
{
    update();
}

bool ViewArea::containsViewProvider(const ViewProvider *vp) const
{
    for (auto cell : cells()) {
        if (cell->childView() && cell->childView()->containsViewProvider(vp))
            return true;
    }
    return false;
}

void ViewArea::print()
{
    MDIView *view = activeSubView();
    if (view && view != this)
        view->print();
}

void ViewArea::printPdf()
{
    MDIView *view = activeSubView();
    if (view && view != this)
        view->printPdf();
}

void ViewArea::exportPdf(const QString& filename)
{
    MDIView *view = activeSubView();
    if (view && view != this)
        view->exportPdf(filename);
    else
        MDIView::exportPdf(filename);
}

void ViewArea::printToPdf(const QString& filename, bool landscape)
{
    MDIView *view = activeSubView();
    if (view && view != this)
        view->printToPdf(filename, landscape);
    else
        MDIView::printToPdf(filename, landscape);
}

void ViewArea::printPreview()
{
    MDIView *view = activeSubView();
    if (view && view != this)
        view->printPreview();
}

void ViewArea::print(QPrinter *printer)
{
    MDIView *view = activeSubView();
    if (view && view != this)
        view->print(printer);
}

QStringList ViewArea::undoActions() const
{
    MDIView *view = const_cast<ViewArea*>(this)->activeSubView();
    if (view && view != this)
        return view->undoActions();
    return MDIView::undoActions();
}

QStringList ViewArea::redoActions() const
{
    MDIView *view = const_cast<ViewArea*>(this)->activeSubView();
    if (view && view != this)
        return view->redoActions();
    return MDIView::redoActions();
}

void ViewArea::setOverrideCursor(const QCursor &cursor)
{
    for (auto cell : cells()) {
        if (cell->childView())
            cell->childView()->setOverrideCursor(cursor);
    }
}

void ViewArea::restoreOverrideCursor()
{
    for (auto cell : cells()) {
        if (cell->childView())
            cell->childView()->restoreOverrideCursor();
    }
}

#include "moc_ViewArea.cpp"
