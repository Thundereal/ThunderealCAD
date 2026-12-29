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

#ifndef PMIGUI_VIEWPROVIDERCALLOUT_H
#define PMIGUI_VIEWPROVIDERCALLOUT_H

#include <memory>
#include <vector>
#include <gp_Ax3.hxx>
#include <Inventor/SbMatrix.h>
#include <Inventor/SbVec2s.h>
#include <App/DocumentObserver.h>
#include <Base/Placement.h>
#include <Gui/TreeItemText.h>
#include <Gui/ViewProviderDocumentObject.h>
#include <Gui/ViewProviderDocumentObjectGroup.h>

#include <Mod/PMI/PMIGlobal.h>

class SoCoordinate3;
class SoDrawStyle;
class SoIndexedFaceSet;
class SoIndexedLineSet;
class SoMaterial;
class SoSeparator;
class SoGroup;
class SoSwitch;
class QMenu;

namespace PMI
{
class Callout;
class Datum;
}
class TopoDS_Shape;

namespace PMIGui
{

/** Draws what Coin needs from a shape: its free edges as lines, its faces
 * filled and rimmed by a hairline -- a callout's strokes and fills
 * (docs/GDandT.md sec 6.5)
 */
class PMIGuiExport ShapeLines
{
public:
    ShapeLines();
    ~ShapeLines();
    SoSeparator* root() const
    {
        return _root;
    }
    void set(const TopoDS_Shape& shape);
    /// The edges of \a shape's faces, followed within \a deflection: a
    /// model's faces outlined, curved edges and all
    void setOutline(const TopoDS_Shape& shape, double deflection);
    void setColor(float r, float g, float b);
    void setLineWidth(float w);
    void setDashed(bool dashed);
    void color(float& r, float& g, float& b) const;
    float lineWidth() const;

private:
    SoSeparator* _root;
    SoMaterial* _material;
    SoDrawStyle* _style;
    SoCoordinate3* _lineCoords;
    SoIndexedLineSet* _lines;
    SoCoordinate3* _faceCoords;
    SoIndexedFaceSet* _faces;
    SoCoordinate3* _rimCoords;
    SoIndexedLineSet* _rims;
};

/** A tolerance, a datum, a dimension, a note: its Presentation, on top of
 * the model, coloured by its condition -- remapped amber, broken and
 * invalid red
 */
class PMIGuiExport ViewProviderCallout: public Gui::ViewProviderDocumentObject,
                                        public Gui::TreeItemText
{
    PROPERTY_HEADER_WITH_OVERRIDE(PMIGui::ViewProviderCallout);

public:
    ViewProviderCallout();
    ~ViewProviderCallout() override;

    App::PropertyColor Color;
    App::PropertyFloatConstraint LineWidth;

    void attach(App::DocumentObject* obj) override;
    void updateData(const App::Property* prop) override;
    void onChanged(const App::Property* prop) override;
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
    /// A colour stored as the default of before is the default of now
    void finishRestoring() override;
    std::vector<std::string> getDisplayModes() const override;
    void setDisplayMode(const char* mode) override;
    QIcon getIcon() const override;
    /// A datum, "Datum A", and a target, "A1", until the user names them
    QString treeItemText() const override;
    /** A datum's targets stand under it (register 1387). One dropped on
     * another datum is that one's; any other thing a datum refuses.
     */
    std::vector<App::DocumentObject*> claimChildren() const override;
    bool canDropObjects() const override;
    bool canDropObject(App::DocumentObject* obj) const override;
    /// Not dragged from where it was: a datum lets go of what is dropped
    /// elsewhere by itself, and the group keeps it
    bool canDragAndDropObject(App::DocumentObject* obj) const override;
    void dropObject(App::DocumentObject* obj) override;
    /// The targets the tree is dropping, \a obj the first of them, made
    /// targets of \a datum, or of a new one: all at once
    static void moveDropped(App::DocumentObject* obj, const PMI::Datum* datum);
    bool useNewSelectionModel() const override
    {
        return true;
    }
    /// An annotation is edited in its panel, TaskDlgCallout: a geometric
    /// tolerance's has the frame builder too
    bool setEdit(int ModNum) override;
    void unsetEdit(int ModNum) override;
    /// Opens the panel. With another annotation's panel up, that panel goes
    /// on to this one (TaskDlgCallout::setObject()); any other panel stays,
    /// and this is refused. A double click in a 3D view on the annotation
    /// comes here as well
    bool doubleClicked() override;
    /// The next setEdit() is of an annotation its command has just made and
    /// whose step is still open: the panel goes on in that step
    static void editAsMade(bool made);
    /// Reattach (register 975), from the menu: the panel opened as by a
    /// double click, waiting at once for the pick of what the annotation is
    /// to be on -- of its missing side first
    bool reattach();
    /// While its panel is up (register 974): pressed on its strokes with the
    /// left button and dragged, it moves in its own plane, the stroke staying
    /// under the pointer. What it is stacked with goes along, its automatic
    /// position is off from then on, and all of it is part of the panel's
    /// undo step. A click without a drag moves nothing and selects it, with
    /// Ctrl beside what is selected or out of it (register 1240)
    bool mouseButtonPressed(int button, bool pressed, const SbVec2s& cursorPos,
                            const Gui::ViewerContext* viewer) override;
    bool mouseMove(const SbVec2s& cursorPos, Gui::ViewerContext* viewer) override;
    /// In edit it is lit and selected by the view as any other: passed over,
    /// as the view does with what is in edit, the face behind it was (register
    /// 1240). Not while its panel waits for a pick, which is for what it covers
    bool isEditingPickSelectable(const std::string& subname) const override;
    /// With its panel up annotations may be deleted, this one too: the panel
    /// goes on to the next one first (register 1241)
    bool acceptDeletionInEdit(const App::DocumentObject* obj) override;
    void makeWayForDeletion(const std::vector<App::DocumentObject*>& objs) override;
    bool onDelete(const std::vector<std::string>& subs) override;
    /// Selected and nothing else, by the way through its part
    static void select(const App::DocumentObject* obj);
    /// The panel goes on to another annotation: no drag, nothing lit, the
    /// pointer as it was
    void letGo();
    /// Edited no more in \a viewer: its pointer and its navigation as before
    void unsetEditViewer(Gui::ViewerContext* viewer) override;
    /// The annotation whose Plane places \a callout: itself, or the one it is
    /// stacked or composed under, to the top (PMI::Callout's own placing)
    static PMI::Callout* placedBy(PMI::Callout* callout);
    /// The 3D view it is edited in, as it is turned now: right, up and toward
    /// the reader, in the annotation's own space. False without such a view
    bool presentView(gp_Ax3& frame, const Base::Placement* seen = nullptr) const;
    /// The way to the reader now, in the part's coordinates, for
    /// Callout::Reader: that of the PMI view active in the 3D view, else of
    /// the 3D view. Zero without either
    /// -- a pick may have come through a link, where no annotation is drawn:
    /// \a seen is where its coordinates were seen by it (PMI::Api::spaceAt)
    Base::Vector3d readerNow(const Base::Placement* seen = nullptr) const;
    /// The icon of an annotation's kind, by its name in the resources
    static const char* iconName(const App::DocumentObject* obj);
    /// \a obj, an annotation, drawn again after a change of it, and with it
    /// the annotations stacked under it, which take their plane and place
    /// from it. Nothing else of the document is recomputed
    static void redraw(App::DocumentObject* obj);

    void beforeDelete() override;
    /// Taken into or out of a PMI view, or made: what each view a PMI view
    /// is active in hides is made again (sec 6.3)
    void refilter();
    /// With the PMI views it is in, each to be made active from here
    void setupContextMenu(QMenu* menu, QObject* receiver, const char* member) override;

    /// How it is lit: not, as what the pointer is over -- the
    /// pre-selection's colour -- or as what is selected -- the selection's
    enum class Light
    {
        None,
        Hovered,
        Selected
    };
    /// Without a PMI view it was in it is as it was, in one view less: no
    /// question is asked on deleting that
    bool canDelete(App::DocumentObject* obj) const override;

    /// Cross-highlighting (sec 6.5): its faces outlined, while it is
    /// selected or preselected, in the colour of which
    void showFaces(Light how);
    /// Lit: a PMI view it is in is picked in the tree, or under the pointer
    void setLit(Light how);
    Light lit() const
    {
        return _lit;
    }
    /// The pointer is over its strokes while it is edited, where the view may
    /// light nothing of it: it lights itself, unless the view does
    void setHovered(bool on);
    /// The view lights it, selected or under the pointer: it is then drawn in
    /// its own colour, which the view makes its highlight distinct from. Lit
    /// by itself as well it would come out in a third (register 1211)
    void setLitByView(bool on);

private:
    void refresh();
    /// Presentation's parts that turn to read upright (PMI::Callout::
    /// UprightAt), each in its own frame under a node that mirrors it per
    /// frame as the view needs, the way a sketch's datum label turns
    void setUprights(std::size_t count);
    ShapeLines _drawing;
    SoSeparator* _turning = nullptr;
    std::vector<std::unique_ptr<ShapeLines>> _uprights;
    ShapeLines _outline;
    /// What is taken of its faces -- an axis, a centre plane, a point --
    /// dashed, beside the outline and while it is shown
    ShapeLines _derived;
    SoGroup* _body = nullptr;
    SoSwitch* _cross = nullptr;
    Light _lit = Light::None;
    Light _outlined = Light::None;
    /// Its colour: the one set, or the one of a state to look at
    Base::Color ownColor() const;
    void colourOutline();
    bool _hovered = false;
    bool _litByView = false;
    /// How it lights itself: not at all where the view does
    Light litByItself() const;

    /// This one in edit and the panel gone on to another: that one, which
    /// the pointer is about; else null
    ViewProviderCallout* shown() const;
    /// This one in edit, the panel up: the annotation pressed on that is not
    /// the one shown. The one lit there, or this one, which the view does not
    /// light; null where the one shown has the press, or a pick waits, or a
    /// key says that more than one is being selected
    ViewProviderCallout* pressedOther(const SbVec2s& cursorPos,
                                      const Gui::ViewerContext* viewer) const;
    /// Whether the pointer at \a cursorPos is on its strokes, wherever that
    /// view shows it, through links too. \a space is given its own space in
    /// the view's at the place the pointer is on
    bool isUnder(const SbVec2s& cursorPos, const Gui::ViewerContext* viewer,
                 Base::Placement* space = nullptr) const;
    /// Its space in \a viewer where it is worked on: of the places it is
    /// shown at the one it was pressed or made at last, else the one its edit
    /// was opened through, else as for a PMI view (ViewProviderView::whereSeen())
    /// or the first
    bool seenIn(const Gui::ViewerContext* viewer, Base::Placement& space) const;
    /// Whether the pointer at \a cursorPos is on its strokes with its panel
    /// up: where a press takes it for a drag. \a space as isUnder()'s
    bool grips(const SbVec2s& cursorPos, const Gui::ViewerContext* viewer,
               Base::Placement* space = nullptr) const;

    /// The way to \a obj through its part, as the tree has it
    static App::SubObjectT pathTo(const App::DocumentObject* obj);
    /// A click on its strokes, a press and a release without a drag: what the
    /// view's own click does, which is off from the press on (SelectionOff)
    static void clicked(const App::SubObjectT& lit, bool toggles);

    /// The drag ended: whether it moved anything. The panel says what a move
    /// left (its automatic position off)
    bool endDrag();

    /** A view's selection off for as long as this lives, and as it was
     * again when it goes -- unless the view went first.
     *
     * The view's selection has a left button's release before any edit, and
     * over a face, an edge or another annotation it takes it for a click
     * there: that is selected, the edit never hears of the release, and the
     * annotation goes on following the pointer with no button down (register
     * 1111). Held by the drag from the press on the strokes on, so every way
     * the drag ends puts the selection back: the release, the edit's end by
     * OK, Cancel or from elsewhere, another view taking the edit, the
     * document closed.
     */
    class SelectionOff
    {
    public:
        explicit SelectionOff(Gui::ViewerContext* viewer);
        ~SelectionOff();
        SelectionOff(const SelectionOff&) = delete;
        SelectionOff& operator=(const SelectionOff&) = delete;

    private:
        Gui::ViewerContext* _viewer;
        std::weak_ptr<const void> _alive;
        bool _was;
    };

    /// The drag, from the press on its strokes to the release
    struct Drag
    {
        std::shared_ptr<SelectionOff> selection;  ///< the view picks nothing meanwhile
        bool pressed = false;        ///< the button is down on its strokes
        bool moving = false;         ///< and the pointer went far enough for a drag
        SbVec2s at;                  ///< where it was pressed, in the view
        App::SubObjectT lit;         ///< it, by the way the view has it: a click's
        bool toggles = false;        ///< pressed with Ctrl
        App::DocumentObjectT moved;  ///< the annotation whose Plane is moved
        Base::Placement plane;       ///< its Plane at the press
        Base::Placement world;       ///< the same plane as the view has it
        Base::Rotation toObject;     ///< a direction of the view in its own space
        Base::Vector3d from;         ///< the pointer on that plane at the press
    };
    Drag _drag;

    /// isUnder()'s: the places a view showed it at, and that view's scene then
    mutable std::vector<SbMatrix> _shownAt;
    mutable const SoNode* _shownIn = nullptr;
    mutable SbUniqueId _shownId = 0;
};

/** A toleranced feature as an object of its own, which files from before
 * the annotations held what they are on have: nothing for the faces
 * themselves, the derived axis, centre plane or point drawn dashed as
 * construction geometry (upstream's PMI_ConstructionGeometry). An
 * annotation draws its own while it is picked (ViewProviderCallout::
 * showFaces).
 */
class PMIGuiExport ViewProviderFeature: public Gui::ViewProviderDocumentObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(PMIGui::ViewProviderFeature);

public:
    ViewProviderFeature();
    ~ViewProviderFeature() override;

    void attach(App::DocumentObject* obj) override;
    void updateData(const App::Property* prop) override;
    std::vector<std::string> getDisplayModes() const override;
    void setDisplayMode(const char* mode) override;
    QIcon getIcon() const override;
    bool useNewSelectionModel() const override
    {
        return true;
    }

private:
    void refresh();
    ShapeLines _drawing;
};

/// The annotation set, a group: nothing is made active with it, a command
/// finds the set of the part it is used on (docs/GDandT.md sec 3)
class PMIGuiExport ViewProviderAnnotationSet: public Gui::ViewProviderDocumentObjectGroup
{
    PROPERTY_HEADER_WITH_OVERRIDE(PMIGui::ViewProviderAnnotationSet);

public:
    ViewProviderAnnotationSet();
    /** Its members but the annotations that are in a PMI view, which stand
     * under that (register 1127): one straight under the set is in none.
     * They are members all the same. Dropped here from a view one is taken
     * out of that view.
     */
    std::vector<App::DocumentObject*> claimChildren() const override;
    bool canDropObject(App::DocumentObject* obj) const override;
    bool canDragAndDropObject(App::DocumentObject* obj) const override;
    std::string dropObjectEx(App::DocumentObject* obj, App::DocumentObject* owner,
                             const char* subname,
                             const std::vector<std::string>& elements) override;
    QIcon getIcon() const override;

private:
    /// Taken out of the PMI views its dropped lines stood under
    void leaveViews(App::DocumentObject* obj);
};

}  // namespace PMIGui

#endif  // PMIGUI_VIEWPROVIDERCALLOUT_H
