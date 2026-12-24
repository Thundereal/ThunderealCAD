// SPDX-License-Identifier: LGPL-2.1-or-later
/****************************************************************************
 *                                                                          *
 *   Copyright (c) 2023 Ondsel <development@ondsel.com>                     *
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

#include <map>
#include <QCoreApplication>
#include <QMetaObject>
#include <fastsignals/signal.h>

#include <Mod/Assembly/AssemblyGlobal.h>

#include <Gui/Selection/Selection.h>
#include <Gui/ViewProviderPart.h>

class SoSwitch;
class SoSeparator;
class SoTransform;
class SoSensor;
class SoDragger;
class SoFieldSensor;

namespace Gui
{
class So3DAnnotation;
class SoTransformDragger;
class View3DInventorViewer;
class ViewerContext;
}  // namespace Gui

namespace AssemblyGui
{
class TaskAssemblyMessages;

struct MovingObject
{
    App::DocumentObject* obj;  // moving part
    Base::Placement plc;
    App::PropertyXLinkSub* ref;
    App::DocumentObject* rootObj;  // object of the selection object
    const std::string sub;         // sub name given by the selection.

    // Constructor
    MovingObject(
        App::DocumentObject* o,
        const Base::Placement& p,
        App::DocumentObject* ro,
        const std::string& s
    )
        : obj(o)
        , plc(p)
        , ref(nullptr)
        , rootObj(ro)
        , sub(s)
    {}

    // Default constructor
    MovingObject()
        : obj(nullptr)
        , ref(nullptr)
        , rootObj(nullptr)
    {}

    ~MovingObject()
    {}
};

class AssemblyGuiExport ViewProviderAssembly: public Gui::ViewProviderPart,
                                              public Gui::SelectionObserver
{
    Q_DECLARE_TR_FUNCTIONS(AssemblyGui::ViewProviderAssembly)
    PROPERTY_HEADER_WITH_OVERRIDE(AssemblyGui::ViewProviderAssembly);

    enum class DragMode
    {
        Translation,
        TranslationNoSolve,
        TranslationOnAxis,
        TranslationOnPlane,
        Rotation,
        RotationOnPlane,
        TranslationOnAxisAndRotationOnePlane,
        Ball,
        None,
    };

public:
    enum class IsolateMode
    {
        Transparent,
        Wireframe,
        Hidden,
    };

    ViewProviderAssembly();
    ~ViewProviderAssembly() override;
    void attach(App::DocumentObject* obj) override;

    /// deliver the icon shown in the tree view. Override from ViewProvider.h
    QIcon getIcon() const override;

    bool doubleClicked() override;
    void setupContextMenu(QMenu* menu, QObject* receiver, const char* member) override;
    /// Freeze or unfreeze the assembly, in a transaction
    void toggleFreeze();
    /// Take the frozen shape again, in a transaction
    void refreshFrozenShape();
    bool onDelete(const std::vector<std::string>& subNames) override;
    bool canDelete(App::DocumentObject* obj) const override;

    void updateData(const App::Property*) override;
    /// Frozen, the Parts group draws the components' shape in their place
    std::vector<App::DocumentObject*> claimChildren3D() const override;

    /** @name enter/exit edit mode */
    //@{
    bool setEdit(int ModNum) override;
    void unsetEdit(int ModNum) override;
    void setEditViewer(Gui::ViewerContext*, int ModNum) override;
    /// A part is picked by the view, by a path from the assembly: "Box.Face6". What the view is
    /// not to pick in an object in edit are elements of its own, which an assembly has none of
    bool isEditingPickSelectable(const std::string& subname) const override
    {
        return subname.find('.') != std::string::npos;
    }
    bool isInEditMode() const;

    /// Ask the view provider if it accepts object deletions while in edit
    bool acceptDeletionsInEdit() override
    {
        return true;
    }

    bool canDragObject(App::DocumentObject*) const override;
    bool canDragObjectToTarget(App::DocumentObject* obj, App::DocumentObject* target) const override;

    App::DocumentObject* getActivePart() const;


    /// is called when the Provider is in edit and a key event ocours. Only ESC ends edit.
    bool keyPressed(bool pressed, int key) override;
    /// is called when the provider is in edit and the mouse is moved
    bool mouseMove(const SbVec2s& cursorPos, Gui::ViewerContext* viewer) override;
    /// is called when the Provider is in edit and the mouse is clicked
    bool mouseButtonPressed(
        int Button,
        bool pressed,
        const SbVec2s& cursorPos,
        const Gui::ViewerContext* viewer
    ) override;
    // Function to handle double click event
    void doubleClickedIn3dView();


    /// Finds what drag mode should be used based on the user selection.
    DragMode findDragMode();
    void initMove(const SbVec2s& cursorPos, Gui::ViewerContext* viewer);
    void endMove();
    virtual void setEnableMovement(bool enable = true)
    {
        enableMovement = enable;
    }
    virtual bool getEnableMovement() const
    {
        return enableMovement;
    }
    virtual void setMoveOnlyPreselected(bool enable = true)
    {
        moveOnlyPreselected = enable;
    }
    virtual bool getMoveOnlyPreselected() const
    {
        return moveOnlyPreselected;
    }
    virtual void setMoveInCommand(bool enable = true)
    {
        moveInCommand = enable;
    }
    virtual bool getMoveInCommand() const
    {
        return moveInCommand;
    }


    bool canDragObjectIn3d(App::DocumentObject* obj) const;
    bool getSelectedObjectsWithinAssembly(bool addPreselection = true, bool onlySolids = false);
    App::DocumentObject* getSelectedJoint();

    /// Get the python wrapper for that ViewProvider
    PyObject* getPyObject() override;

    // protected:
    /// get called by the container whenever a property has been changed
    // void onChanged(const App::Property* prop) override;

    void onSelectionChanged(const Gui::SelectionChanges& msg) override;

    // Dragger controls:
    void initMoveDragger();
    void endMoveDragger();
    static void draggerMotionCallback(void* data, SoDragger* d);
    // Collision while dragging, for the dragger's moves: watched from its
    // start to its finish
    static void draggerStartCallback(void* data, SoDragger* d);
    static void draggerFinishCallback(void* data, SoDragger* d);

    void setDragger();
    void unsetDragger();
    void setDraggerVisibility(bool val);
    bool getDraggerVisibility();
    void setDraggerPlacement(Base::Placement plc);
    Base::Placement getDraggerPlacement();
    Gui::SoTransformDragger* getDragger();

    static Base::Vector3d getCenterOfBoundingBox(const std::vector<MovingObject>& movingObjs);

    void UpdateSolverInformation();
    // The joints whose tree icon marks a limit the last solve left them
    // outside (register 750), refreshed where that changed
    void refreshViolatedLimitIcons();

    void isolateComponents(std::set<App::DocumentObject*>& parts, IsolateMode mode);
    void isolateJointReferences(App::DocumentObject* joint, IsolateMode mode = IsolateMode::Transparent);
    void clearIsolate();
    bool explodeTemporarily(App::DocumentObject* explodedView);
    void clearTemporaryExplosion();

    DragMode dragMode;
    bool canStartDragging;
    bool partMoving;
    bool enableMovement;
    bool moveOnlyPreselected;
    bool moveInCommand;
    bool ctrlPressed;
    bool forceSolveOnMoveForRigid;
    bool ungroundedJointDrag;

    long lastClickTime;  // Store last click time as milliseconds

    int numberOfSel;
    Base::Vector3d prevPosition;
    Base::Vector3d initialPosition;
    Base::Vector3d initialPositionRot;
    Base::Vector3d initialUngroundedDragPosition;
    Base::Placement jcsPlc;
    Base::Placement jcsGlobalPlc;
    Base::Placement draggerInitPlc;

    App::DocumentObject* movingJoint;

    std::vector<std::pair<App::DocumentObject*, bool>> jointVisibilitiesBackup;
    std::vector<std::pair<App::DocumentObject*, double>> objectMasses;
    std::vector<MovingObject> docsToMove;

    Gui::SoTransformDragger* asmDragger = nullptr;
    SoSwitch* asmDraggerSwitch = nullptr;
    // Collision while dragging: the faces of the components that cross each
    // other drawn in red while the drag brings them into collision, or would
    // have (Stop) -- the whole component when none cross, one inside the
    // other -- from the meshes the assembly's collision watch checks with,
    // placed as the components are
    SoSwitch* collisionSwitch = nullptr;
    SoSeparator* collisionGroup = nullptr;
    struct CollisionNode
    {
        SoSeparator* node = nullptr;
        SoTransform* transform = nullptr;
        // What it draws: these faces (InterferenceResult's touchFaces), or all
        std::vector<std::pair<int, int>> faces;
        bool whole = false;
    };
    std::map<App::DocumentObject*, CollisionNode> collisionNodes;
    // The markers of where drags brought components into collision
    // (AssemblyObject::getCollisionMarkers()): arrows pointing at where they
    // met, drawn over everything, the selection's highlight too, and the same
    // size on screen however far the view is zoomed
    Gui::So3DAnnotation* markerGroup = nullptr;
    fastsignals::scoped_connection connectCollisionMarkers;
    // The joints' frames drawn again where the parts are, once, at the next
    // turn of the event loop after a placement changed without a solve
    // (AssemblyObject::signalFramesStale, register 1033)
    fastsignals::scoped_connection connectFramesStale;
    bool frameRedrawPending = false;
    void scheduleFrameRedraw();
    void redrawStaleFrames();
    // In edit, an arrow the mouse is over highlights the faces where the two
    // met, and a click selects them: the arrows, picked alone; the faces of
    // the one hovered (its index, -1 for none), drawn over everything
    SoSeparator* markerArrows = nullptr;
    SoSeparator* markerHover = nullptr;
    int hoveredMarker = -1;
    bool markerPressed = false;
    SoFieldSensor* translationSensor = nullptr;
    SoFieldSensor* rotationSensor = nullptr;

    fastsignals::signal<
        void(const QString& state, const QString& msg, const QString& url, const QString& linkText)>
        signalSetUp;

private:
    void showCollisionMarkers();
    // The arrow under the cursor, hovered: its faces drawn, its tooltip
    // shown; true when there is one
    bool hoverCollisionMarker(const SbVec2s& cursorPos, Gui::ViewerContext* viewer);
    void showMarkerFaces(int index);
    QString markerText(int index) const;
    void selectMarkerFaces(int index);
    void showDragStopped();
    void showDragCollisions();
    void clearDragCollisions();
    bool tryMouseMove(const SbVec2s& cursorPos, Gui::ViewerContext* viewer);
    void tryInitMove(const SbVec2s& cursorPos, Gui::ViewerContext* viewer);

    void collectMovableObjects(
        App::DocumentObject* selRoot,
        const std::string& subNamePrefix,
        App::DocumentObject* currentObject,
        bool onlySolids
    );

    void slotAboutToOpenTransaction(const std::string& cmdName);
    void slotStartSave(const App::Document& doc, const std::string& filename);
    void slotDeletedObject(const App::DocumentObject& obj);
    void slotActivatedVP(const Gui::ViewProviderDocumentObject* vp, const char* name);

    void onWorkbenchActivated(const QString& name);
    void updateTaskPanel(bool show);

    struct ComponentState
    {
        bool visibility;
        bool selectable;
        // For Links
        bool overrideMaterial;
        App::MaterialAppearance shapeMaterial;
    };

    std::unordered_map<App::DocumentObject*, ComponentState> stateBackup;
    App::DocumentObject* temporaryExplosion {nullptr};
    App::DocumentObject* isolatedJoint {nullptr};
    bool isolatedJointVisibilityBackup {false};

    void highlightJointElements(App::DocumentObject* joint);
    void clearJointElementHighlight();

    void applyIsolationRecursively(
        App::DocumentObject* current,
        std::set<App::DocumentObject*>& isolateSet,
        IsolateMode mode,
        std::set<App::DocumentObject*>& visited
    );

    TaskAssemblyMessages* taskSolver {nullptr};

    QMetaObject::Connection workbenchConnection;
    fastsignals::connection connectActivatedVP;
    fastsignals::connection connectSolverUpdate;
    std::set<std::string> violatedLimitJoints;
    fastsignals::scoped_connection m_preTransactionConn;
    fastsignals::scoped_connection m_startSaveConn;
    fastsignals::scoped_connection m_deletedObjectConn;
};

}  // namespace AssemblyGui
