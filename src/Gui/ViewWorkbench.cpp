// SPDX-License-Identifier: LGPL-2.1-or-later
/***************************************************************************
 *   Copyright (c) 2026 Zheng, Lei (realthunder) <realthunder.dev@gmail.com>*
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

#include <QApplication>
#include <QDeadlineTimer>
#include <QEvent>
#include <QFocusEvent>
#include <QMdiSubWindow>
#include <QPointer>
#include <QTimer>

#include <App/Application.h>
#include <App/Document.h>

#include "Application.h"
#include "Control.h"
#include "Document.h"
#include "MainWindow.h"
#include "MDIView.h"
#include "ToolContext.h"
#include "Tree.h"
#include "ViewArea.h"
#include "ViewParams.h"
#include "ViewWorkbench.h"
#include "Workbench.h"
#include "WorkbenchManager.h"
#include "PreferencePages/DlgSettingsWorkbenchesImp.h"

using namespace Gui;

namespace
{

/// Where a tab, or a view of its own workbench, keeps the one left in it
/// ("Remember active workbench by tab", MainWindow::activateWorkbench())
constexpr const char* KeptKey = "ownWB";

/// A view the workbench has gone by before
constexpr const char* KnownKey = "ViewWorkbenchKnown";

QString activeName()
{
    auto wb = WorkbenchManager::instance()->active();
    return wb ? QString::fromStdString(wb->name()) : QString();
}

bool isThere(const QString& name)
{
    return !name.isEmpty()
        && Dialog::DlgSettingsWorkbenchesImp::getEnabledWorkbenches().contains(name)
        && Application::Instance->workbenches().contains(name);
}

class Follower: public QObject
{
public:
    explicit Follower(QObject* parent)
        : QObject(parent)
    {
        timer.setSingleShot(true);
        connect(&timer, &QTimer::timeout, this, [this]() { follow(); });
        activated = Application::Instance->signalActivateView.connect([this](const MDIView* view) {
            // Given back by Qt with a window that came forward: only once the user works
            // in it (eventFilter()). Not a view that is new: on macOS a window of its own
            // is brought forward by the system as it opens, and its first focus looks the
            // same. Nor where the one before has gone, as a window closed on Linux has
            // by then: there is nothing to come back to
            waitsForInput = givenBack && view && view->property(KnownKey).toBool() && onShow(last);
            if (!waitsForInput) {
                look(0);
            }
        });
        qApp->installEventFilter(this);
    }

    void look(int delay)
    {
        // Not before the second press may have come, whoever asks meanwhile or did before
        const int wait = static_cast<int>(secondPress.remainingTime());
        delay = std::max(delay, wait);
        if (!timer.isActive() || timer.remainingTime() > delay || timer.remainingTime() < wait) {
            timer.start(delay);
        }
    }

    int holds {0};

protected:
    bool eventFilter(QObject* watched, QEvent* event) override
    {
        switch (event->type()) {
            case QEvent::Hide:
                // It goes only once another has been activated for it, on macOS: looked at
                // again
                if (!event->spontaneous() && watched == last.data()) {
                    // while it can still be asked: one that is closed is gone by the time
                    // of follow()
                    forgetIfOff();
                    if (waitsForInput) {
                        look(0);
                    }
                }
                break;
            case QEvent::FocusIn:
                // The view takes it from there in the same turn (ViewArea::onFocusChanged())
                if (static_cast<QFocusEvent*>(event)->reason() == Qt::ActiveWindowFocusReason) {
                    givenBack = true;
                    QTimer::singleShot(0, this, [this]() { givenBack = false; });
                }
                break;
            case QEvent::MouseButtonPress:
            case QEvent::KeyPress:
                // The first press in the tree brings the object's view forward, and a second
                // one begins an edit: with the workbench of that at once
                if (event->type() == QEvent::KeyPress) {
                    secondPress.setRemainingTime(0);
                }
                else if (watched->isWidgetType()) {
                    secondPress.setRemainingTime(inTree(static_cast<QWidget*>(watched))
                                                     ? QApplication::doubleClickInterval()
                                                     : 0);
                }
                givenBack = false;    // what is activated by this is the user's choice
                if (waitsForInput) {
                    auto widget = qobject_cast<QWidget*>(watched);
                    auto view = getMainWindow() ? getMainWindow()->activeWindow() : nullptr;
                    if (widget && view && (widget == view || view->isAncestorOf(widget))) {
                        waitsForInput = false;
                        look(0);
                    }
                }
                break;
            default:
                break;
        }
        return false;
    }

private:
    /// Whether the user sees it: one drawn on the canvas its tab shares is hidden itself
    static bool onShow(const MDIView* view)
    {
        auto cell = view ? qobject_cast<const ViewAreaCell*>(view->parentWidget()) : nullptr;
        return view && (view->isVisible() || (cell && cell->isVisible()));
    }

    static bool inTree(const QWidget* widget)
    {
        for (; widget && !widget->isWindow(); widget = widget->parentWidget()) {
            if (qobject_cast<const TreeWidget*>(widget)) {
                return true;
            }
        }
        return false;
    }

    /// Switched off while the user was with such a view: the workbench stays theirs
    void forgetIfOff()
    {
        if (wasInside && last && !isThere(last->ownWorkbench())) {
            wasInside = false;
        }
    }

    /// Something is under way that a change of the workbench would disturb
    bool isBusy() const
    {
        return holds > 0 || Application::Instance->editDocument() || Control().hasOpenDialog()
            || QApplication::activeModalWidget() || QApplication::activePopupWidget()
            || QApplication::mouseButtons() != Qt::NoButton || App::Document::isAnyRecomputing()
            || App::GetApplication().isRestoring();
    }

    void follow()
    {
        auto window = getMainWindow();
        if (!window || !window->isVisible()) {
            return;    // looked at again as it is shown
        }
        MDIView* view = window->activeWindow();
        if (waitsForInput && last != view && onShow(last)) {
            return;
        }
        const QString own = view ? view->ownWorkbench() : QString();
        const bool inside = isThere(own);
        forgetIfOff();
        if (view == last && inside == wasInside) {
            // Where the user is still, with what they chose there. What is on show beside
            // it may be another
            ToolContext::refreshLater();
            return;
        }
        if (isBusy()) {
            look(150);
            return;
        }
        const QString now = activeName();
        const QString target = settle(view, inside, now);
        if (target != now) {
            change(target, inside);
        }
        if (ViewParams::getSaveWBbyTab() && view) {
            QObject* place = inside ? static_cast<QObject*>(view) : tabOf(view);
            if (place) {
                place->setProperty(KeptKey, activeName());
            }
        }
        ToolContext::refreshLater();
    }

    /// The workbench is \a view's from here on; which one that is, \a now if none else
    QString settle(MDIView* view, bool inside, const QString& now)
    {
        const bool byTab = ViewParams::getSaveWBbyTab();
        QMdiSubWindow* tab = tabOf(view);
        QString target;
        if (inside) {
            if (!wasInside) {
                outside = now;
            }
            const QString kept = byTab ? view->property(KeptKey).toString() : QString();
            if (!kept.isEmpty()) {
                target = kept;
            }
            else if (!wasInside || byTab) {
                target = view->ownWorkbench();
            }
        }
        else {
            const QString kept = byTab && tab ? tab->property(KeptKey).toString() : QString();
            if (!kept.isEmpty()) {
                target = kept;
            }
            else if (wasInside) {
                target = outside;
            }
        }
        last = view;
        waitsForInput = false;
        if (view) {
            view->setProperty(KnownKey, true);
        }
        wasInside = inside;
        return isThere(target) ? target : now;
    }

public:
    QString afterEdit(const QString& before)
    {
        auto window = getMainWindow();
        MDIView* view = window ? window->activeWindow() : nullptr;
        const bool inside = view && isThere(view->ownWorkbench());
        forgetIfOff();
        if (!view || holds > 0 || (view == last && inside == wasInside)
            || (waitsForInput && onShow(last))) {
            return before;
        }
        return settle(view, inside, before);
    }

private:
    /// \a passing: with a view of its own; the program starts next with the user's
    void change(const QString& name, bool passing)
    {
        auto general = App::GetApplication().GetParameterGroupByPath(
            "User parameter:BaseApp/Preferences/General");
        const std::string used = general->GetASCII("LastModule", "");
        Application::Instance->activateWorkbench(name.toUtf8().constData());
        if (passing && !used.empty()) {
            general->SetASCII("LastModule", used.c_str());
        }
    }

    static QMdiSubWindow* tabOf(QWidget* view)
    {
        for (QWidget* w = view; w; w = w->parentWidget()) {
            if (auto sub = qobject_cast<QMdiSubWindow*>(w)) {
                return sub;
            }
        }
        return nullptr;
    }

    QTimer timer;
    fastsignals::scoped_connection activated;
    QPointer<MDIView> last;
    bool wasInside {false};
    /// The workbench from before the views that have one of their own
    QString outside;
    /// The last focus was Qt's to give back, and so was the view's activation
    bool givenBack {false};
    bool waitsForInput {false};
    /// Until when a second press may follow one in a tree of the model
    QDeadlineTimer secondPress;
};

QPointer<Follower>& follower()
{
    static QPointer<Follower> it;
    return it;
}

int& heldBefore()
{
    static int count = 0;
    return count;
}

}  // namespace

void ViewWorkbench::start()
{
    if (!follower() && getMainWindow()) {
        follower() = new Follower(getMainWindow());  // NOLINT: the window's child
        follower()->holds = heldBefore();
    }
}

void ViewWorkbench::later()
{
    if (follower()) {
        follower()->look(0);
    }
}

QString ViewWorkbench::afterEdit(const QString& before)
{
    return follower() ? follower()->afterEdit(before) : before;
}

ViewWorkbench::Hold::Hold()
{
    ++heldBefore();
    if (follower()) {
        follower()->holds = heldBefore();
    }
}

ViewWorkbench::Hold::~Hold()
{
    --heldBefore();
    if (follower()) {
        follower()->holds = heldBefore();
        follower()->look(0);
    }
}

std::vector<MDIView*> ViewWorkbench::shownBeside(MDIView* view)
{
    std::vector<MDIView*> shown;
    ViewArea* area = view ? ViewArea::areaOf(view) : nullptr;
    if (!area) {
        return shown;
    }
    for (auto cell : area->cells()) {
        // The cell, not the view: one drawn on the shared canvas is hidden itself
        MDIView* other = cell->childView();
        if (other && other != view && cell->isVisibleTo(area)) {
            shown.push_back(other);
        }
    }
    return shown;
}
