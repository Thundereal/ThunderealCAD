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

#include "PreCompiled.h"

#include <cstring>

#include <QApplication>
#include <QIcon>

#include <App/Application.h>
#include <App/WorkerPool.h>
#include <Base/Parameter.h>

#include "WorkerIndicator.h"
#include <App/WorkerParams.h>

using namespace Gui;

/// Follows the switch whoever sets it: the preference page, Python, the
/// parameter editor, another button. Through the class's signal, which comes
/// after its value is current (docs/ParamThreads.md sec 5)
class WorkerIndicator::ParamObserver
{
public:
    explicit ParamObserver(WorkerIndicator* owner)
        : connection(App::WorkerParams::signalParamChanged().connect([owner](const char* name) {
            if (name && std::strcmp(name, "Enabled") == 0) {
                owner->updateState();
            }
        }))
    {}

private:
    fastsignals::scoped_connection connection;
};

WorkerIndicator::WorkerIndicator(QWidget* parent)
    : QToolButton(parent)
{
    setAutoRaise(true);
    setCheckable(true);
    // Its own click flips the parameter, and the observer shows that:
    // never the button's check state ahead of the setting
    connect(this, &QToolButton::clicked, this, &WorkerIndicator::toggle);
    observer = std::make_unique<ParamObserver>(this);
    updateState();
}

WorkerIndicator::~WorkerIndicator() = default;

namespace
{
QString& lastMadeHere()
{
    static QString text;
    return text;
}
}  // namespace

void WorkerIndicator::noteMadeHere(const QString& text)
{
    if (lastMadeHere() == text) {
        return;
    }
    lastMadeHere() = text;
    for (auto w : QApplication::allWidgets()) {
        if (auto b = qobject_cast<WorkerIndicator*>(w)) {
            b->updateState();
        }
    }
}

void WorkerIndicator::updateState()
{
    const bool on = App::WorkerParams::getEnabled();
    setChecked(on);
    setIcon(QIcon(on ? QStringLiteral(":/icons/workers-on.svg")
                     : QStringLiteral(":/icons/workers-off.svg")));

    QString state;
    QString action;
    if (on) {
        state = tr("<b>Work is handed to worker processes.</b><br/>"
                   "Recomputes, long edits, export, Check Geometry and meshes "
                   "may run in a separate process, each by its own switch: "
                   "the window stays usable, and a crash there does not take "
                   "FreeCAD down.");
        action = tr("Click to switch workers off: everything then runs in this "
                    "process, and the workers standing by, with their copies of "
                    "the document, are let go. A recompute already with a "
                    "worker finishes and is put in.");
    }
    else {
        state = tr("<b>Workers are off.</b><br/>"
                   "Everything runs in this process: no worker is started, and "
                   "no copy of the document is kept for one.");
        action = tr("Click to hand work to worker processes again. Each kind of "
                    "work keeps its own switch as it was.");
    }
    std::string why;
    if (on && !App::WorkerPool::supported(&why)) {
        state += QStringLiteral("<br/>")
            + tr("None can be had now: %1").arg(QString::fromStdString(why).toHtmlEscaped());
    }
    const QString where = tr("The same switch is \"Use worker processes\" on "
                             "Preferences > General > Document.");
    QString tip = QStringLiteral("%1<br/><br/>%2<br/><br/>%3").arg(state, action, where);
    if (!lastMadeHere().isEmpty()) {
        tip += QStringLiteral("<br/><br/>")
            + tr("Last made in this process: %1").arg(lastMadeHere().toHtmlEscaped());
    }
    setToolTip(tip);
}

void WorkerIndicator::toggle()
{
    App::WorkerParams::setEnabled(!App::WorkerParams::getEnabled());
    // the observer has shown it; a value the same as before sends nothing
    updateState();
}

