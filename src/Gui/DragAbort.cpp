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

#include "PreCompiled.h"

#ifndef _PreComp_
#include <QApplication>
#include <QKeyEvent>
#include <QMouseEvent>
#include <QTimer>
#endif

#include "DragAbort.h"

using namespace Gui;

DragAbort::DragAbort() = default;

DragAbort& DragAbort::instance()
{
    // made on the first drag, after the QApplication; never destroyed
    // before it, being its child
    static QPointer<DragAbort> self;
    if (!self) {
        self = new DragAbort();
        self->setParent(qApp);
    }
    return *self;
}

DragAbort::Token DragAbort::begin(Drag drag)
{
    if (!qApp || !drag.abort) {
        return 0;
    }
    DragAbort& self = instance();
    if (self.m_state == State::Dragging) {
        // two drags at once is one too many: the older is put back
        self.abortNow();
    }
    self.m_drag = std::move(drag);
    self.m_token = ++self.m_next;
    self.m_state = State::Dragging;
    self.m_buttons = self.m_drag.button;
    if (QObject* owner = self.m_drag.owner.data()) {
        // its owner gone without end(): the registration goes with it, at
        // once, abort() not called -- it may be the owner's
        const Token token = self.m_token;
        QObject::connect(owner, &QObject::destroyed, &self, [token] {
            DragAbort& self = instance();
            if (self.m_state == State::Dragging && self.m_token == token) {
                self.m_drag = Drag();
                self.m_state = State::Idle;
                self.uninstall();
            }
        });
    }
    self.install();
    return self.m_token;
}

void DragAbort::end(Token token)
{
    if (!qApp || token == 0) {
        return;
    }
    DragAbort& self = instance();
    if (self.m_state != State::Dragging || token != self.m_token) {
        // ended already, or aborted -- whose gesture is still taken
        return;
    }
    self.m_drag = Drag();
    self.m_state = State::Idle;
    self.uninstall();
}

bool DragAbort::dragging()
{
    return qApp && instance().m_state == State::Dragging;
}

bool DragAbort::watching()
{
    return qApp && instance().m_installed;
}

int DragAbort::aborted()
{
    return qApp ? instance().m_aborted : 0;
}

void DragAbort::install()
{
    if (!m_installed) {
        qApp->installEventFilter(this);
        m_installed = true;
    }
}

void DragAbort::uninstall()
{
    if (m_installed) {
        qApp->removeEventFilter(this);
        m_installed = false;
    }
}

//! the drag put back; from here until every button is up its gesture is
//! taken (takeRest)
void DragAbort::abortNow()
{
    Drag drag = std::move(m_drag);
    m_drag = Drag();
    // before abort(): an end() it calls finds the drag over
    m_state = State::Taking;
    ++m_aborted;
    if (drag.abort) {
        drag.abort();
    }
    if (m_buttons == Qt::NoButton && m_state == State::Taking) {
        // no button held (its release was not seen): nothing more of the
        // gesture is coming
        close();
    }
}

//! every button up: what may still follow the last release -- a context
//! menu, on Windows -- is taken until the event loop turns, then the filter
//! goes
void DragAbort::close()
{
    m_state = State::Closing;
    QTimer::singleShot(0, this, [this] {
        if (m_state == State::Closing) {
            m_state = State::Idle;
            uninstall();
        }
    });
}

//! After an abort: the rest of the gesture does nothing. Every mouse, wheel
//! and context menu event and every Esc is taken, for any receiver, until
//! a release leaves no button held; the context menu that may follow that
//! release (Windows shows it on the release) is taken until the event loop
//! turns.
bool DragAbort::takeRest(QEvent* event)
{
    switch (event->type()) {
        case QEvent::MouseButtonRelease: {
            m_buttons = static_cast<QMouseEvent*>(event)->buttons();
            if (m_buttons == Qt::NoButton && m_state == State::Taking) {
                close();
            }
            return true;
        }
        case QEvent::MouseButtonPress:
        case QEvent::MouseButtonDblClick:
        case QEvent::MouseMove:
        case QEvent::Wheel:
            return m_state == State::Taking;
        case QEvent::ContextMenu:
            return true;
        case QEvent::ShortcutOverride:
        case QEvent::KeyPress:
        case QEvent::KeyRelease:
            if (static_cast<QKeyEvent*>(event)->key() == Qt::Key_Escape) {
                event->accept();
                return true;
            }
            return false;
        default:
            return false;
    }
}

bool DragAbort::eventFilter(QObject* watched, QEvent* event)
{
    // An owner that goes ends its registration through its destroyed()
    // signal (begin()); a drag registered without one has nothing to check

    switch (event->type()) {
        case QEvent::MouseButtonPress:
        case QEvent::MouseButtonDblClick:
        case QEvent::MouseMove:
        case QEvent::MouseButtonRelease:
        case QEvent::Wheel:
            // A mouse event comes to the window first (QWidgetWindow), which
            // keeps Qt's own record of the gesture -- the widget that took
            // the press, the implicit grab -- and then hands it to the
            // widget. Taken at the window, that record outlives the gesture:
            // the next right click's context menu goes to the widget of the
            // aborted drag and opens nothing. Only the widget's delivery is
            // judged and taken (docs/DragAbort.md sec 3).
            if (!watched->isWidgetType()) {
                return false;
            }
            break;
        default:
            break;
    }

    if (event->type() == QEvent::ShortcutOverride && m_installed
        && static_cast<QKeyEvent*>(event)->key() == Qt::Key_Escape) {
        // First for the key press that follows, ahead of any application
        // filter installed since begin() -- the last installed is asked
        // first, and installing again moves a filter to the front: an Esc
        // during a drag is the drag's, whoever else would take Esc
        // (docs/DragAbort.md sec 4)
        qApp->installEventFilter(this);
    }

    if (event->type() == QEvent::ApplicationStateChange) {
        if (QGuiApplication::applicationState() != Qt::ApplicationActive) {
            // the drag's release will not be seen: put back, and nothing
            // more to take
            if (m_state == State::Dragging) {
                abortNow();
            }
            m_state = State::Idle;
            uninstall();
        }
        return false;
    }

    if (m_state == State::Taking || m_state == State::Closing) {
        return takeRest(event);
    }
    if (m_state != State::Dragging) {
        return false;
    }

    // the buttons held, as the events say: a synthetic event (a test) does
    // not reach QGuiApplication::mouseButtons()
    switch (event->type()) {
        case QEvent::MouseButtonPress:
        case QEvent::MouseButtonDblClick:
        case QEvent::MouseMove:
        case QEvent::MouseButtonRelease:
            m_buttons = static_cast<QMouseEvent*>(event)->buttons();
            break;
        default:
            break;
    }

    switch (event->type()) {
        case QEvent::ShortcutOverride:
            // taken: no Esc shortcut fires, the key press comes instead
            if (static_cast<QKeyEvent*>(event)->key() == Qt::Key_Escape) {
                event->accept();
                return true;
            }
            return false;
        case QEvent::KeyPress:
            if (static_cast<QKeyEvent*>(event)->key() == Qt::Key_Escape) {
                abortNow();
                return true;
            }
            return false;
        case QEvent::KeyRelease:
            return static_cast<QKeyEvent*>(event)->key() == Qt::Key_Escape;
        case QEvent::MouseButtonPress:
        case QEvent::MouseButtonDblClick: {
            auto* mouse = static_cast<QMouseEvent*>(event);
            if (m_drag.otherButtonsAbort && mouse->button() != m_drag.button) {
                abortNow();
                return true;
            }
            return false;
        }
        default:
            return false;
    }
}

#include "moc_DragAbort.cpp"
