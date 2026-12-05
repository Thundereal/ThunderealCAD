# The addon's workbench, for gui-test-addons-linked.py to find and activate


class GuiTestAddonWorkbench(Workbench):
    MenuText = "Gui test addon"
    ToolTip = "A workbench gui-test-addons-linked.py loads from GT_ADDONS"

    def Initialize(self):
        import FreeCAD

        FreeCAD.GuiTestAddonInitialized = True

    def GetClassName(self):
        return "Gui::PythonWorkbench"


Gui.addWorkbench(GuiTestAddonWorkbench())
