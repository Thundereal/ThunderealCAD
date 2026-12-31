// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#ifndef _PreComp_
#include <QApplication>
#include <QFocusEvent>
#include <QMdiArea>
#include <QMdiSubWindow>
#endif

#include "MDIView.h"
#include "MainWindow.h"
#include "StrayFocus.h"

using namespace Gui;

namespace
{
template<class T>
T* outer(const QWidget* widget)
{
    for (auto w = const_cast<QWidget*>(widget); w; w = w->parentWidget()) {
        if (auto found = qobject_cast<T*>(w)) {
            return found;
        }
    }
    return nullptr;
}
}  // namespace

StrayFocus::StrayFocus(QMdiArea* area)
    : QObject(area)
    , area(area)
{
    qApp->installEventFilter(this);
}

bool StrayFocus::isStray(QWidget* widget, const MDIView* active) const
{
    if (!area->isAncestorOf(widget)) {
        return false;
    }
    if (outer<QMdiSubWindow>(widget) != outer<QMdiSubWindow>(active)) {
        return true;
    }
    // Side by side in one tab: another view's, not a panel's that is beside them
    auto view = outer<MDIView>(widget);
    return view && view != active && !view->isAncestorOf(active);
}

bool StrayFocus::eventFilter(QObject* watched, QEvent* event)
{
    if (event->type() == QEvent::FocusAboutToChange && watched->isWidgetType() && area) {
        auto old = static_cast<QWidget*>(watched);
        lost = !area->isAncestorOf(old) && (!old->isVisible() || !old->isEnabled());
    }
    else if (event->type() == QEvent::FocusIn && watched->isWidgetType() && area) {
        const auto reason = static_cast<QFocusEvent*>(event)->reason();
        const bool given = lost
            && (reason == Qt::TabFocusReason || reason == Qt::BacktabFocusReason);
        lost = false;
        if (!given) {
            return false;
        }
        auto widget = static_cast<QWidget*>(watched);
        auto active = getMainWindow() ? getMainWindow()->activeWindow() : nullptr;
        // One that is closed is still the active view for a moment
        if (active && active->isVisible() && isStray(widget, active)) {
            if (area->isAncestorOf(active)) {
                active->setFocus(Qt::OtherFocusReason);
            }
            else {
                // In a window of its own, which is not brought forward for this
                getMainWindow()->setFocus(Qt::OtherFocusReason);
            }
            return true;
        }
    }
    return false;
}
