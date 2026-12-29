"""A VRML object's scene names its pictures; a document keeps its own.

What the scene of a VRML object names is taken into the document it is added
to, and a save writes it. Read from a document, the scene's text may name any
file of the user's (register 1359):

  - a scene added here, with pictures beside it, in a folder below and in one
    next to its own ("../maps/wood.png"): each is listed, saved, and after
    the document is opened again elsewhere its image is drawn from the
    document's own copy;
  - a document whose scene names a file of the user's: it opens, nothing is
    listed, and a save has nothing of that file.

  scripts/gui-test.sh tests/gui/vrml-names-in-a-file.py /tmp/vrml-names
"""

import os
import shutil
import traceback
import zipfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from pivy import coin

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
SHAPE = ('Transform { translation %d 0 0 children Shape { appearance Appearance { texture '
         'ImageTexture { url "%s" } } geometry Box { size 1 1 1 } } }\n')


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=300):
    timer = QtCore.QElapsedTimer()
    timer.start()
    while timer.elapsed() < ms or Gui.isBuildingVisuals():
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)


def picture(path, color):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    image = QtGui.QImage(8, 8, QtGui.QImage.Format_RGB32)
    image.fill(QtGui.QColor(*color))
    image.save(path, "PNG")


def scene(path, names):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write("#VRML V2.0 utf8\n" + "".join(SHAPE % (3 * i, n) for i, n in enumerate(names)))


def textures(obj):
    """(file, whether its image is there) for each texture, once drawn"""
    search = coin.SoSearchAction()
    search.setType(coin.SoVRMLShape.getClassTypeId())
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(True)
    search.apply(obj.ViewObject.RootNode)
    paths = search.getPaths()
    nodes = [paths[i].getTail().appearance.getValue().texture.getValue()
             for i in range(paths.getLength())]
    for _ in range(20):
        Gui.ActiveDocument.ActiveView.redraw()
        settle(150)
        if all(n.getImage() is not None and n.getImage().hasData() for n in nodes):
            break
    return [(n.url.getValues()[0], n.getImage() is not None and n.getImage().hasData())
            for n in nodes]


def ownPictures():
    names = ["wood.png", "sub/stone.png", "../maps/brick.png"]
    folder = os.path.join(OUT, "scene", "folder")
    for i, name in enumerate(names):
        picture(os.path.normpath(os.path.join(folder, name)), (200, 40 * i, 20))
    scene(os.path.join(folder, "scene.wrl"), names)
    doc = App.newDocument("Added")
    obj = doc.addObject("App::VRMLObject", "Scene")
    obj.VrmlFile = os.path.join(folder, "scene.wrl")
    settle()
    check("added here: every picture is listed", len(obj.Urls) == len(names), obj.Urls)
    path = os.path.join(OUT, "added.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    # as on another computer
    shutil.move(os.path.join(OUT, "scene"), os.path.join(OUT, "moved"))
    for again in ("opened again", "saved and opened once more"):
        doc = App.openDocument(path)
        settle()
        root = os.path.realpath(doc.TransientDir) + os.sep
        found = textures(doc.Scene)
        check("%s: every picture is drawn" % again,
              len(found) == len(names) and all(ok for _, ok in found), found)
        check("%s: from the document's own copies" % again,
              all(os.path.realpath(p).startswith(root) for p, _ in found), found)
        path = os.path.join(OUT, "again.FCStd")
        doc.saveAs(path)
        App.closeDocument(doc.Name)


def usersPicture():
    own = os.path.join(OUT, "user", "own.png")
    picture(own, (1, 2, 3))
    with open(own, "ab") as f:
        f.write(b"THE USERS OWN")
    folder = os.path.join(OUT, "other")
    picture(os.path.join(folder, "wood.png"), (200, 0, 0))
    doc = App.newDocument("Named")
    obj = doc.addObject("App::VRMLObject", "Scene")
    scene(os.path.join(folder, "scene.wrl"), [])
    obj.VrmlFile = os.path.join(folder, "scene.wrl")
    settle()
    path = os.path.join(OUT, "empty.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    # its scene, stored by content: written anew with the older format's name
    named = os.path.join(OUT, "named.FCStd")
    scene(os.path.join(folder, "named.wrl"), [own.replace(os.sep, "/")])
    with open(os.path.join(folder, "named.wrl"), "rb") as f:
        text = f.read()
    with zipfile.ZipFile(path) as old, zipfile.ZipFile(named, "w") as new:
        for entry in old.namelist():
            data = old.read(entry)
            if data.startswith(b"#VRML"):
                data = text
            new.writestr(entry, data)
    with zipfile.ZipFile(named) as z:
        inside = any(z.read(n).startswith(b"#VRML") and b"own.png" in z.read(n)
                     for n in z.namelist())
    if not check("the document's scene names the user's file", inside):
        return
    doc = App.openDocument(named)
    settle(800)
    check("a scene that names the user's file: it is not listed", not list(doc.Scene.Urls),
          doc.Scene.Urls)
    after = os.path.join(OUT, "after.FCStd")
    doc.saveAs(after)
    with zipfile.ZipFile(after) as z:
        found = [n for n in z.namelist() if b"THE USERS OWN" in z.read(n)]
    check("a save has nothing of it", not found, found)
    App.closeDocument(doc.Name)


def run():
    for case in (ownPictures, usersPicture):
        try:
            case()
        except Exception:
            check("%s: the case ran" % case.__name__, False,
                  traceback.format_exc()[-700:].replace("\n", " / "))
            for name in list(App.listDocuments()):
                App.closeDocument(name)
    note("DONE")
    Gui.getMainWindow().close()
    QtCore.QTimer.singleShot(3000, lambda: os._exit(0))


QtCore.QTimer.singleShot(2500, run)
