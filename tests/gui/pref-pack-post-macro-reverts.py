# SPDX-License-Identifier: LGPL-2.1-or-later
"""A preference pack whose post.FCMacro fails leaves the settings as they were (register 565).

Applying a pack writes its settings, then runs its post.FCMacro; when that fails the apply is
taken back from the backup it made of the user's settings. It was taken back by loading the
backup into the live user parameter manager, whose groups the session holds: they stayed on
the document before, so nothing the session could read changed (the pack's settings stayed),
and what it wrote then through those groups went to a document the next save no longer wrote.

The pack PostFails, in the user's Mod folder: a setting y = 2 and a post.FCMacro that raises.
Before it, the user's group PackRevert holds x = 1. Claims:
  - applying it fails (the post macro);
  - x = 1 and no y, read through the group held since before and through a group fetched anew;
  - z = 5 written through the group held since before, the settings saved: the saved file has it.
"""
import os
import time
import traceback
import xml.etree.ElementTree as ET

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
GROUP = "User parameter:BaseApp/Preferences/PackRevert"
counts = {"pass": 0, "fail": 0}

PACKAGE = """<?xml version="1.0" encoding="UTF-8"?>
<package format="1">
  <name>PostFails</name>
  <description>A pack whose post macro fails</description>
  <version>1.0.0</version>
  <maintainer email="nobody@example.org">test</maintainer>
  <license>LGPL2</license>
  <content>
    <preferencepack>
      <name>PostFails</name>
      <type>Theme</type>
      <description>A pack whose post macro fails</description>
      <version>1.0.0</version>
    </preferencepack>
  </content>
</package>
"""
CONFIG = """<?xml version="1.0" encoding="utf-8"?>
<FCParameters><FCParamGroup Name="Root"><FCParamGroup Name="BaseApp">
<FCParamGroup Name="Preferences"><FCParamGroup Name="PackRevert">
<FCInt Name="y" Value="2"/>
</FCParamGroup></FCParamGroup></FCParamGroup></FCParamGroup></FCParameters>
"""


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.5):
    end = time.monotonic() + seconds
    while True:
        QtWidgets.QApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def make_pack():
    folder = os.path.join(FreeCAD.getUserAppDataDir(), "Mod", "PostFails")
    os.makedirs(os.path.join(folder, "PostFails"), exist_ok=True)
    with open(os.path.join(folder, "package.xml"), "w", encoding="utf-8") as f:
        f.write(PACKAGE)
    with open(os.path.join(folder, "PostFails", "PostFails.cfg"), "w", encoding="utf-8") as f:
        f.write(CONFIG)
    with open(os.path.join(folder, "PostFails", "post.FCMacro"), "w", encoding="utf-8") as f:
        f.write('raise RuntimeError("the pack\'s post macro fails")\n')


def saved_value(path, group, name):
    """the FCInt `name` of the group BaseApp/Preferences/`group` in the saved file"""
    root = ET.parse(path).getroot()
    node = root.find("FCParamGroup[@Name='Root']")
    for part in ("BaseApp", "Preferences", group):
        node = node.find("FCParamGroup[@Name='%s']" % part) if node is not None else None
    item = node.find("FCInt[@Name='%s']" % name) if node is not None else None
    return int(item.get("Value")) if item is not None else None


def run():
    try:
        make_pack()
        held = FreeCAD.ParamGet(GROUP)
        held.SetInt("x", 1)
        applied = FreeCADGui.applyTheme("PostFails")
        settle()
        check("the pack whose post macro fails: applying it fails", applied is False, applied)
        fresh = FreeCAD.ParamGet(GROUP)
        got = [(g.GetInt("x", -1), g.GetInt("y", -1)) for g in (held, fresh)]
        check("x = 1 and no y, through the group held since before and one fetched anew",
              got == [(1, -1), (1, -1)], got)

        held.SetInt("z", 5)
        FreeCAD.saveParameter()
        path = FreeCAD.ConfigGet("UserParameter")
        check("z = 5 written through the group held since before, saved: the saved file has it",
              saved_value(path, "PackRevert", "z") == 5,
              (path, saved_value(path, "PackRevert", "z"), saved_value(path, "PackRevert", "y")))
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
