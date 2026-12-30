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
#include <cmath>
#include <cstring>
#include <map>
#include <memory>
#include <set>
#include <utility>
#include <vector>

#include <QAction>
#include <QApplication>
#include <QMenu>
#include <QMouseEvent>
#include <QPointer>
#include <QStringList>
#include <QTimer>

#include <Inventor/nodes/SoCamera.h>
#include <Inventor/nodes/SoOrthographicCamera.h>
#include <Inventor/nodes/SoPerspectiveCamera.h>
#include <Inventor/nodes/SoSeparator.h>

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObserver.h>
#include <App/GroupExtension.h>
#include <Base/Tools.h>
#include <Gui/ActiveObjectList.h>
#include <Gui/Application.h>
#include <Gui/BitmapFactory.h>
#include <Gui/Command.h>
#include <Gui/Control.h>
#include <Gui/Document.h>
#include <Gui/MDIView.h>
#include <Gui/MainWindow.h>
#include <Gui/Notifications.h>
#include <Gui/Tree.h>
#include <Gui/Selection/Selection.h>
#include <Gui/Selection/SelectionObject.h>
#include <Gui/View3DInventor.h>
#include <Gui/View3DInventorViewer.h>
#include <Gui/ViewVisibility.h>
#include <Gui/ViewerContext.h>
#include <Mod/PMI/App/AnnotationSet.h>
#include <Mod/PMI/App/Api.h>
#include <Mod/PMI/App/Callout.h>
#include <Mod/PMI/App/Datum.h>
#include <Mod/PMI/App/View.h>

#include "TaskCallout.h"
#include "ViewProviderCallout.h"
#include "TaskClip.h"
#include "TaskLook.h"
#include "ViewProviderView.h"

using namespace PMIGui;

PROPERTY_SOURCE(PMIGui::ViewProviderView, Gui::ViewProviderDocumentObject)

namespace
{
/// A PMI view made active in one view -- a desktop 3D view, or a browser's
/// (Gui::MirrorViewer): the view it is, the camera from before any PMI view
/// was active there, whether it clips. Per view, not per PMI view: going
/// from one PMI view straight to another keeps the camera from before the
/// first.
struct Active
{
    Gui::ViewerContext* viewer = nullptr;
    /// Expires with the view, a browser's going with its client
    std::weak_ptr<const void> life;
    /// The desktop 3D view, which has a camera and clipping of its own
    QPointer<Gui::View3DInventor> mdi;
    const App::Document* doc = nullptr;
    const PMI::View* view = nullptr;
    SoCamera* saved = nullptr;
    bool clipped = false;
    /// The PMI views whose annotations show there, by name: itself and those
    /// switched on beside it; and the annotations shown or hidden there by
    /// their own eyes. Gone when it is let go
    std::set<std::string> on;
    std::map<std::string, bool> own;
};

/// An annotation in no PMI view, where one is active: out of sight with those
/// of the other views, or left as the document has it
constexpr bool HidesUnowned = true;

/// Whether \a callout shows where \a a is active
bool shownIn(const Active& a, const PMI::Callout* callout)
{
    auto own = a.own.find(callout->getNameInDocument());
    if (own != a.own.end()) {
        return own->second;
    }
    if (!HidesUnowned && callout->Views.getValues().empty()) {
        return callout->Visibility.getValue();
    }
    for (auto view : callout->Views.getValues()) {
        if (view && view->isAttachedToDocument() && a.on.count(view->getNameInDocument())) {
            return true;
        }
    }
    return false;
}

std::vector<Active>& actives()
{
    static std::vector<Active> list;
    return list;
}

/// A view closed, a browser gone: what it held goes with it. Done where a
/// request comes in, never under a loop over the list
void prune()
{
    auto& list = actives();
    for (auto it = list.begin(); it != list.end();) {
        if (it->life.expired()) {
            if (it->saved) {
                it->saved->unref();
            }
            it = list.erase(it);
        }
        else {
            ++it;
        }
    }
}

Active* find(const Gui::ViewerContext* viewer)
{
    if (!viewer) {
        return nullptr;
    }
    for (auto& a : actives()) {
        if (a.viewer == viewer) {
            return &a;
        }
    }
    return nullptr;
}

/// The owner of a PMI view's layer of a view's transient visibility
constexpr const char* VisibilityOwner = "PMI::View";

Gui::VisibilityEntry hide(const App::DocumentObject* obj)
{
    Gui::VisibilityEntry entry;
    entry.doc = obj->getDocument()->getName();
    entry.obj = obj->getNameInDocument();
    entry.rooted = false;
    entry.visible = false;
    return entry;
}

/// What a 3D view a PMI view is active in shows of the annotations and hides:
/// those of the views that are on there, whatever the document's Visibility
/// of them, and none other but by its own eye. And when the active one
/// lists Objects, it hides each object at the top of the tree it does not
/// list, and within a group holding one it lists, the rest of the group.
/// What it lists and the groups holding them stay
std::vector<Gui::VisibilityEntry> layerOf(const Active& a)
{
    const PMI::View* view = a.view;
    std::vector<Gui::VisibilityEntry> hides;
    const std::vector<App::DocumentObject*> shown = view->Objects.getValues();
    std::set<App::DocumentObject*> keep(shown.begin(), shown.end());
    std::set<App::DocumentObject*> holders;
    for (auto obj : shown) {
        for (auto group = App::GroupExtension::getGroupOfObject(obj); group;
             group = App::GroupExtension::getGroupOfObject(group)) {
            holders.insert(group);
        }
    }
    for (auto obj : view->getDocument()->getObjects()) {
        if (auto callout = freecad_cast<PMI::Callout*>(obj)) {
            if (!shownIn(a, callout)) {
                hides.push_back(hide(obj));
            }
            else if (!callout->Visibility.getValue()) {
                hides.push_back(hide(obj));
                hides.back().visible = true;
            }
            continue;
        }
        if (shown.empty() || keep.count(obj) || holders.count(obj)
            || std::strncmp(obj->getTypeId().getName(), "PMI::", 5) == 0) {
            continue;
        }
        auto group = App::GroupExtension::getGroupOfObject(obj);
        bool top = !group && obj->getInList().empty();
        if (top || (group && holders.count(group))) {
            hides.push_back(hide(obj));
        }
    }
    return hides;
}

void relayer(const Active& a)
{
    a.viewer->setVisibilityLayer(VisibilityOwner, layerOf(a));
}

/// Set the camera from \a view. A browser's is its own: it is asked to turn
/// it (a section is not streamed, so a browser's view does not clip)
void turn(Gui::ViewerContext* client, const Gui::View3DInventor* mdi, const PMI::View* view)
{
    if (!mdi) {
        const Base::Placement& pla = view->Camera.getValue();
        double q0, q1, q2, q3;
        pla.getRotation().getValue(q0, q1, q2, q3);
        const Base::Vector3d o = pla.getPosition();
        client->turnClientCamera(SbRotation(float(q0), float(q1), float(q2), float(q3)),
                                   SbVec3f(float(o.x), float(o.y), float(o.z)),
                                   float(view->Height.getValue()));
        return;
    }
    auto viewer = mdi->getViewer();
    SoType want = view->Perspective.getValue() ? SoPerspectiveCamera::getClassTypeId()
                                               : SoOrthographicCamera::getClassTypeId();
    if (viewer->getSoRenderManager()->getCamera()->getTypeId() != want) {
        viewer->setCameraType(want);
    }
    SoCamera* cam = viewer->getSoRenderManager()->getCamera();
    const Base::Placement& pla = view->Camera.getValue();
    double q0, q1, q2, q3;
    pla.getRotation().getValue(q0, q1, q2, q3);
    SbRotation rot {float(q0), float(q1), float(q2), float(q3)};
    cam->orientation.setValue(rot);
    if (view->Height.getValue() <= 0.0) {
        viewer->viewAll();
    }
    else {
        Base::Vector3d o = pla.getPosition();
        SbVec3f z;
        rot.multVec(SbVec3f(0, 0, 1), z);
        float dist = cam->focalDistance.getValue();
        cam->position.setValue(SbVec3f(float(o.x), float(o.y), float(o.z)) + z * dist);
        if (cam->isOfType(SoOrthographicCamera::getClassTypeId())) {
            static_cast<SoOrthographicCamera*>(cam)->height = float(view->Height.getValue());
        }
        else if (cam->isOfType(SoPerspectiveCamera::getClassTypeId())) {
            // The height shows at the focal distance
            auto persp = static_cast<SoPerspectiveCamera*>(cam);
            persp->heightAngle = float(2 * std::atan2(view->Height.getValue() / 2, dist));
        }
    }
}

/// The clipping of the view active in \a a, on the desktop
void clip(Active& a)
{
    const PMI::View* view = a.view;
    if (!a.mdi) {
        return;
    }
    auto viewer = a.mdi->getViewer();
    if (a.clipped) {
        viewer->toggleClippingPlane(0);
        a.clipped = false;
    }
    if (view->Clip.getValue()) {
        viewer->toggleClippingPlane(1, false, true, view->ClipPlane.getValue());
        a.clipped = true;
    }
}

/// The camera and the clipping of the view active in \a a
void apply(Active& a)
{
    turn(a.viewer, a.mdi, a.view);
    clip(a);
}

/// Take back what \a a did to its view: the layer, the clipping, the camera
void restore(Active& a)
{
    a.viewer->setVisibilityLayer(VisibilityOwner, {});
    if (!a.mdi) {
        a.viewer->restoreClientCamera();
        return;
    }
    auto viewer = a.mdi->getViewer();
    if (a.clipped) {
        viewer->toggleClippingPlane(0);
    }
    if (a.saved) {
        if (viewer->getSoRenderManager()->getCamera()->getTypeId() != a.saved->getTypeId()) {
            viewer->setCameraType(a.saved->getTypeId());
        }
        viewer->getSoRenderManager()->getCamera()->copyFieldValues(a.saved);
    }
}

std::vector<Gui::View3DInventor*> views3D(Gui::Document* gdoc)
{
    std::vector<Gui::View3DInventor*> views;
    if (gdoc) {
        for (auto mdi : gdoc->getMDIViewsOfType(Gui::View3DInventor::getClassTypeId())) {
            views.push_back(static_cast<Gui::View3DInventor*>(mdi));
        }
    }
    return views;
}

Gui::View3DInventor* mdiOf(Gui::ViewerContext* viewer)
{
    auto gdoc = viewer ? viewer->getDocument() : nullptr;
    for (auto mdi : views3D(gdoc)) {
        if (mdi->getViewer() == viewer) {
            return mdi;
        }
    }
    return nullptr;
}

/// Mark \a action as one that changes only the view it runs in, which a
/// browser may run whatever its access (SceneContextMenu)
void viewerOnly(QAction* action)
{
    action->setProperty(Gui::ViewProviderDocumentObject::ViewerEntryProperty, true);
}
}  // namespace

ViewProviderView::ViewProviderView() = default;

ViewProviderView::~ViewProviderView()
{
    auto obj = getObject();
    auto& list = actives();
    for (auto it = list.begin(); it != list.end();) {
        if (it->view == obj) {
            if (it->saved) {
                it->saved->unref();
            }
            it = list.erase(it);
        }
        else {
            ++it;
        }
    }
}

bool ViewProviderView::newViewOnDoubleClick()
{
    return App::GetApplication()
        .GetParameterGroupByPath("User parameter:BaseApp/Preferences/Mod/PMI")
        ->GetBool("DoubleClickNewView", false);
}

Gui::ViewerContext* ViewProviderView::currentViewer(const App::Document* doc)
{
    if (auto viewer = Gui::ViewerContext::current()) {
        auto gdoc = viewer->getDocument();
        if (gdoc && gdoc->getDocument() == doc) {
            return viewer;
        }
    }
    auto gdoc = Gui::Application::Instance->getDocument(doc);
    auto mdi = gdoc ? qobject_cast<Gui::View3DInventor*>(gdoc->getActiveView()) : nullptr;
    return mdi ? mdi->getViewer() : nullptr;
}

const PMI::View* ViewProviderView::activeIn(const Gui::ViewerContext* viewer)
{
    prune();
    const Active* a = find(viewer);
    return a ? a->view : nullptr;
}

const PMI::View* ViewProviderView::active(const App::Document* doc)
{
    return activeIn(currentViewer(doc));
}

void ViewProviderView::relayerAll(const App::Document* doc)
{
    prune();
    for (const auto& a : actives()) {
        if (a.doc == doc) {
            relayer(a);
        }
    }
}

void ViewProviderView::activateIn(Gui::ViewerContext* viewer)
{
    auto view = freecad_cast<PMI::View*>(getObject());
    if (!view || !viewer) {
        return;
    }
    prune();
    Active* a = find(viewer);
    if (!a) {
        Active fresh;
        fresh.viewer = viewer;
        fresh.life = viewer->lifetime();
        fresh.mdi = mdiOf(viewer);
        fresh.doc = view->getDocument();
        actives().push_back(fresh);
        a = &actives().back();
        if (a->mdi) {
            SoCamera* cam = a->mdi->getViewer()->getSoRenderManager()->getCamera();
            a->saved = static_cast<SoCamera*>(cam->copy());
            a->saved->ref();
        }
    }
    a->view = view;
    // Its annotations and no others, to begin with
    a->on = {view->getNameInDocument()};
    a->own.clear();
    // What it shows first: a view fitting everything fits what it shows
    relayer(*a);
    apply(*a);
    redrawEyes(view->getDocument());
    TaskDlgClip::left(viewer);
    TaskDlgLook::left(viewer);
}

void ViewProviderView::deactivateIn(Gui::ViewerContext* viewer)
{
    auto& list = actives();
    for (auto it = list.begin(); it != list.end(); ++it) {
        if (it->viewer == viewer) {
            Active a = *it;
            list.erase(it);
            restore(a);
            if (a.saved) {
                a.saved->unref();
            }
            redrawEyes(a.doc);
            TaskDlgClip::left(viewer);
            TaskDlgLook::left(viewer);
            return;
        }
    }
}

void ViewProviderView::toggleIn(Gui::ViewerContext* viewer)
{
    auto obj = getObject();
    if (!viewer || !obj) {
        return;
    }
    // A desktop 3D view says what is active in it with its active objects,
    // which the tree highlights: set there, and followed (follow())
    if (auto mdi = mdiOf(viewer)) {
        bool on = mdi->getActiveObject<App::DocumentObject*>(PMIVIEWKEY) != obj;
        mdi->setActiveObject(on ? obj : nullptr, PMIVIEWKEY);
        return;
    }
    if (activeIn(viewer) == obj) {
        deactivateIn(viewer);
    }
    else {
        activateIn(viewer);
    }
}

Gui::View3DInventor* ViewProviderView::showInNewView()
{
    auto obj = getObject();
    auto gdoc = getDocument();
    if (!obj || !gdoc) {
        return nullptr;
    }
    auto mdi = qobject_cast<Gui::View3DInventor*>(
        gdoc->createView(Gui::View3DInventor::getClassTypeId()));
    if (!mdi) {
        return nullptr;
    }
    mdi->setWindowTitle(QStringLiteral("%1 : %2[*]")
                            .arg(QString::fromUtf8(obj->getDocument()->Label.getValue()),
                                 QString::fromUtf8(obj->Label.getValue())));
    Gui::getMainWindow()->setActiveWindow(mdi);
    mdi->setActiveObject(obj, PMIVIEWKEY);
    return mdi;
}

void ViewProviderView::follow()
{
    auto obj = getObject();
    for (auto mdi : views3D(getDocument())) {
        auto viewer = mdi->getViewer();
        auto named = mdi->getActiveObject<App::DocumentObject*>(PMIVIEWKEY);
        if (named == obj) {
            if (activeIn(viewer) != obj) {
                activateIn(viewer);
            }
        }
        else if (!named && activeIn(viewer) == obj) {
            deactivateIn(viewer);
        }
    }
}

void ViewProviderView::turnEverywhere()
{
    for (auto& a : actives()) {
        if (a.view == getObject()) {
            turn(a.viewer, a.mdi, a.view);
        }
    }
}

void ViewProviderView::clipEverywhere()
{
    for (auto& a : actives()) {
        if (a.view == getObject()) {
            clip(a);
        }
    }
}

void ViewProviderView::relayerEverywhere()
{
    for (const auto& a : actives()) {
        if (a.view == getObject()) {
            relayer(a);
        }
    }
}

void ViewProviderView::attach(App::DocumentObject* obj)
{
    ViewProviderDocumentObject::attach(obj);
    addDisplayMaskMode(new SoSeparator, "View");
    // The eyes are those of the 3D view in front where a PMI view is active:
    // another one in front, drawn again. Once for all
    static bool watching = false;
    if (!watching) {
        watching = true;
        (void)Gui::Application::Instance->signalActivateView.connect([](const Gui::MDIView* mdi) {
            auto gdoc = mdi ? mdi->getGuiDocument() : nullptr;
            if (gdoc && !actives().empty()) {
                ViewProviderView::redrawEyes(gdoc->getDocument());
            }
        });
    }
    _connActivated = getDocument()->signalActivatedViewProvider.connect(
        [this](const Gui::ViewProviderDocumentObject* vp, const char* name) {
            if (!name || std::strcmp(name, PMIVIEWKEY) != 0) {
                return;
            }
            // Made active somewhere, or let go: which 3D view it was the
            // signal does not say, their active objects do
            if (vp == this || !vp) {
                follow();
            }
        });
}

std::vector<std::string> ViewProviderView::getDisplayModes() const
{
    return {"View"};
}

void ViewProviderView::setDisplayMode(const char* mode)
{
    setDisplayMaskMode("View");
    ViewProviderDocumentObject::setDisplayMode(mode);
}

QIcon ViewProviderView::getIcon() const
{
    return mergeOverlayIcons(Gui::BitmapFactory().pixmap("PMI_View"));
}

bool ViewProviderView::onDelete(const std::vector<std::string>& subs)
{
    letGo();
    return ViewProviderDocumentObject::onDelete(subs);
}

void ViewProviderView::beforeDelete()
{
    letGo();
    ViewProviderDocumentObject::beforeDelete();
}

namespace
{
/// What is active in the 3D view \a doc is looked at through now
Active* front(const App::Document* doc)
{
    return find(ViewProviderView::currentViewer(doc));
}
}  // namespace

int ViewProviderView::seen(const App::DocumentObject* obj)
{
    if (!obj || !obj->isAttachedToDocument() || actives().empty()) {
        return -1;
    }
    const Active* a = front(obj->getDocument());
    if (!a) {
        return -1;
    }
    if (auto callout = freecad_cast<PMI::Callout*>(obj)) {
        return shownIn(*a, callout) ? 1 : 0;
    }
    return a->on.count(obj->getNameInDocument()) ? 1 : 0;
}

bool ViewProviderView::see(const App::DocumentObject* obj, bool on)
{
    Active* a = obj && obj->isAttachedToDocument() && !actives().empty()
        ? front(obj->getDocument())
        : nullptr;
    if (!a) {
        return false;
    }
    if (auto view = freecad_cast<PMI::View*>(obj)) {
        if (on) {
            a->on.insert(obj->getNameInDocument());
        }
        else {
            a->on.erase(obj->getNameInDocument());
        }
        // Each of its annotations with it, one switched by its own eye too
        for (auto member : view->members()) {
            a->own.erase(member->getNameInDocument());
        }
    }
    else {
        a->own[obj->getNameInDocument()] = on;
    }
    relayer(*a);
    redrawEyes(obj->getDocument());
    return true;
}

void ViewProviderView::redrawEyes(const App::Document* doc)
{
    auto gdoc = doc ? Gui::Application::Instance->getDocument(doc) : nullptr;
    if (!gdoc) {
        return;
    }
    for (auto obj : doc->getObjects()) {
        if (obj->isDerivedFrom<PMI::Callout>() || obj->isDerivedFrom<PMI::View>()) {
            if (auto vp = gdoc->getViewProvider(obj)) {
                vp->signalChangeIcon();
            }
        }
    }
    TaskDlgCallout::eyesChanged(doc);
}

bool ViewProviderView::isShow() const
{
    const int seen = ViewProviderView::seen(getObject());
    return seen < 0 ? ViewProviderDocumentObject::isShow() : seen > 0;
}

void ViewProviderView::show()
{
    // User2: called because Visibility changed, which is the document's
    if (Visibility.testStatus(App::Property::User2) || !ViewProviderView::see(getObject(), true)) {
        ViewProviderDocumentObject::show();
    }
}

namespace
{
/// Whether a command that hides what is selected runs from its menu entry,
/// button or key: not one a script runs
bool hidesByHand()
{
    for (auto name : {"Std_ToggleVisibility", "Std_HideSelection"}) {
        auto cmd = Gui::Application::Instance->commandManager().getCommandByName(name);
        if (cmd && cmd->triggerSource() != Gui::Command::TriggerNone) {
            return true;
        }
    }
    return false;
}

QString labelOf(const App::DocumentObject* obj)
{
    return QString::fromUtf8(obj->Label.getValue());
}

/// What of \a view, its eye off, shows still by another view's; empty: nothing
QString whatStays(const PMI::View* view)
{
    auto shows = [](const App::DocumentObject* obj) {
        auto vp = Gui::Application::Instance->getViewProvider(obj);
        return vp && vp->isShow();
    };
    int count = 0;
    std::vector<const App::DocumentObject*> owners;
    for (auto obj : view->members()) {
        auto callout = freecad_cast<PMI::Callout*>(obj);
        if (!callout || !shows(callout)) {
            continue;
        }
        bool kept = false;
        for (auto other : callout->Views.getValues()) {
            if (other && other != view && shows(other)) {
                kept = true;
                if (std::find(owners.begin(), owners.end(), other) == owners.end()) {
                    owners.push_back(other);
                }
            }
        }
        count += kept ? 1 : 0;
    }
    if (!count) {
        return {};
    }
    QStringList names;
    for (auto owner : owners) {
        names << labelOf(owner);
    }
    const QString where = names.join(QStringLiteral(", "));
    return count == 1
        ? QObject::tr("1 annotation of %1 stays visible: it is in %2 too.")
              .arg(labelOf(view), where)
        : QObject::tr("%1 annotations of %2 stay visible: they are in %3 too.")
              .arg(QString::number(count), labelOf(view), where);
}
}  // namespace

void ViewProviderView::sayWhatStays() const
{
    // Several views may go off by one click or key: said when all are
    static std::vector<App::DocumentObjectT> off;
    if (off.empty()) {
        QTimer::singleShot(0, qApp, []() {
            const auto views = std::exchange(off, {});
            for (auto& which : views) {
                auto view = freecad_cast<PMI::View*>(which.getObject());
                auto vp = view ? Gui::Application::Instance->getViewProvider(view) : nullptr;
                const QString text = vp && !vp->isShow() ? whatStays(view) : QString();
                if (!text.isEmpty()) {
                    Gui::TranslatedNotification(view->getDocument(), QObject::tr("PMI view"),
                                                text + QLatin1Char('\n'));
                }
            }
        });
    }
    const App::DocumentObjectT me(getObject());
    if (std::find(off.begin(), off.end(), me) == off.end()) {
        off.push_back(me);
    }
}

void ViewProviderView::hide()
{
    if (hidesByHand()) {
        sayWhatStays();
    }
    if (Visibility.testStatus(App::Property::User2) || !ViewProviderView::see(getObject(), false)) {
        ViewProviderDocumentObject::hide();
    }
}

bool ViewProviderView::iconMouseEvent(QMouseEvent* event, const QByteArray& tag)
{
    if (tag == Gui::treeVisibilityIconTag() && event->button() == Qt::LeftButton
        && !(event->modifiers() & Qt::AltModifier)) {
        if (event->type() == QEvent::MouseButtonPress && isShow()) {
            sayWhatStays();
        }
        // The tree would set Visibility by itself
        if (ViewProviderView::seen(getObject()) >= 0) {
            ViewProviderView::see(getObject(), !isShow());
            return true;
        }
    }
    return ViewProviderDocumentObject::iconMouseEvent(event, tag);
}

void ViewProviderView::onChanged(const App::Property* prop)
{
    ViewProviderDocumentObject::onChanged(prop);
    if (prop != &Visibility) {
        return;
    }
    const bool was = _on;
    _on = Visibility.getValue();
    auto obj = getObject();
    if (was == _on || !obj || !obj->isAttachedToDocument() || isRestoring()
        || obj->getDocument()->testStatus(App::Document::Restoring)
        || obj->getDocument()->isPerformingTransaction()) {
        return;
    }
    showMembers(_on);
}

void ViewProviderView::showMembers(bool on)
{
    auto view = freecad_cast<PMI::View*>(getObject());
    if (!view) {
        return;
    }
    for (auto obj : view->members()) {
        auto callout = freecad_cast<PMI::Callout*>(obj);
        auto vp = callout ? freecad_cast<Gui::ViewProviderDocumentObject*>(
                                Gui::Application::Instance->getViewProvider(callout))
                          : nullptr;
        if (!vp) {
            continue;
        }
        bool shown = on;
        for (auto other : callout->Views.getValues()) {
            auto owner = other == view ? nullptr
                                       : freecad_cast<Gui::ViewProviderDocumentObject*>(
                                             Gui::Application::Instance->getViewProvider(other));
            shown = shown || (owner && owner->Visibility.getValue());
        }
        // Switched off, one that is kept by another view is left as it is,
        // hidden by hand or not
        if (on || !shown) {
            if (vp->Visibility.getValue() != shown) {
                vp->Visibility.setValue(shown);
            }
        }
    }
}

void ViewProviderView::writeCamera(const std::string& var, const Gui::View3DInventor* mdi)
{
    SoCamera* cam = mdi->getViewer()->getSoRenderManager()->getCamera();
    const SbRotation rot = cam->orientation.getValue();
    float q0, q1, q2, q3;
    rot.getValue(q0, q1, q2, q3);
    SbVec3f z;
    rot.multVec(SbVec3f(0, 0, 1), z);
    const SbVec3f target = cam->position.getValue() - z * cam->focalDistance.getValue();
    const bool ortho = cam->isOfType(SoOrthographicCamera::getClassTypeId());
    double height = 0.0;
    if (ortho) {
        height = static_cast<SoOrthographicCamera*>(cam)->height.getValue();
    }
    else if (cam->isOfType(SoPerspectiveCamera::getClassTypeId())) {
        // The height seen at the focal distance, as the view gives it back
        height = 2.0 * cam->focalDistance.getValue()
            * std::tan(static_cast<SoPerspectiveCamera*>(cam)->heightAngle.getValue() / 2.0);
    }
    // All of it read before the first is written: active in this 3D view, the
    // PMI view sets the camera at each, to the height it had before, and to
    // another camera, this one gone, where it was of the other type
    Gui::Command::doCommand(Gui::Command::Doc,
                            "_followed = PMI.lookFrom(%s, App.Placement(App.Vector(%.9g, %.9g, "
                            "%.9g), App.Rotation(%.9g, %.9g, %.9g, %.9g)))",
                            var.c_str(), target[0], target[1], target[2], q0, q1, q2, q3);
    Gui::Command::doCommand(Gui::Command::Doc, "%s.Perspective = %s", var.c_str(),
                            ortho ? "False" : "True");
    Gui::Command::doCommand(Gui::Command::Doc, "%s.Height = %.9g", var.c_str(), height);
}

void ViewProviderView::writeSeenAt(const std::string& var, const Base::Placement* seen)
{
    if (!seen) {
        Gui::Command::doCommand(Gui::Command::Doc, "%s.PartSeenAt = []", var.c_str());
        return;
    }
    const Base::Vector3d p = seen->getPosition();
    double q0, q1, q2, q3;
    seen->getRotation().getValue(q0, q1, q2, q3);
    Gui::Command::doCommand(Gui::Command::Doc,
                            "%s.PartSeenAt = [App.Placement(App.Vector(%.17g, %.17g, %.17g), "
                            "App.Rotation(%.17g, %.17g, %.17g, %.17g))]",
                            var.c_str(), p.x, p.y, p.z, q0, q1, q2, q3);
}

bool ViewProviderView::whereSeen(const Gui::MDIView* mdi, App::DocumentObject* part,
                                 Base::Placement& seen)
{
    // Chosen in the tree below a part that is hidden there, it is not that
    // place it is seen at
    const Base::Placement own = PMI::Api::space(part);
    const bool shows = part->Visibility.getValue();
    auto at = [&](App::DocumentObject* top, const std::string& way) {
        seen = PMI::Api::spaceAt(top, way, part);
        return shows || !seen.isSame(own, 1e-7);
    };
    for (auto& sel : Gui::Selection().getSelectionEx(nullptr,
                                                     App::DocumentObject::getClassTypeId(),
                                                     Gui::ResolveMode::NoResolve)) {
        auto subs = sel.getSubNames();
        if (subs.empty()) {
            subs.emplace_back();
        }
        for (auto& sub : subs) {
            for (auto one : sel.getObject()->getSubObjectList(sub.c_str())) {
                if ((one == part || (one && one->getLinkedObject(true) == part))
                    && at(sel.getObject(), sub)) {
                    return true;
                }
            }
        }
    }
    App::DocumentObject* top = nullptr;
    std::string way;
    if (mdi && mdi->getActiveObject<App::DocumentObject*>("pdbody", &top, &way) == part && top
        && at(top, way)) {
        return true;
    }
    if (shows) {
        seen = own;
        return true;
    }
    std::vector<App::DocumentObject*> links;
    for (auto obj : part->getDocument()->getObjects()) {
        if (obj != part && obj->Visibility.getValue() && obj->getLinkedObject(true) == part) {
            links.push_back(obj);
        }
    }
    return links.size() == 1 && at(links.front(), std::string());
}

void ViewProviderView::saveCurrentCamera()
{
    saveCamera(qobject_cast<Gui::View3DInventor*>(getDocument()->getActiveView()),
               QT_TRANSLATE_NOOP("Command", "Save current camera"));
}

void ViewProviderView::saveCamera(const Gui::View3DInventor* mdi, const char* step)
{
    auto view = freecad_cast<PMI::View*>(getObject());
    if (!mdi || !view) {
        return;
    }
    // Which stood by its plane before: they follow, or stay
    std::map<App::DocumentObject*, Base::Rotation> stood;
    for (auto obj : view->members()) {
        if (auto callout = freecad_cast<PMI::Callout*>(obj)) {
            stood[callout] = callout->Plane.getValue().getRotation();
        }
    }
    const std::string name = view->getFullName(true);
    Gui::Command::openCommand(step);
    Gui::Command::doCommand(Gui::Command::Doc, "import PMI");
    // Where the part is seen now: a link to it may have moved, or a view from
    // before 1276 have none. Undecided -- two links to it show -- it stays
    auto set = view->getSet();
    auto part = set ? set->getPart() : nullptr;
    Base::Placement seen;
    if (part && whereSeen(mdi, part, seen)) {
        const bool own = seen.isSame(PMI::Api::space(part), 1e-7);
        if (!own || view->PartSeenAt.getSize()) {
            writeSeenAt(name, own ? nullptr : &seen);
        }
    }
    writeCamera(name, mdi);
    // Its own document, which need not be the one in front
    Gui::Command::doCommand(Gui::Command::Doc, "%s.recompute()",
                            App::DocumentT(view->getDocument()).getDocumentPython().c_str());
    Gui::Command::commitCommand();
    int followed = 0;
    for (auto& [obj, was] : stood) {
        auto callout = freecad_cast<PMI::Callout*>(obj);
        followed += callout && !callout->Plane.getValue().getRotation().isSame(was, 1e-6) ? 1 : 0;
    }
    const QString label = QString::fromUtf8(view->Label.getValue());
    QString text = QObject::tr("%1 now looks at the part as the 3D view does.").arg(label);
    if (followed) {
        text += QLatin1Char(' ')
            + QObject::tr("Annotations that lie in its plane turned with it: %1.").arg(followed);
    }
    text += QLatin1Char(' ')
        + QObject::tr("A drawing made of it follows with Sync PMI Views, in TechDraw.");
    Gui::TranslatedNotification(view->getDocument(), QObject::tr("PMI view"),
                                text + QLatin1Char('\n'));
}

std::vector<App::DocumentObject*> ViewProviderView::claimChildren() const
{
    std::vector<App::DocumentObject*> res;
    auto view = freecad_cast<PMI::View*>(getObject());
    auto set = view ? view->getSet() : nullptr;
    if (!set) {
        return res;
    }
    // In the set's order
    for (auto obj : set->Group.getValues()) {
        auto callout = freecad_cast<PMI::Callout*>(obj);
        if (!callout || !callout->inView(view)) {
            continue;
        }
        // A target under its datum, where that is in the view (1387)
        auto target = freecad_cast<PMI::DatumTarget*>(callout);
        auto datum = target ? target->getDatum() : nullptr;
        if (!datum || !datum->inView(view)) {
            res.push_back(callout);
        }
    }
    return res;
}

bool ViewProviderView::canDropObject(App::DocumentObject* obj) const
{
    auto view = freecad_cast<PMI::View*>(getObject());
    auto callout = freecad_cast<PMI::Callout*>(obj);
    return view && callout && callout->getSet() && callout->getSet() == view->getSet()
        && !callout->inView(view);
}

bool ViewProviderView::canDragAndDropObject(App::DocumentObject* obj) const
{
    (void)obj;
    return false;
}

void ViewProviderView::dropObject(App::DocumentObject* obj)
{
    Gui::Command::doCommand(Gui::Command::Doc, "import PMI");
    Gui::Command::doCommand(Gui::Command::Doc, "PMI.show(%s, [%s])",
                            getObject()->getFullName(true).c_str(),
                            obj->getFullName(true).c_str());
}

std::vector<PMI::View*> ViewProviderView::draggedFrom(const App::DocumentObject* callout)
{
    std::vector<PMI::View*> views;
    if (!callout || !callout->getDocument()) {
        return views;
    }
    for (auto& sel : Gui::TreeWidget::getDroppedLines()) {
        auto under = freecad_cast<ViewProviderView*>(sel.parentVp);
        if (under && sel.vp->getObject() == callout) {
            views.push_back(freecad_cast<PMI::View*>(under->getObject()));
        }
    }
    return views;
}

void ViewProviderView::regroup(const PMI::AnnotationSet* set)
{
    if (!set || !set->isAttachedToDocument()
        || set->getDocument()->testStatus(App::Document::Restoring)) {
        return;  // a load tells the tree of every object at its end
    }
    // The views first, and the datums, whose targets stand under them: the
    // set lists what none of them has
    for (auto obj : set->Group.getValues()) {
        if (!obj->isDerivedFrom<PMI::View>() && !obj->isDerivedFrom<PMI::Datum>()) {
            continue;
        }
        auto vp = freecad_cast<Gui::ViewProviderDocumentObject*>(
            Gui::Application::Instance->getViewProvider(obj));
        if (vp) {
            vp->signalChangedChildren(*vp);
        }
    }
    auto vp = freecad_cast<Gui::ViewProviderDocumentObject*>(
        Gui::Application::Instance->getViewProvider(set));
    if (vp) {
        vp->signalChangedChildren(*vp);
    }
}

void ViewProviderView::addRemoveFromView(QMenu* menu, const PMI::Callout* callout)
{
    // A line of the tree stands under a view or under the set: which, the
    // tree's selection says. The desktop's tree: not for a browser's menu
    if (!callout || !callout->getDocument() || Gui::ViewerContext::current()) {
        return;
    }
    std::vector<std::pair<App::DocumentObjectT, App::DocumentObjectT>> out;
    std::set<App::DocumentObject*> views;
    bool among = false;
    for (auto& sel : Gui::TreeWidget::getSelection(callout->getDocument())) {
        auto under = freecad_cast<ViewProviderView*>(sel.parentVp);
        auto one = freecad_cast<PMI::Callout*>(sel.vp->getObject());
        if (!under || !one) {
            continue;
        }
        among = among || one == callout;
        views.insert(under->getObject());
        out.emplace_back(App::DocumentObjectT(one), App::DocumentObjectT(under->getObject()));
    }
    if (!among) {
        return;
    }
    // By the view's name: a line under another view is another matter, and
    // Delete, beside it, deletes the annotation
    const QString text = views.size() == 1
        ? QObject::tr("Remove from \"%1\"")
              .arg(QString::fromUtf8((*views.begin())->Label.getValue()))
        : QObject::tr("Remove from their PMI views");
    QAction* act = menu->addAction(text);
    act->setObjectName(QStringLiteral("PMIRemoveFromView"));
    act->setToolTip(QObject::tr("No longer shown in this PMI view. The annotation stays, and stays "
                                "in the other views it is in."));
    QObject::connect(act, &QAction::triggered, [out] {
        Gui::Command::openCommand(QT_TRANSLATE_NOOP("Command", "Take out of PMI view"));
        Gui::Command::doCommand(Gui::Command::Doc, "import PMI");
        for (auto& [which, where] : out) {
            auto one = which.getObject();
            auto view = where.getObject();
            if (one && view) {
                Gui::Command::doCommand(Gui::Command::Doc, "PMI.hide(%s, [%s])",
                                        view->getFullName(true).c_str(),
                                        one->getFullName(true).c_str());
            }
        }
        Gui::Command::updateActive();
        Gui::Command::commitCommand();
    });
}

void ViewProviderView::letGo()
{
    // Deleted while active: the cameras and the clipping come back first
    auto obj = getObject();
    for (auto mdi : views3D(getDocument())) {
        if (mdi->getActiveObject<App::DocumentObject*>(PMIVIEWKEY) == obj) {
            mdi->setActiveObject(nullptr, PMIVIEWKEY);
        }
    }
    std::vector<Gui::ViewerContext*> still;
    for (const auto& a : actives()) {
        if (a.view == obj) {
            still.push_back(a.viewer);
        }
    }
    for (auto viewer : still) {
        deactivateIn(viewer);
    }
}

bool ViewProviderView::doubleClicked()
{
    auto obj = getObject();
    auto gdoc = getDocument();
    if (!obj || !gdoc) {
        return false;
    }
    auto current = qobject_cast<Gui::View3DInventor*>(gdoc->getActiveView());
    if (newViewOnDoubleClick()
        && !(current && current->getActiveObject<App::DocumentObject*>(PMIVIEWKEY) == obj)) {
        // Active in a 3D view already: that one comes up; else a new one
        for (auto mdi : views3D(gdoc)) {
            if (mdi->getActiveObject<App::DocumentObject*>(PMIVIEWKEY) == obj) {
                Gui::getMainWindow()->setActiveWindow(mdi);
                return true;
            }
        }
        return showInNewView() != nullptr;
    }
    auto view = gdoc->setActiveView(this);
    if (!view) {
        return false;
    }
    if (view->getActiveObject<App::DocumentObject*>(PMIVIEWKEY) == obj) {
        Gui::Command::doCommand(Gui::Command::Gui,
                                "Gui.ActiveDocument.ActiveView.setActiveObject('%s', None)",
                                PMIVIEWKEY);
        return true;
    }
    Gui::Command::doCommand(Gui::Command::Gui,
                            "Gui.ActiveDocument.ActiveView.setActiveObject('%s', %s)",
                            PMIVIEWKEY,
                            obj->getFullName(true).c_str());
    return true;
}

void ViewProviderView::setupContextMenu(QMenu* menu, QObject* receiver, const char* member)
{
    auto obj = getObject();
    auto viewer = obj ? currentViewer(obj->getDocument()) : nullptr;
    if (viewer) {
        QAction* act = menu->addAction(activeIn(viewer) == obj ? QObject::tr("Let go")
                                                                : QObject::tr("Make active"));
        viewerOnly(act);
        std::weak_ptr<const void> life = viewer->lifetime();
        QObject::connect(act, &QAction::triggered, [this, viewer, life] {
            // The view may have gone while the menu was open
            if (!life.expired()) {
                toggleIn(viewer);
            }
        });
        // Only the camera, the same way it goes when made active: nothing
        // else of the 3D view changes, and no eye
        QAction* go = menu->addAction(QObject::tr("Go to saved camera"));
        go->setObjectName(QStringLiteral("PMIGoToCamera"));
        go->setToolTip(QObject::tr("Turn the 3D view to where this PMI view looks from, without "
                                   "making it active"));
        viewerOnly(go);
        QObject::connect(go, &QAction::triggered, [this, viewer, life] {
            auto view = freecad_cast<PMI::View*>(getObject());
            if (view && !life.expired()) {
                turn(viewer, mdiOf(viewer), view);
            }
        });
    }
    // A new 3D view is a window of the desktop's: not from a browser
    if (!Gui::ViewerContext::current()) {
        QAction* save = menu->addAction(QObject::tr("Save current camera"));
        save->setObjectName(QStringLiteral("PMISaveCamera"));
        save->setToolTip(QObject::tr("From now on this PMI view looks at the part as the 3D view "
                                     "does now"));
        QObject::connect(save, &QAction::triggered, [this] {
            saveCurrentCamera();
        });
        QAction* cut = menu->addAction(QObject::tr("Set Up Clipping"));
        cut->setObjectName(QStringLiteral("PMISetUpClipping"));
        cut->setToolTip(QObject::tr("Cut the part open in this PMI view, with a handle in the 3D "
                                    "view to move and tilt the cut"));
        // Of the panels only an annotation's or another PMI view's makes way
        auto up = Gui::Control().activeDialog();
        cut->setEnabled(!up || qobject_cast<TaskDlgCallout*>(up) || qobject_cast<TaskDlgClip*>(up));
        QObject::connect(cut, &QAction::triggered, [this] {
            auto obj = getObject();
            if (TaskDlgClip::of(obj)) {
                Gui::Control().showTaskView();
                return;
            }
            const char* doc = obj->getDocument()->getName();
            Gui::Command::doCommand(
                Gui::Command::Gui,
                "Gui.getDocument('%s').setEdit(App.getDocument('%s').getObject('%s'))",
                doc,
                doc,
                obj->getNameInDocument());
        });
        QAction* look = menu->addAction(QObject::tr("View Direction"));
        look->setObjectName(QStringLiteral("PMIViewDirection"));
        const bool may = Gui::TaskDlgViewDirection::mayShow();
        look->setEnabled(may);
        look->setToolTip(may ? QObject::tr("Set where this PMI view looks from by angles, or in "
                                           "line with its cut")
                             : Gui::TaskDlgViewDirection::whyNot());
        QObject::connect(look, &QAction::triggered, [this] {
            TaskDlgLook::show(this);
        });
        QAction* act = menu->addAction(QObject::tr("Show in new 3D view"));
        QObject::connect(act, &QAction::triggered, [this] {
            showInNewView();
        });
    }
    ViewProviderDocumentObject::setupContextMenu(menu, receiver, member);
}

bool ViewProviderView::setEdit(int ModNum)
{
    auto view = freecad_cast<PMI::View*>(getObject());
    if (ModNum != ViewProvider::Default || !view) {
        return ViewProviderDocumentObject::setEdit(ModNum);
    }
    auto mdi = qobject_cast<Gui::View3DInventor*>(getDocument()->getActiveView());
    if (!mdi || Gui::ViewerContext::current()) {
        // A browser's view is not cut
        return false;
    }
    if (auto dlg = Gui::Control().activeDialog()) {
        if (dlg == TaskDlgClip::of(view)) {
            Gui::Control().showDialog(dlg);
            return true;
        }
        // An annotation's or another PMI view's, whose edit this one has just
        // ended: gone with the next event, and in the way until then
        auto callout = qobject_cast<TaskDlgCallout*>(dlg);
        auto clip = qobject_cast<TaskDlgClip*>(dlg);
        if (!(callout && callout->isOver()) && !(clip && clip->isOver())) {
            return false;
        }
        Gui::Control().closeDialog(dlg->owner());
    }
    Gui::Control().showDialog(new TaskDlgClip(view, mdi));
    return true;
}

void ViewProviderView::unsetEdit(int ModNum)
{
    if (ModNum == ViewProvider::Default) {
        // Ended from elsewhere than its panel's buttons: what was set stays
        if (auto mine = TaskDlgClip::of(getObject())) {
            mine->keep();
        }
        Gui::Control().closeEditDialogLater(this);
        return;
    }
    ViewProviderDocumentObject::unsetEdit(ModNum);
}

bool ViewProviderView::acceptDeletionInEdit(const App::DocumentObject* obj)
{
    return obj && (obj->isDerivedFrom<PMI::View>() || obj->isDerivedFrom<PMI::Callout>())
        && obj->getDocument() == getObject()->getDocument();
}

void ViewProviderView::makeWayForDeletion(const std::vector<App::DocumentObject*>& objs)
{
    if (std::find(objs.begin(), objs.end(), getObject()) != objs.end()
        && TaskDlgClip::of(getObject())) {
        getDocument()->resetEditOf(this);
    }
}

void ViewProviderView::addViewsMenu(QMenu* menu, const PMI::Callout* callout)
{
    auto set = callout ? callout->getSet() : nullptr;
    if (!set) {
        return;
    }
    App::Document* doc = callout->getDocument();
    // The views it can be in, ticked where it is, with those selected along
    // with it: a click puts all of them in, or takes them out (1124)
    std::vector<App::DocumentObjectT> those {App::DocumentObjectT(callout)};
    bool among = false;
    std::vector<App::DocumentObjectT> along;
    for (auto& sel : Gui::Selection().getSelectionEx()) {
        auto other = freecad_cast<PMI::Callout*>(sel.getObject());
        if (other == callout) {
            among = true;
        }
        else if (other && other->getSet() == set) {
            along.emplace_back(other);
        }
    }
    if (among) {
        those.insert(those.end(), along.begin(), along.end());
    }
    QMenu* within = nullptr;
    for (auto obj : set->Group.getValues()) {
        auto view = freecad_cast<PMI::View*>(obj);
        if (!view) {
            continue;
        }
        if (!within) {
            within = menu->addMenu(QObject::tr("PMI views"));
            within->setObjectName(QStringLiteral("PMIViews"));
            within->setToolTipsVisible(true);
        }
        bool in = true;
        for (auto& one : those) {
            auto c = freecad_cast<PMI::Callout*>(one.getObject());
            in = in && c && c->inView(view);
        }
        QAction* act = within->addAction(QString::fromUtf8(view->Label.getValue()));
        act->setCheckable(true);
        act->setChecked(in);
        act->setToolTip(QObject::tr("Shown in this PMI view, and on a drawing made of it"));
        App::DocumentObjectT where(view);
        QObject::connect(act, &QAction::triggered, [those, where, in] {
            auto view = freecad_cast<PMI::View*>(where.getObject());
            if (!view) {
                return;
            }
            Gui::Command::openCommand(in ? QT_TRANSLATE_NOOP("Command", "Take out of PMI view")
                                         : QT_TRANSLATE_NOOP("Command", "Put into PMI view"));
            const std::string to = view->getFullName(true);
            Gui::Command::doCommand(Gui::Command::Doc, "import PMI");
            for (auto& one : those) {
                auto c = one.getObject();
                if (!c) {
                    continue;
                }
                const std::string name = c->getFullName(true);
                Gui::Command::doCommand(Gui::Command::Doc, "PMI.%s(%s, [%s])",
                                        in ? "hide" : "show", to.c_str(), name.c_str());
            }
            Gui::Command::updateActive();
            Gui::Command::commitCommand();
        });
    }
    Gui::ViewerContext* viewer = currentViewer(doc);
    auto gdoc = Gui::Application::Instance->getDocument(doc);
    if (!viewer || !gdoc || callout->Views.getValues().empty()) {
        return;
    }
    // Those it is in, to look at
    QMenu* sub = menu->addMenu(QObject::tr("Show PMI view"));
    sub->setObjectName(QStringLiteral("PMIShowView"));
    const PMI::View* now = activeIn(viewer);
    std::weak_ptr<const void> life = viewer->lifetime();
    for (auto obj : callout->Views.getValues()) {
        auto vp = freecad_cast<ViewProviderView*>(gdoc->getViewProvider(obj));
        if (!vp) {
            continue;
        }
        QAction* act = sub->addAction(QString::fromUtf8(obj->Label.getValue()));
        act->setCheckable(true);
        act->setChecked(now == obj);
        viewerOnly(act);
        QObject::connect(act, &QAction::triggered, [vp, viewer, life] {
            if (!life.expired()) {
                vp->toggleIn(viewer);
            }
        });
    }
    if (now) {
        auto vp = freecad_cast<ViewProviderView*>(gdoc->getViewProvider(
            const_cast<PMI::View*>(now)));
        QAction* act = sub->addAction(QObject::tr("Show all annotations"));
        viewerOnly(act);
        QObject::connect(act, &QAction::triggered, [vp, viewer, life] {
            if (vp && !life.expired() && activeIn(viewer) == vp->getObject()) {
                vp->toggleIn(viewer);
            }
        });
    }
    if (!Gui::ViewerContext::current()) {
        sub->addSeparator();
        QMenu* fresh = sub->addMenu(QObject::tr("In a new 3D view"));
        for (auto obj : callout->Views.getValues()) {
            auto vp = freecad_cast<ViewProviderView*>(gdoc->getViewProvider(obj));
            if (!vp) {
                continue;
            }
            QAction* act = fresh->addAction(QString::fromUtf8(obj->Label.getValue()));
            QObject::connect(act, &QAction::triggered, [vp] {
                vp->showInNewView();
            });
        }
    }
}

void ViewProviderView::updateData(const App::Property* prop)
{
    auto view = freecad_cast<PMI::View*>(getObject());
    // Only its camera turns the 3D views it is active in: the user may have
    // turned one since, and an edit of anything else leaves it there
    if (view
        && (prop == &view->Camera || prop == &view->Height || prop == &view->Perspective)) {
        turnEverywhere();
    }
    if (view && (prop == &view->Clip || prop == &view->ClipPlane)) {
        clipEverywhere();
    }
    if (view && (prop == &view->Clip || prop == &view->ClipPlane || prop == &view->Camera)) {
        TaskDlgClip::changed(view);
        TaskDlgLook::changed(view);
    }
    if (view && prop == &view->Objects) {
        relayerEverywhere();
    }
    ViewProviderDocumentObject::updateData(prop);
}
