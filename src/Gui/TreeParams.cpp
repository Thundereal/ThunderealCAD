/****************************************************************************
 *   Copyright (c) 2022 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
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
#include "Tree.h"

/*[[[cog
import TreeParams
TreeParams.define()
]]]*/

// Auto generated code (Tools/params_utils.py:define)
#include <atomic>
#include <mutex>
#include <shared_mutex>
#include <unordered_map>
#include <App/Application.h>
#include <App/DynamicProperty.h>
#include <App/ParamRegistry.h>
#include "TreeParams.h"
using namespace Gui;

// Auto generated code (Tools/params_utils.py:define)
namespace {
class TreeParamsP: public ParameterGrp::ObserverType {
public:
    ParameterGrp::handle handle;
    std::unordered_map<const char *,void(*)(TreeParamsP*),App::CStringHasher,App::CStringHasher> funcs;
    std::atomic<bool> SyncSelection;
    std::atomic<bool> CheckBoxesSelection;
    std::atomic<bool> SyncView;
    std::atomic<bool> PreSelection;
    std::atomic<bool> SyncPlacement;
    std::atomic<bool> RecordSelection;
    std::atomic<long> DocumentMode;
    std::atomic<long> StatusTimeout;
    std::atomic<long> SelectionTimeout;
    std::atomic<long> PreSelectionTimeout;
    std::atomic<long> PreSelectionDelay;
    std::atomic<long> PreSelectionMinDelay;
    std::atomic<bool> RecomputeOnDrop;
    std::atomic<bool> KeepRootOrder;
    std::atomic<bool> TreeActiveAutoExpand;
    std::atomic<unsigned long> TreeActiveColor;
    std::atomic<bool> TreeActiveColorChecked;
    std::atomic<unsigned long> TreeEditColor;
    std::atomic<bool> TreeEditColorChecked;
    std::atomic<unsigned long> SelectingGroupColor;
    std::atomic<bool> TreeActiveBold;
    std::atomic<bool> TreeActiveItalic;
    std::atomic<bool> TreeActiveUnderlined;
    std::atomic<bool> TreeActiveOverlined;
    std::atomic<long> Indentation;
    std::atomic<bool> LabelExpression;
    std::atomic<long> IconSize;
    std::atomic<long> FontSize;
    std::atomic<long> ItemSpacing;
    std::atomic<unsigned long> ItemBackground;
    std::atomic<long> ItemBackgroundPadding;
    std::atomic<bool> HideColumn;
    std::atomic<bool> HideScrollBarInOverlay;
    std::atomic<bool> HideHeaderView;
    std::atomic<bool> ResizableColumn;
    std::atomic<long> ColumnSize1;
    std::atomic<long> ColumnSize2;
    std::atomic<bool> TreeToolTipIcon;

    // Auto generated code (Tools/params_utils.py:define)
    TreeParamsP() {
        handle = App::GetApplication().GetParameterGroupByPath("User parameter:BaseApp/Preferences/TreeView");
        handle->Attach(this);

        SyncSelection = this->handle->GetBool("SyncSelection", true);
        funcs["SyncSelection"] = &TreeParamsP::updateSyncSelection;
        CheckBoxesSelection = this->handle->GetBool("CheckBoxesSelection", false);
        funcs["CheckBoxesSelection"] = &TreeParamsP::updateCheckBoxesSelection;
        SyncView = this->handle->GetBool("SyncView", true);
        funcs["SyncView"] = &TreeParamsP::updateSyncView;
        PreSelection = this->handle->GetBool("PreSelection", true);
        funcs["PreSelection"] = &TreeParamsP::updatePreSelection;
        SyncPlacement = this->handle->GetBool("SyncPlacement", false);
        funcs["SyncPlacement"] = &TreeParamsP::updateSyncPlacement;
        RecordSelection = this->handle->GetBool("RecordSelection", true);
        funcs["RecordSelection"] = &TreeParamsP::updateRecordSelection;
        DocumentMode = this->handle->GetInt("DocumentMode", 2);
        funcs["DocumentMode"] = &TreeParamsP::updateDocumentMode;
        StatusTimeout = this->handle->GetInt("StatusTimeout", 100);
        funcs["StatusTimeout"] = &TreeParamsP::updateStatusTimeout;
        SelectionTimeout = this->handle->GetInt("SelectionTimeout", 100);
        funcs["SelectionTimeout"] = &TreeParamsP::updateSelectionTimeout;
        PreSelectionTimeout = this->handle->GetInt("PreSelectionTimeout", 500);
        funcs["PreSelectionTimeout"] = &TreeParamsP::updatePreSelectionTimeout;
        PreSelectionDelay = this->handle->GetInt("PreSelectionDelay", 700);
        funcs["PreSelectionDelay"] = &TreeParamsP::updatePreSelectionDelay;
        PreSelectionMinDelay = this->handle->GetInt("PreSelectionMinDelay", 200);
        funcs["PreSelectionMinDelay"] = &TreeParamsP::updatePreSelectionMinDelay;
        RecomputeOnDrop = this->handle->GetBool("RecomputeOnDrop", true);
        funcs["RecomputeOnDrop"] = &TreeParamsP::updateRecomputeOnDrop;
        KeepRootOrder = this->handle->GetBool("KeepRootOrder", true);
        funcs["KeepRootOrder"] = &TreeParamsP::updateKeepRootOrder;
        TreeActiveAutoExpand = this->handle->GetBool("TreeActiveAutoExpand", true);
        funcs["TreeActiveAutoExpand"] = &TreeParamsP::updateTreeActiveAutoExpand;
        TreeActiveColor = this->handle->GetUnsigned("TreeActiveColor", 3873898495);
        funcs["TreeActiveColor"] = &TreeParamsP::updateTreeActiveColor;
        TreeActiveColorChecked = this->handle->GetBool("TreeActiveColorChecked", false);
        funcs["TreeActiveColorChecked"] = &TreeParamsP::updateTreeActiveColorChecked;
        TreeEditColor = this->handle->GetUnsigned("TreeEditColor", 2459042047);
        funcs["TreeEditColor"] = &TreeParamsP::updateTreeEditColor;
        TreeEditColorChecked = this->handle->GetBool("TreeEditColorChecked", false);
        funcs["TreeEditColorChecked"] = &TreeParamsP::updateTreeEditColorChecked;
        SelectingGroupColor = this->handle->GetUnsigned("SelectingGroupColor", 1082163711);
        funcs["SelectingGroupColor"] = &TreeParamsP::updateSelectingGroupColor;
        TreeActiveBold = this->handle->GetBool("TreeActiveBold", true);
        funcs["TreeActiveBold"] = &TreeParamsP::updateTreeActiveBold;
        TreeActiveItalic = this->handle->GetBool("TreeActiveItalic", false);
        funcs["TreeActiveItalic"] = &TreeParamsP::updateTreeActiveItalic;
        TreeActiveUnderlined = this->handle->GetBool("TreeActiveUnderlined", false);
        funcs["TreeActiveUnderlined"] = &TreeParamsP::updateTreeActiveUnderlined;
        TreeActiveOverlined = this->handle->GetBool("TreeActiveOverlined", false);
        funcs["TreeActiveOverlined"] = &TreeParamsP::updateTreeActiveOverlined;
        Indentation = this->handle->GetInt("Indentation", 0);
        funcs["Indentation"] = &TreeParamsP::updateIndentation;
        LabelExpression = this->handle->GetBool("LabelExpression", false);
        funcs["LabelExpression"] = &TreeParamsP::updateLabelExpression;
        IconSize = this->handle->GetInt("IconSize", 0);
        funcs["IconSize"] = &TreeParamsP::updateIconSize;
        FontSize = this->handle->GetInt("FontSize", 0);
        funcs["FontSize"] = &TreeParamsP::updateFontSize;
        ItemSpacing = this->handle->GetInt("ItemSpacing", 0);
        funcs["ItemSpacing"] = &TreeParamsP::updateItemSpacing;
        ItemBackground = this->handle->GetUnsigned("ItemBackground", 0x00000000);
        funcs["ItemBackground"] = &TreeParamsP::updateItemBackground;
        ItemBackgroundPadding = this->handle->GetInt("ItemBackgroundPadding", 0);
        funcs["ItemBackgroundPadding"] = &TreeParamsP::updateItemBackgroundPadding;
        HideColumn = this->handle->GetBool("HideColumn", true);
        funcs["HideColumn"] = &TreeParamsP::updateHideColumn;
        HideScrollBarInOverlay = this->handle->GetBool("HideScrollBarInOverlay", false);
        funcs["HideScrollBarInOverlay"] = &TreeParamsP::updateHideScrollBarInOverlay;
        HideHeaderView = this->handle->GetBool("HideHeaderView", true);
        funcs["HideHeaderView"] = &TreeParamsP::updateHideHeaderView;
        ResizableColumn = this->handle->GetBool("ResizableColumn", false);
        funcs["ResizableColumn"] = &TreeParamsP::updateResizableColumn;
        ColumnSize1 = this->handle->GetInt("ColumnSize1", 0);
        funcs["ColumnSize1"] = &TreeParamsP::updateColumnSize1;
        ColumnSize2 = this->handle->GetInt("ColumnSize2", 0);
        funcs["ColumnSize2"] = &TreeParamsP::updateColumnSize2;
        TreeToolTipIcon = this->handle->GetBool("TreeToolTipIcon", false);
        funcs["TreeToolTipIcon"] = &TreeParamsP::updateTreeToolTipIcon;
    }

    // Auto generated code (Tools/params_utils.py:define)
    ~TreeParamsP() override = default;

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
    static void updateSyncSelection(TreeParamsP *self) {
        auto v = self->handle->GetBool("SyncSelection", true);
        if (self->SyncSelection.exchange(v) != v) {
            TreeParams::onSyncSelectionChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCheckBoxesSelection(TreeParamsP *self) {
        auto v = self->handle->GetBool("CheckBoxesSelection", false);
        if (self->CheckBoxesSelection.exchange(v) != v) {
            TreeParams::onCheckBoxesSelectionChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSyncView(TreeParamsP *self) {
        self->SyncView = self->handle->GetBool("SyncView", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePreSelection(TreeParamsP *self) {
        self->PreSelection = self->handle->GetBool("PreSelection", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSyncPlacement(TreeParamsP *self) {
        self->SyncPlacement = self->handle->GetBool("SyncPlacement", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateRecordSelection(TreeParamsP *self) {
        self->RecordSelection = self->handle->GetBool("RecordSelection", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDocumentMode(TreeParamsP *self) {
        auto v = self->handle->GetInt("DocumentMode", 2);
        if (self->DocumentMode.exchange(v) != v) {
            TreeParams::onDocumentModeChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateStatusTimeout(TreeParamsP *self) {
        self->StatusTimeout = self->handle->GetInt("StatusTimeout", 100);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSelectionTimeout(TreeParamsP *self) {
        self->SelectionTimeout = self->handle->GetInt("SelectionTimeout", 100);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePreSelectionTimeout(TreeParamsP *self) {
        self->PreSelectionTimeout = self->handle->GetInt("PreSelectionTimeout", 500);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePreSelectionDelay(TreeParamsP *self) {
        self->PreSelectionDelay = self->handle->GetInt("PreSelectionDelay", 700);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updatePreSelectionMinDelay(TreeParamsP *self) {
        self->PreSelectionMinDelay = self->handle->GetInt("PreSelectionMinDelay", 200);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateRecomputeOnDrop(TreeParamsP *self) {
        self->RecomputeOnDrop = self->handle->GetBool("RecomputeOnDrop", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateKeepRootOrder(TreeParamsP *self) {
        self->KeepRootOrder = self->handle->GetBool("KeepRootOrder", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTreeActiveAutoExpand(TreeParamsP *self) {
        self->TreeActiveAutoExpand = self->handle->GetBool("TreeActiveAutoExpand", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTreeActiveColor(TreeParamsP *self) {
        auto v = self->handle->GetUnsigned("TreeActiveColor", 3873898495);
        if (self->TreeActiveColor.exchange(v) != v) {
            TreeParams::onTreeActiveColorChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTreeActiveColorChecked(TreeParamsP *self) {
        self->TreeActiveColorChecked = self->handle->GetBool("TreeActiveColorChecked", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTreeEditColor(TreeParamsP *self) {
        auto v = self->handle->GetUnsigned("TreeEditColor", 2459042047);
        if (self->TreeEditColor.exchange(v) != v) {
            TreeParams::onTreeEditColorChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTreeEditColorChecked(TreeParamsP *self) {
        self->TreeEditColorChecked = self->handle->GetBool("TreeEditColorChecked", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateSelectingGroupColor(TreeParamsP *self) {
        auto v = self->handle->GetUnsigned("SelectingGroupColor", 1082163711);
        if (self->SelectingGroupColor.exchange(v) != v) {
            TreeParams::onSelectingGroupColorChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTreeActiveBold(TreeParamsP *self) {
        auto v = self->handle->GetBool("TreeActiveBold", true);
        if (self->TreeActiveBold.exchange(v) != v) {
            TreeParams::onTreeActiveBoldChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTreeActiveItalic(TreeParamsP *self) {
        auto v = self->handle->GetBool("TreeActiveItalic", false);
        if (self->TreeActiveItalic.exchange(v) != v) {
            TreeParams::onTreeActiveItalicChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTreeActiveUnderlined(TreeParamsP *self) {
        auto v = self->handle->GetBool("TreeActiveUnderlined", false);
        if (self->TreeActiveUnderlined.exchange(v) != v) {
            TreeParams::onTreeActiveUnderlinedChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTreeActiveOverlined(TreeParamsP *self) {
        auto v = self->handle->GetBool("TreeActiveOverlined", false);
        if (self->TreeActiveOverlined.exchange(v) != v) {
            TreeParams::onTreeActiveOverlinedChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateIndentation(TreeParamsP *self) {
        auto v = self->handle->GetInt("Indentation", 0);
        if (self->Indentation.exchange(v) != v) {
            TreeParams::onIndentationChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateLabelExpression(TreeParamsP *self) {
        self->LabelExpression = self->handle->GetBool("LabelExpression", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateIconSize(TreeParamsP *self) {
        auto v = self->handle->GetInt("IconSize", 0);
        if (self->IconSize.exchange(v) != v) {
            TreeParams::onIconSizeChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateFontSize(TreeParamsP *self) {
        auto v = self->handle->GetInt("FontSize", 0);
        if (self->FontSize.exchange(v) != v) {
            TreeParams::onFontSizeChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateItemSpacing(TreeParamsP *self) {
        auto v = self->handle->GetInt("ItemSpacing", 0);
        if (self->ItemSpacing.exchange(v) != v) {
            TreeParams::onItemSpacingChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateItemBackground(TreeParamsP *self) {
        auto v = self->handle->GetUnsigned("ItemBackground", 0x00000000);
        if (self->ItemBackground.exchange(v) != v) {
            TreeParams::onItemBackgroundChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateItemBackgroundPadding(TreeParamsP *self) {
        auto v = self->handle->GetInt("ItemBackgroundPadding", 0);
        if (self->ItemBackgroundPadding.exchange(v) != v) {
            TreeParams::onItemBackgroundPaddingChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHideColumn(TreeParamsP *self) {
        auto v = self->handle->GetBool("HideColumn", true);
        if (self->HideColumn.exchange(v) != v) {
            TreeParams::onHideColumnChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHideScrollBarInOverlay(TreeParamsP *self) {
        self->HideScrollBarInOverlay = self->handle->GetBool("HideScrollBarInOverlay", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateHideHeaderView(TreeParamsP *self) {
        self->HideHeaderView = self->handle->GetBool("HideHeaderView", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateResizableColumn(TreeParamsP *self) {
        auto v = self->handle->GetBool("ResizableColumn", false);
        if (self->ResizableColumn.exchange(v) != v) {
            TreeParams::onResizableColumnChanged();
        }
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateColumnSize1(TreeParamsP *self) {
        self->ColumnSize1 = self->handle->GetInt("ColumnSize1", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateColumnSize2(TreeParamsP *self) {
        self->ColumnSize2 = self->handle->GetInt("ColumnSize2", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTreeToolTipIcon(TreeParamsP *self) {
        self->TreeToolTipIcon = self->handle->GetBool("TreeToolTipIcon", false);
    }
};

// Auto generated code (Tools/params_utils.py:define)
TreeParamsP *instance() {
    static TreeParamsP *inst = new TreeParamsP;
    return inst;
}

} // Anonymous namespace

// Auto generated code (Tools/params_utils.py:define)
static const App::ParamRegistry::Registrar _TreeParamsRegistrar({
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "SyncSelection", "SyncSelection", App::ParamInfo::Bool, true)
        .setTitle("Auto expand tree item when the corresponding object is selected in 3D view")
        .setDoc("Expand the tree view to show the item of an object when it is\n"
"selected in the 3D view, and scroll to it. When off, the item is\n"
"selected without expanding its parents.")
        .setOnChange(),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "CheckBoxesSelection", "CheckBoxesSelection", App::ParamInfo::Bool, false)
        .setTitle("Add checkboxes for selection in document tree")
        .setDoc("Show a checkbox on every object in the tree view. Ticking the box\n"
"selects the object and clearing it deselects the object.")
        .setOnChange(),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "SyncView", "SyncView", App::ParamInfo::Bool, true)
        .setTitle("Auto switch to the 3D view containing the selected item")
        .setDoc("Switch to the 3D view that shows an object when its item is selected\n"
"in the tree view."),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "PreSelection", "PreSelection", App::ParamInfo::Bool, true)
        .setTitle("Preselect the object in 3D view when mouse over the tree item")
        .setDoc("Preselect an object in the 3D view while the mouse rests on its item\n"
"in the tree view."),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "SyncPlacement", "SyncPlacement", App::ParamInfo::Bool, false)
        .setTitle("Sync Placement")
        .setDoc("Adjust the placement of an object dragged and dropped in the tree\n"
"view into another coordinate system, so that it stays where it was\n"
"in space."),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "RecordSelection", "RecordSelection", App::ParamInfo::Bool, true)
        .setTitle("Record selection in tree view in order to go back/forward using navigation button")
        .setDoc("Record every selection, so that the selection back and forward\n"
"buttons can step through earlier selections."),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "DocumentMode", "DocumentMode", App::ParamInfo::Int, 2)
        .setTitle("Document Mode")
        .setDoc("How open documents are listed in the tree view. 0 shows only the\n"
"active document, 1 shows all documents, 2 shows all and expands the\n"
"active one while collapsing the others.")
        .setOnChange(),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "StatusTimeout", "StatusTimeout", App::ParamInfo::Int, 100)
        .setTitle("Status Timeout")
        .setDoc("Milliseconds the tree view waits before it refreshes its items after\n"
"objects change. Changes within that time are handled in one pass."),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "SelectionTimeout", "SelectionTimeout", App::ParamInfo::Int, 100)
        .setTitle("Selection Timeout")
        .setDoc("Milliseconds the tree view waits before it follows a change of the\n"
"selection. Changes within that time are handled in one pass."),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "PreSelectionTimeout", "PreSelectionTimeout", App::ParamInfo::Int, 500)
        .setTitle("Pre Selection Timeout")
        .setDoc("Milliseconds the mouse must rest on a tree view item before its\n"
"object is preselected in the 3D view. Applies when nothing was\n"
"preselected from the tree within PreSelectionDelay."),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "PreSelectionDelay", "PreSelectionDelay", App::ParamInfo::Int, 700)
        .setTitle("Pre Selection Delay")
        .setDoc("Milliseconds after a preselection from the tree view during which\n"
"moving to another item preselects it at once. After that the mouse\n"
"has to rest for PreSelectionTimeout again."),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "PreSelectionMinDelay", "PreSelectionMinDelay", App::ParamInfo::Int, 200)
        .setTitle("Pre Selection Min Delay")
        .setDoc("Shortest time in milliseconds between two preselections from the\n"
"tree view. Moving across items faster than this waits before the\n"
"next one is preselected. 0 sets no limit."),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "RecomputeOnDrop", "RecomputeOnDrop", App::ParamInfo::Bool, true)
        .setTitle("Recompute On Drop")
        .setDoc("Recompute the document after objects are dragged and dropped in the\n"
"tree view."),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "KeepRootOrder", "KeepRootOrder", App::ParamInfo::Bool, true)
        .setTitle("Keep Root Order")
        .setDoc("Keep the top level objects of the tree view in the order they were\n"
"created. An object that returns to the top level goes back to its\n"
"place instead of to the end."),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "TreeActiveAutoExpand", "TreeActiveAutoExpand", App::ParamInfo::Bool, true)
        .setTitle("Tree Active Auto Expand")
        .setDoc("Expand the tree view item of an object when it becomes the active\n"
"one, such as the active body or part. Objects that ask for it are\n"
"collapsed again when they stop being active."),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "TreeActiveColor", "TreeActiveColor", App::ParamInfo::UInt, 3873898495)
        .setTitle("Tree Active Color")
        .setDoc("Background colour of the tree view item of an active object, such\n"
"as the active body or part.")
        .setOnChange(),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "TreeActiveColorChecked", "TreeActiveColorChecked", App::ParamInfo::Bool, false)
        .setTitle("Tree Active Color Checked")
        .setDoc("Set by the program once it has looked at the stored background colour of the active object. The Light themes used to store a magenta; one found on that first look is replaced by the colour they have now. A magenta chosen afterwards stays."),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "TreeEditColor", "TreeEditColor", App::ParamInfo::UInt, 2459042047)
        .setTitle("Tree Edit Color")
        .setDoc("Background colour of the tree view item of the object being edited.")
        .setOnChange(),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "TreeEditColorChecked", "TreeEditColorChecked", App::ParamInfo::Bool, false)
        .setTitle("Tree Edit Color Checked")
        .setDoc("Set by the program once it has looked at the stored background colour of the object being edited. The Dark and Light themes used to store the blue of their selection; one found on that first look is replaced by the green they have now. A blue chosen afterwards stays."),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "SelectingGroupColor", "SelectingGroupColor", App::ParamInfo::UInt, 1082163711)
        .setTitle("Selecting Group Color")
        .setDoc("Background colour of the tree view item marked with 'Toggle\n"
"selecting group'. A pick in the 3D view inside that group selects\n"
"its child object as a whole.")
        .setOnChange(),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "TreeActiveBold", "TreeActiveBold", App::ParamInfo::Bool, true)
        .setTitle("Tree Active Bold")
        .setDoc("Show the label of an active object, such as the active body or part,\n"
"in bold in the tree view.")
        .setOnChange(),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "TreeActiveItalic", "TreeActiveItalic", App::ParamInfo::Bool, false)
        .setTitle("Tree Active Italic")
        .setDoc("Show the label of an active object, such as the active body or part,\n"
"in italics in the tree view.")
        .setOnChange(),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "TreeActiveUnderlined", "TreeActiveUnderlined", App::ParamInfo::Bool, false)
        .setTitle("Tree Active Underlined")
        .setDoc("Underline the label of an active object, such as the active body or\n"
"part, in the tree view.")
        .setOnChange(),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "TreeActiveOverlined", "TreeActiveOverlined", App::ParamInfo::Bool, false)
        .setTitle("Tree Active Overlined")
        .setDoc("Draw a line over the label of an active object, such as the active\n"
"body or part, in the tree view.")
        .setOnChange(),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "Indentation", "Indentation", App::ParamInfo::Int, 0)
        .setTitle("Indentation")
        .setDoc("Width in pixels by which each level of the tree view is indented. 0\n"
"uses the default of the style. Applies to tree views created\n"
"afterwards.")
        .setOnChange(),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "LabelExpression", "LabelExpression", App::ParamInfo::Bool, false)
        .setTitle("Label Expression")
        .setDoc("Edit an object's label in the tree view with an editor that accepts\n"
"an expression, so that the label can be bound to one."),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "IconSize", "IconSize", App::ParamInfo::Int, 0)
        .setTitle("Icon Size")
        .setDoc("Size in pixels of the icons in the tree view, which also sets the\n"
"row height. 0 uses the system default size.")
        .setOnChange(),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "FontSize", "FontSize", App::ParamInfo::Int, 0)
        .setTitle("Font Size")
        .setDoc("Point size of the label font in the tree view. 0 uses the\n"
"application font size.")
        .setOnChange(),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "ItemSpacing", "ItemSpacing", App::ParamInfo::Int, 0)
        .setTitle("Item Spacing")
        .setDoc("Extra height in pixels added to every row of the tree view.")
        .setOnChange(),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "ItemBackground", "ItemBackground", App::ParamInfo::Hex, 0x00000000)
        .setTitle("Item background color")
        .setDoc("Background of the items of an overlaid tree view, and of the text of\n"
"an overlaid Python console, report view and selection view. Only\n"
"used while 'Item background follows the theme' is off; with no\n"
"colour set the text views keep their own background.")
        .setOnChange()
        .setProxy("Color")
        .setTransparency(true),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "ItemBackgroundPadding", "ItemBackgroundPadding", App::ParamInfo::Int, 0)
        .setTitle("Item background padding")
        .setDoc("Tree view item background padding.")
        .setOnChange()
        .setProxy("SpinBox")
        .setRange(0, 100, 1, 0),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "HideColumn", "HideColumn", App::ParamInfo::Bool, true)
        .setTitle("Hide extra column")
        .setDoc("Hide extra tree view column for item description.")
        .setOnChange(),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "HideScrollBarInOverlay", "HideScrollBarInOverlay", App::ParamInfo::Bool, false)
        .setTitle("Hide scroll bar")
        .setDoc("Hide tree view scroll bar in dock overlay. Off, the tree shows thin\n"
"scroll bars laid over it there, as the other lists do."),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "HideHeaderView", "HideHeaderView", App::ParamInfo::Bool, true)
        .setTitle("Hide header")
        .setDoc("Hide tree view header view in dock overlay."),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "ResizableColumn", "ResizableColumn", App::ParamInfo::Bool, false)
        .setTitle("Resizable columns")
        .setDoc("Allow tree view columns to be manually resized.")
        .setOnChange(),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "ColumnSize1", "ColumnSize1", App::ParamInfo::Int, 0)
        .setTitle("Column Size1")
        .setDoc("Width in pixels of the first tree view column, remembered when the\n"
"column is resized by hand. Used only with resizable columns. 0\n"
"leaves the width alone."),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "ColumnSize2", "ColumnSize2", App::ParamInfo::Int, 0)
        .setTitle("Column Size2")
        .setDoc("Width in pixels of the second tree view column, remembered when the\n"
"column is resized by hand. Used only with resizable columns. 0\n"
"leaves the width alone."),
    App::ParamInfo("Gui", "TreeParams", "User parameter:BaseApp/Preferences/TreeView", "TreeToolTipIcon", "TreeToolTipIcon", App::ParamInfo::Bool, false)
        .setTitle("Show icon in tool tip")
        .setDoc("Show the icon of the object in the tool tip of its tree view item."),
}, [] { (void)instance(); }, true);

// Auto generated code (Tools/params_utils.py:define)
ParameterGrp::handle TreeParams::getHandle() {
    return instance()->handle;
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docSyncSelection() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Expand the tree view to show the item of an object when it is\n"
"selected in the 3D view, and scroll to it. When off, the item is\n"
"selected without expanding its parents.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TreeParams::getSyncSelection() {
    return instance()->SyncSelection.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TreeParams::defaultSyncSelection() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setSyncSelection(const bool &v) {
    instance()->handle->SetBool("SyncSelection",v);
    instance()->SyncSelection = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeSyncSelection() {
    instance()->handle->RemoveBool("SyncSelection");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docCheckBoxesSelection() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Show a checkbox on every object in the tree view. Ticking the box\n"
"selects the object and clearing it deselects the object.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TreeParams::getCheckBoxesSelection() {
    return instance()->CheckBoxesSelection.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TreeParams::defaultCheckBoxesSelection() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setCheckBoxesSelection(const bool &v) {
    instance()->handle->SetBool("CheckBoxesSelection",v);
    instance()->CheckBoxesSelection = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeCheckBoxesSelection() {
    instance()->handle->RemoveBool("CheckBoxesSelection");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docSyncView() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Switch to the 3D view that shows an object when its item is selected\n"
"in the tree view.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TreeParams::getSyncView() {
    return instance()->SyncView.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TreeParams::defaultSyncView() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setSyncView(const bool &v) {
    instance()->handle->SetBool("SyncView",v);
    instance()->SyncView = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeSyncView() {
    instance()->handle->RemoveBool("SyncView");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docPreSelection() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Preselect an object in the 3D view while the mouse rests on its item\n"
"in the tree view.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TreeParams::getPreSelection() {
    return instance()->PreSelection.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TreeParams::defaultPreSelection() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setPreSelection(const bool &v) {
    instance()->handle->SetBool("PreSelection",v);
    instance()->PreSelection = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removePreSelection() {
    instance()->handle->RemoveBool("PreSelection");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docSyncPlacement() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Adjust the placement of an object dragged and dropped in the tree\n"
"view into another coordinate system, so that it stays where it was\n"
"in space.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TreeParams::getSyncPlacement() {
    return instance()->SyncPlacement.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TreeParams::defaultSyncPlacement() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setSyncPlacement(const bool &v) {
    instance()->handle->SetBool("SyncPlacement",v);
    instance()->SyncPlacement = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeSyncPlacement() {
    instance()->handle->RemoveBool("SyncPlacement");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docRecordSelection() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Record every selection, so that the selection back and forward\n"
"buttons can step through earlier selections.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TreeParams::getRecordSelection() {
    return instance()->RecordSelection.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TreeParams::defaultRecordSelection() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setRecordSelection(const bool &v) {
    instance()->handle->SetBool("RecordSelection",v);
    instance()->RecordSelection = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeRecordSelection() {
    instance()->handle->RemoveBool("RecordSelection");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docDocumentMode() {
    return QT_TRANSLATE_NOOP("TreeParams",
"How open documents are listed in the tree view. 0 shows only the\n"
"active document, 1 shows all documents, 2 shows all and expands the\n"
"active one while collapsing the others.");
}

// Auto generated code (Tools/params_utils.py:define)
long TreeParams::getDocumentMode() {
    return instance()->DocumentMode.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TreeParams::defaultDocumentMode() {
    const static long def = 2;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setDocumentMode(const long &v) {
    instance()->handle->SetInt("DocumentMode",v);
    instance()->DocumentMode = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeDocumentMode() {
    instance()->handle->RemoveInt("DocumentMode");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docStatusTimeout() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Milliseconds the tree view waits before it refreshes its items after\n"
"objects change. Changes within that time are handled in one pass.");
}

// Auto generated code (Tools/params_utils.py:define)
long TreeParams::getStatusTimeout() {
    return instance()->StatusTimeout.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TreeParams::defaultStatusTimeout() {
    const static long def = 100;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setStatusTimeout(const long &v) {
    instance()->handle->SetInt("StatusTimeout",v);
    instance()->StatusTimeout = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeStatusTimeout() {
    instance()->handle->RemoveInt("StatusTimeout");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docSelectionTimeout() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Milliseconds the tree view waits before it follows a change of the\n"
"selection. Changes within that time are handled in one pass.");
}

// Auto generated code (Tools/params_utils.py:define)
long TreeParams::getSelectionTimeout() {
    return instance()->SelectionTimeout.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TreeParams::defaultSelectionTimeout() {
    const static long def = 100;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setSelectionTimeout(const long &v) {
    instance()->handle->SetInt("SelectionTimeout",v);
    instance()->SelectionTimeout = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeSelectionTimeout() {
    instance()->handle->RemoveInt("SelectionTimeout");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docPreSelectionTimeout() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Milliseconds the mouse must rest on a tree view item before its\n"
"object is preselected in the 3D view. Applies when nothing was\n"
"preselected from the tree within PreSelectionDelay.");
}

// Auto generated code (Tools/params_utils.py:define)
long TreeParams::getPreSelectionTimeout() {
    return instance()->PreSelectionTimeout.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TreeParams::defaultPreSelectionTimeout() {
    const static long def = 500;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setPreSelectionTimeout(const long &v) {
    instance()->handle->SetInt("PreSelectionTimeout",v);
    instance()->PreSelectionTimeout = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removePreSelectionTimeout() {
    instance()->handle->RemoveInt("PreSelectionTimeout");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docPreSelectionDelay() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Milliseconds after a preselection from the tree view during which\n"
"moving to another item preselects it at once. After that the mouse\n"
"has to rest for PreSelectionTimeout again.");
}

// Auto generated code (Tools/params_utils.py:define)
long TreeParams::getPreSelectionDelay() {
    return instance()->PreSelectionDelay.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TreeParams::defaultPreSelectionDelay() {
    const static long def = 700;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setPreSelectionDelay(const long &v) {
    instance()->handle->SetInt("PreSelectionDelay",v);
    instance()->PreSelectionDelay = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removePreSelectionDelay() {
    instance()->handle->RemoveInt("PreSelectionDelay");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docPreSelectionMinDelay() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Shortest time in milliseconds between two preselections from the\n"
"tree view. Moving across items faster than this waits before the\n"
"next one is preselected. 0 sets no limit.");
}

// Auto generated code (Tools/params_utils.py:define)
long TreeParams::getPreSelectionMinDelay() {
    return instance()->PreSelectionMinDelay.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TreeParams::defaultPreSelectionMinDelay() {
    const static long def = 200;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setPreSelectionMinDelay(const long &v) {
    instance()->handle->SetInt("PreSelectionMinDelay",v);
    instance()->PreSelectionMinDelay = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removePreSelectionMinDelay() {
    instance()->handle->RemoveInt("PreSelectionMinDelay");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docRecomputeOnDrop() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Recompute the document after objects are dragged and dropped in the\n"
"tree view.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TreeParams::getRecomputeOnDrop() {
    return instance()->RecomputeOnDrop.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TreeParams::defaultRecomputeOnDrop() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setRecomputeOnDrop(const bool &v) {
    instance()->handle->SetBool("RecomputeOnDrop",v);
    instance()->RecomputeOnDrop = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeRecomputeOnDrop() {
    instance()->handle->RemoveBool("RecomputeOnDrop");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docKeepRootOrder() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Keep the top level objects of the tree view in the order they were\n"
"created. An object that returns to the top level goes back to its\n"
"place instead of to the end.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TreeParams::getKeepRootOrder() {
    return instance()->KeepRootOrder.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TreeParams::defaultKeepRootOrder() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setKeepRootOrder(const bool &v) {
    instance()->handle->SetBool("KeepRootOrder",v);
    instance()->KeepRootOrder = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeKeepRootOrder() {
    instance()->handle->RemoveBool("KeepRootOrder");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docTreeActiveAutoExpand() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Expand the tree view item of an object when it becomes the active\n"
"one, such as the active body or part. Objects that ask for it are\n"
"collapsed again when they stop being active.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TreeParams::getTreeActiveAutoExpand() {
    return instance()->TreeActiveAutoExpand.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TreeParams::defaultTreeActiveAutoExpand() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setTreeActiveAutoExpand(const bool &v) {
    instance()->handle->SetBool("TreeActiveAutoExpand",v);
    instance()->TreeActiveAutoExpand = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeTreeActiveAutoExpand() {
    instance()->handle->RemoveBool("TreeActiveAutoExpand");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docTreeActiveColor() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Background colour of the tree view item of an active object, such\n"
"as the active body or part.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TreeParams::getTreeActiveColor() {
    return instance()->TreeActiveColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TreeParams::defaultTreeActiveColor() {
    const static unsigned long def = 3873898495;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setTreeActiveColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("TreeActiveColor",v);
    instance()->TreeActiveColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeTreeActiveColor() {
    instance()->handle->RemoveUnsigned("TreeActiveColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docTreeActiveColorChecked() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Set by the program once it has looked at the stored background colour of the active object. The Light themes used to store a magenta; one found on that first look is replaced by the colour they have now. A magenta chosen afterwards stays.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TreeParams::getTreeActiveColorChecked() {
    return instance()->TreeActiveColorChecked.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TreeParams::defaultTreeActiveColorChecked() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setTreeActiveColorChecked(const bool &v) {
    instance()->handle->SetBool("TreeActiveColorChecked",v);
    instance()->TreeActiveColorChecked = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeTreeActiveColorChecked() {
    instance()->handle->RemoveBool("TreeActiveColorChecked");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docTreeEditColor() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Background colour of the tree view item of the object being edited.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TreeParams::getTreeEditColor() {
    return instance()->TreeEditColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TreeParams::defaultTreeEditColor() {
    const static unsigned long def = 2459042047;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setTreeEditColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("TreeEditColor",v);
    instance()->TreeEditColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeTreeEditColor() {
    instance()->handle->RemoveUnsigned("TreeEditColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docTreeEditColorChecked() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Set by the program once it has looked at the stored background colour of the object being edited. The Dark and Light themes used to store the blue of their selection; one found on that first look is replaced by the green they have now. A blue chosen afterwards stays.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TreeParams::getTreeEditColorChecked() {
    return instance()->TreeEditColorChecked.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TreeParams::defaultTreeEditColorChecked() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setTreeEditColorChecked(const bool &v) {
    instance()->handle->SetBool("TreeEditColorChecked",v);
    instance()->TreeEditColorChecked = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeTreeEditColorChecked() {
    instance()->handle->RemoveBool("TreeEditColorChecked");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docSelectingGroupColor() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Background colour of the tree view item marked with 'Toggle\n"
"selecting group'. A pick in the 3D view inside that group selects\n"
"its child object as a whole.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TreeParams::getSelectingGroupColor() {
    return instance()->SelectingGroupColor.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TreeParams::defaultSelectingGroupColor() {
    const static unsigned long def = 1082163711;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setSelectingGroupColor(const unsigned long &v) {
    instance()->handle->SetUnsigned("SelectingGroupColor",v);
    instance()->SelectingGroupColor = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeSelectingGroupColor() {
    instance()->handle->RemoveUnsigned("SelectingGroupColor");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docTreeActiveBold() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Show the label of an active object, such as the active body or part,\n"
"in bold in the tree view.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TreeParams::getTreeActiveBold() {
    return instance()->TreeActiveBold.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TreeParams::defaultTreeActiveBold() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setTreeActiveBold(const bool &v) {
    instance()->handle->SetBool("TreeActiveBold",v);
    instance()->TreeActiveBold = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeTreeActiveBold() {
    instance()->handle->RemoveBool("TreeActiveBold");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docTreeActiveItalic() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Show the label of an active object, such as the active body or part,\n"
"in italics in the tree view.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TreeParams::getTreeActiveItalic() {
    return instance()->TreeActiveItalic.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TreeParams::defaultTreeActiveItalic() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setTreeActiveItalic(const bool &v) {
    instance()->handle->SetBool("TreeActiveItalic",v);
    instance()->TreeActiveItalic = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeTreeActiveItalic() {
    instance()->handle->RemoveBool("TreeActiveItalic");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docTreeActiveUnderlined() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Underline the label of an active object, such as the active body or\n"
"part, in the tree view.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TreeParams::getTreeActiveUnderlined() {
    return instance()->TreeActiveUnderlined.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TreeParams::defaultTreeActiveUnderlined() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setTreeActiveUnderlined(const bool &v) {
    instance()->handle->SetBool("TreeActiveUnderlined",v);
    instance()->TreeActiveUnderlined = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeTreeActiveUnderlined() {
    instance()->handle->RemoveBool("TreeActiveUnderlined");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docTreeActiveOverlined() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Draw a line over the label of an active object, such as the active\n"
"body or part, in the tree view.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TreeParams::getTreeActiveOverlined() {
    return instance()->TreeActiveOverlined.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TreeParams::defaultTreeActiveOverlined() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setTreeActiveOverlined(const bool &v) {
    instance()->handle->SetBool("TreeActiveOverlined",v);
    instance()->TreeActiveOverlined = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeTreeActiveOverlined() {
    instance()->handle->RemoveBool("TreeActiveOverlined");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docIndentation() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Width in pixels by which each level of the tree view is indented. 0\n"
"uses the default of the style. Applies to tree views created\n"
"afterwards.");
}

// Auto generated code (Tools/params_utils.py:define)
long TreeParams::getIndentation() {
    return instance()->Indentation.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TreeParams::defaultIndentation() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setIndentation(const long &v) {
    instance()->handle->SetInt("Indentation",v);
    instance()->Indentation = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeIndentation() {
    instance()->handle->RemoveInt("Indentation");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docLabelExpression() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Edit an object's label in the tree view with an editor that accepts\n"
"an expression, so that the label can be bound to one.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TreeParams::getLabelExpression() {
    return instance()->LabelExpression.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TreeParams::defaultLabelExpression() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setLabelExpression(const bool &v) {
    instance()->handle->SetBool("LabelExpression",v);
    instance()->LabelExpression = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeLabelExpression() {
    instance()->handle->RemoveBool("LabelExpression");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docIconSize() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Size in pixels of the icons in the tree view, which also sets the\n"
"row height. 0 uses the system default size.");
}

// Auto generated code (Tools/params_utils.py:define)
long TreeParams::getIconSize() {
    return instance()->IconSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TreeParams::defaultIconSize() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setIconSize(const long &v) {
    instance()->handle->SetInt("IconSize",v);
    instance()->IconSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeIconSize() {
    instance()->handle->RemoveInt("IconSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docFontSize() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Point size of the label font in the tree view. 0 uses the\n"
"application font size.");
}

// Auto generated code (Tools/params_utils.py:define)
long TreeParams::getFontSize() {
    return instance()->FontSize.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TreeParams::defaultFontSize() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setFontSize(const long &v) {
    instance()->handle->SetInt("FontSize",v);
    instance()->FontSize = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeFontSize() {
    instance()->handle->RemoveInt("FontSize");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docItemSpacing() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Extra height in pixels added to every row of the tree view.");
}

// Auto generated code (Tools/params_utils.py:define)
long TreeParams::getItemSpacing() {
    return instance()->ItemSpacing.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TreeParams::defaultItemSpacing() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setItemSpacing(const long &v) {
    instance()->handle->SetInt("ItemSpacing",v);
    instance()->ItemSpacing = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeItemSpacing() {
    instance()->handle->RemoveInt("ItemSpacing");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docItemBackground() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Background of the items of an overlaid tree view, and of the text of\n"
"an overlaid Python console, report view and selection view. Only\n"
"used while 'Item background follows the theme' is off; with no\n"
"colour set the text views keep their own background.");
}

// Auto generated code (Tools/params_utils.py:define)
unsigned long TreeParams::getItemBackground() {
    return instance()->ItemBackground.load();
}

// Auto generated code (Tools/params_utils.py:define)
const unsigned long & TreeParams::defaultItemBackground() {
    const static unsigned long def = 0x00000000;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setItemBackground(const unsigned long &v) {
    instance()->handle->SetUnsigned("ItemBackground",v);
    instance()->ItemBackground = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeItemBackground() {
    instance()->handle->RemoveUnsigned("ItemBackground");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docItemBackgroundPadding() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Tree view item background padding.");
}

// Auto generated code (Tools/params_utils.py:define)
long TreeParams::getItemBackgroundPadding() {
    return instance()->ItemBackgroundPadding.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TreeParams::defaultItemBackgroundPadding() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setItemBackgroundPadding(const long &v) {
    instance()->handle->SetInt("ItemBackgroundPadding",v);
    instance()->ItemBackgroundPadding = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeItemBackgroundPadding() {
    instance()->handle->RemoveInt("ItemBackgroundPadding");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docHideColumn() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Hide extra tree view column for item description.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TreeParams::getHideColumn() {
    return instance()->HideColumn.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TreeParams::defaultHideColumn() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setHideColumn(const bool &v) {
    instance()->handle->SetBool("HideColumn",v);
    instance()->HideColumn = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeHideColumn() {
    instance()->handle->RemoveBool("HideColumn");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docHideScrollBarInOverlay() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Hide tree view scroll bar in dock overlay. Off, the tree shows thin\n"
"scroll bars laid over it there, as the other lists do.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TreeParams::getHideScrollBarInOverlay() {
    return instance()->HideScrollBarInOverlay.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TreeParams::defaultHideScrollBarInOverlay() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setHideScrollBarInOverlay(const bool &v) {
    instance()->handle->SetBool("HideScrollBarInOverlay",v);
    instance()->HideScrollBarInOverlay = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeHideScrollBarInOverlay() {
    instance()->handle->RemoveBool("HideScrollBarInOverlay");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docHideHeaderView() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Hide tree view header view in dock overlay.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TreeParams::getHideHeaderView() {
    return instance()->HideHeaderView.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TreeParams::defaultHideHeaderView() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setHideHeaderView(const bool &v) {
    instance()->handle->SetBool("HideHeaderView",v);
    instance()->HideHeaderView = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeHideHeaderView() {
    instance()->handle->RemoveBool("HideHeaderView");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docResizableColumn() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Allow tree view columns to be manually resized.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TreeParams::getResizableColumn() {
    return instance()->ResizableColumn.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TreeParams::defaultResizableColumn() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setResizableColumn(const bool &v) {
    instance()->handle->SetBool("ResizableColumn",v);
    instance()->ResizableColumn = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeResizableColumn() {
    instance()->handle->RemoveBool("ResizableColumn");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docColumnSize1() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Width in pixels of the first tree view column, remembered when the\n"
"column is resized by hand. Used only with resizable columns. 0\n"
"leaves the width alone.");
}

// Auto generated code (Tools/params_utils.py:define)
long TreeParams::getColumnSize1() {
    return instance()->ColumnSize1.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TreeParams::defaultColumnSize1() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setColumnSize1(const long &v) {
    instance()->handle->SetInt("ColumnSize1",v);
    instance()->ColumnSize1 = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeColumnSize1() {
    instance()->handle->RemoveInt("ColumnSize1");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docColumnSize2() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Width in pixels of the second tree view column, remembered when the\n"
"column is resized by hand. Used only with resizable columns. 0\n"
"leaves the width alone.");
}

// Auto generated code (Tools/params_utils.py:define)
long TreeParams::getColumnSize2() {
    return instance()->ColumnSize2.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & TreeParams::defaultColumnSize2() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setColumnSize2(const long &v) {
    instance()->handle->SetInt("ColumnSize2",v);
    instance()->ColumnSize2 = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeColumnSize2() {
    instance()->handle->RemoveInt("ColumnSize2");
}

// Auto generated code (Tools/params_utils.py:define)
const char *TreeParams::docTreeToolTipIcon() {
    return QT_TRANSLATE_NOOP("TreeParams",
"Show the icon of the object in the tool tip of its tree view item.");
}

// Auto generated code (Tools/params_utils.py:define)
bool TreeParams::getTreeToolTipIcon() {
    return instance()->TreeToolTipIcon.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & TreeParams::defaultTreeToolTipIcon() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::setTreeToolTipIcon(const bool &v) {
    instance()->handle->SetBool("TreeToolTipIcon",v);
    instance()->TreeToolTipIcon = v;
}

// Auto generated code (Tools/params_utils.py:define)
void TreeParams::removeTreeToolTipIcon() {
    instance()->handle->RemoveBool("TreeToolTipIcon");
}
//[[[end]]]

void TreeParams::onSyncSelectionChanged() {
    if(!TreeParams::getSyncSelection() || !Gui::Selection().hasSelection())
        return;
    TreeWidget::scrollItemToTop();
}

void TreeParams::onCheckBoxesSelectionChanged()
{
    TreeWidget::synchronizeSelectionCheckBoxes();
}

void TreeParams::onDocumentModeChanged() {
    App::GetApplication().setActiveDocument(App::GetApplication().getActiveDocument());
}

void TreeParams::onResizableColumnChanged() {
    TreeWidget::setupResizableColumn();
}

void TreeParams::onIconSizeChanged() {
    auto tree = TreeWidget::instance();
    if (tree)
        tree->setIconHeight(TreeParams::getIconSize());
}

void TreeParams::onFontSizeChanged() {
    int fontSize = TreeParams::getFontSize();
    if (fontSize <= 0)
        return;
    for(auto tree : TreeWidget::Instances) {
        QFont font = tree->font();
        font.setPointSize(std::max(8,fontSize));
        tree->setFont(font);
    }
}

void TreeParams::onItemSpacingChanged()
{
    refreshTreeViews();
}

void TreeParams::refreshTreeViews()
{
    for(auto tree : TreeWidget::Instances) {
        tree->scheduleDelayedItemsLayout();
    }
}

void TreeParams::onTreeActiveColorChanged()
{
    refreshTreeViews();
}

void TreeParams::migrate()
{
    // The Light themes had #dd00ff behind the active object's name, and a
    // theme once applied is stored: a profile with it would keep it for good
    // (register 917). Looked at once, or a magenta the user picks later would
    // be taken away at the next start
    constexpr unsigned long OldLight = 0xdd00ffff;
    constexpr unsigned long Light = 0xf3c99fff;
    if (!getTreeActiveColorChecked()) {
        if (getTreeActiveColor() == OldLight)
            setTreeActiveColor(Light);
        setTreeActiveColorChecked(true);
    }

    // And the blue of their selection behind the name of the object in edit,
    // which looked like a selected one (register 1117)
    constexpr unsigned long OldDarkEdit = 0x557bb6ff;
    constexpr unsigned long DarkEdit = 0x3b7647ff;
    constexpr unsigned long OldLightEdit = 0x8ab6e9ff;
    constexpr unsigned long LightEdit = 0xa6d3abff;
    if (!getTreeEditColorChecked()) {
        if (getTreeEditColor() == OldDarkEdit)
            setTreeEditColor(DarkEdit);
        else if (getTreeEditColor() == OldLightEdit)
            setTreeEditColor(LightEdit);
        setTreeEditColorChecked(true);
    }
}

void TreeParams::onTreeEditColorChanged()
{
    refreshTreeViews();
}

void TreeParams::onSelectingGroupColorChanged()
{
    refreshTreeViews();
}

void TreeParams::onTreeActiveBoldChanged()
{
    refreshTreeViews();
}

void TreeParams::onTreeActiveItalicChanged()
{
    refreshTreeViews();
}

void TreeParams::onTreeActiveUnderlinedChanged()
{
    refreshTreeViews();
}

void TreeParams::onTreeActiveOverlinedChanged()
{
    refreshTreeViews();
}

void TreeParams::onIndentationChanged()
{
    refreshTreeViews();
}

void TreeParams::onItemBackgroundPaddingChanged()
{
    if (getItemBackground())
        refreshTreeViews();
}

void TreeParams::onHideColumnChanged()
{
    for(auto tree : TreeWidget::Instances)
        tree->setColumnHidden(1, TreeParams::getHideColumn());
}
