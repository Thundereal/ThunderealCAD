/****************************************************************************
 *   Copyright (c) 2020 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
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
import ExprParams
ExprParams.define()
]]]*/

#ifdef FC_OS_MACOSX
    // Both MacOSX and Windows will pass through mouse event for the
    // transparent part of a top level dialog, and we need the mouse event to
    // handle resizing of expression editor. Windows will capture the mouse
    // event as long as there is any non transparency, hence setting alpha to 1
    // works. But OSX seems to require a higher transparency.
#   define FC_EXPR_PARAM_EDIT_BG_ALPHA 16
#else
#   define FC_EXPR_PARAM_EDIT_BG_ALPHA 1
#endif

// Auto generated code (Tools/params_utils.py:define)
#include <atomic>
#include <mutex>
#include <shared_mutex>
#include <unordered_map>
#include <App/Application.h>
#include <App/DynamicProperty.h>
#include <App/ParamRegistry.h>
#include "ExprParams.h"
using namespace Gui;

// Auto generated code (Tools/params_utils.py:define)
namespace {
class ExprParamsP: public ParameterGrp::ObserverType {
public:
    ParameterGrp::handle handle;
    std::unordered_map<const char *,void(*)(ExprParamsP*),App::CStringHasher,App::CStringHasher> funcs;
    std::atomic<bool> CompleterCaseSensitive;
    std::atomic<bool> CompleterMatchExact;
    std::atomic<bool> CompleterUnfiltered;
    std::atomic<bool> NoSystemBackground;
    std::string EditorTrigger;
    std::atomic<bool> AutoHideEditorIcon;
    std::atomic<bool> AllowReturn;
    std::atomic<bool> EvalFuncOnEdit;
    std::atomic<long> EditDialogWidth;
    std::atomic<long> EditDialogHeight;
    std::atomic<long> EditDialogTextHeight;
    std::atomic<long> EditDialogBGAlpha;
    mutable std::shared_mutex valueLock;

    // Auto generated code (Tools/params_utils.py:define)
    ExprParamsP() {
        handle = App::GetApplication().GetParameterGroupByPath("User parameter:BaseApp/Preferences/Expression");
        handle->Attach(this);

        CompleterCaseSensitive = this->handle->GetBool("CompleterCaseSensitive", false);
        funcs["CompleterCaseSensitive"] = &ExprParamsP::updateCompleterCaseSensitive;
        CompleterMatchExact = this->handle->GetBool("CompleterMatchExact", false);
        funcs["CompleterMatchExact"] = &ExprParamsP::updateCompleterMatchExact;
        CompleterUnfiltered = this->handle->GetBool("CompleterUnfiltered", false);
        funcs["CompleterUnfiltered"] = &ExprParamsP::updateCompleterUnfiltered;
        NoSystemBackground = this->handle->GetBool("NoSystemBackground", false);
        funcs["NoSystemBackground"] = &ExprParamsP::updateNoSystemBackground;
        EditorTrigger = this->handle->GetASCII("EditorTrigger", "=");
        funcs["EditorTrigger"] = &ExprParamsP::updateEditorTrigger;
        AutoHideEditorIcon = this->handle->GetBool("AutoHideEditorIcon", true);
        funcs["AutoHideEditorIcon"] = &ExprParamsP::updateAutoHideEditorIcon;
        AllowReturn = this->handle->GetBool("AllowReturn", false);
        funcs["AllowReturn"] = &ExprParamsP::updateAllowReturn;
        EvalFuncOnEdit = this->handle->GetBool("EvalFuncOnEdit", false);
        funcs["EvalFuncOnEdit"] = &ExprParamsP::updateEvalFuncOnEdit;
        EditDialogWidth = this->handle->GetInt("EditDialogWidth", 0);
        funcs["EditDialogWidth"] = &ExprParamsP::updateEditDialogWidth;
        EditDialogHeight = this->handle->GetInt("EditDialogHeight", 0);
        funcs["EditDialogHeight"] = &ExprParamsP::updateEditDialogHeight;
        EditDialogTextHeight = this->handle->GetInt("EditDialogTextHeight", 0);
        funcs["EditDialogTextHeight"] = &ExprParamsP::updateEditDialogTextHeight;
        EditDialogBGAlpha = this->handle->GetInt("EditDialogBGAlpha", FC_EXPR_PARAM_EDIT_BG_ALPHA);
        funcs["EditDialogBGAlpha"] = &ExprParamsP::updateEditDialogBGAlpha;
    }

    // Auto generated code (Tools/params_utils.py:define)
    ~ExprParamsP() override = default;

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
    static void updateCompleterCaseSensitive(ExprParamsP *self) {
        self->CompleterCaseSensitive = self->handle->GetBool("CompleterCaseSensitive", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCompleterMatchExact(ExprParamsP *self) {
        self->CompleterMatchExact = self->handle->GetBool("CompleterMatchExact", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCompleterUnfiltered(ExprParamsP *self) {
        self->CompleterUnfiltered = self->handle->GetBool("CompleterUnfiltered", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateNoSystemBackground(ExprParamsP *self) {
        self->NoSystemBackground = self->handle->GetBool("NoSystemBackground", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateEditorTrigger(ExprParamsP *self) {
        auto v = self->handle->GetASCII("EditorTrigger", "=");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->EditorTrigger = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAutoHideEditorIcon(ExprParamsP *self) {
        self->AutoHideEditorIcon = self->handle->GetBool("AutoHideEditorIcon", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateAllowReturn(ExprParamsP *self) {
        self->AllowReturn = self->handle->GetBool("AllowReturn", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateEvalFuncOnEdit(ExprParamsP *self) {
        self->EvalFuncOnEdit = self->handle->GetBool("EvalFuncOnEdit", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateEditDialogWidth(ExprParamsP *self) {
        self->EditDialogWidth = self->handle->GetInt("EditDialogWidth", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateEditDialogHeight(ExprParamsP *self) {
        self->EditDialogHeight = self->handle->GetInt("EditDialogHeight", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateEditDialogTextHeight(ExprParamsP *self) {
        self->EditDialogTextHeight = self->handle->GetInt("EditDialogTextHeight", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateEditDialogBGAlpha(ExprParamsP *self) {
        self->EditDialogBGAlpha = self->handle->GetInt("EditDialogBGAlpha", FC_EXPR_PARAM_EDIT_BG_ALPHA);
    }
};

// Auto generated code (Tools/params_utils.py:define)
ExprParamsP *instance() {
    static ExprParamsP *inst = new ExprParamsP;
    return inst;
}

} // Anonymous namespace

// Auto generated code (Tools/params_utils.py:define)
static const App::ParamRegistry::Registrar _ExprParamsRegistrar({
    App::ParamInfo("Gui", "ExprParams", "User parameter:BaseApp/Preferences/Expression", "CompleterCaseSensitive", "CompleterCaseSensitive", App::ParamInfo::Bool, false)
        .setTitle("Expression completer with case sensitive")
        .setDoc("Expression completer with case sensitive"),
    App::ParamInfo("Gui", "ExprParams", "User parameter:BaseApp/Preferences/Expression", "CompleterMatchExact", "CompleterMatchExact", App::ParamInfo::Bool, false)
        .setTitle("Expression completer match exact")
        .setDoc("Expression completer match exact"),
    App::ParamInfo("Gui", "ExprParams", "User parameter:BaseApp/Preferences/Expression", "CompleterUnfiltered", "CompleterUnfiltered", App::ParamInfo::Bool, false)
        .setTitle("Expression completer unfiltered completion mode")
        .setDoc("Expression completer unfiltered completion mode"),
    App::ParamInfo("Gui", "ExprParams", "User parameter:BaseApp/Preferences/Expression", "NoSystemBackground", "NoSystemBackground", App::ParamInfo::Bool, false)
        .setTitle("In place editing")
        .setDoc("Enable in place expression editing"),
    App::ParamInfo("Gui", "ExprParams", "User parameter:BaseApp/Preferences/Expression", "EditorTrigger", "EditorTrigger", App::ParamInfo::String, "=")
        .setTitle("Editor trigger shortcut")
        .setDoc("Expression editor trigger character")
        .setProxy("ShortcutEdit"),
    App::ParamInfo("Gui", "ExprParams", "User parameter:BaseApp/Preferences/Expression", "AutoHideEditorIcon", "AutoHideEditorIcon", App::ParamInfo::Bool, true)
        .setTitle("Auto hide editor icon")
        .setDoc("Only show editor icon on mouse over"),
    App::ParamInfo("Gui", "ExprParams", "User parameter:BaseApp/Preferences/Expression", "AllowReturn", "AllowReturn", App::ParamInfo::Bool, false)
        .setTitle("Allow return key in expression edit box")
        .setDoc("Allow return key in expression edit box"),
    App::ParamInfo("Gui", "ExprParams", "User parameter:BaseApp/Preferences/Expression", "EvalFuncOnEdit", "EvalFuncOnEdit", App::ParamInfo::Bool, false)
        .setTitle("Auto evaluate function call when editing expression")
        .setDoc("Auto evaluate function call when editing expression"),
    App::ParamInfo("Gui", "ExprParams", "User parameter:BaseApp/Preferences/Expression", "EditDialogWidth", "EditDialogWidth", App::ParamInfo::Int, 0)
        .setTitle("Edit Dialog Width")
        .setDoc("Width in pixels the expression editor dialog had when it was last\n"
"closed. The dialog opens at least this wide. 0 uses the default."),
    App::ParamInfo("Gui", "ExprParams", "User parameter:BaseApp/Preferences/Expression", "EditDialogHeight", "EditDialogHeight", App::ParamInfo::Int, 0)
        .setTitle("Edit Dialog Height")
        .setDoc("Height in pixels the expression editor dialog had when it was last\n"
"closed. The dialog opens at least this tall. 0 uses the default."),
    App::ParamInfo("Gui", "ExprParams", "User parameter:BaseApp/Preferences/Expression", "EditDialogTextHeight", "EditDialogTextHeight", App::ParamInfo::Int, 0)
        .setTitle("Edit Dialog Text Height")
        .setDoc("Height in pixels the text box of the expression editor dialog had\n"
"when it was last closed. The box opens at least this tall. 0 sizes\n"
"it to the text, between four and eight lines."),
    App::ParamInfo("Gui", "ExprParams", "User parameter:BaseApp/Preferences/Expression", "EditDialogBGAlpha", "EditDialogBGAlpha", App::ParamInfo::Int, FC_EXPR_PARAM_EDIT_BG_ALPHA)
        .setTitle("Background opacity")
        .setDoc("Expression editor background opacity value when using in place editing")
        .setProxy("SpinBox")
        .setRange(0, 255, 1, 0),
}, [] { (void)instance(); }, true);

// Auto generated code (Tools/params_utils.py:define)
ParameterGrp::handle ExprParams::getHandle() {
    return instance()->handle;
}

// Auto generated code (Tools/params_utils.py:define)
const char *ExprParams::docCompleterCaseSensitive() {
    return QT_TRANSLATE_NOOP("ExprParams",
"Expression completer with case sensitive");
}

// Auto generated code (Tools/params_utils.py:define)
bool ExprParams::getCompleterCaseSensitive() {
    return instance()->CompleterCaseSensitive.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ExprParams::defaultCompleterCaseSensitive() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::setCompleterCaseSensitive(const bool &v) {
    instance()->handle->SetBool("CompleterCaseSensitive",v);
    instance()->CompleterCaseSensitive = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::removeCompleterCaseSensitive() {
    instance()->handle->RemoveBool("CompleterCaseSensitive");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ExprParams::docCompleterMatchExact() {
    return QT_TRANSLATE_NOOP("ExprParams",
"Expression completer match exact");
}

// Auto generated code (Tools/params_utils.py:define)
bool ExprParams::getCompleterMatchExact() {
    return instance()->CompleterMatchExact.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ExprParams::defaultCompleterMatchExact() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::setCompleterMatchExact(const bool &v) {
    instance()->handle->SetBool("CompleterMatchExact",v);
    instance()->CompleterMatchExact = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::removeCompleterMatchExact() {
    instance()->handle->RemoveBool("CompleterMatchExact");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ExprParams::docCompleterUnfiltered() {
    return QT_TRANSLATE_NOOP("ExprParams",
"Expression completer unfiltered completion mode");
}

// Auto generated code (Tools/params_utils.py:define)
bool ExprParams::getCompleterUnfiltered() {
    return instance()->CompleterUnfiltered.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ExprParams::defaultCompleterUnfiltered() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::setCompleterUnfiltered(const bool &v) {
    instance()->handle->SetBool("CompleterUnfiltered",v);
    instance()->CompleterUnfiltered = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::removeCompleterUnfiltered() {
    instance()->handle->RemoveBool("CompleterUnfiltered");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ExprParams::docNoSystemBackground() {
    return QT_TRANSLATE_NOOP("ExprParams",
"Enable in place expression editing");
}

// Auto generated code (Tools/params_utils.py:define)
bool ExprParams::getNoSystemBackground() {
    return instance()->NoSystemBackground.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ExprParams::defaultNoSystemBackground() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::setNoSystemBackground(const bool &v) {
    instance()->handle->SetBool("NoSystemBackground",v);
    instance()->NoSystemBackground = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::removeNoSystemBackground() {
    instance()->handle->RemoveBool("NoSystemBackground");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ExprParams::docEditorTrigger() {
    return QT_TRANSLATE_NOOP("ExprParams",
"Expression editor trigger character");
}

// Auto generated code (Tools/params_utils.py:define)
std::string ExprParams::getEditorTrigger() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->EditorTrigger;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & ExprParams::defaultEditorTrigger() {
    const static std::string def = "=";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::setEditorTrigger(const std::string &v) {
    instance()->handle->SetASCII("EditorTrigger",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->EditorTrigger = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::removeEditorTrigger() {
    instance()->handle->RemoveASCII("EditorTrigger");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ExprParams::docAutoHideEditorIcon() {
    return QT_TRANSLATE_NOOP("ExprParams",
"Only show editor icon on mouse over");
}

// Auto generated code (Tools/params_utils.py:define)
bool ExprParams::getAutoHideEditorIcon() {
    return instance()->AutoHideEditorIcon.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ExprParams::defaultAutoHideEditorIcon() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::setAutoHideEditorIcon(const bool &v) {
    instance()->handle->SetBool("AutoHideEditorIcon",v);
    instance()->AutoHideEditorIcon = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::removeAutoHideEditorIcon() {
    instance()->handle->RemoveBool("AutoHideEditorIcon");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ExprParams::docAllowReturn() {
    return QT_TRANSLATE_NOOP("ExprParams",
"Allow return key in expression edit box");
}

// Auto generated code (Tools/params_utils.py:define)
bool ExprParams::getAllowReturn() {
    return instance()->AllowReturn.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ExprParams::defaultAllowReturn() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::setAllowReturn(const bool &v) {
    instance()->handle->SetBool("AllowReturn",v);
    instance()->AllowReturn = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::removeAllowReturn() {
    instance()->handle->RemoveBool("AllowReturn");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ExprParams::docEvalFuncOnEdit() {
    return QT_TRANSLATE_NOOP("ExprParams",
"Auto evaluate function call when editing expression");
}

// Auto generated code (Tools/params_utils.py:define)
bool ExprParams::getEvalFuncOnEdit() {
    return instance()->EvalFuncOnEdit.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & ExprParams::defaultEvalFuncOnEdit() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::setEvalFuncOnEdit(const bool &v) {
    instance()->handle->SetBool("EvalFuncOnEdit",v);
    instance()->EvalFuncOnEdit = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::removeEvalFuncOnEdit() {
    instance()->handle->RemoveBool("EvalFuncOnEdit");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ExprParams::docEditDialogWidth() {
    return QT_TRANSLATE_NOOP("ExprParams",
"Width in pixels the expression editor dialog had when it was last\n"
"closed. The dialog opens at least this wide. 0 uses the default.");
}

// Auto generated code (Tools/params_utils.py:define)
long ExprParams::getEditDialogWidth() {
    return instance()->EditDialogWidth.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ExprParams::defaultEditDialogWidth() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::setEditDialogWidth(const long &v) {
    instance()->handle->SetInt("EditDialogWidth",v);
    instance()->EditDialogWidth = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::removeEditDialogWidth() {
    instance()->handle->RemoveInt("EditDialogWidth");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ExprParams::docEditDialogHeight() {
    return QT_TRANSLATE_NOOP("ExprParams",
"Height in pixels the expression editor dialog had when it was last\n"
"closed. The dialog opens at least this tall. 0 uses the default.");
}

// Auto generated code (Tools/params_utils.py:define)
long ExprParams::getEditDialogHeight() {
    return instance()->EditDialogHeight.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ExprParams::defaultEditDialogHeight() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::setEditDialogHeight(const long &v) {
    instance()->handle->SetInt("EditDialogHeight",v);
    instance()->EditDialogHeight = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::removeEditDialogHeight() {
    instance()->handle->RemoveInt("EditDialogHeight");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ExprParams::docEditDialogTextHeight() {
    return QT_TRANSLATE_NOOP("ExprParams",
"Height in pixels the text box of the expression editor dialog had\n"
"when it was last closed. The box opens at least this tall. 0 sizes\n"
"it to the text, between four and eight lines.");
}

// Auto generated code (Tools/params_utils.py:define)
long ExprParams::getEditDialogTextHeight() {
    return instance()->EditDialogTextHeight.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ExprParams::defaultEditDialogTextHeight() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::setEditDialogTextHeight(const long &v) {
    instance()->handle->SetInt("EditDialogTextHeight",v);
    instance()->EditDialogTextHeight = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::removeEditDialogTextHeight() {
    instance()->handle->RemoveInt("EditDialogTextHeight");
}

// Auto generated code (Tools/params_utils.py:define)
const char *ExprParams::docEditDialogBGAlpha() {
    return QT_TRANSLATE_NOOP("ExprParams",
"Expression editor background opacity value when using in place editing");
}

// Auto generated code (Tools/params_utils.py:define)
long ExprParams::getEditDialogBGAlpha() {
    return instance()->EditDialogBGAlpha.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & ExprParams::defaultEditDialogBGAlpha() {
    const static long def = FC_EXPR_PARAM_EDIT_BG_ALPHA;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::setEditDialogBGAlpha(const long &v) {
    instance()->handle->SetInt("EditDialogBGAlpha",v);
    instance()->EditDialogBGAlpha = v;
}

// Auto generated code (Tools/params_utils.py:define)
void ExprParams::removeEditDialogBGAlpha() {
    instance()->handle->RemoveInt("EditDialogBGAlpha");
}
//[[[end]]]
