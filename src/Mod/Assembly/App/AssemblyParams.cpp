/****************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
 *                                                                          *
 *   This file is part of the FreeCAD CAx development system.               *
 *                                                                          *
 *   This library is free software; you can redistribute it and/or          *
 *   modify it under the terms of the GNU Library General Public            *
 *   License as published by the Free Software Foundation; either           *
 *   version 2 of the License, or (at your option) any later version.       *
 *                                                                          *
 *   This library  is distributed in the hope that it will be useful,       *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of         *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the          *
 *   GNU Library General Public License for more details.                   *
 *                                                                          *
 *   You should have received a copy of the GNU Library General Public      *
 *   License along with this library; see the file COPYING.LIB. If not,     *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,          *
 *   Suite 330, Boston, MA  02111-1307, USA                                 *
 *                                                                          *
 ****************************************************************************/

#include "PreCompiled.h"

/*[[[cog
import AssemblyParams
AssemblyParams.define()
]]]*/

// Auto generated code (Tools/params_utils.py:198)
#include <unordered_map>
#include <App/Application.h>
#include <App/DynamicProperty.h>
#include <App/ParamRegistry.h>
#include "AssemblyParams.h"
using namespace Assembly;

// Auto generated code (Tools/params_utils.py:210)
namespace {
class AssemblyParamsP: public ParameterGrp::ObserverType {
public:
    ParameterGrp::handle handle;
    std::unordered_map<const char *,void(*)(AssemblyParamsP*),App::CStringHasher,App::CStringHasher> funcs;
    bool SolveOnRecompute;
    bool SolveOnMove;
    long DragCollision;
    double DragCollisionTolerance;
    bool LeaveEditWithEscape;
    bool SwitchToWB;
    unsigned long JointHighlightColor;
    std::string SolverBackend;
    bool LogSolverDebug;
    std::string BomMirroredSuffix;

    // Auto generated code (Tools/params_utils.py:254)
    AssemblyParamsP() {
        handle = App::GetApplication().GetParameterGroupByPath("User parameter:BaseApp/Preferences/Mod/Assembly");
        handle->Attach(this);

        SolveOnRecompute = this->handle->GetBool("SolveOnRecompute", true);
        funcs["SolveOnRecompute"] = &AssemblyParamsP::updateSolveOnRecompute;
        SolveOnMove = this->handle->GetBool("SolveOnMove", true);
        funcs["SolveOnMove"] = &AssemblyParamsP::updateSolveOnMove;
        DragCollision = this->handle->GetInt("DragCollision", 0);
        funcs["DragCollision"] = &AssemblyParamsP::updateDragCollision;
        DragCollisionTolerance = this->handle->GetFloat("DragCollisionTolerance", 0.0);
        funcs["DragCollisionTolerance"] = &AssemblyParamsP::updateDragCollisionTolerance;
        LeaveEditWithEscape = this->handle->GetBool("LeaveEditWithEscape", true);
        funcs["LeaveEditWithEscape"] = &AssemblyParamsP::updateLeaveEditWithEscape;
        SwitchToWB = this->handle->GetBool("SwitchToWB", true);
        funcs["SwitchToWB"] = &AssemblyParamsP::updateSwitchToWB;
        JointHighlightColor = this->handle->GetUnsigned("JointHighlightColor", 0x00000000);
        funcs["JointHighlightColor"] = &AssemblyParamsP::updateJointHighlightColor;
        SolverBackend = this->handle->GetASCII("SolverBackend", "Ondsel");
        funcs["SolverBackend"] = &AssemblyParamsP::updateSolverBackend;
        LogSolverDebug = this->handle->GetBool("LogSolverDebug", false);
        funcs["LogSolverDebug"] = &AssemblyParamsP::updateLogSolverDebug;
        BomMirroredSuffix = this->handle->GetASCII("BomMirroredSuffix", " (mirrored)");
        funcs["BomMirroredSuffix"] = &AssemblyParamsP::updateBomMirroredSuffix;
    }

    // Auto generated code (Tools/params_utils.py:284)
    ~AssemblyParamsP() override = default;

    // Auto generated code (Tools/params_utils.py:297)
    void OnChange(Base::Subject<const char*> &, const char* sReason) override {
        if(!sReason)
            return;
        auto it = funcs.find(sReason);
        if(it == funcs.end())
            return;
        it->second(this);
    }


    // Auto generated code (Tools/params_utils.py:314)
    static void updateSolveOnRecompute(AssemblyParamsP *self) {
        self->SolveOnRecompute = self->handle->GetBool("SolveOnRecompute", true);
    }
    // Auto generated code (Tools/params_utils.py:314)
    static void updateSolveOnMove(AssemblyParamsP *self) {
        self->SolveOnMove = self->handle->GetBool("SolveOnMove", true);
    }
    // Auto generated code (Tools/params_utils.py:314)
    static void updateDragCollision(AssemblyParamsP *self) {
        self->DragCollision = self->handle->GetInt("DragCollision", 0);
    }
    // Auto generated code (Tools/params_utils.py:314)
    static void updateDragCollisionTolerance(AssemblyParamsP *self) {
        self->DragCollisionTolerance = self->handle->GetFloat("DragCollisionTolerance", 0.0);
    }
    // Auto generated code (Tools/params_utils.py:314)
    static void updateLeaveEditWithEscape(AssemblyParamsP *self) {
        self->LeaveEditWithEscape = self->handle->GetBool("LeaveEditWithEscape", true);
    }
    // Auto generated code (Tools/params_utils.py:314)
    static void updateSwitchToWB(AssemblyParamsP *self) {
        self->SwitchToWB = self->handle->GetBool("SwitchToWB", true);
    }
    // Auto generated code (Tools/params_utils.py:314)
    static void updateJointHighlightColor(AssemblyParamsP *self) {
        self->JointHighlightColor = self->handle->GetUnsigned("JointHighlightColor", 0x00000000);
    }
    // Auto generated code (Tools/params_utils.py:314)
    static void updateSolverBackend(AssemblyParamsP *self) {
        self->SolverBackend = self->handle->GetASCII("SolverBackend", "Ondsel");
    }
    // Auto generated code (Tools/params_utils.py:314)
    static void updateLogSolverDebug(AssemblyParamsP *self) {
        self->LogSolverDebug = self->handle->GetBool("LogSolverDebug", false);
    }
    // Auto generated code (Tools/params_utils.py:314)
    static void updateBomMirroredSuffix(AssemblyParamsP *self) {
        self->BomMirroredSuffix = self->handle->GetASCII("BomMirroredSuffix", " (mirrored)");
    }
};

// Auto generated code (Tools/params_utils.py:336)
AssemblyParamsP *instance() {
    static AssemblyParamsP *inst = new AssemblyParamsP;
    return inst;
}

} // Anonymous namespace

// Auto generated code (Tools/params_utils.py:352)
static const App::ParamRegistry::Registrar _AssemblyParamsRegistrar({
    App::ParamInfo("Assembly", "AssemblyParams", "User parameter:BaseApp/Preferences/Mod/Assembly", "SolveOnRecompute", "SolveOnRecompute", App::ParamInfo::Bool, true)
        .setTitle("Solve on recompute")
        .setDoc("Solves the joints of an assembly every time the assembly is\n"
"recomputed. Takes effect at the next recompute."),
    App::ParamInfo("Assembly", "AssemblyParams", "User parameter:BaseApp/Preferences/Mod/Assembly", "SolveOnMove", "SolveOnMove", App::ParamInfo::Bool, true)
        .setTitle("Solve while dragging")
        .setDoc("Solves the joints continuously while a part is dragged, so that\n"
"connected parts follow. When off, only the joint markers are\n"
"redrawn during the drag. Takes effect at the next drag."),
    App::ParamInfo("Assembly", "AssemblyParams", "User parameter:BaseApp/Preferences/Mod/Assembly", "DragCollision", "DragCollision", App::ParamInfo::Int, 0)
        .setTitle("Collision while dragging")
        .setDoc("What a drag does when it brings two components into collision\n"
"(docs/AssemblyInterference.md): 0 nothing, 1 highlights them,\n"
"2 stops the drag before they collide. Components interfering\n"
"when the drag starts are left out. Takes effect at the next drag."),
    App::ParamInfo("Assembly", "AssemblyParams", "User parameter:BaseApp/Preferences/Mod/Assembly", "DragCollisionTolerance", "DragCollisionTolerance", App::ParamInfo::Float, 0.0)
        .setTitle("Collision tolerance")
        .setDoc("mm. Components closer than this touch while dragging, and only\n"
"collide when they overlap; taken at least twice the deflection of\n"
"the meshes the check uses. Takes effect at the next drag."),
    App::ParamInfo("Assembly", "AssemblyParams", "User parameter:BaseApp/Preferences/Mod/Assembly", "LeaveEditWithEscape", "LeaveEditWithEscape", App::ParamInfo::Bool, true)
        .setTitle("Esc leaves edit mode")
        .setDoc("Lets the Esc key leave the edit mode of an assembly when no task\n"
"dialogue is open. Takes effect at once."),
    App::ParamInfo("Assembly", "AssemblyParams", "User parameter:BaseApp/Preferences/Mod/Assembly", "SwitchToWB", "SwitchToWB", App::ParamInfo::Bool, true)
        .setTitle("Switch to Assembly workbench")
        .setDoc("Switches to the Assembly workbench when an assembly is double-\n"
"clicked for editing. Takes effect at the next double-click."),
    App::ParamInfo("Assembly", "AssemblyParams", "User parameter:BaseApp/Preferences/Mod/Assembly", "JointHighlightColor", "JointHighlightColor", App::ParamInfo::Hex, 0x00000000)
        .setTitle("Joint highlight colour")
        .setDoc("Colour the elements a joint connects are shown in while the\n"
"joint is selected or edited. 0, the value while it is not set,\n"
"is as upstream: the preselection colour of the 3D view once that\n"
"is stored, a red until then. Takes effect at the next highlight.")
        .setProxy("Color")
        .setTransparency(false),
    App::ParamInfo("Assembly", "AssemblyParams", "User parameter:BaseApp/Preferences/Mod/Assembly", "SolverBackend", "SolverBackend", App::ParamInfo::String, "Ondsel")
        .setTitle("Solver backend")
        .setDoc("The solver backend assemblies are solved with, by name\n"
"(AssemblyApp.getAvailableSolvers()). An assembly's own SolverBackend\n"
"property, when set, takes precedence. Takes effect at the next solve."),
    App::ParamInfo("Assembly", "AssemblyParams", "User parameter:BaseApp/Preferences/Mod/Assembly", "LogSolverDebug", "LogSolverDebug", App::ParamInfo::Bool, false)
        .setTitle("Log dragging steps")
        .setDoc("Writes the dragging steps of the solver to the files\n"
"runPreDrag.asmt and dragging.log, which helps when reporting a\n"
"solver problem. Takes effect the next time the assembly is solved."),
    App::ParamInfo("Assembly", "AssemblyParams", "User parameter:BaseApp/Preferences/Mod/Assembly", "BomMirroredSuffix", "BomMirroredSuffix", App::ParamInfo::String, " (mirrored)")
        .setTitle("Mirrored part suffix")
        .setDoc("Text appended to the name of a mirrored part in a bill of\n"
"materials. Takes effect the next time the bill of materials is\n"
"generated."),
});

// Auto generated code (Tools/params_utils.py:368)
ParameterGrp::handle AssemblyParams::getHandle() {
    return instance()->handle;
}

// Auto generated code (Tools/params_utils.py:397)
const char *AssemblyParams::docSolveOnRecompute() {
    return QT_TRANSLATE_NOOP("AssemblyParams",
"Solves the joints of an assembly every time the assembly is\n"
"recomputed. Takes effect at the next recompute.");
}

// Auto generated code (Tools/params_utils.py:405)
const bool & AssemblyParams::getSolveOnRecompute() {
    return ParameterWorkerScope::cached(instance()->SolveOnRecompute, "AssemblyParams::getSolveOnRecompute");
}

// Auto generated code (Tools/params_utils.py:413)
const bool & AssemblyParams::defaultSolveOnRecompute() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:422)
void AssemblyParams::setSolveOnRecompute(const bool &v) {
    instance()->handle->SetBool("SolveOnRecompute",v);
    instance()->SolveOnRecompute = v;
}

// Auto generated code (Tools/params_utils.py:431)
void AssemblyParams::removeSolveOnRecompute() {
    instance()->handle->RemoveBool("SolveOnRecompute");
}

// Auto generated code (Tools/params_utils.py:397)
const char *AssemblyParams::docSolveOnMove() {
    return QT_TRANSLATE_NOOP("AssemblyParams",
"Solves the joints continuously while a part is dragged, so that\n"
"connected parts follow. When off, only the joint markers are\n"
"redrawn during the drag. Takes effect at the next drag.");
}

// Auto generated code (Tools/params_utils.py:405)
const bool & AssemblyParams::getSolveOnMove() {
    return ParameterWorkerScope::cached(instance()->SolveOnMove, "AssemblyParams::getSolveOnMove");
}

// Auto generated code (Tools/params_utils.py:413)
const bool & AssemblyParams::defaultSolveOnMove() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:422)
void AssemblyParams::setSolveOnMove(const bool &v) {
    instance()->handle->SetBool("SolveOnMove",v);
    instance()->SolveOnMove = v;
}

// Auto generated code (Tools/params_utils.py:431)
void AssemblyParams::removeSolveOnMove() {
    instance()->handle->RemoveBool("SolveOnMove");
}

// Auto generated code (Tools/params_utils.py:397)
const char *AssemblyParams::docDragCollision() {
    return QT_TRANSLATE_NOOP("AssemblyParams",
"What a drag does when it brings two components into collision\n"
"(docs/AssemblyInterference.md): 0 nothing, 1 highlights them,\n"
"2 stops the drag before they collide. Components interfering\n"
"when the drag starts are left out. Takes effect at the next drag.");
}

// Auto generated code (Tools/params_utils.py:405)
const long & AssemblyParams::getDragCollision() {
    return ParameterWorkerScope::cached(instance()->DragCollision, "AssemblyParams::getDragCollision");
}

// Auto generated code (Tools/params_utils.py:413)
const long & AssemblyParams::defaultDragCollision() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:422)
void AssemblyParams::setDragCollision(const long &v) {
    instance()->handle->SetInt("DragCollision",v);
    instance()->DragCollision = v;
}

// Auto generated code (Tools/params_utils.py:431)
void AssemblyParams::removeDragCollision() {
    instance()->handle->RemoveInt("DragCollision");
}

// Auto generated code (Tools/params_utils.py:397)
const char *AssemblyParams::docDragCollisionTolerance() {
    return QT_TRANSLATE_NOOP("AssemblyParams",
"mm. Components closer than this touch while dragging, and only\n"
"collide when they overlap; taken at least twice the deflection of\n"
"the meshes the check uses. Takes effect at the next drag.");
}

// Auto generated code (Tools/params_utils.py:405)
const double & AssemblyParams::getDragCollisionTolerance() {
    return ParameterWorkerScope::cached(instance()->DragCollisionTolerance, "AssemblyParams::getDragCollisionTolerance");
}

// Auto generated code (Tools/params_utils.py:413)
const double & AssemblyParams::defaultDragCollisionTolerance() {
    const static double def = 0.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:422)
void AssemblyParams::setDragCollisionTolerance(const double &v) {
    instance()->handle->SetFloat("DragCollisionTolerance",v);
    instance()->DragCollisionTolerance = v;
}

// Auto generated code (Tools/params_utils.py:431)
void AssemblyParams::removeDragCollisionTolerance() {
    instance()->handle->RemoveFloat("DragCollisionTolerance");
}

// Auto generated code (Tools/params_utils.py:397)
const char *AssemblyParams::docLeaveEditWithEscape() {
    return QT_TRANSLATE_NOOP("AssemblyParams",
"Lets the Esc key leave the edit mode of an assembly when no task\n"
"dialogue is open. Takes effect at once.");
}

// Auto generated code (Tools/params_utils.py:405)
const bool & AssemblyParams::getLeaveEditWithEscape() {
    return ParameterWorkerScope::cached(instance()->LeaveEditWithEscape, "AssemblyParams::getLeaveEditWithEscape");
}

// Auto generated code (Tools/params_utils.py:413)
const bool & AssemblyParams::defaultLeaveEditWithEscape() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:422)
void AssemblyParams::setLeaveEditWithEscape(const bool &v) {
    instance()->handle->SetBool("LeaveEditWithEscape",v);
    instance()->LeaveEditWithEscape = v;
}

// Auto generated code (Tools/params_utils.py:431)
void AssemblyParams::removeLeaveEditWithEscape() {
    instance()->handle->RemoveBool("LeaveEditWithEscape");
}

// Auto generated code (Tools/params_utils.py:397)
const char *AssemblyParams::docSwitchToWB() {
    return QT_TRANSLATE_NOOP("AssemblyParams",
"Switches to the Assembly workbench when an assembly is double-\n"
"clicked for editing. Takes effect at the next double-click.");
}

// Auto generated code (Tools/params_utils.py:405)
const bool & AssemblyParams::getSwitchToWB() {
    return ParameterWorkerScope::cached(instance()->SwitchToWB, "AssemblyParams::getSwitchToWB");
}

// Auto generated code (Tools/params_utils.py:413)
const bool & AssemblyParams::defaultSwitchToWB() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:422)
void AssemblyParams::setSwitchToWB(const bool &v) {
    instance()->handle->SetBool("SwitchToWB",v);
    instance()->SwitchToWB = v;
}

// Auto generated code (Tools/params_utils.py:431)
void AssemblyParams::removeSwitchToWB() {
    instance()->handle->RemoveBool("SwitchToWB");
}

// Auto generated code (Tools/params_utils.py:397)
const char *AssemblyParams::docJointHighlightColor() {
    return QT_TRANSLATE_NOOP("AssemblyParams",
"Colour the elements a joint connects are shown in while the\n"
"joint is selected or edited. 0, the value while it is not set,\n"
"is as upstream: the preselection colour of the 3D view once that\n"
"is stored, a red until then. Takes effect at the next highlight.");
}

// Auto generated code (Tools/params_utils.py:405)
const unsigned long & AssemblyParams::getJointHighlightColor() {
    return ParameterWorkerScope::cached(instance()->JointHighlightColor, "AssemblyParams::getJointHighlightColor");
}

// Auto generated code (Tools/params_utils.py:413)
const unsigned long & AssemblyParams::defaultJointHighlightColor() {
    const static unsigned long def = 0x00000000;
    return def;
}

// Auto generated code (Tools/params_utils.py:422)
void AssemblyParams::setJointHighlightColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("JointHighlightColor",v);
    instance()->JointHighlightColor = v;
}

// Auto generated code (Tools/params_utils.py:431)
void AssemblyParams::removeJointHighlightColor() {
    instance()->handle->RemoveUnsigned("JointHighlightColor");
}

// Auto generated code (Tools/params_utils.py:397)
const char *AssemblyParams::docSolverBackend() {
    return QT_TRANSLATE_NOOP("AssemblyParams",
"The solver backend assemblies are solved with, by name\n"
"(AssemblyApp.getAvailableSolvers()). An assembly's own SolverBackend\n"
"property, when set, takes precedence. Takes effect at the next solve.");
}

// Auto generated code (Tools/params_utils.py:405)
const std::string & AssemblyParams::getSolverBackend() {
    return ParameterWorkerScope::cached(instance()->SolverBackend, "AssemblyParams::getSolverBackend");
}

// Auto generated code (Tools/params_utils.py:413)
const std::string & AssemblyParams::defaultSolverBackend() {
    const static std::string def = "Ondsel";
    return def;
}

// Auto generated code (Tools/params_utils.py:422)
void AssemblyParams::setSolverBackend(const std::string &v) {
    instance()->handle->SetASCII("SolverBackend",v);
    instance()->SolverBackend = v;
}

// Auto generated code (Tools/params_utils.py:431)
void AssemblyParams::removeSolverBackend() {
    instance()->handle->RemoveASCII("SolverBackend");
}

// Auto generated code (Tools/params_utils.py:397)
const char *AssemblyParams::docLogSolverDebug() {
    return QT_TRANSLATE_NOOP("AssemblyParams",
"Writes the dragging steps of the solver to the files\n"
"runPreDrag.asmt and dragging.log, which helps when reporting a\n"
"solver problem. Takes effect the next time the assembly is solved.");
}

// Auto generated code (Tools/params_utils.py:405)
const bool & AssemblyParams::getLogSolverDebug() {
    return ParameterWorkerScope::cached(instance()->LogSolverDebug, "AssemblyParams::getLogSolverDebug");
}

// Auto generated code (Tools/params_utils.py:413)
const bool & AssemblyParams::defaultLogSolverDebug() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:422)
void AssemblyParams::setLogSolverDebug(const bool &v) {
    instance()->handle->SetBool("LogSolverDebug",v);
    instance()->LogSolverDebug = v;
}

// Auto generated code (Tools/params_utils.py:431)
void AssemblyParams::removeLogSolverDebug() {
    instance()->handle->RemoveBool("LogSolverDebug");
}

// Auto generated code (Tools/params_utils.py:397)
const char *AssemblyParams::docBomMirroredSuffix() {
    return QT_TRANSLATE_NOOP("AssemblyParams",
"Text appended to the name of a mirrored part in a bill of\n"
"materials. Takes effect the next time the bill of materials is\n"
"generated.");
}

// Auto generated code (Tools/params_utils.py:405)
const std::string & AssemblyParams::getBomMirroredSuffix() {
    return ParameterWorkerScope::cached(instance()->BomMirroredSuffix, "AssemblyParams::getBomMirroredSuffix");
}

// Auto generated code (Tools/params_utils.py:413)
const std::string & AssemblyParams::defaultBomMirroredSuffix() {
    const static std::string def = " (mirrored)";
    return def;
}

// Auto generated code (Tools/params_utils.py:422)
void AssemblyParams::setBomMirroredSuffix(const std::string &v) {
    instance()->handle->SetASCII("BomMirroredSuffix",v);
    instance()->BomMirroredSuffix = v;
}

// Auto generated code (Tools/params_utils.py:431)
void AssemblyParams::removeBomMirroredSuffix() {
    instance()->handle->RemoveASCII("BomMirroredSuffix");
}
//[[[end]]]
