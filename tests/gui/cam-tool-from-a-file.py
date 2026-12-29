"""A tool brought in from a file is kept in the user's tools, by the name the
file gives it (register 1361).

The library editor's own import, with the file dialog answered here, the
user's tools being a folder of this test's: the tool is there after it, and
in the library.

  scripts/gui-test.sh tests/gui/cam-tool-from-a-file.py /tmp/tool
"""

import json
import os
import pathlib
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
said = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def boxes_away():
    box = QtWidgets.QApplication.activeModalWidget()
    if box is not None:
        said.append(box.text() if hasattr(box, "text") else box.windowTitle())
        box.close()


def run():
    timer = QtCore.QTimer()
    try:
        Gui.activateWorkbench("CAMWorkbench")
        from Path.Tool.assets.ui import AssetOpenDialog
        from Path.Tool.camassets import cam_assets, ensure_assets_initialized, user_asset_store
        from Path.Tool.library.models import Library
        from Path.Tool.library.ui.editor import LibraryEditor

        top = pathlib.Path(OUT) / "top"
        tools = top / "mine" / "tools"
        tools.mkdir(parents=True)
        user_asset_store.set_dir(tools)
        ensure_assets_initialized(cam_assets)
        library = Library("Library for the test")
        cam_assets.add(library)
        source = json.loads(next((tools / "Tools" / "Bit").glob("*.fctb")).read_text())
        editor = LibraryEditor()
        editor.browser.get_current_library = lambda: library
        timer.timeout.connect(boxes_away)
        timer.start(100)

        def everything():
            return {str(p.relative_to(top)) for p in top.rglob("*") if p.is_file()}

        def bring(name):
            file = pathlib.Path(OUT) / "received.fctb"
            file.write_text(json.dumps(dict(source, id=name, name="Received")))
            AssetOpenDialog.exec_ = lambda self: (
                lambda asset: (file, asset) if asset else None
            )(self.deserialize_file(file))
            said.clear()
            before = everything()
            try:
                editor._on_import_toolbit_requested()
            except Exception as e:
                said.append("raised: %r" % e)
            return sorted(everything() - before)

        new = bring("an_endmill")
        check("an ordinary tool: it is in the user's tools",
              new == [os.path.join("mine", "tools", "Tools", "Bit", "an_endmill.fctb")], new)
        check("... in the library", [b.get_id() for b in library] == ["an_endmill"],
              [b.get_id() for b in library])
        check("... and nothing is said", not said, said)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    timer.stop()
    note("DONE")
    App.closeAllDocuments() if hasattr(App, "closeAllDocuments") else None
    QtCore.QTimer.singleShot(200, lambda: os._exit(0))


QtCore.QTimer.singleShot(1500, run)
