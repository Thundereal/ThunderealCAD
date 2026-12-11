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

// Auto generated code (Tools/params_utils.py:define)
#include <atomic>
#include <mutex>
#include <shared_mutex>
#include <unordered_map>
#include <App/Application.h>
#include <App/DynamicProperty.h>
#include <App/ParamRegistry.h>
#include "AssemblyParams.h"
using namespace Assembly;

// Auto generated code (Tools/params_utils.py:define)
namespace {
class AssemblyParamsP: public ParameterGrp::ObserverType {
public:
    ParameterGrp::handle handle;
    std::unordered_map<const char *,void(*)(AssemblyParamsP*),App::CStringHasher,App::CStringHasher> funcs;
    std::atomic<bool> SolveOnRecompute;
    std::atomic<bool> SolveOnMove;
    std::atomic<long> DragCollision;
    std::atomic<double> DragCollisionTolerance;
    std::atomic<bool> SwitchToWB;
    std::atomic<unsigned long> JointHighlightColor;
    std::string SolverBackend;
    std::atomic<bool> LogSolverDebug;
    std::string BomMirroredSuffix;
    mutable std::shared_mutex valueLock;

    // Auto generated code (Tools/params_utils.py:define)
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

    // Auto generated code (Tools/params_utils.py:define)
    ~AssemblyParamsP() override = default;

    // Auto generated code (Tools/params_utils.py:define)
    void OnChange(Base::Subject<const char*> &, const char* sReason) override {
        if(!sReason)
            return;
        auto it = funcs.find(sReason);
        if(it == funcs.end())
            return;
        it->second(this);
    }


    // Auto generated code (Tools/params_utils.py:define)
    static void updateSolveOnRecompute(AssemblyParamsP *self) {
        self->SolveOnRecompute = self->handle->GetBool("SolveOnRecompute", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSolveOnMove(AssemblyParamsP *self) {
        self->SolveOnMove = self->handle->GetBool("SolveOnMove", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDragCollision(AssemblyParamsP *self) {
        self->DragCollision = self->handle->GetInt("DragCollision", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDragCollisionTolerance(AssemblyParamsP *self) {
        self->DragCollisionTolerance = self->handle->GetFloat("DragCollisionTolerance", 0.0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSwitchToWB(AssemblyParamsP *self) {
        self->SwitchToWB = self->handle->GetBool("SwitchToWB", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateJointHighlightColor(AssemblyParamsP *self) {
        self->JointHighlightColor = self->handle->GetUnsigned("JointHighlightColor", 0x00000000);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSolverBackend(AssemblyParamsP *self) {
        auto v = self->handle->GetASCII("SolverBackend", "Ondsel");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->SolverBackend = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLogSolverDebug(AssemblyParamsP *self) {
        self->LogSolverDebug = self->handle->GetBool("LogSolverDebug", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateBomMirroredSuffix(AssemblyParamsP *self) {
        auto v = self->handle->GetASCII("BomMirroredSuffix", " (mirrored)");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->BomMirroredSuffix = std::move(v);
    }
};

// Auto generated code (Tools/params_utils.py:define)
AssemblyParamsP *instance() {
    static AssemblyParamsP *inst = new AssemblyParamsP;
    return inst;
}

} // Anonymous namespace

// Auto generated code (Tools/params_utils.py:define)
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
        .setDoc("What a drag does when it brings two components into collision: 0 nothing, 1 highlights them, 2 stops the drag just before they collide. Components already interfering when the drag starts are left out. Takes effect at the next drag."),
    App::ParamInfo("Assembly", "AssemblyParams", "User parameter:BaseApp/Preferences/Mod/Assembly", "DragCollisionTolerance", "DragCollisionTolerance", App::ParamInfo::Float, 0.0)
        .setTitle("Collision tolerance")
        .setDoc("mm. Components closer than this touch while dragging, and only\n"
"collide when they overlap; taken at least twice the deflection of\n"
"the meshes the check uses. Takes effect at the next drag."),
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
        .setDoc("The solver assemblies are solved with: Ondsel (the default), Reference (meant for checking the others) or Chrono when the program is built with it. An assembly's own Solver Backend property, when set, takes precedence. A name not available falls back to Ondsel with a warning. Takes effect at the next solve."),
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
}, [] { (void)instance(); }, false);

// Auto generated code (Tools/params_utils.py:define)
ParameterGrp::handle AssemblyParams::getHandle() {
    return instance()->handle;
}

// Auto generated code (Tools/params_utils.py:define)
const char *AssemblyParams::docSolveOnRecompute() {
    return QT_TRANSLATE_NOOP("AssemblyParams",
"Solves the joints of an assembly every time the assembly is\n"
"recomputed. Takes effect at the next recompute.");
}

// Auto generated code (Tools/params_utils.py:define)
bool AssemblyParams::getSolveOnRecompute() {
    return instance()->SolveOnRecompute.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & AssemblyParams::defaultSolveOnRecompute() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void AssemblyParams::setSolveOnRecompute(const bool &v) {
    instance()->handle->SetBool("SolveOnRecompute",v);
    instance()->SolveOnRecompute = v;
}

// Auto generated code (Tools/params_utils.py:define)
void AssemblyParams::removeSolveOnRecompute() {
    instance()->handle->RemoveBool("SolveOnRecompute");
}

// Auto generated code (Tools/params_utils.py:define)
const char *AssemblyParams::docSolveOnMove() {
    return QT_TRANSLATE_NOOP("AssemblyParams",
"Solves the joints continuously while a part is dragged, so that\n"
"connected parts follow. When off, only the joint markers are\n"
"redrawn during the drag. Takes effect at the next drag.");
}

// Auto generated code (Tools/params_utils.py:define)
bool AssemblyParams::getSolveOnMove() {
    return instance()->SolveOnMove.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & AssemblyParams::defaultSolveOnMove() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void AssemblyParams::setSolveOnMove(const bool &v) {
    instance()->handle->SetBool("SolveOnMove",v);
    instance()->SolveOnMove = v;
}

// Auto generated code (Tools/params_utils.py:define)
void AssemblyParams::removeSolveOnMove() {
    instance()->handle->RemoveBool("SolveOnMove");
}

// Auto generated code (Tools/params_utils.py:define)
const char *AssemblyParams::docDragCollision() {
    return QT_TRANSLATE_NOOP("AssemblyParams",
"What a drag does when it brings two components into collision: 0 nothing, 1 highlights them, 2 stops the drag just before they collide. Components already interfering when the drag starts are left out. Takes effect at the next drag.");
}

// Auto generated code (Tools/params_utils.py:define)
long AssemblyParams::getDragCollision() {
    return instance()->DragCollision.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & AssemblyParams::defaultDragCollision() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void AssemblyParams::setDragCollision(const long &v) {
    instance()->handle->SetInt("DragCollision",v);
    instance()->DragCollision = v;
}

// Auto generated code (Tools/params_utils.py:define)
void AssemblyParams::removeDragCollision() {
    instance()->handle->RemoveInt("DragCollision");
}

// Auto generated code (Tools/params_utils.py:define)
const char *AssemblyParams::docDragCollisionTolerance() {
    return QT_TRANSLATE_NOOP("AssemblyParams",
"mm. Components closer than this touch while dragging, and only\n"
"collide when they overlap; taken at least twice the deflection of\n"
"the meshes the check uses. Takes effect at the next drag.");
}

// Auto generated code (Tools/params_utils.py:define)
double AssemblyParams::getDragCollisionTolerance() {
    return instance()->DragCollisionTolerance.load();
}

// Auto generated code (Tools/params_utils.py:define)
const double & AssemblyParams::defaultDragCollisionTolerance() {
    const static double def = 0.0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void AssemblyParams::setDragCollisionTolerance(const double &v) {
    instance()->handle->SetFloat("DragCollisionTolerance",v);
    instance()->DragCollisionTolerance = v;
}

// Auto generated code (Tools/params_utils.py:define)
void AssemblyParams::removeDragCollisionTolerance() {
    instance()->handle->RemoveFloat("DragCollisionTolerance");
}

// Auto generated code (Tools/params_utils.py:define)
const char *AssemblyParams::docSwitchToWB() {
    return QT_TRANSLATE_NOOP("AssemblyParams",
"Switches to the Assembly workbench when an assembly is double-\n"
"clicked for editing. Takes effect at the next double-click.");
}

// Auto generated code (Tools/params_utils.py:define)
bool AssemblyParams::getSwitchToWB() {
    return instance()->SwitchToWB.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & AssemblyParams::defaultSwitchToWB() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void AssemblyParams::setSwitchToWB(const bool &v) {
    instance()->handle->SetBool("SwitchToWB",v);
    instance()->SwitchToWB = v;
}

// Auto generated code (Tools/params_utils.py:define)
void AssemblyParams::removeSwitchToWB() {
    instance()->handle->RemoveBool("SwitchToWB");
}

// Auto generated code (Tools/params_utils.py:define)
const char *AssemblyParams::docJointHighlightColor() {
    return QT_TRANSLATE_NOOP("AssemblyParams",
"Colour the elements a joint connects are shown in while the\n"
"joint is selected or edited. 0, the value while it is not set,\n"
"is as upstream: the preselection colour of the 3D view once that\n"
"is stored, a red until then. Takes effect at the next highlight.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long AssemblyParams::getJointHighlightColor() {
    return instance()->JointHighlightColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & AssemblyParams::defaultJointHighlightColor() {
    const static unsigned long def = 0x00000000;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void AssemblyParams::setJointHighlightColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("JointHighlightColor",v);
    instance()->JointHighlightColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void AssemblyParams::removeJointHighlightColor() {
    instance()->handle->RemoveUnsigned("JointHighlightColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *AssemblyParams::docSolverBackend() {
    return QT_TRANSLATE_NOOP("AssemblyParams",
"The solver assemblies are solved with: Ondsel (the default), Reference (meant for checking the others) or Chrono when the program is built with it. An assembly's own Solver Backend property, when set, takes precedence. A name not available falls back to Ondsel with a warning. Takes effect at the next solve.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string AssemblyParams::getSolverBackend() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->SolverBackend;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & AssemblyParams::defaultSolverBackend() {
    const static std::string def = "Ondsel";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void AssemblyParams::setSolverBackend(const std::string &v) {
    instance()->handle->SetASCII("SolverBackend",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->SolverBackend = v;
}

// Auto generated code (Tools/params_utils.py:define)
void AssemblyParams::removeSolverBackend() {
    instance()->handle->RemoveASCII("SolverBackend");
}

// Auto generated code (Tools/params_utils.py:define)
const char *AssemblyParams::docLogSolverDebug() {
    return QT_TRANSLATE_NOOP("AssemblyParams",
"Writes the dragging steps of the solver to the files\n"
"runPreDrag.asmt and dragging.log, which helps when reporting a\n"
"solver problem. Takes effect the next time the assembly is solved.");
}

// Auto generated code (Tools/params_utils.py:define)
bool AssemblyParams::getLogSolverDebug() {
    return instance()->LogSolverDebug.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & AssemblyParams::defaultLogSolverDebug() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void AssemblyParams::setLogSolverDebug(const bool &v) {
    instance()->handle->SetBool("LogSolverDebug",v);
    instance()->LogSolverDebug = v;
}

// Auto generated code (Tools/params_utils.py:define)
void AssemblyParams::removeLogSolverDebug() {
    instance()->handle->RemoveBool("LogSolverDebug");
}

// Auto generated code (Tools/params_utils.py:define)
const char *AssemblyParams::docBomMirroredSuffix() {
    return QT_TRANSLATE_NOOP("AssemblyParams",
"Text appended to the name of a mirrored part in a bill of\n"
"materials. Takes effect the next time the bill of materials is\n"
"generated.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string AssemblyParams::getBomMirroredSuffix() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->BomMirroredSuffix;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & AssemblyParams::defaultBomMirroredSuffix() {
    const static std::string def = " (mirrored)";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void AssemblyParams::setBomMirroredSuffix(const std::string &v) {
    instance()->handle->SetASCII("BomMirroredSuffix",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->BomMirroredSuffix = v;
}

// Auto generated code (Tools/params_utils.py:define)
void AssemblyParams::removeBomMirroredSuffix() {
    instance()->handle->RemoveASCII("BomMirroredSuffix");
}
//[[[end]]]
