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


#ifndef PMIGUI_VIEWPROVIDERVIEW_H
#define PMIGUI_VIEWPROVIDERVIEW_H

#include <fastsignals/signal.h>

#include <Gui/ViewProviderDocumentObject.h>

#include <Mod/PMI/PMIGlobal.h>

class QMenu;

namespace App
{
class Document;
}
namespace PMI
{
class AnnotationSet;
class Callout;
class View;
}

namespace Gui
{
class MDIView;
class View3DInventor;
class ViewerContext;
}

namespace PMIGui
{

/// The key of the active PMI view in a 3D view
static const char PMIVIEWKEY[] = "pmiview";

/** A PMI view (docs/GDandT.md sec 6.3). Made active in a view -- a desktop
 * 3D view, or a browser's view of a served document -- the camera is set
 * from it, its clipping applied, and only its annotations and its Objects
 * show there. Let go, the camera and clipping come back; everything shows
 * again. Each view keeps its own: two 3D views may show two PMI views side
 * by side, and what one hides the others do not.
 */
class PMIGuiExport ViewProviderView: public Gui::ViewProviderDocumentObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(PMIGui::ViewProviderView);

public:
    ViewProviderView();
    ~ViewProviderView() override;

    void attach(App::DocumentObject* obj) override;
    void updateData(const App::Property* prop) override;
    /** Its eye in the tree, and Space. While a PMI view is active in the 3D
     * view in front these are of that 3D view alone, by its layer: nothing
     * of the document changes, and letting go forgets them. With none
     * active they are the document's Visibility. That itself changed, by a
     * script or an undo, is the document's in either case.
     */
    bool isShow() const override;
    void show() override;
    void hide() override;
    bool iconMouseEvent(QMouseEvent* event, const QByteArray& tag) override;
    /** Its eye with no PMI view active (register 1127). Switched on, each
     * annotation in it is shown, one hidden by hand too. Switched off, each
     * is hidden that no other view with its eye on has. Never the camera
     * (the user, 2026-12-25): that turns when a view is made active, or by
     * "Go to saved camera" in its menu. Its clipping and its Objects are for
     * the active view alone. Not at an undo, nor while a document is opened.
     */
    void onChanged(const App::Property* prop) override;
    std::vector<std::string> getDisplayModes() const override;
    void setDisplayMode(const char* mode) override;
    bool doubleClicked() override;
    void setupContextMenu(QMenu* menu, QObject* receiver, const char* member) override;
    /// In edit, where it cuts the part open is set in the 3D view (register
    /// 1306, TaskClip)
    bool setEdit(int ModNum) override;
    void unsetEdit(int ModNum) override;
    /// Itself, another PMI view or an annotation: with itself its edit ends
    bool acceptDeletionInEdit(const App::DocumentObject* obj) override;
    void makeWayForDeletion(const std::vector<App::DocumentObject*>& objs) override;
    bool onDelete(const std::vector<std::string>& subs) override;
    /// Removed by any way (an undo of its creation, removeObject, its
    /// set's deletion), not only Std_Delete: the views it is active in get
    /// their cameras, clipping and callouts back
    void beforeDelete() override;

    /** The annotations that are in it stand under it in the tree (register
     * 1127), one in several views under each. They stay members of the set:
     * dropped here one is put into the view and leaves nothing -- not the
     * set, not another view it is dragged from -- and dragged out it leaves
     * this view alone.
     */
    std::vector<App::DocumentObject*> claimChildren() const override;
    bool canDropObjects() const override
    {
        return true;
    }
    bool canDropObject(App::DocumentObject* obj) const override;
    /// Not dragged from where it was: a group lets go of what is dragged
    /// from it, and the annotation would be in no set
    bool canDragAndDropObject(App::DocumentObject* obj) const override;
    void dropObject(App::DocumentObject* obj) override;
    /// Nor dragged from here: a Body refuses a drag from one of its members
    /// to another. Dropped on the set it is taken out of the view its line
    /// stood under (ViewProviderAnnotationSet::dropObjectEx())
    bool canDragObjects() const override
    {
        return false;
    }
    /// The views under which the lines of \a callout stand that are being
    /// dropped in the tree
    static std::vector<PMI::View*> draggedFrom(const App::DocumentObject* callout);
    /// Whether \a obj, a PMI view or an annotation, shows in the 3D view in
    /// front where a PMI view is active there: 1 or 0; -1 where none is
    static int seen(const App::DocumentObject* obj);
    /// Shown or hidden there; false, and nothing done, where none is active.
    /// A view beside the active one with its annotations, by the same rule as
    /// its eye has: hidden only what no other view that is on has
    static bool see(const App::DocumentObject* obj, bool on);
    /// The eyes of \a doc's PMI views and annotations drawn again: another
    /// PMI view is active, or another 3D view in front
    static void redrawEyes(const App::Document* doc);
    /// The tree told of the annotations now under the views of \a set
    static void regroup(const PMI::AnnotationSet* set);
    /// For the context menu: the annotations selected in the tree under a
    /// PMI view taken out of that one
    static void addRemoveFromView(QMenu* menu, const PMI::Callout* callout);
    /// The camera of \a mdi written to the PMI view named \a var in the
    /// command's Python: where it looks from, perspective, height
    static void writeCamera(const std::string& var, const Gui::View3DInventor* mdi);
    /// Write \a seen as the PartSeenAt of the view \a var, none if null
    static void writeSeenAt(const std::string& var, const Base::Placement* seen);
    /// Where the coordinates of \a part's annotations are seen in \a mdi
    /// (Api::spaceAt()) put into \a seen: as what is selected of it was picked,
    /// which may be through a link; else as the active Body is; else where the
    /// part itself shows, or at the one link to it that does. False if none of
    /// these says it
    static bool whereSeen(const Gui::MDIView* mdi, App::DocumentObject* part,
                          Base::Placement& seen);
    /// The camera of the 3D view in front made this one's, and where its part
    /// is seen there, one undo step
    void saveCurrentCamera();
    /// The camera of \a mdi, as one undo step named \a step
    void saveCamera(const Gui::View3DInventor* mdi, const char* step);

private:
    /// Its eye put off by hand, with a click or a command: where some of its
    /// annotations stay, since another view with its eye on has them, that is
    /// said, once the click or the command is through (register 1256)
    void sayWhatStays() const;
    void letGo();
    /// The annotations' eyes after its own
    void showMembers(bool on);
    bool _on = true;

public:
    QIcon getIcon() const override;

    /// The PMI view active in the view \a doc is looked at through now --
    /// a browser's while its request runs (Gui::ViewerScope), else the
    /// document's active 3D view -- or null
    static const PMI::View* active(const App::Document* doc);
    /// The PMI view active in \a viewer, or null
    static const PMI::View* activeIn(const Gui::ViewerContext* viewer);
    /// The view \a doc is looked at through now (see active())
    static Gui::ViewerContext* currentViewer(const App::Document* doc);
    /// What each view \a doc's PMI views are active in hides, made again:
    /// an annotation added, or taken into or out of a view
    static void relayerAll(const App::Document* doc);
    /// The menu of the PMI views \a callout is in, for its context menu:
    /// each made active or let go in the view the menu was opened in; on
    /// the desktop, each also in a new 3D view
    static void addViewsMenu(QMenu* menu, const PMI::Callout* callout);

    /// Make it active in \a viewer, or let it go there when it is already
    void toggleIn(Gui::ViewerContext* viewer);
    /// Make it active in a new 3D view of the document, placed as an
    /// additional view is (a split by default), named after it
    Gui::View3DInventor* showInNewView();
    /// Whether a double click opens a new 3D view (preferences, PMI)
    static bool newViewOnDoubleClick();

private:
    void activateIn(Gui::ViewerContext* viewer);
    void deactivateIn(Gui::ViewerContext* viewer);
    /// The desktop 3D views' active objects, followed: made active where
    /// one names it now, let go where none names it any more
    void follow();
    /// The camera, or the clipping, set again where this view is active
    void turnEverywhere();
    void clipEverywhere();
    void relayerEverywhere();

    fastsignals::scoped_connection _connActivated;
};

}  // namespace PMIGui

#endif  // PMIGUI_VIEWPROVIDERVIEW_H
