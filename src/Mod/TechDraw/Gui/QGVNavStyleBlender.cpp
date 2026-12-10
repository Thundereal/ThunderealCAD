/***************************************************************************
 *   Copyright (c) 2022 Wanderer Fan <wandererfan@gmail.com>               *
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
# include <QGuiApplication>
# include <QMouseEvent>
#endif

#include "QGVNavStyleBlender.h"
#include "QGVPage.h"


using namespace TechDrawGui;

namespace TechDrawGui {

QGVNavStyleBlender::QGVNavStyleBlender(QGVPage* qgvp) :
    QGVNavStyle(qgvp)
{
}

QGVNavStyleBlender::~QGVNavStyleBlender()
{
}

void QGVNavStyleBlender::handleKeyReleaseEvent(QKeyEvent *event)
{
    if ((event->key() == Qt::Key_Shift) && panningActive) {
        stopPan();
        event->accept();
    }
}

void QGVNavStyleBlender::handleMousePressEvent(QMouseEvent *event)
{
//    Base::Console().Message("QGVNSBlender::handleMousePressEvent() - button: %d buttons: %d\n", event->button(), event->buttons());
    // a new gesture: no two buttons in it yet, and no menu waiting
    if (event->buttons() == event->button()) {
        twoButtons = false;
        menuPending = false;
    }
    // LMB + RMB down is the pan's chord, moved or not (entry 237, the
    // reporter: "Two button press should not open menu")
    if ((event->buttons() & Qt::LeftButton) && (event->buttons() & Qt::RightButton)) {
        twoButtons = true;
    }
}

void QGVNavStyleBlender::handleMouseMoveEvent(QMouseEvent *event)
{
//    Base::Console().Message("QGVNSBlender::handleMouseMoveEvent() - buttons: %d modifiers: %X\n",
//                            QGuiApplication::mouseButtons() & Qt::MiddleButton,
//                            QGuiApplication::keyboardModifiers().testFlag(Qt::ShiftModifier));

    if (getViewer()->isBalloonPlacing()) {
        balloonCursorMovement(event);
        return;
    }

    if ((QGuiApplication::mouseButtons() & Qt::LeftButton) &&
        (QGuiApplication::mouseButtons() & Qt::RightButton)) {
        //pan mode 1 - LMB + RMB
        if (panningActive) {
            pan(event->pos());
        } else {
            startPan(event->pos());
        }
        twoButtons = true;
        event->accept();
    } else if ((QGuiApplication::mouseButtons() & Qt::MiddleButton) &&
               (QGuiApplication::keyboardModifiers().testFlag(Qt::ShiftModifier)) ) {
        //pan mode 2 - Shift + MMB
        if (panningActive) {
            pan(event->pos());
        } else {
            startPan(event->pos());
        }
        event->accept();
    }
}

void QGVNavStyleBlender::handleMouseReleaseEvent(QMouseEvent *event)
{
//    Base::Console().Message("QGVNSBlender::handleMouseReleaseEvent() - button: %d buttons: %d\n", event->button(), event->buttons());
    if (getViewer()->isBalloonPlacing()) {
        placeBalloon(event->pos());
    }

    if (panningActive) {
        //pan mode 1 - LMB + RMB + mouse move
        //stop panning if either button released
        if ( (event->button() == Qt::LeftButton) ||
             (event->button() == Qt::RightButton)) {
            stopPan();
            event->accept();
        }
        //pan mode 2 - Shift + MMB
        //stop panning if MMB released
        if (event->button() == Qt::MiddleButton) {
            stopPan();
            event->accept();
        }
    }

    // The menu asked for at the right button's press opens now, at its
    // release, unless the gesture became the two-button chord: the release is
    // the one moment every platform knows which it was.
    if (event->button() == Qt::RightButton && menuPending) {
        menuPending = false;
        if (!twoButtons && !(event->buttons() & Qt::LeftButton)) {
            event->accept();
            pseudoContextEvent();
        }
    }
}

bool QGVNavStyleBlender::allowContextMenu(QContextMenuEvent *event)
{
//    Base::Console().Message("QGVNSBlender::allowContextMenu()\n");
    if (event->reason() == QContextMenuEvent::Mouse) {
        //must check for a button combination involving context menu button
        if (QGuiApplication::mouseButtons() & Qt::LeftButton) {
            //LeftButton is down, so this is LMB + RMB - don't allow context menu
            menuPending = false;
            return false;
        }
        // Asked for at the right button's PRESS, as xcb asks (styleHints()
        // ->contextMenuTrigger() is Press there; Windows asks at the release):
        // whether this is a click or the start of the LMB + RMB pan is not
        // known yet. Opening here put the menu up at the first button of a
        // right-first chord, and the pan never started (register 323, the
        // user: "the last one I did flash the menu instead of trigger the
        // pan"). The page keeps the event (QGVPage::contextMenuEvent); the
        // release decides (handleMouseReleaseEvent).
        if (QGuiApplication::mouseButtons() & Qt::RightButton) {
            menuPending = true;
            return false;
        }
        // LMB + RMB whose LMB went up first: the menu comes with the RMB's
        // release (Windows), the LMB up by then, and it opened at the end of
        // a pan (docs/HandsOnQueue.md entry 237, the reporter: "pan techdraw
        // page with left and right button button down drag works. but will
        // releasing the button the page context menu pops up"), and after a
        // two-button press without a move too ("Two button press should not
        // open menu"). As the 3D view's Blender style: no menu after either.
        if (twoButtons) {
            twoButtons = false;
            return false;
        }
    }
    return true;
}

}  // namespace TechDrawGui
