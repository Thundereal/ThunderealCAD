// SPDX-License-Identifier: LGPL-2.1-or-later
/****************************************************************************
 *                                                                          *
 *   Copyright (c) 2025 Sayantan Deb <sayantandebin[at]gmail.com>           *
 *                                                                          *
 *   This file is part of FreeCAD.                                          *
 *                                                                          *
 *   FreeCAD is free software: you can redistribute it and/or modify it     *
 *   under the terms of the GNU Lesser General Public License as            *
 *   published by the Free Software Foundation, either version 2.1 of the   *
 *   License, or (at your option) any later version.                        *
 *                                                                          *
 *   FreeCAD is distributed in the hope that it will be useful, but         *
 *   WITHOUT ANY WARRANTY; without even the implied warranty of             *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU       *
 *   Lesser General Public License for more details.                        *
 *                                                                          *
 *   You should have received a copy of the GNU Lesser General Public       *
 *   License along with FreeCAD. If not, see                                *
 *   <https://www.gnu.org/licenses/>.                                       *
 *                                                                          *
 ***************************************************************************/

#pragma once

#include <functional>
#include <initializer_list>
#include <memory>
#include <optional>
#include <vector>

#include <QtCore/Qt>

#include <Inventor/fields/SoSFBool.h>
#include <Inventor/sensors/SoFieldSensor.h>
#include <Inventor/nodekits/SoBaseKit.h>
#include <Inventor/SbVec2s.h>
#include <Inventor/SbVec3f.h>
#include <Inventor/SbColor.h>
#include <QMetaObject>
#include <QString>

#include <Base/Color.h>
#include <Base/Matrix.h>
#include <Base/Placement.h>
#include <fastsignals/signal.h>
#include <Gui/DocumentObserver.h>
#include <Gui/InputHint.h>

#include <FCGlobal.h>

class SoBaseColor;
class SoDragger;
class SoCamera;
class SoEventCallback;
class SoInteractionKit;
class SoNode;
class SoScale;
class SoSwitch;
class SoSeparator;
class SoTransform;

namespace Gui
{
class QuantitySpinBox;
class SoLinearDragger;
class SoLinearDraggerContainer;
class SoRotationDragger;
class SoRotationDraggerContainer;
class ViewerContext;
class ViewProviderDragger;

struct GizmoPlacement
{
    SbVec3f pos;
    SbVec3f dir;
};

class GuiExport Gizmo
{
public:
    virtual ~Gizmo()
    {
        // a timer still to fire finds the handle gone, and the tool tip
        // forgets it
        *alive = false;
        dropTip();
        leaveDragScope();
    }
    virtual SoInteractionKit* initDragger() = 0;
    virtual void uninitDragger() = 0;

    virtual GizmoPlacement getDraggerPlacement() = 0;
    virtual void setDraggerPlacement(const SbVec3f& pos, const SbVec3f& dir) = 0;
    void setDraggerPlacement(const Base::Vector3d& pos, const Base::Vector3d& dir);

    /** Where the handle stands now, in its container's frame, and which way
     * it reaches from there: an arrow's foot and the way it points, a
     * rotation handle's knob and the way out from its axis (\a radial). Its
     * value's label goes beside it (docs/HandsOnQueue.md entry 241). None
     * before the handle is made.
     */
    struct HandleBase
    {
        SbVec3f point;
        SbVec3f direction;
        bool radial = false;
    };
    virtual std::optional<HandleBase> getHandleBase()
    {
        return std::nullopt;
    }

    virtual void setGeometryScale(float scale) = 0;
    /// The share of the view's smaller side a unit of the handle is drawn at,
    /// resolved each frame by whoever draws it (register 470, phase 2). A
    /// handle that cannot be sized so keeps setGeometryScale's.
    virtual void setViewShare(float share)
    {
        (void)share;
    }
    virtual void orientAlongCamera([[maybe_unused]] SoCamera* camera) {};
    /// What the gizmo has beside its dragger, put in the container after it:
    /// the node that hears the pointer over the handle. Made by initDragger().
    virtual SoNode* getExtraNode();
    bool isDelayedUpdateEnabled();

    double getMultFactor();
    double getAddFactor();

    bool getVisibility();

    /** @name What a value in the view asks of its handle
     * (Gui::OnViewValueSet, docs/OnViewValueEditing.md 3.1 to 3.3). A kind
     * of handle without one of these ignores it.
     */
    //@{
    /// Called when the pointer lets go of the handle, dragged or only clicked
    using ReleaseCallback = std::function<void(bool dragged)>;
    using MenuCallback = std::function<void()>;
    /// Draw the handle in its active colour while not dragged
    virtual void setHighlighted([[maybe_unused]] bool highlighted) {}
    virtual void setReleaseCallback([[maybe_unused]] ReleaseCallback callback) {}
    /** Whether letting go of the handle puts the focus in its spin box, the
     * way upstream has it (the default). A handle whose value is typed in
     * the view keeps the focus in the view instead.
     */
    virtual void setFocusBoxOnRelease([[maybe_unused]] bool focus) {}
    /// The handle's own colour; none for the theme's
    virtual void setColor([[maybe_unused]] const std::optional<Base::Color>& color) {}
    /** Lit as a shape is under the pointer: View/HighlightColor, made
     * distinct from the handle's own colour where the two are close
     * (docs/HandsOnQueue.md entry 144); it wins over the highlighted state
     * above, View/SelectionColor, as on a shape (entry 196)
     */
    virtual void setPreselected([[maybe_unused]] bool preselected) {}
    /** Told when the pointer comes onto the handle and leaves it. A press on
     * the handle tells it left, though the pointer stays: the click shows
     * the handle selected (the user, 2026-10-20: "when click to select the
     * handle, its highlight should change from hover to selection"); it is
     * told on again once the pointer has left and come back.
     */
    using HoverCallback = std::function<void(bool over)>;
    void setHoverCallback(HoverCallback callback)
    {
        hoverCallback = std::move(callback);
    }
    /** A right click on the handle calls \a callback -- which opens its
     * value's menu -- and the pointer over it shows \a toolTip (entry 135,
     * the reporter 2026-10-15 11:30: "show tooltip on hover the arrow to
     * hint right click for context menu"). Null for neither.
     */
    void setMenu(MenuCallback callback, const QString& toolTip = QString());
    /** A tip waiting to show, of the handle the pointer rests on, does not,
     * and one up hides: any press, and a context menu (339, the user: "the
     * tooltip of the handle shows a bit later behind the menu. so the fix,
     * cancel tooltip timer with any mouse click"). The pointer's next rest
     * on a handle shows its tip as ever.
     */
    static void cancelTip();
    /** The tool tip alone, the menu kept -- its value's text leads it and
     * changes with the value (entry 241 (d)); a tip showing it now shows
     * the new text
     */
    void setMenuToolTip(const QString& toolTip);
    /// The pointer is over the handle, as the scene last said
    bool isHovered() const
    {
        return hovered;
    }
    /// The hint the pointer over the handle shows
    const QString& getMenuToolTip() const
    {
        return menuToolTip;
    }
    /// The menu's callback, for a right click taken before the scene sees it
    void openMenu()
    {
        if (menuCallback) {
            menuCallback();
        }
    }
    /** Hidden by the view's "Show handles" (OnViewValueSet::setHandlesShown,
     * docs/OnViewValueEditing.md 8.5), whatever the owner's setVisibility()
     * says; shown again as the owner has it
     */
    virtual void setHiddenInView(bool hidden)
    {
        hiddenInView = hidden;
    }
    //@}

    /** @name A drag as one undo step (entry 136)
     * The handle says when a drag starts, finishes, or is cancelled -- by
     * Esc or another mouse button while it lasts (the reporter, 2026-10-15
     * 09:58: "when dragging, any other button click, or esc shall cancel and
     * restore to before the drag"). The owner holds one transaction for it.
     * Moved: the handle moved in the drag, its value set -- a label beside
     * it follows (entry 241).
     */
    //@{
    enum class DragEvent
    {
        Started,
        Moved,
        Finished,
        Cancelled,
    };
    using DragCallback = std::function<void(DragEvent)>;
    void setDragCallback(DragCallback callback)
    {
        dragCallback = std::move(callback);
    }
    bool isDragging() const
    {
        return dragging && !dragCancelled;
    }
    /** What a drag writes, given the value the pointer gives: SIGNED, as
     * travelled from the start, negative once past it -- before the turn
     * is taken from it and before the box's range -- so that what \a filter
     * returns carries the turn with it: a negative one turns the feature
     * (reverseIfPast()), a positive one does not. OnViewValueSet holds a
     * drag at its last working state with it while the pointer is past one
     * that failed, the value and the turn together (docs/HandsOnQueue.md
     * entry 191; a held length given back without its turn was a shape
     * that never recomputed as working, 2026-11-29).
     */
    using ValueFilter = std::function<double(double)>;
    void setValueFilter(ValueFilter filter)
    {
        valueFilter = std::move(filter);
    }
    /// The value back to where the drag began; the rest of the drag changes
    /// nothing
    virtual void cancelDrag() {}
    //@}

    /** @name The step a drag snaps to (docs/OnViewValueEditing.md 8.9)
     * A plain drag snaps to the step, the fine snap modifier held to a tenth
     * of it; with "Snap to the step" off (GizmoContainer::
     * isCoarseSnapEnabled()) it moves by a tenth of the step from where it
     * began. The step is the preference's (MiscParams LinearDragStep,
     * AngularDragStep), a length handle's following the view's zoom while
     * that is 0, or the handle's own (LinearGizmo::setValueStep()), which
     * no preference changes. The view's top row shows and takes it
     * (OnViewValueSet).
     */
    //@{
    enum class StepKind
    {
        Length,
        Angle,
        /// the handle's own step, in its value's units: not the user's to set
        Own,
    };
    virtual StepKind stepKind() const
    {
        return StepKind::Length;
    }
    /// The step now, in the value's units (mm and deg for the preferences')
    virtual double dragStep() const
    {
        return 1.0;
    }
    /// A length step that follows the zoom: no step set in the preferences
    virtual bool stepFollowsZoom() const
    {
        return false;
    }
    /// Told when the step changes with no preference changed: the zoom
    /// moved a step that follows it
    void setStepListener(std::function<void()> listener)
    {
        stepListener = std::move(listener);
    }
    //@}

    /** @name Reverse by dragging past the start (entry 170, the reporter
     * 2026-10-18 12:10: "support auto reverse on drag beyond")
     * A drag that goes back past the value's zero calls \a callback, which
     * turns the feature the other way (its Reversed) and says whether it
     * did; the value then grows again the other way instead of stopping at
     * its minimum, and dragging back past the start turns it back. While a
     * drag has turned it (isTurnedInDrag()), the owner leaves the handle
     * where it is -- a handle moved or turned under the pointer would read
     * the drag the other way round -- and \a replace, called when the drag
     * ends, puts it where the feature now has it. A cancelled drag turns
     * the feature back. Null for a value with nothing to reverse.
     */
    //@{
    using ReverseCallback = std::function<bool()>;
    void setReverseCallback(ReverseCallback callback, std::function<void()> replace)
    {
        reverseCallback = std::move(callback);
        replaceCallback = std::move(replace);
    }
    bool isTurnedInDrag() const
    {
        return dragging && reversedInDrag;
    }
    /** The feature turned the other way, as a drag past the start turns it,
     * for a turn to be given back: the hold putting back the last working
     * state (OnViewValueSet). In a drag the turn is the drag's own, and the
     * handle stays where it is; outside one \a replace puts it where the
     * feature now has it. False where the feature cannot turn now.
     */
    bool toggleTurn();
    /// Whether a drag past the start turns the feature (setReverseCallback()).
    /// The value of a handle that never does has its sign itself
    bool canTurn() const
    {
        return static_cast<bool>(reverseCallback);
    }
    //@}

protected:
    /// What the pointer is over or not: the handle's own geometry. Made by
    /// initDragger(), and put in the container after the dragger.
    void buildEventNode(SoNode* own);
    void releaseEventNode();
    static void eventNodeCallback(void* data, SoEventCallback* cb);

    SoEventCallback* eventNode = nullptr;
    SoNode* ownNode = nullptr;
    MenuCallback menuCallback;
    QString menuToolTip;
    bool menuPressed = false;
    bool hovered = false;
    /// Pressed on while hovered: no hover until the pointer leaves
    bool hoverHeld = false;
    /// The press on the handle (its dragger's start): the hover dropped
    void pressedOn();
    HoverCallback hoverCallback;
    /// Bumped at each change of hovered: a timer of an older one does nothing
    int hoverSerial = 0;
    std::shared_ptr<bool> alive = std::make_shared<bool>(true);
    /// The pointer over the handle or not: Qt's tool tip shows its hint
    /// while it is, and a moment after it is off, as a thin arrow's pick
    /// misses now and then (entry 141)
    void setHovered(bool over);
    /** The pointer moved over the handle, or in its drag, at viewport pixel
     * \a pos: a tip up hides, and comes back -- with the value as it is
     * then -- once the pointer rests, as an ordinary tool tip does (entry
     * 241 (d), the reporter 2026-11-02: "Tooltips text update as dragging
     * ... hide with some timer when mouse move and reappear with some timer
     * when mouse stop"). Qt asks for no tip while a button is down.
     */
    void restTip(const SbVec2s& pos);
    int tipSerial = 0;
    /// No longer the handle whose hint shows; its tip hidden
    void dropTip();
    /// The view with no widget -- a browser's -- this handle's hint was
    /// given to (ViewerContext::setHint), and that view's lifetime
    ViewerContext* hintView = nullptr;
    std::weak_ptr<const void> hintViewLife;
    void dropViewHint();

    DragCallback dragCallback;
    ValueFilter valueFilter;
    std::function<void()> stepListener;
    /** \a value as the drag gives it, snapped: to the step, to a tenth of
     * it with the fine snap modifier held -- as is, with snapping off
     */
    double snapToDragStep(double value, SoDragger* dragger) const;
    /** The drag's scope (Gui::DragInProgress): entered as a drag begins,
     * left once as it ends or the handle goes while dragged. What must not
     * move the view under the pointer -- the Report view's pop -- waits
     * for it to end.
     */
    void enterDragScope();
    void leaveDragScope();
    bool inDragScope = false;
    bool dragging = false;
    bool dragCancelled = false;
    void notifyDrag(DragEvent event)
    {
        if (dragCallback) {
            dragCallback(event);
        }
    }
    /// For the dragger's other events: Esc or another button cancels the drag
    static void otherDragEvent(void* data, SoDragger* dragger);

    ReverseCallback reverseCallback;
    std::function<void()> replaceCallback;
    /// The feature turned by this drag, past its start
    bool reversedInDrag = false;
    /** \a value as dragged, from the start: past zero the feature is turned
     * (or turned back) and the value is given back the other way round
     */
    double reverseIfPast(double value);
    /// The drag's end: the feature turned back if \a cancelled, and the
    /// handle put where the feature has it; true if it had turned the feature
    bool endReverse(bool cancelled);

protected:
    double multFactor = 1.0f;
    double addFactor = 0.0f;

    QuantitySpinBox* property = nullptr;
    double initialValue;

    bool visible = true;
    bool hiddenInView = false;
};

enum class LinearDraggerStyle
{
    Arrow,
    Sphere,
};

class GuiExport LinearGizmo: public Gizmo
{
public:
    using ClickCallback = std::function<void()>;

    LinearGizmo(QuantitySpinBox* property);
    /// Lets go of its spin box: a box may outlive a gizmo taken out early
    ~LinearGizmo() override;

    SoInteractionKit* initDragger() override;
    void uninitDragger() override;

    void updateColorTheme();

    // Returns the position and rotation of the base of the dragger
    GizmoPlacement getDraggerPlacement() override;
    void setDraggerPlacement(const SbVec3f& pos, const SbVec3f& dir) override;
    std::optional<HandleBase> getHandleBase() override;
    void reverseDir();
    // Returns the drag distance from the base of the feature
    double getDragLength();
    void setDragLength(double dragLength);
    void setGeometryScale(float scale) override;
    void setViewShare(float share) override;
    SoLinearDraggerContainer* getDraggerContainer();
    void setProperty(QuantitySpinBox* property);
    void setMultFactor(const double val);
    void setAddFactor(const double val);
    void setDraggerStyle(LinearDraggerStyle style);
    /** The step a drag snaps to, whatever the zoom and the preferences: for
     * a value that is not a length -- a surface's weight -- whose steps the
     * view's scale (powers of ten of a millimetre) does not suit. None for
     * the preference's, or the zoom's.
     */
    void setValueStep(std::optional<double> step);
    /** For a length that is small beside what it is set on -- a fit's
     * tolerance (register 1260): the handle travels a power of ten times the
     * value, by \a size, that of the thing in mm: 10 below 50, 100 below 500,
     * 1000 from there on, and less where the handle would stand more than
     * half of \a size out. Its step is the zoom's divided by that, never the
     * typed one, which is for lengths. The gear holds through a drag and
     * after it, and is chosen again once the value is set otherwise, or the
     * size is another. To be called whenever the handle is placed.
     */
    void setGear(double size);
    StepKind stepKind() const override;
    double dragStep() const override;
    bool stepFollowsZoom() const override;
    void setClickCallback(ClickCallback callback);
    void setReleaseCallback(ReleaseCallback callback) override;
    void setVisibility(bool visible);
    void setHiddenInView(bool hidden) override;
    /** Draw the handle in its active colour while not dragged: the handle
     * that takes typed values (docs/OnViewValueEditing.md 3.2).
     */
    void setHighlighted(bool highlighted) override;
    void setFocusBoxOnRelease(bool focus) override;
    void cancelDrag() override;
    void setPreselected(bool preselected) override;

    /// The handle's own colour; none for the theme's
    void setColor(const std::optional<Base::Color>& color) override;

private:
    /** The pointer measured on the arrow's line as it stood at the drag's
     * start, in world coordinates -- not in the dragger's own frame, which
     * moves with the translation written into it. A drag writes that
     * translation itself (the value, reversed past the start, clamped,
     * held) and so does a value written back into the box under it
     * (docs/HandsOnQueue.md entry 191); measured in the dragger's frame,
     * each such write moved what the following moves were measured from,
     * and where a drag ended turned on how long its recomputes took.
     */
    struct DragFrame
    {
        SbVec3f start;
        SbVec3f axis;
        /// world length of the dragger's unit along the axis
        float unit = 0.0F;
        bool valid = false;
    } dragFrame;
    void startDragFrame();
    /// The pointer's increments from the drag's start on that line, in the
    /// dragger's own rounding (SoLinearDragger::roundTranslation); none
    /// without a frame
    std::optional<int> pointerIncrements();

    bool preselected = false;
    SoLinearDragger* dragger = nullptr;
    SoLinearDraggerContainer* draggerContainer = nullptr;
    std::optional<Base::Color> ownColor;
    QMetaObject::Connection quantityChangedConnection;
    QMetaObject::Connection formulaDialogConnection;
    LinearDraggerStyle draggerStyle = LinearDraggerStyle::Arrow;
    std::optional<double> valueStep;
    /// setGear(): the size it was chosen for, 0 without one, and the value
    double gearSize = 0.0;
    double gearedValue = 0.0;
    float geometryScale = 1.0F;
    /// The step the zoom gives: the power of ten the handle's scale is in
    double zoomStep() const;
    /// The dragger's increment: a tenth of the step, so that a drag moves
    /// no coarser than the fine snap
    void applyStep();
    bool hasDragged = false;
    bool highlighted = false;
    bool focusBoxOnRelease = true;
    ClickCallback clickCallback;
    ReleaseCallback releaseCallback;

    void draggingStarted();
    void draggingFinished();
    void draggingContinued();

    using inherited = Gizmo;
};

class GuiExport RotationGizmo: public Gizmo
{
public:
    using ClickCallback = std::function<void()>;

    RotationGizmo(QuantitySpinBox* property);
    ~RotationGizmo() override;

    SoInteractionKit* initDragger() override;
    void uninitDragger() override;

    void updateColorTheme();

    // Distance between the linear gizmo base and rotation gizmo
    double sepDistance = 0;
    // Controls if the gizmo is automatically rotated around the pointer in the
    // to always face the camera
    bool automaticOrientation = false;

    // Returns the position and rotation of the base of the dragger
    GizmoPlacement getDraggerPlacement() override;
    void setDraggerPlacement(const SbVec3f& pos, const SbVec3f& dir) override;
    std::optional<HandleBase> getHandleBase() override;
    void reverseDir();
    // The two gizmos are separated by sepDistance units
    void placeOverLinearGizmo(LinearGizmo* gizmo);
    void placeBelowLinearGizmo(LinearGizmo* gizmo);
    // Returns the rotation angle wrt the normal axis
    double getRotAngle();
    void setRotAngle(double angle);
    void setGeometryScale(float scale) override;
    StepKind stepKind() const override
    {
        return StepKind::Angle;
    }
    double dragStep() const override;
    SoRotationDraggerContainer* getDraggerContainer();
    void orientAlongCamera(SoCamera* camera) override;
    void setProperty(QuantitySpinBox* property);
    void setMultFactor(const double val);
    void setAddFactor(const double val);
    void setClickCallback(ClickCallback callback);
    void setVisibility(bool visible);
    void setHiddenInView(bool hidden) override;

    /// As a linear handle's (an angle typed in the view, a chamfer's), but
    /// with no root button: its value's menu is opened from another handle
    /// of its edge, or by Space
    void setHighlighted(bool highlighted) override;
    void setReleaseCallback(ReleaseCallback callback) override;
    void setFocusBoxOnRelease(bool focus) override;
    void cancelDrag() override;
    void setColor(const std::optional<Base::Color>& color) override;
    void setPreselected(bool preselected) override;

private:
    /** The pointer measured about the axis as it stood at the drag's start,
     * in world coordinates, as a linear handle's (LinearGizmo::dragFrame):
     * the dragger's own frame turns with the rotation written into it, the
     * angle reversed past the start, clamped, held, or written back under
     * it (docs/HandsOnQueue.md entries 170, 191)
     */
    struct DragFrame
    {
        SbVec3f center;
        SbVec3f axis;
        /// the starting point's direction from the axis, in its plane
        SbVec3f start;
        bool valid = false;
    } dragFrame;
    void startDragFrame();
    /// The pointer's increments from the drag's start about that axis, in
    /// the dragger's own rounding (SoRotationDragger::roundIncrement)
    std::optional<int> pointerIncrements();

    bool preselected = false;
    SoRotationDragger* dragger = nullptr;
    SoRotationDraggerContainer* draggerContainer = nullptr;
    SoFieldSensor translationSensor;
    LinearGizmo* linearGizmo = nullptr;
    QMetaObject::Connection quantityChangedConnection;
    QMetaObject::Connection formulaDialogConnection;
    double lastDragOffset = 0.0;
    bool hasDragged = false;
    bool highlighted = false;
    bool focusBoxOnRelease = true;
    std::optional<Base::Color> ownColor;
    ClickCallback clickCallback;
    ReleaseCallback releaseCallback;

    void draggingStarted();
    void draggingFinished();
    void draggingContinued();
    static void translationSensorCB(void* data, SoSensor* sensor);

    using inherited = Gizmo;
};

class GuiExport DirectedRotationGizmo: public RotationGizmo
{
public:
    DirectedRotationGizmo(QuantitySpinBox* property);

    SoInteractionKit* initDragger() override;

    void flipArrow();

private:
    using inherited = RotationGizmo;
};

class GuiExport RadialGizmo: public RotationGizmo
{
public:
    RadialGizmo(QuantitySpinBox* property);

    SoInteractionKit* initDragger() override;

    void updateColorTheme();

    void setRadius(float radius);
    void flipArrow();

private:
    using inherited = RotationGizmo;
};

class GuiExport GizmoContainer: public SoBaseKit
{
    SO_KIT_HEADER(GizmoContainer);
    SO_KIT_CATALOG_ENTRY_HEADER(annotation);
    SO_KIT_CATALOG_ENTRY_HEADER(pickStyle);
    SO_KIT_CATALOG_ENTRY_HEADER(toggleSwitch);
    SO_KIT_CATALOG_ENTRY_HEADER(geometry);
    SO_KIT_CATALOG_ENTRY_HEADER(marks);

public:
    static void initClass();
    GizmoContainer();
    ~GizmoContainer() override;

    SoSFBool visible;

    void initGizmos();
    void uninitGizmos();

    template<typename T = Gizmo>
    T* getGizmo(int index)
    {
        assert(index >= 0 && index < static_cast<int>(gizmos.size()) && "index out of range!");
        return dynamic_cast<T*>(gizmos[index]);
    }
    // This should be called only once after construction
    void addGizmos(std::initializer_list<Gui::Gizmo*> gizmos);
    /** Add one more gizmo after addGizmos(): made, scaled and shown at once.
     * The container owns it. For handles whose number follows the feature
     * -- one per edge of a fillet (docs/OnViewValueEditing.md 3.1).
     */
    void appendGizmo(Gui::Gizmo* gizmo);
    /// Take out and delete a gizmo of this container
    void removeGizmo(Gui::Gizmo* gizmo);
    void attachViewer(Gui::ViewerContext* viewer, Base::Placement& origin);
    /** The gizmos' frame in world coordinates: where the edited object's
     * parent puts it, the editing transform less the object's own
     * placement, as attachViewer() was given it; where a value's label
     * beside its handle goes (OnViewValueSet::placeAnchors). Worked out
     * from the edit as it is now, the object's placement included.
     */
    Base::Matrix4D getWorldMatrix() const;
    void setUpAutoScale(SoCamera* cameraIn);
    void calculateScaleAndOrientation();

    /** Marks drawn with the gizmos, in their frame and on top, but not
     * picked and not hidden with them (`visible`): what an owner shows where
     * a gizmo cannot be -- a fillet's red cross where a failed edge's arrow
     * would stand (docs/HandsOnQueue.md entry 180, addCross()). Its first
     * child is the pick style that makes it unpickable; clearMarks()
     * removes everything after it.
     */
    SoSeparator* getMarks();
    void clearMarks();
    /** A cross at \a pos in the marks: two bars as thick as a linear
     * handle's shaft, facing the camera and kept at the handles' size on
     * the screen as they are (the reporter 2026-10-19 15:08: "make the two
     * bars in the cross as thick as the handle arrow lines")
     */
    void addCross(const SbVec3f& pos, const SbColor& color);

    // Checks if the gizmos are enabled in the preferences
    static bool isEnabled();
    // Whether a drag snaps to the step ("Snap to the step", EnableCoarseSnap)
    static bool isCoarseSnapEnabled();
    // Returns the modifier key used for fine snapping (Shift or Ctrl)
    static Qt::KeyboardModifier getFineSnapModifier();
    // Returns the InputHint key for the fine snap modifier
    static InputHint::UserInput getFineSnapKey();

    static std::unique_ptr<GizmoContainer> create(
        std::initializer_list<Gui::Gizmo*> gizmos,
        ViewProviderDragger* vp
    );

private:
    std::vector<Gizmo*> gizmos;
    /// What each gizmo put in the geometry: its dragger, then its extra node
    std::vector<std::pair<SoNode*, SoNode*>> gizmoNodes;
    SoFieldSensor cameraSensor;
    SoFieldSensor cameraPositionSensor;
    WeakPtrT<ViewProviderDragger> viewProvider;
    /// The gizmos' frame attachViewer() was given (getWorldMatrix())
    Base::Matrix4D origin;
    /** The document setting the editing transform again -- the edited
     * object's placement changed in the edit -- sets it whole on the
     * editing root, the object's placement included, which the gizmos'
     * frame is less: the frame is set back (docs/HandsOnQueue.md entry 236)
     */
    fastsignals::scoped_connection connEditingTransform;
    void onEditingTransformChanged();
    /// addCross()'s crosses: where each stands, and its transform, which
    /// the camera callbacks scale and turn as they do the gizmos
    std::vector<std::pair<SbVec3f, SoTransform*>> crosses;
    /// The view attachViewer() put the gizmos in, and its lifetime: whose
    /// event grab a gizmo going away must not leave behind
    ViewerContext* viewer = nullptr;
    std::weak_ptr<const void> viewerLife;
    /** Lets go of the view's event grab when the grabber is \a node or
     * under it: Coin keeps the grabber as a plain pointer, and a grabber
     * deleted with its gizmo was traversed (a pure virtual call) and then
     * released (an access violation) -- docs/HandsOnQueue.md entry 186
     */
    void releaseGrabUnder(SoNode* node);

    void addGizmo(Gizmo* gizmo);

    static void cameraChangeCallback(void* data, SoSensor*);
    static void cameraPositionChangeCallback(void* data, SoSensor*);
};

}  // namespace Gui
