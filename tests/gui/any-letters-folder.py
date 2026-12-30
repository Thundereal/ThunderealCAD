"""The window program in a folder with an umlaut, a Greek and a Chinese letter (register 1460).

Everything of the second program started here -- its home, its temporary folder and the document --
is in such a folder, as it is for a user of that name. Claims:
  - started with nothing but the document, as a double click does it, the program opens that one,
    and saves it there;
  - a crash of it leaves its dump and its log in that home;
  - text is made into wires by a font file of that folder, and a font whose family has such a name
    is known by it.
The clipboard is left alone: on Windows a hidden desktop shares it with the user's.
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import time
import traceback

import FreeCAD
from freecad import hiddenprocess
from PySide import QtCore, QtGui

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
NAME = "M\u00fcller \u0394\u94a2"
LIMIT = 150

PROBE = '''# Tells what is open once a document is, and ends the program: by a crash if asked to
import json, os, time
from PySide import QtCore
import FreeCAD, FreeCADGui
begun = time.monotonic()
def look():
    # shapes come in after the document is there
    docs = [d for d in FreeCAD.listDocuments().values() if d.FileName and d.getObject("Box")]
    ready = [d for d in docs if not d.getObject("Box").Shape.isNull()]
    if not ready and time.monotonic() - begun < 60:
        return
    timer.stop()
    told = {"files": [d.FileName for d in docs], "home": FreeCAD.getUserAppDataDir()}
    for d in ready:
        told["volume"] = d.getObject("Box").Shape.Volume
        d.getObject("Box").Length = 30
        d.recompute()
        d.save()
    with open(os.environ["PROBE_TELLS"], "w", encoding="utf-8") as f:
        json.dump(told, f)
    if os.environ.get("PROBE_CRASHES"):
        import faulthandler
        faulthandler._read_null()
    os._exit(0)
timer = QtCore.QTimer()
timer.timeout.connect(look)
timer.start(500)
'''


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + ascii(detail) if detail != "" else ""))
    return cond


def start(root, document, crashes=False):
    """The program with that document alone, its home in root: (exit code, what it told, home)"""
    home = os.path.join(root, "home of a crash" if crashes else "home")
    os.makedirs(os.path.join(home, "Mod", "Probe"))
    os.makedirs(os.path.join(home, "temp"))
    # A module: what InitGui.py itself holds goes when it ends, the timer too
    files = {"InitGui.py": "import any_letters_probe\n", "any_letters_probe.py": PROBE}
    for name, text in files.items():
        with open(os.path.join(home, "Mod", "Probe", name), "w", encoding="utf-8") as f:
            f.write(text)
    config = os.path.join(OUT, "home", "user.cfg")
    if os.path.exists(config):
        shutil.copy(config, home)
    env = {k: v for k, v in os.environ.items() if not k.startswith("GT_")}
    env.pop("FREECAD_USER_DATA", None)
    temp = os.path.join(home, "temp")
    env.update(FREECAD_USER_HOME=home, FREECAD_USER_TEMP=temp, TEMP=temp, TMP=temp, TMPDIR=temp)
    env["PROBE_TELLS"] = os.path.join(root, "told.json")
    if crashes:
        env["PROBE_CRASHES"] = "1"
    program = QtCore.QCoreApplication.applicationFilePath()
    run = hiddenprocess.Popen(
        [program, document],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    end = time.monotonic() + LIMIT
    while run.poll() is None and time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.1)
    if run.poll() is None:
        run.kill()
        run.wait()
        note("INFO ended after %d s" % LIMIT)
    told = {}
    if os.path.exists(env["PROBE_TELLS"]):
        with open(env["PROBE_TELLS"], encoding="utf-8") as f:
            told = json.load(f)
        os.remove(env["PROBE_TELLS"])
    return run.returncode, told, home


def same(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def main():
    root = os.path.join(OUT, NAME)
    os.makedirs(root)
    document = os.path.join(root, "K\u00fcche \u94a2.FCStd")
    doc = FreeCAD.newDocument("Letters")
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    doc.saveAs(document)
    FreeCAD.closeDocument(doc.Name)
    check("a document is saved in such a folder", os.path.isfile(document))

    code, told, home = start(root, document)
    files = told.get("files", [])
    check("started with the document alone, the program opens it", len(files) == 1, told)
    check("under its own name", len(files) == 1 and same(files[0], document), files)
    check("with what is in it", abs(told.get("volume", 0) - 1000) < 1e-6, told.get("volume"))
    check("with its home there", same(told.get("home", "."), home), told.get("home"))
    doc = FreeCAD.openDocument(document)
    length = doc.getObject("Box").Length.Value
    check("what that program saved is in the file", length == 30, length)
    FreeCAD.closeDocument(doc.Name)

    if sys.platform == "win32":
        code, told, home = start(root, document, crashes=True)
        left = [os.path.basename(p) for p in glob.glob(os.path.join(home, "**"), recursive=True)]
        check("the program crashed as asked", bool(told) and code != 0, code)
        check("the crash left its dump", "crash.dmp" in left)
        logs = [n for n in left if n.startswith("crash-") and n.endswith(".log")]
        check("the crash left its log", bool(logs), sorted(n for n in left if "crash" in n))

    fonts = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Resources", "fonts")
    source = os.path.join(fonts, "osifont-lgpl3fe.ttf")
    if not os.path.isfile(source):
        note("INFO no font at " + source)
        return
    shutil.copy(source, os.path.join(root, "schrift \u0394.ttf"))
    import Part

    wires = Part.makeWireString("A", root + os.sep, "schrift \u0394.ttf", 10, 0)
    check("a font file of such a folder makes wires", len(wires) == 1 and len(wires[0]) == 2)
    try:
        from fontTools import ttLib
    except ImportError:
        note("INFO no fontTools: the font's own name was not tried")
        return
    font = ttLib.TTFont(source)
    for record in font["name"].names:
        if record.nameID in (1, 4, 16) and record.platformID == 3:
            record.string = NAME
    font["name"].names = [r for r in font["name"].names if r.platformID == 3]
    named = os.path.join(root, "named.ttf")
    font.save(named)
    families = QtGui.QFontDatabase.applicationFontFamilies(
        QtGui.QFontDatabase.addApplicationFont(named)
    )
    check("a font's family of such a name is known by it", NAME in families, families)
    check("and found", QtGui.QFontInfo(QtGui.QFont(NAME)).family() == NAME)


def run():
    try:
        main()
    except Exception:
        note("FAIL exception\n" + traceback.format_exc())
    note("DONE")
    FreeCAD.closeActiveTransaction()
    os._exit(0)


QtCore.QTimer.singleShot(1500, run)
