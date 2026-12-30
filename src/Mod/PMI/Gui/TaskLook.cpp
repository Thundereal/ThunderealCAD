// SPDX-License-Identifier: LGPL-2.1-or-later

/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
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

#include <algorithm>
#include <vector>

#include <QPushButton>
#include <QTimer>

#include <Inventor/nodes/SoOrthographicCamera.h>
#include <Inventor/nodes/SoPerspectiveCamera.h>

#include <App/Document.h>
#include <Gui/ActiveObjectList.h>
#include <Gui/Application.h>
#include <Gui/Command.h>
#include <Gui/Control.h>
#include <Gui/Document.h>
#include <Gui/TaskView/TaskView.h>
#include <Gui/View3DInventor.h>
#include <Gui/View3DInventorViewer.h>
#include <Mod/PMI/App/View.h>

#include "TaskLook.h"
#include "ViewProviderView.h"

using namespace PMIGui;

namespace
{
/// The panels that are up: one a 3D view at the most
std::vector<TaskDlgLook*>& panels()
{
    static std::vector<TaskDlgLook*> up;
    return up;
}

SoCamera* cameraOf(const Gui::View3DInventor* mdi)
{
    return mdi->getViewer()->getSoRenderManager()->getCamera();
}
}  // namespace

TaskDlgLook::TaskDlgLook(PMI::View* view, Gui::View3DInventor* mdi)
    : Gui::TaskDlgViewDirection(
          mdi, tr("View Direction of %1").arg(QString::fromUtf8(view->Label.getValue())))
    , _obj(view)
{
    if (auto was = mdi->getActiveObject<App::DocumentObject*>(PMIVIEWKEY)) {
        _before = App::DocumentObjectT(was);
    }
    if (_before.getObject() != view) {
        mdi->setActiveObject(view, PMIVIEWKEY);
    }
    _set = static_cast<SoCamera*>(cameraOf(mdi)->copy());
    _cut = new QPushButton(tr("In Line with the Cut"));
    _cut->setObjectName(QStringLiteral("PMILookAtCut"));
    _cut->setAutoDefault(false);
    widget()->addStart(_cut);
    connect(_cut, &QPushButton::clicked, this, [this]() {
        if (auto view = this->view()) {
            widget()->face(
                view->ClipPlane.getValue().getRotation().multVec(Base::Vector3d(0, 0, 1)));
        }
    });
    showCut();
    widget()->refresh();
    panels().push_back(this);
}

TaskDlgLook::~TaskDlgLook()
{
    auto& up = panels();
    up.erase(std::remove(up.begin(), up.end(), this), up.end());
}

PMI::View* TaskDlgLook::view() const
{
    return freecad_cast<PMI::View*>(_obj.getObject());
}

void TaskDlgLook::showCut()
{
    auto view = this->view();
    const bool cut = view && view->Clip.getValue();
    _cut->setEnabled(cut);
    _cut->setToolTip(cut ? tr("Look square at the plane this PMI view cuts the part along")
                         : tr("This PMI view does not cut the part open"));
}

void TaskDlgLook::show(ViewProviderView* vp)
{
    auto view = freecad_cast<PMI::View*>(vp->getObject());
    auto mdi = qobject_cast<Gui::View3DInventor*>(vp->getDocument()->getActiveView());
    if (!view || !mdi) {
        return;
    }
    auto up = qobject_cast<Gui::TaskDlgViewDirection*>(Gui::Control().activeDialog());
    if (up) {
        auto mine = qobject_cast<TaskDlgLook*>(up);
        if (mine && mine->view() == view && mine->mdi() == mdi) {
            Gui::Control().showTaskView();
            return;
        }
        // The 3D view's own, or another PMI view's: as with its Cancel
        Gui::Control().reject(up->owner());
    }
    if (Gui::Control().mayShowDialog(Gui::TaskOwner(mdi))) {
        Gui::Control().showDialog(new TaskDlgLook(view, mdi), Gui::TaskOwner(mdi));
    }
}

void TaskDlgLook::changed(const PMI::View* view)
{
    for (auto one : panels()) {
        if (!one->_ended && one->view() == view) {
            one->showCut();
        }
    }
}

void TaskDlgLook::left(const Gui::ViewerContext* viewer)
{
    for (auto one : panels()) {
        if (one->_ended || !one->mdi() || one->mdi()->getViewer() != viewer) {
            continue;
        }
        // Once whatever changes it is through: it may be on its way to this one
        QTimer::singleShot(0, one, [one]() {
            if (one->_ended || !one->mdi()) {
                return;
            }
            auto obj = one->view();
            if (!obj || ViewProviderView::activeIn(one->mdi()->getViewer()) != obj) {
                one->_ended = true;
                Gui::Control().closeDialogLater(one);
            }
        });
    }
}

bool TaskDlgLook::moved() const
{
    const SoCamera* now = cameraOf(mdi());
    if (now->getTypeId() != _set->getTypeId()) {
        return true;
    }
    const float reach = std::max(_set->focalDistance.getValue(), 1e-3F);
    auto zoom = [](const SoCamera* cam) {
        return cam->isOfType(SoOrthographicCamera::getClassTypeId())
            ? static_cast<const SoOrthographicCamera*>(cam)->height.getValue()
            : static_cast<const SoPerspectiveCamera*>(cam)->heightAngle.getValue()
                * cam->focalDistance.getValue();
    };
    return !now->orientation.getValue().equals(_set->orientation.getValue(), 1e-6F)
        || (now->position.getValue() - _set->position.getValue()).length() > 1e-6F * reach
        || std::fabs(zoom(now) - zoom(_set)) > 1e-6F * zoom(_set);
}

bool TaskDlgLook::accept()
{
    auto obj = view();
    if (_ended || !obj || !mdi()) {
        return true;
    }
    _ended = true;
    widget()->end();
    mdi()->getViewer()->stopAnimating();
    auto vp = freecad_cast<ViewProviderView*>(
        Gui::Application::Instance->getViewProvider(obj));
    if (vp && moved()) {
        vp->saveCamera(mdi(), QT_TRANSLATE_NOOP("Command", "Set view direction"));
    }
    return true;
}

bool TaskDlgLook::reject()
{
    if (_ended) {
        return true;
    }
    _ended = true;
    auto obj = view();
    auto before = _before.getObject();
    if (mdi() && obj && before != obj
        && mdi()->getActiveObject<App::DocumentObject*>(PMIVIEWKEY) == obj) {
        mdi()->setActiveObject(before, PMIVIEWKEY);
    }
    // Last: what was active before turns the 3D view its own way
    putBack();
    return true;
}

void TaskDlgLook::closed()
{
    _ended = true;
    Gui::TaskDlgViewDirection::closed();
}

#include "moc_TaskLook.cpp"
