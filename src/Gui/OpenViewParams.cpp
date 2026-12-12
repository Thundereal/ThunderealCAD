/****************************************************************************
 *   Copyright (c) 2026 realthunder <realthunder.dev@gmail.com>             *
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
import OpenViewParams
OpenViewParams.define()
]]]*/

// Auto generated code (Tools/params_utils.py:define)
#include <atomic>
#include <mutex>
#include <shared_mutex>
#include <unordered_map>
#include <App/Application.h>
#include <App/DynamicProperty.h>
#include <App/ParamRegistry.h>
#include "OpenViewParams.h"
using namespace Gui;

// Auto generated code (Tools/params_utils.py:define)
namespace {
class OpenViewParamsP: public ParameterGrp::ObserverType {
public:
    ParameterGrp::handle handle;
    std::unordered_map<const char *,void(*)(OpenViewParamsP*),App::CStringHasher,App::CStringHasher> funcs;
    std::string DocumentTarget;
    std::string DocViewTarget;
    std::string UtilityTarget;
    std::string SplitDirection;
    std::atomic<long> MinimumCellSize;
    mutable std::shared_mutex valueLock;

    // Auto generated code (Tools/params_utils.py:define)
    OpenViewParamsP() {
        handle = App::GetApplication().GetParameterGroupByPath("User parameter:BaseApp/Preferences/View/OpenView");
        handle->Attach(this);

        DocumentTarget = this->handle->GetASCII("DocumentTarget", "Tab");
        funcs["DocumentTarget"] = &OpenViewParamsP::updateDocumentTarget;
        DocViewTarget = this->handle->GetASCII("DocViewTarget", "Split");
        funcs["DocViewTarget"] = &OpenViewParamsP::updateDocViewTarget;
        UtilityTarget = this->handle->GetASCII("UtilityTarget", "Tab");
        funcs["UtilityTarget"] = &OpenViewParamsP::updateUtilityTarget;
        SplitDirection = this->handle->GetASCII("SplitDirection", "Auto");
        funcs["SplitDirection"] = &OpenViewParamsP::updateSplitDirection;
        MinimumCellSize = this->handle->GetInt("MinimumCellSize", 200);
        funcs["MinimumCellSize"] = &OpenViewParamsP::updateMinimumCellSize;
    }

    // Auto generated code (Tools/params_utils.py:define)
    ~OpenViewParamsP() override = default;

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
    static void updateDocumentTarget(OpenViewParamsP *self) {
        auto v = self->handle->GetASCII("DocumentTarget", "Tab");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->DocumentTarget = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDocViewTarget(OpenViewParamsP *self) {
        auto v = self->handle->GetASCII("DocViewTarget", "Split");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->DocViewTarget = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateUtilityTarget(OpenViewParamsP *self) {
        auto v = self->handle->GetASCII("UtilityTarget", "Tab");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->UtilityTarget = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSplitDirection(OpenViewParamsP *self) {
        auto v = self->handle->GetASCII("SplitDirection", "Auto");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->SplitDirection = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMinimumCellSize(OpenViewParamsP *self) {
        self->MinimumCellSize = self->handle->GetInt("MinimumCellSize", 200);
    }
};

// Auto generated code (Tools/params_utils.py:define)
OpenViewParamsP *instance() {
    static OpenViewParamsP *inst = new OpenViewParamsP;
    return inst;
}

} // Anonymous namespace

// Auto generated code (Tools/params_utils.py:define)
static const App::ParamRegistry::Registrar _OpenViewParamsRegistrar({
    App::ParamInfo("Gui", "OpenViewParams", "User parameter:BaseApp/Preferences/View/OpenView", "DocumentTarget", "DocumentTarget", App::ParamInfo::String, "Tab")
        .setTitle("New documents open in")
        .setDoc("Where the first view of a newly opened document lands")
        .setProxy("ComboBox")
        .setItems({{"Their own tab", "", "Tab"}, {"A split beside the current view", "", "Split"}, {"A floating window", "", "Floating"}}, true, true),
    App::ParamInfo("Gui", "OpenViewParams", "User parameter:BaseApp/Preferences/View/OpenView", "DocViewTarget", "DocViewTarget", App::ParamInfo::String, "Split")
        .setTitle("Additional views of a document open in")
        .setDoc("Where a second 3D view, a drawing page, a spreadsheet or the\n"
"CAM simulator of an already open document lands")
        .setProxy("ComboBox")
        .setItems({{"Their own tab", "", "Tab"}, {"A split beside the current view", "", "Split"}, {"A new split, never reusing a cell", "", "NewSplit"}, {"A floating window", "", "Floating"}}, true, true),
    App::ParamInfo("Gui", "OpenViewParams", "User parameter:BaseApp/Preferences/View/OpenView", "UtilityTarget", "UtilityTarget", App::ParamInfo::String, "Tab")
        .setTitle("Utility windows open in")
        .setDoc("Where a window that shows no document data lands, such as the\n"
"dependency graph")
        .setProxy("ComboBox")
        .setItems({{"Their own tab", "", "Tab"}, {"A split beside the current view", "", "Split"}, {"A floating window", "", "Floating"}}, true, true),
    App::ParamInfo("Gui", "OpenViewParams", "User parameter:BaseApp/Preferences/View/OpenView", "SplitDirection", "SplitDirection", App::ParamInfo::String, "Auto")
        .setTitle("New splits go")
        .setDoc("Which way a cell is divided when a view opens in a split")
        .setProxy("ComboBox")
        .setItems({{"Along the longer side", "", "Auto"}, {"To the right", "", "Right"}, {"Below", "", "Down"}}, true, true),
    App::ParamInfo("Gui", "OpenViewParams", "User parameter:BaseApp/Preferences/View/OpenView", "MinimumCellSize", "MinimumCellSize", App::ParamInfo::Int, 200)
        .setTitle("Minimum view cell size")
        .setDoc("The least width and height, in pixels, of a view in a split view area.\n"
"A split that would leave a view smaller than this is not made: a\n"
"drag shows the forbidden cursor and says why in the status bar, a\n"
"menu command also in the report view, and a view opening by itself\n"
"goes to a tab instead. A view dragged on past it, by a corner handle\n"
"or a border, closes. 0 for no limit.")
        .setProxy("SpinBox")
        .setRange(0, 2000, 10, 0),
}, [] { (void)instance(); }, true);

// Auto generated code (Tools/params_utils.py:define)
ParameterGrp::handle OpenViewParams::getHandle() {
    return instance()->handle;
}

// Auto generated code (Tools/params_utils.py:define)
const char *OpenViewParams::docDocumentTarget() {
    return QT_TRANSLATE_NOOP("OpenViewParams",
"Where the first view of a newly opened document lands");
}

// Auto generated code (Tools/params_utils.py:define)
std::string OpenViewParams::getDocumentTarget() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->DocumentTarget;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & OpenViewParams::defaultDocumentTarget() {
    const static std::string def = "Tab";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void OpenViewParams::setDocumentTarget(const std::string &v) {
    instance()->handle->SetASCII("DocumentTarget",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->DocumentTarget = v;
}

// Auto generated code (Tools/params_utils.py:define)
void OpenViewParams::removeDocumentTarget() {
    instance()->handle->RemoveASCII("DocumentTarget");
}

// Auto generated code (Tools/params_utils.py:define)
const char *OpenViewParams::docDocViewTarget() {
    return QT_TRANSLATE_NOOP("OpenViewParams",
"Where a second 3D view, a drawing page, a spreadsheet or the\n"
"CAM simulator of an already open document lands");
}

// Auto generated code (Tools/params_utils.py:define)
std::string OpenViewParams::getDocViewTarget() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->DocViewTarget;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & OpenViewParams::defaultDocViewTarget() {
    const static std::string def = "Split";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void OpenViewParams::setDocViewTarget(const std::string &v) {
    instance()->handle->SetASCII("DocViewTarget",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->DocViewTarget = v;
}

// Auto generated code (Tools/params_utils.py:define)
void OpenViewParams::removeDocViewTarget() {
    instance()->handle->RemoveASCII("DocViewTarget");
}

// Auto generated code (Tools/params_utils.py:define)
const char *OpenViewParams::docUtilityTarget() {
    return QT_TRANSLATE_NOOP("OpenViewParams",
"Where a window that shows no document data lands, such as the\n"
"dependency graph");
}

// Auto generated code (Tools/params_utils.py:define)
std::string OpenViewParams::getUtilityTarget() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->UtilityTarget;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & OpenViewParams::defaultUtilityTarget() {
    const static std::string def = "Tab";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void OpenViewParams::setUtilityTarget(const std::string &v) {
    instance()->handle->SetASCII("UtilityTarget",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->UtilityTarget = v;
}

// Auto generated code (Tools/params_utils.py:define)
void OpenViewParams::removeUtilityTarget() {
    instance()->handle->RemoveASCII("UtilityTarget");
}

// Auto generated code (Tools/params_utils.py:define)
const char *OpenViewParams::docSplitDirection() {
    return QT_TRANSLATE_NOOP("OpenViewParams",
"Which way a cell is divided when a view opens in a split");
}

// Auto generated code (Tools/params_utils.py:define)
std::string OpenViewParams::getSplitDirection() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->SplitDirection;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & OpenViewParams::defaultSplitDirection() {
    const static std::string def = "Auto";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void OpenViewParams::setSplitDirection(const std::string &v) {
    instance()->handle->SetASCII("SplitDirection",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->SplitDirection = v;
}

// Auto generated code (Tools/params_utils.py:define)
void OpenViewParams::removeSplitDirection() {
    instance()->handle->RemoveASCII("SplitDirection");
}

// Auto generated code (Tools/params_utils.py:define)
const char *OpenViewParams::docMinimumCellSize() {
    return QT_TRANSLATE_NOOP("OpenViewParams",
"The least width and height, in pixels, of a view in a split view area.\n"
"A split that would leave a view smaller than this is not made: a\n"
"drag shows the forbidden cursor and says why in the status bar, a\n"
"menu command also in the report view, and a view opening by itself\n"
"goes to a tab instead. A view dragged on past it, by a corner handle\n"
"or a border, closes. 0 for no limit.");
}

// Auto generated code (Tools/params_utils.py:define)
long OpenViewParams::getMinimumCellSize() {
    return instance()->MinimumCellSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & OpenViewParams::defaultMinimumCellSize() {
    const static long def = 200;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void OpenViewParams::setMinimumCellSize(const long &v) {
    instance()->handle->SetInt("MinimumCellSize",v);
    instance()->MinimumCellSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void OpenViewParams::removeMinimumCellSize() {
    instance()->handle->RemoveInt("MinimumCellSize");
}
//[[[end]]]
