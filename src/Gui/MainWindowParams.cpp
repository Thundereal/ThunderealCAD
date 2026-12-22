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
import MainWindowParams
MainWindowParams.define()
]]]*/

// Auto generated code (Tools/params_utils.py:define)
#include <atomic>
#include <mutex>
#include <shared_mutex>
#include <unordered_map>
#include <App/Application.h>
#include <App/DynamicProperty.h>
#include <App/ParamRegistry.h>
#include "MainWindowParams.h"
using namespace Gui;

// Auto generated code (Tools/params_utils.py:define)
namespace {
class MainWindowParamsP: public ParameterGrp::ObserverType {
public:
    ParameterGrp::handle handle;
    std::unordered_map<const char *,void(*)(MainWindowParamsP*),App::CStringHasher,App::CStringHasher> funcs;
    // Auto generated code (Tools/params_utils.py:define)
    fastsignals::signal<void (const char*)> signalParamChanged;
    void signalAll()
    {
        signalParamChanged("ColorScheme");
        signalParamChanged("StyleSheet");
        signalParamChanged("OverlayActiveStyleSheet");
        signalParamChanged("MenuStyleSheet");
        signalParamChanged("IconSet");
        signalParamChanged("ThemeIconSetPolicy");
        signalParamChanged("TiledBackground");
        signalParamChanged("QtStyle");
        signalParamChanged("ThemeAuto");
        signalParamChanged("ThemeStyleParametersFile");
        signalParamChanged("CustomTitleBar");
        signalParamChanged("TitleBarToolBars");
        signalParamChanged("TitleBarHoldsFileEdit");
        signalParamChanged("FoldTitleBarMenu");
        signalParamChanged("TitleBarMenuClickGuard");
        signalParamChanged("DefaultToolBarArea");
        signalParamChanged("GlobalToolBarArea");
        signalParamChanged("WSPosition");
        signalParamChanged("DockableWindowShortcut");
        signalParamChanged("ClearMenuBar");
        signalParamChanged("Geometry");
        signalParamChanged("Maximized");
        signalParamChanged("MainWindowState");
        signalParamChanged("TaskDockDragged");
        signalParamChanged("TaskDockOwnWidth");
        signalParamChanged("StatusBar");
        signalParamChanged("WindowStateRestored");
        signalParamChanged("Theme");
        signalParamChanged("ThemeAutoApplied");

    // Auto generated code (Tools/params_utils.py:define)
    }
    std::string ColorScheme;
    std::string StyleSheet;
    std::string OverlayActiveStyleSheet;
    std::string MenuStyleSheet;
    std::string IconSet;
    std::string ThemeIconSetPolicy;
    std::atomic<bool> TiledBackground;
    std::string QtStyle;
    std::atomic<bool> ThemeAuto;
    std::string ThemeStyleParametersFile;
    std::atomic<bool> CustomTitleBar;
    std::atomic<bool> TitleBarToolBars;
    std::atomic<bool> TitleBarHoldsFileEdit;
    std::atomic<bool> FoldTitleBarMenu;
    std::atomic<long> TitleBarMenuClickGuard;
    std::string DefaultToolBarArea;
    std::string GlobalToolBarArea;
    std::string WSPosition;
    std::string DockableWindowShortcut;
    std::atomic<bool> ClearMenuBar;
    std::string Geometry;
    std::atomic<bool> Maximized;
    std::string MainWindowState;
    std::atomic<bool> TaskDockDragged;
    std::atomic<long> TaskDockOwnWidth;
    std::atomic<bool> StatusBar;
    std::atomic<bool> WindowStateRestored;
    std::string Theme;
    std::string ThemeAutoApplied;
    mutable std::shared_mutex valueLock;

    // Auto generated code (Tools/params_utils.py:define)
    MainWindowParamsP() {
        handle = App::GetApplication().GetParameterGroupByPath("User parameter:BaseApp/Preferences/MainWindow");
        handle->Attach(this);

        ColorScheme = this->handle->GetASCII("ColorScheme", "Light");
        funcs["ColorScheme"] = &MainWindowParamsP::updateColorScheme;
        StyleSheet = this->handle->GetASCII("StyleSheet", "");
        funcs["StyleSheet"] = &MainWindowParamsP::updateStyleSheet;
        OverlayActiveStyleSheet = this->handle->GetASCII("OverlayActiveStyleSheet", "");
        funcs["OverlayActiveStyleSheet"] = &MainWindowParamsP::updateOverlayActiveStyleSheet;
        MenuStyleSheet = this->handle->GetASCII("MenuStyleSheet", "");
        funcs["MenuStyleSheet"] = &MainWindowParamsP::updateMenuStyleSheet;
        IconSet = this->handle->GetASCII("IconSet", "");
        funcs["IconSet"] = &MainWindowParamsP::updateIconSet;
        ThemeIconSetPolicy = this->handle->GetASCII("ThemeIconSetPolicy", "Reset");
        funcs["ThemeIconSetPolicy"] = &MainWindowParamsP::updateThemeIconSetPolicy;
        TiledBackground = this->handle->GetBool("TiledBackground", false);
        funcs["TiledBackground"] = &MainWindowParamsP::updateTiledBackground;
        QtStyle = this->handle->GetASCII("QtStyle", "");
        funcs["QtStyle"] = &MainWindowParamsP::updateQtStyle;
        ThemeAuto = this->handle->GetBool("ThemeAuto", false);
        funcs["ThemeAuto"] = &MainWindowParamsP::updateThemeAuto;
        ThemeStyleParametersFile = this->handle->GetASCII("ThemeStyleParametersFile", "");
        funcs["ThemeStyleParametersFile"] = &MainWindowParamsP::updateThemeStyleParametersFile;
        CustomTitleBar = this->handle->GetBool("CustomTitleBar", false);
        funcs["CustomTitleBar"] = &MainWindowParamsP::updateCustomTitleBar;
        TitleBarToolBars = this->handle->GetBool("TitleBarToolBars", true);
        funcs["TitleBarToolBars"] = &MainWindowParamsP::updateTitleBarToolBars;
        TitleBarHoldsFileEdit = this->handle->GetBool("TitleBarHoldsFileEdit", false);
        funcs["TitleBarHoldsFileEdit"] = &MainWindowParamsP::updateTitleBarHoldsFileEdit;
        FoldTitleBarMenu = this->handle->GetBool("FoldTitleBarMenu", true);
        funcs["FoldTitleBarMenu"] = &MainWindowParamsP::updateFoldTitleBarMenu;
        TitleBarMenuClickGuard = this->handle->GetInt("TitleBarMenuClickGuard", 1000);
        funcs["TitleBarMenuClickGuard"] = &MainWindowParamsP::updateTitleBarMenuClickGuard;
        DefaultToolBarArea = this->handle->GetASCII("DefaultToolBarArea", "Top");
        funcs["DefaultToolBarArea"] = &MainWindowParamsP::updateDefaultToolBarArea;
        GlobalToolBarArea = this->handle->GetASCII("GlobalToolBarArea", "Top");
        funcs["GlobalToolBarArea"] = &MainWindowParamsP::updateGlobalToolBarArea;
        WSPosition = this->handle->GetASCII("WSPosition", "WSToolbar");
        funcs["WSPosition"] = &MainWindowParamsP::updateWSPosition;
        DockableWindowShortcut = this->handle->GetASCII("DockableWindowShortcut", "D, D");
        funcs["DockableWindowShortcut"] = &MainWindowParamsP::updateDockableWindowShortcut;
        ClearMenuBar = this->handle->GetBool("ClearMenuBar", false);
        funcs["ClearMenuBar"] = &MainWindowParamsP::updateClearMenuBar;
        Geometry = this->handle->GetASCII("Geometry", "");
        funcs["Geometry"] = &MainWindowParamsP::updateGeometry;
        Maximized = this->handle->GetBool("Maximized", false);
        funcs["Maximized"] = &MainWindowParamsP::updateMaximized;
        MainWindowState = this->handle->GetASCII("MainWindowState", "");
        funcs["MainWindowState"] = &MainWindowParamsP::updateMainWindowState;
        TaskDockDragged = this->handle->GetBool("TaskDockDragged", false);
        funcs["TaskDockDragged"] = &MainWindowParamsP::updateTaskDockDragged;
        TaskDockOwnWidth = this->handle->GetInt("TaskDockOwnWidth", 0);
        funcs["TaskDockOwnWidth"] = &MainWindowParamsP::updateTaskDockOwnWidth;
        StatusBar = this->handle->GetBool("StatusBar", true);
        funcs["StatusBar"] = &MainWindowParamsP::updateStatusBar;
        WindowStateRestored = this->handle->GetBool("WindowStateRestored", false);
        funcs["WindowStateRestored"] = &MainWindowParamsP::updateWindowStateRestored;
        Theme = this->handle->GetASCII("Theme", "");
        funcs["Theme"] = &MainWindowParamsP::updateTheme;
        ThemeAutoApplied = this->handle->GetASCII("ThemeAutoApplied", "");
        funcs["ThemeAutoApplied"] = &MainWindowParamsP::updateThemeAutoApplied;
    }

    // Auto generated code (Tools/params_utils.py:define)
    ~MainWindowParamsP() override = default;

    // Auto generated code (Tools/params_utils.py:define)
    void OnChange(Base::Subject<const char*> &, const char* sReason) override {
        if(!sReason)
            return;
        auto it = funcs.find(sReason);
        if(it == funcs.end())
            return;
        it->second(this);
        signalParamChanged(sReason);
    }


    // Auto generated code (Tools/params_utils.py:define)
    static void updateColorScheme(MainWindowParamsP *self) {
        auto v = self->handle->GetASCII("ColorScheme", "Light");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->ColorScheme = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateStyleSheet(MainWindowParamsP *self) {
        auto v = self->handle->GetASCII("StyleSheet", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->StyleSheet = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateOverlayActiveStyleSheet(MainWindowParamsP *self) {
        auto v = self->handle->GetASCII("OverlayActiveStyleSheet", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->OverlayActiveStyleSheet = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMenuStyleSheet(MainWindowParamsP *self) {
        auto v = self->handle->GetASCII("MenuStyleSheet", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->MenuStyleSheet = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateIconSet(MainWindowParamsP *self) {
        auto v = self->handle->GetASCII("IconSet", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->IconSet = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateThemeIconSetPolicy(MainWindowParamsP *self) {
        auto v = self->handle->GetASCII("ThemeIconSetPolicy", "Reset");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->ThemeIconSetPolicy = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTiledBackground(MainWindowParamsP *self) {
        self->TiledBackground = self->handle->GetBool("TiledBackground", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateQtStyle(MainWindowParamsP *self) {
        auto v = self->handle->GetASCII("QtStyle", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->QtStyle = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateThemeAuto(MainWindowParamsP *self) {
        self->ThemeAuto = self->handle->GetBool("ThemeAuto", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateThemeStyleParametersFile(MainWindowParamsP *self) {
        auto v = self->handle->GetASCII("ThemeStyleParametersFile", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->ThemeStyleParametersFile = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateCustomTitleBar(MainWindowParamsP *self) {
        self->CustomTitleBar = self->handle->GetBool("CustomTitleBar", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTitleBarToolBars(MainWindowParamsP *self) {
        self->TitleBarToolBars = self->handle->GetBool("TitleBarToolBars", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTitleBarHoldsFileEdit(MainWindowParamsP *self) {
        self->TitleBarHoldsFileEdit = self->handle->GetBool("TitleBarHoldsFileEdit", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateFoldTitleBarMenu(MainWindowParamsP *self) {
        self->FoldTitleBarMenu = self->handle->GetBool("FoldTitleBarMenu", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTitleBarMenuClickGuard(MainWindowParamsP *self) {
        self->TitleBarMenuClickGuard = self->handle->GetInt("TitleBarMenuClickGuard", 1000);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDefaultToolBarArea(MainWindowParamsP *self) {
        auto v = self->handle->GetASCII("DefaultToolBarArea", "Top");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->DefaultToolBarArea = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateGlobalToolBarArea(MainWindowParamsP *self) {
        auto v = self->handle->GetASCII("GlobalToolBarArea", "Top");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->GlobalToolBarArea = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateWSPosition(MainWindowParamsP *self) {
        auto v = self->handle->GetASCII("WSPosition", "WSToolbar");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->WSPosition = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateDockableWindowShortcut(MainWindowParamsP *self) {
        auto v = self->handle->GetASCII("DockableWindowShortcut", "D, D");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->DockableWindowShortcut = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateClearMenuBar(MainWindowParamsP *self) {
        self->ClearMenuBar = self->handle->GetBool("ClearMenuBar", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateGeometry(MainWindowParamsP *self) {
        auto v = self->handle->GetASCII("Geometry", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->Geometry = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMaximized(MainWindowParamsP *self) {
        self->Maximized = self->handle->GetBool("Maximized", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateMainWindowState(MainWindowParamsP *self) {
        auto v = self->handle->GetASCII("MainWindowState", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->MainWindowState = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTaskDockDragged(MainWindowParamsP *self) {
        self->TaskDockDragged = self->handle->GetBool("TaskDockDragged", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTaskDockOwnWidth(MainWindowParamsP *self) {
        self->TaskDockOwnWidth = self->handle->GetInt("TaskDockOwnWidth", 0);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateStatusBar(MainWindowParamsP *self) {
        self->StatusBar = self->handle->GetBool("StatusBar", true);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateWindowStateRestored(MainWindowParamsP *self) {
        self->WindowStateRestored = self->handle->GetBool("WindowStateRestored", false);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateTheme(MainWindowParamsP *self) {
        auto v = self->handle->GetASCII("Theme", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->Theme = std::move(v);
    }
    // Auto generated code (Tools/params_utils.py:define)
    static void updateThemeAutoApplied(MainWindowParamsP *self) {
        auto v = self->handle->GetASCII("ThemeAutoApplied", "");
        std::unique_lock<std::shared_mutex> guard(self->valueLock);
        self->ThemeAutoApplied = std::move(v);
    }
};

// Auto generated code (Tools/params_utils.py:define)
MainWindowParamsP *instance() {
    static MainWindowParamsP *inst = new MainWindowParamsP;
    return inst;
}

} // Anonymous namespace

// Auto generated code (Tools/params_utils.py:define)
static const App::ParamRegistry::Registrar _MainWindowParamsRegistrar({
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "ColorScheme", "ColorScheme", App::ParamInfo::String, "Light")
        .setTitle("Colour scheme")
        .setDoc("Palette the interface is drawn with: Light, Dark, or empty to\n"
"follow the desktop. Not set at all means Light. Ignored while the\n"
"theme follows the desktop. Takes effect at once."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "StyleSheet", "StyleSheet", App::ParamInfo::String, "")
        .setTitle("Style sheet")
        .setDoc("Style sheet of the interface: a file of the 'qss' search path, or\n"
"a full path. Empty means none. Applied shortly after a change."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "OverlayActiveStyleSheet", "OverlayActiveStyleSheet", App::ParamInfo::String, "")
        .setTitle("Overlay style sheet")
        .setDoc("Style sheet of the overlay dock panels: a file of the 'overlay'\n"
"search path, or a path. Empty picks the light or the dark outline\n"
"sheet to match the interface. Takes effect at once."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "MenuStyleSheet", "MenuStyleSheet", App::ParamInfo::String, "")
        .setTitle("View menu style sheet")
        .setDoc("Style sheet of the menus that pop up over the 3D view: a file of\n"
"the 'qssm' search path, or a path. Empty gives ordinary menus.\n"
"Read each time such a menu is set up."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "IconSet", "IconSet", App::ParamInfo::String, "")
        .setTitle("Icon set")
        .setDoc("Icon set that replaces built-in icons: a file of the 'iconset'\n"
"search path or a path, or several separated by ';'. Empty means\n"
"none. Applied with the style sheet shortly after a change."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "ThemeIconSetPolicy", "ThemeIconSetPolicy", App::ParamInfo::String, "Reset")
        .setTitle("Theme icon set policy")
        .setDoc("What applying a theme does to the icon set: Reset takes the\n"
"theme's (none if it names none), Merge puts the theme's over the\n"
"user's, Keep leaves it alone."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "TiledBackground", "TiledBackground", App::ParamInfo::Bool, false)
        .setTitle("Tiled background")
        .setDoc("Fill the empty area of the main window with a tiled image instead\n"
"of plain grey. Drawn only while no style sheet is chosen."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "QtStyle", "QtStyle", App::ParamInfo::String, "")
        .setTitle("Widget style")
        .setDoc("Qt widget style the interface is drawn with: FreeCAD for the\n"
"built-in one, System for the platform's, or any style name Qt\n"
"knows. Empty leaves the style as it is. Themes set it."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "ThemeAuto", "ThemeAuto", App::ParamInfo::Bool, false)
        .setTitle("Theme follows the desktop")
        .setDoc("Follow the desktop's light or dark mode: the Light or the Dark\n"
"theme is applied at start and when the desktop changes. Set by\n"
"Match Desktop on the Start page; cleared when a theme is applied."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "ThemeStyleParametersFile", "ThemeStyleParametersFile", App::ParamInfo::String, "")
        .setTitle("Style parameters file")
        .setDoc("Path of a YAML file of style parameters used instead of the\n"
"current theme's own. Empty uses the theme's. Read at start and\n"
"each time the style sheet is applied."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "CustomTitleBar", "CustomTitleBar", App::ParamInfo::Bool, false)
        .setTitle("Custom title bar")
        .setDoc("Draw the title bar inside the application instead of the\n"
"platform's, so that the menu and tool bars can share its row.\n"
"Themes set it. Takes effect at once."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "TitleBarToolBars", "TitleBarToolBars", App::ParamInfo::Bool, true)
        .setTitle("Tool bars in the title bar")
        .setDoc("With the custom title bar, put the File, Edit and workbench tool\n"
"bars into the title bar instead of under the menu bar. No effect\n"
"with the platform's title bar. Takes effect at once."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "TitleBarHoldsFileEdit", "TitleBarHoldsFileEdit", App::ParamInfo::Bool, false)
        .setTitle("Title bar took File and Edit")
        .setDoc("Set once the File and Edit tool bars have been moved into the\n"
"title bar beside the workbench tool bar, which a profile made\n"
"before the title bar held them gets once at its next start.\n"
"Never moved in again at a start after that: a tool bar dragged\n"
"out of the title bar stays out."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "FoldTitleBarMenu", "FoldTitleBarMenu", App::ParamInfo::Bool, true)
        .setTitle("Fold the title bar menu")
        .setDoc("With the custom title bar, hide the menu bar behind the logo\n"
"button and open it on hover, leaving the row to tool bars. No\n"
"effect with the platform's title bar or on macOS."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "TitleBarMenuClickGuard", "TitleBarMenuClickGuard", App::ParamInfo::Int, 1000)
        .setTitle("Title bar menu click guard")
        .setDoc("How long, in milliseconds, a click on the title bar's logo is\n"
"ignored after hovering has opened the folded menu, so that a\n"
"habitual click does not close it again. 0 turns the guard off."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "DefaultToolBarArea", "DefaultToolBarArea", App::ParamInfo::String, "Top")
        .setTitle("Workbench tool bar area")
        .setDoc("Side of the main window where workbench tool bars are docked by\n"
"default: Top, Left, Right or Bottom. Anything else means Top. The\n"
"tool bars are moved shortly after a change."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "GlobalToolBarArea", "GlobalToolBarArea", App::ParamInfo::String, "Top")
        .setTitle("Global tool bar area")
        .setDoc("Side of the main window where the global tool bars (File,\n"
"Structure, Macro, View and those made global) are docked by\n"
"default: Top, Left, Right or Bottom. Anything else means Top."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "WSPosition", "WSPosition", App::ParamInfo::String, "WSToolbar")
        .setTitle("Workbench selector position")
        .setDoc("Where the workbench selector goes. WSToolbar puts it into a tool\n"
"bar of its own. Read each time a workbench sets its tool bars up."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "DockableWindowShortcut", "DockableWindowShortcut", App::ParamInfo::String, "D, D")
        .setTitle("Dock window shortcut prefix")
        .setDoc("Keys that start the shortcuts of the items of View > Panels: each panel's shortcut is these keys followed by its number, 1 to 9, such as D, D, 1. Empty turns these shortcuts off. Used only while the 'Menu bar check boxes' setting is on. Read each time the menu opens."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "ClearMenuBar", "ClearMenuBar", App::ParamInfo::Bool, false)
        .setTitle("Clear the menu bar before it is rebuilt")
        .setDoc("Empties the menu bar each time a workbench sets its menus up: a\n"
"way round a fault of the global menu of some Linux desktops.\n"
"It can break access to the menu bar from Python. On no page."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "Geometry", "Geometry", App::ParamInfo::String, "")
        .setTitle("Main window: place and size")
        .setDoc("Where the main window last was and how large, as 'x y width\n"
"height'. Stored by the program when the window closes."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "Maximized", "Maximized", App::ParamInfo::Bool, false)
        .setTitle("Main window: maximized")
        .setDoc("The main window was last maximized. Stored by the program when\n"
"the window closes."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "MainWindowState", "MainWindowState", App::ParamInfo::String, "")
        .setTitle("Main window: layout")
        .setDoc("Where the tool bars and the dock windows last were, as Qt packs\n"
"it. Stored by the program when the window closes; a preference\n"
"pack that holds a layout stores it too, and the layout follows a\n"
"change. Not for editing by hand."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "TaskDockDragged", "TaskDockDragged", App::ParamInfo::Bool, false)
        .setTitle("Main window: task panel width chosen")
        .setDoc("You have dragged the edge of the docked panel that shows the tasks.\n"
"Its width is then yours, and the program no longer widens the panel\n"
"to show its commands whole. Stored by the program at the drag;\n"
"turned off, the width is chosen for you again from the next start."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "TaskDockOwnWidth", "TaskDockOwnWidth", App::ParamInfo::Int, 0)
        .setTitle("Main window: task panel width before widening")
        .setDoc("Width in pixels the docked panel that shows the tasks had before\n"
"the program widened it to show its commands whole; laid over the\n"
"3D view, the panel takes this width. 0 means it was not widened.\n"
"Stored by the program."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "StatusBar", "StatusBar", App::ParamInfo::Bool, true)
        .setTitle("Main window: status bar")
        .setDoc("The status bar was last shown. Stored by the program when the\n"
"window closes."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "WindowStateRestored", "WindowStateRestored", App::ParamInfo::Bool, false)
        .setTitle("Main window: layout restored (signal)")
        .setDoc("Flipped by the program each time it has put the layout of the\n"
"main window back, so that code watching the group hears of it.\n"
"Its value means nothing."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "Theme", "Theme", App::ParamInfo::String, "")
        .setTitle("Theme in force")
        .setDoc("Name of the theme last applied, kept by the theme manager so that\n"
"it knows what the interface carries. Choose a theme on the Theme\n"
"page, not here."),
    App::ParamInfo("Gui", "MainWindowParams", "User parameter:BaseApp/Preferences/MainWindow", "ThemeAutoApplied", "ThemeAutoApplied", App::ParamInfo::String, "")
        .setTitle("Theme: what 'follow the desktop' chose")
        .setDoc("Dark or Light, as following the desktop last came out; empty\n"
"while a theme is chosen by hand. Kept by the theme manager."),
}, [] { (void)instance(); }, true);

// Auto generated code (Tools/params_utils.py:define)
ParameterGrp::handle MainWindowParams::getHandle() {
    return instance()->handle;
}

// Auto generated code (Tools/params_utils.py:define)
fastsignals::signal<void (const char*)> &
MainWindowParams::signalParamChanged() {
    return instance()->signalParamChanged;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::signalAll() {
    instance()->signalAll();
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docColorScheme() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"Palette the interface is drawn with: Light, Dark, or empty to\n"
"follow the desktop. Not set at all means Light. Ignored while the\n"
"theme follows the desktop. Takes effect at once.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string MainWindowParams::getColorScheme() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->ColorScheme;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & MainWindowParams::defaultColorScheme() {
    const static std::string def = "Light";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setColorScheme(const std::string &v) {
    instance()->handle->SetASCII("ColorScheme",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->ColorScheme = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeColorScheme() {
    instance()->handle->RemoveASCII("ColorScheme");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docStyleSheet() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"Style sheet of the interface: a file of the 'qss' search path, or\n"
"a full path. Empty means none. Applied shortly after a change.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string MainWindowParams::getStyleSheet() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->StyleSheet;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & MainWindowParams::defaultStyleSheet() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setStyleSheet(const std::string &v) {
    instance()->handle->SetASCII("StyleSheet",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->StyleSheet = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeStyleSheet() {
    instance()->handle->RemoveASCII("StyleSheet");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docOverlayActiveStyleSheet() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"Style sheet of the overlay dock panels: a file of the 'overlay'\n"
"search path, or a path. Empty picks the light or the dark outline\n"
"sheet to match the interface. Takes effect at once.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string MainWindowParams::getOverlayActiveStyleSheet() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->OverlayActiveStyleSheet;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & MainWindowParams::defaultOverlayActiveStyleSheet() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setOverlayActiveStyleSheet(const std::string &v) {
    instance()->handle->SetASCII("OverlayActiveStyleSheet",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->OverlayActiveStyleSheet = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeOverlayActiveStyleSheet() {
    instance()->handle->RemoveASCII("OverlayActiveStyleSheet");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docMenuStyleSheet() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"Style sheet of the menus that pop up over the 3D view: a file of\n"
"the 'qssm' search path, or a path. Empty gives ordinary menus.\n"
"Read each time such a menu is set up.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string MainWindowParams::getMenuStyleSheet() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->MenuStyleSheet;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & MainWindowParams::defaultMenuStyleSheet() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setMenuStyleSheet(const std::string &v) {
    instance()->handle->SetASCII("MenuStyleSheet",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->MenuStyleSheet = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeMenuStyleSheet() {
    instance()->handle->RemoveASCII("MenuStyleSheet");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docIconSet() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"Icon set that replaces built-in icons: a file of the 'iconset'\n"
"search path or a path, or several separated by ';'. Empty means\n"
"none. Applied with the style sheet shortly after a change.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string MainWindowParams::getIconSet() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->IconSet;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & MainWindowParams::defaultIconSet() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setIconSet(const std::string &v) {
    instance()->handle->SetASCII("IconSet",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->IconSet = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeIconSet() {
    instance()->handle->RemoveASCII("IconSet");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docThemeIconSetPolicy() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"What applying a theme does to the icon set: Reset takes the\n"
"theme's (none if it names none), Merge puts the theme's over the\n"
"user's, Keep leaves it alone.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string MainWindowParams::getThemeIconSetPolicy() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->ThemeIconSetPolicy;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & MainWindowParams::defaultThemeIconSetPolicy() {
    const static std::string def = "Reset";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setThemeIconSetPolicy(const std::string &v) {
    instance()->handle->SetASCII("ThemeIconSetPolicy",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->ThemeIconSetPolicy = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeThemeIconSetPolicy() {
    instance()->handle->RemoveASCII("ThemeIconSetPolicy");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docTiledBackground() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"Fill the empty area of the main window with a tiled image instead\n"
"of plain grey. Drawn only while no style sheet is chosen.");
}

// Auto generated code (Tools/params_utils.py:define)
bool MainWindowParams::getTiledBackground() {
    return instance()->TiledBackground.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & MainWindowParams::defaultTiledBackground() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setTiledBackground(const bool &v) {
    instance()->handle->SetBool("TiledBackground",v);
    instance()->TiledBackground = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeTiledBackground() {
    instance()->handle->RemoveBool("TiledBackground");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docQtStyle() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"Qt widget style the interface is drawn with: FreeCAD for the\n"
"built-in one, System for the platform's, or any style name Qt\n"
"knows. Empty leaves the style as it is. Themes set it.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string MainWindowParams::getQtStyle() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->QtStyle;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & MainWindowParams::defaultQtStyle() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setQtStyle(const std::string &v) {
    instance()->handle->SetASCII("QtStyle",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->QtStyle = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeQtStyle() {
    instance()->handle->RemoveASCII("QtStyle");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docThemeAuto() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"Follow the desktop's light or dark mode: the Light or the Dark\n"
"theme is applied at start and when the desktop changes. Set by\n"
"Match Desktop on the Start page; cleared when a theme is applied.");
}

// Auto generated code (Tools/params_utils.py:define)
bool MainWindowParams::getThemeAuto() {
    return instance()->ThemeAuto.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & MainWindowParams::defaultThemeAuto() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setThemeAuto(const bool &v) {
    instance()->handle->SetBool("ThemeAuto",v);
    instance()->ThemeAuto = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeThemeAuto() {
    instance()->handle->RemoveBool("ThemeAuto");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docThemeStyleParametersFile() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"Path of a YAML file of style parameters used instead of the\n"
"current theme's own. Empty uses the theme's. Read at start and\n"
"each time the style sheet is applied.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string MainWindowParams::getThemeStyleParametersFile() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->ThemeStyleParametersFile;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & MainWindowParams::defaultThemeStyleParametersFile() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setThemeStyleParametersFile(const std::string &v) {
    instance()->handle->SetASCII("ThemeStyleParametersFile",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->ThemeStyleParametersFile = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeThemeStyleParametersFile() {
    instance()->handle->RemoveASCII("ThemeStyleParametersFile");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docCustomTitleBar() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"Draw the title bar inside the application instead of the\n"
"platform's, so that the menu and tool bars can share its row.\n"
"Themes set it. Takes effect at once.");
}

// Auto generated code (Tools/params_utils.py:define)
bool MainWindowParams::getCustomTitleBar() {
    return instance()->CustomTitleBar.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & MainWindowParams::defaultCustomTitleBar() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setCustomTitleBar(const bool &v) {
    instance()->handle->SetBool("CustomTitleBar",v);
    instance()->CustomTitleBar = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeCustomTitleBar() {
    instance()->handle->RemoveBool("CustomTitleBar");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docTitleBarToolBars() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"With the custom title bar, put the File, Edit and workbench tool\n"
"bars into the title bar instead of under the menu bar. No effect\n"
"with the platform's title bar. Takes effect at once.");
}

// Auto generated code (Tools/params_utils.py:define)
bool MainWindowParams::getTitleBarToolBars() {
    return instance()->TitleBarToolBars.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & MainWindowParams::defaultTitleBarToolBars() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setTitleBarToolBars(const bool &v) {
    instance()->handle->SetBool("TitleBarToolBars",v);
    instance()->TitleBarToolBars = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeTitleBarToolBars() {
    instance()->handle->RemoveBool("TitleBarToolBars");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docTitleBarHoldsFileEdit() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"Set once the File and Edit tool bars have been moved into the\n"
"title bar beside the workbench tool bar, which a profile made\n"
"before the title bar held them gets once at its next start.\n"
"Never moved in again at a start after that: a tool bar dragged\n"
"out of the title bar stays out.");
}

// Auto generated code (Tools/params_utils.py:define)
bool MainWindowParams::getTitleBarHoldsFileEdit() {
    return instance()->TitleBarHoldsFileEdit.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & MainWindowParams::defaultTitleBarHoldsFileEdit() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setTitleBarHoldsFileEdit(const bool &v) {
    instance()->handle->SetBool("TitleBarHoldsFileEdit",v);
    instance()->TitleBarHoldsFileEdit = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeTitleBarHoldsFileEdit() {
    instance()->handle->RemoveBool("TitleBarHoldsFileEdit");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docFoldTitleBarMenu() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"With the custom title bar, hide the menu bar behind the logo\n"
"button and open it on hover, leaving the row to tool bars. No\n"
"effect with the platform's title bar or on macOS.");
}

// Auto generated code (Tools/params_utils.py:define)
bool MainWindowParams::getFoldTitleBarMenu() {
    return instance()->FoldTitleBarMenu.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & MainWindowParams::defaultFoldTitleBarMenu() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setFoldTitleBarMenu(const bool &v) {
    instance()->handle->SetBool("FoldTitleBarMenu",v);
    instance()->FoldTitleBarMenu = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeFoldTitleBarMenu() {
    instance()->handle->RemoveBool("FoldTitleBarMenu");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docTitleBarMenuClickGuard() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"How long, in milliseconds, a click on the title bar's logo is\n"
"ignored after hovering has opened the folded menu, so that a\n"
"habitual click does not close it again. 0 turns the guard off.");
}

// Auto generated code (Tools/params_utils.py:define)
long MainWindowParams::getTitleBarMenuClickGuard() {
    return instance()->TitleBarMenuClickGuard.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & MainWindowParams::defaultTitleBarMenuClickGuard() {
    const static long def = 1000;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setTitleBarMenuClickGuard(const long &v) {
    instance()->handle->SetInt("TitleBarMenuClickGuard",v);
    instance()->TitleBarMenuClickGuard = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeTitleBarMenuClickGuard() {
    instance()->handle->RemoveInt("TitleBarMenuClickGuard");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docDefaultToolBarArea() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"Side of the main window where workbench tool bars are docked by\n"
"default: Top, Left, Right or Bottom. Anything else means Top. The\n"
"tool bars are moved shortly after a change.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string MainWindowParams::getDefaultToolBarArea() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->DefaultToolBarArea;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & MainWindowParams::defaultDefaultToolBarArea() {
    const static std::string def = "Top";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setDefaultToolBarArea(const std::string &v) {
    instance()->handle->SetASCII("DefaultToolBarArea",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->DefaultToolBarArea = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeDefaultToolBarArea() {
    instance()->handle->RemoveASCII("DefaultToolBarArea");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docGlobalToolBarArea() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"Side of the main window where the global tool bars (File,\n"
"Structure, Macro, View and those made global) are docked by\n"
"default: Top, Left, Right or Bottom. Anything else means Top.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string MainWindowParams::getGlobalToolBarArea() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->GlobalToolBarArea;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & MainWindowParams::defaultGlobalToolBarArea() {
    const static std::string def = "Top";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setGlobalToolBarArea(const std::string &v) {
    instance()->handle->SetASCII("GlobalToolBarArea",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->GlobalToolBarArea = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeGlobalToolBarArea() {
    instance()->handle->RemoveASCII("GlobalToolBarArea");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docWSPosition() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"Where the workbench selector goes. WSToolbar puts it into a tool\n"
"bar of its own. Read each time a workbench sets its tool bars up.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string MainWindowParams::getWSPosition() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->WSPosition;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & MainWindowParams::defaultWSPosition() {
    const static std::string def = "WSToolbar";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setWSPosition(const std::string &v) {
    instance()->handle->SetASCII("WSPosition",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->WSPosition = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeWSPosition() {
    instance()->handle->RemoveASCII("WSPosition");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docDockableWindowShortcut() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"Keys that start the shortcuts of the items of View > Panels: each panel's shortcut is these keys followed by its number, 1 to 9, such as D, D, 1. Empty turns these shortcuts off. Used only while the 'Menu bar check boxes' setting is on. Read each time the menu opens.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string MainWindowParams::getDockableWindowShortcut() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->DockableWindowShortcut;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & MainWindowParams::defaultDockableWindowShortcut() {
    const static std::string def = "D, D";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setDockableWindowShortcut(const std::string &v) {
    instance()->handle->SetASCII("DockableWindowShortcut",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->DockableWindowShortcut = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeDockableWindowShortcut() {
    instance()->handle->RemoveASCII("DockableWindowShortcut");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docClearMenuBar() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"Empties the menu bar each time a workbench sets its menus up: a\n"
"way round a fault of the global menu of some Linux desktops.\n"
"It can break access to the menu bar from Python. On no page.");
}

// Auto generated code (Tools/params_utils.py:define)
bool MainWindowParams::getClearMenuBar() {
    return instance()->ClearMenuBar.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & MainWindowParams::defaultClearMenuBar() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setClearMenuBar(const bool &v) {
    instance()->handle->SetBool("ClearMenuBar",v);
    instance()->ClearMenuBar = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeClearMenuBar() {
    instance()->handle->RemoveBool("ClearMenuBar");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docGeometry() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"Where the main window last was and how large, as 'x y width\n"
"height'. Stored by the program when the window closes.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string MainWindowParams::getGeometry() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->Geometry;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & MainWindowParams::defaultGeometry() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setGeometry(const std::string &v) {
    instance()->handle->SetASCII("Geometry",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->Geometry = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeGeometry() {
    instance()->handle->RemoveASCII("Geometry");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docMaximized() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"The main window was last maximized. Stored by the program when\n"
"the window closes.");
}

// Auto generated code (Tools/params_utils.py:define)
bool MainWindowParams::getMaximized() {
    return instance()->Maximized.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & MainWindowParams::defaultMaximized() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setMaximized(const bool &v) {
    instance()->handle->SetBool("Maximized",v);
    instance()->Maximized = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeMaximized() {
    instance()->handle->RemoveBool("Maximized");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docMainWindowState() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"Where the tool bars and the dock windows last were, as Qt packs\n"
"it. Stored by the program when the window closes; a preference\n"
"pack that holds a layout stores it too, and the layout follows a\n"
"change. Not for editing by hand.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string MainWindowParams::getMainWindowState() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->MainWindowState;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & MainWindowParams::defaultMainWindowState() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setMainWindowState(const std::string &v) {
    instance()->handle->SetASCII("MainWindowState",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->MainWindowState = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeMainWindowState() {
    instance()->handle->RemoveASCII("MainWindowState");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docTaskDockDragged() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"You have dragged the edge of the docked panel that shows the tasks.\n"
"Its width is then yours, and the program no longer widens the panel\n"
"to show its commands whole. Stored by the program at the drag;\n"
"turned off, the width is chosen for you again from the next start.");
}

// Auto generated code (Tools/params_utils.py:define)
bool MainWindowParams::getTaskDockDragged() {
    return instance()->TaskDockDragged.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & MainWindowParams::defaultTaskDockDragged() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setTaskDockDragged(const bool &v) {
    instance()->handle->SetBool("TaskDockDragged",v);
    instance()->TaskDockDragged = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeTaskDockDragged() {
    instance()->handle->RemoveBool("TaskDockDragged");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docTaskDockOwnWidth() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"Width in pixels the docked panel that shows the tasks had before\n"
"the program widened it to show its commands whole; laid over the\n"
"3D view, the panel takes this width. 0 means it was not widened.\n"
"Stored by the program.");
}

// Auto generated code (Tools/params_utils.py:define)
long MainWindowParams::getTaskDockOwnWidth() {
    return instance()->TaskDockOwnWidth.load();
}

// Auto generated code (Tools/params_utils.py:define)
const long & MainWindowParams::defaultTaskDockOwnWidth() {
    const static long def = 0;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setTaskDockOwnWidth(const long &v) {
    instance()->handle->SetInt("TaskDockOwnWidth",v);
    instance()->TaskDockOwnWidth = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeTaskDockOwnWidth() {
    instance()->handle->RemoveInt("TaskDockOwnWidth");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docStatusBar() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"The status bar was last shown. Stored by the program when the\n"
"window closes.");
}

// Auto generated code (Tools/params_utils.py:define)
bool MainWindowParams::getStatusBar() {
    return instance()->StatusBar.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & MainWindowParams::defaultStatusBar() {
    const static bool def = true;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setStatusBar(const bool &v) {
    instance()->handle->SetBool("StatusBar",v);
    instance()->StatusBar = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeStatusBar() {
    instance()->handle->RemoveBool("StatusBar");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docWindowStateRestored() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"Flipped by the program each time it has put the layout of the\n"
"main window back, so that code watching the group hears of it.\n"
"Its value means nothing.");
}

// Auto generated code (Tools/params_utils.py:define)
bool MainWindowParams::getWindowStateRestored() {
    return instance()->WindowStateRestored.load();
}

// Auto generated code (Tools/params_utils.py:define)
const bool & MainWindowParams::defaultWindowStateRestored() {
    const static bool def = false;
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setWindowStateRestored(const bool &v) {
    instance()->handle->SetBool("WindowStateRestored",v);
    instance()->WindowStateRestored = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeWindowStateRestored() {
    instance()->handle->RemoveBool("WindowStateRestored");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docTheme() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"Name of the theme last applied, kept by the theme manager so that\n"
"it knows what the interface carries. Choose a theme on the Theme\n"
"page, not here.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string MainWindowParams::getTheme() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->Theme;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & MainWindowParams::defaultTheme() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setTheme(const std::string &v) {
    instance()->handle->SetASCII("Theme",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->Theme = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeTheme() {
    instance()->handle->RemoveASCII("Theme");
}

// Auto generated code (Tools/params_utils.py:define)
const char *MainWindowParams::docThemeAutoApplied() {
    return QT_TRANSLATE_NOOP("MainWindowParams",
"Dark or Light, as following the desktop last came out; empty\n"
"while a theme is chosen by hand. Kept by the theme manager.");
}

// Auto generated code (Tools/params_utils.py:define)
std::string MainWindowParams::getThemeAutoApplied() {
    auto inst = instance();
    std::shared_lock<std::shared_mutex> guard(inst->valueLock);
    return inst->ThemeAutoApplied;
}

// Auto generated code (Tools/params_utils.py:define)
const std::string & MainWindowParams::defaultThemeAutoApplied() {
    const static std::string def = "";
    return def;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::setThemeAutoApplied(const std::string &v) {
    instance()->handle->SetASCII("ThemeAutoApplied",v);
    auto inst = instance();
    std::unique_lock<std::shared_mutex> guard(inst->valueLock);
    inst->ThemeAutoApplied = v;
}

// Auto generated code (Tools/params_utils.py:define)
void MainWindowParams::removeThemeAutoApplied() {
    instance()->handle->RemoveASCII("ThemeAutoApplied");
}
//[[[end]]]
