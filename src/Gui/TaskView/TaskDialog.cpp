/***************************************************************************
 *   Copyright (c) 2009 Jürgen Riegel <juergen.riegel@web.de>              *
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
# include <QEvent>
# include <QMessageBox>
#endif

#include <algorithm>

#include <App/DocumentObject.h>
#include <App/DocumentObserver.h>
#include <Gui/MainWindow.h>
#include <Gui/Selection/Selection.h>

#include "Control.h"
#include "TaskDialog.h"
#include "TaskView.h"

using namespace Gui::TaskView;


//**************************************************************************
//**************************************************************************
// TaskDialog
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

TaskDialog::TaskDialog()
    : QObject(nullptr), pos(North)
    , escapeButton(true)
    , autoCloseTransaction(false)
{

}

TaskDialog::~TaskDialog()
{
    for (auto it : Content) {
        delete it;
        it = nullptr;
    }
}

bool TaskDialog::event(QEvent *ev)
{
    if (ev->type() == QEvent::DeferredDelete && lastGate) {
        // Gone when this returns
        OlderSelectionGatesOnly scope(*lastGate);
        return QObject::event(ev);
    }
    return QObject::event(ev);
}

void TaskDialogAttorney::endGates(TaskDialog* dlg)
{
    dlg->lastGate = SelectionSingleton::lastSelectionGate();
}

Gui::MDIView* TaskDialog::getAssociatedView() const
{
    return taskOwner.mdiView();
}

//==== Slots ===============================================================

void TaskDialog::addTaskBox(QWidget* widget)
{
    Gui::TaskView::TaskBox* taskbox = new Gui::TaskView::TaskBox(
        QPixmap(), widget->windowTitle(), true, nullptr);
    taskbox->groupLayout()->addWidget(widget);
    Content.push_back(taskbox);
}

void TaskDialog::addTaskBox(const QPixmap& icon, QWidget* widget)
{
    Gui::TaskView::TaskBox* taskbox = new Gui::TaskView::TaskBox(
        icon, widget->windowTitle(), true, nullptr);
    taskbox->groupLayout()->addWidget(widget);
    Content.push_back(taskbox);
}

const std::vector<QWidget*> &TaskDialog::getDialogContent() const
{
    return Content;
}

bool TaskDialog::canClose() const
{
    QMessageBox msgBox(Gui::getMainWindow());
    msgBox.setText(tr("A dialog is already open in the task panel"));
    msgBox.setInformativeText(QObject::tr("Do you want to close this dialog?"));
    msgBox.setStandardButtons(QMessageBox::Yes | QMessageBox::No);
    msgBox.setDefaultButton(QMessageBox::Yes);
    int ret = msgBox.exec();
    if (ret == QMessageBox::Yes)
        return true;
    else
        return false;
}

bool TaskDialog::tryClose()
{
    if (!canClose())
        return false;
    // Note, this tryClose() function is meant to replace lots of duplicate
    // code doing mostly the same thing, with one exception. Many code closes
    // the dialog by calling TaskDialog::reject(). This will very likely
    // trigger active transaction abortion, which may cause some object bening
    // deleted. And if unlucky, this could be the very object we are trying to
    // edit.
    //
    // What's worse, abort is not like undo. It can't be redo. The object or
    // some already performed operation is truly lost. If the user really
    // meant for rejecting, he can always manually undo.
    Gui::Control().closeDialog();
    return true;
}

void TaskDialog::closeWith(const App::DocumentObject* obj)
{
    if (obj && !standsOn(*obj)) {
        objects.emplace_back(obj);
    }
}

void TaskDialog::closeWith(std::function<std::vector<App::DocumentObjectT>()> held)
{
    heldObjects = std::move(held);
}

std::vector<App::DocumentObjectT> TaskDialog::objectsStoodOn() const
{
    auto all = objects;
    if (heldObjects) {
        auto held = heldObjects();
        all.insert(all.end(), held.begin(), held.end());
    }
    all.erase(std::remove_if(all.begin(), all.end(),
                             [](const auto& object) { return object.getObjectName().empty(); }),
              all.end());
    return all;
}

bool TaskDialog::standsOn(const App::DocumentObject& obj) const
{
    const auto all = objectsStoodOn();
    return !all.empty()
        && std::find(all.begin(), all.end(), App::DocumentObjectT(&obj)) != all.end();
}

bool TaskDialog::lacksObject() const
{
    const auto all = objectsStoodOn();
    return std::any_of(all.begin(), all.end(), [](const App::DocumentObjectT& object) {
        return !object.getObject();
    });
}

//==== calls from the TaskView ===============================================================

void TaskDialog::open()
{

}

void TaskDialog::closed()
{

}

void TaskDialog::autoClosedOnTransactionChange()
{

}

void TaskDialog::autoClosedOnResetEdit()
{

}

void TaskDialog::autoClosedOnDeletedDocument()
{

}

void TaskDialog::autoClosedOnClosedView()
{

}

void TaskDialog::activate()
{

}

void TaskDialog::deactivate()
{

}

void TaskDialog::clicked(int)
{

}

bool TaskDialog::accept()
{
    return true;
}

bool TaskDialog::reject()
{
    return true;
}

void TaskDialog::helpRequested()
{

}




#include "moc_TaskDialog.cpp"
