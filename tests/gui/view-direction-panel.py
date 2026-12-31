"""Where a 3D view looks from, set by angles in a panel (register 1497).

A plate with a pin on it, in two 3D views. View > View Direction, also in the menu of the
navigation cube:

  - its fields have the angles of the 3D view it was opened for: azimuth 0 and elevation 0
    is the front, azimuth 90 the right, elevation 90 the top;
  - a field turns the 3D view, in all quadrants and straight from above, where the azimuth
    still turns it; a command, a script, the mouse turning it change the fields; an
    animated turn arrives where it was going;
  - Step is what one press of an arrow turns; it is there again the next time, and so is
    what the view turns about;
  - the center chosen -- the middle of the 3D view, of the part, of the selected -- stays
    where it is on the screen while the fields turn, orthographic and in perspective;
    choosing another moves nothing; the mark of the rotation center stands at it;
  - the selected: of an arc its center, of a round face the middle of its axis; it follows
    the selection, which goes on, its name beside it; the mark is seen in what is selected;
  - Fit all fits the part and not the mark; a saved picture, a print and the thumbnail are
    without it, and in split views it is seen in the panel's own alone; a field that loses the focus turns nothing back;
  - the other 3D view stays as it is; its own command moves the panel over to it; the 3D
    view closed takes its panel along; the document is not touched;
  - the panel is at most 280 pixels wide.

  scripts/gui-test.sh tests/gui/view-direction-panel.py /tmp/view-direction
"""

import math
import os
import traceback
import zipfile

import FreeCAD as App
import FreeCADGui as Gui
from pivy import coin
from PySide import QtCore, QtGui, QtWidgets
from PySide.QtCore import Qt

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PREFS = App.ParamGet("User parameter:BaseApp/Preferences/View")
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
PREFS.SetBool("UseSpinningAnimations", False)
PREFS.SetUnsigned("RotationCenterColor", 0xFF0000FF)  # opaque red, to be found in a picture
PREFS.SetFloat("RotationCenterSize", 12.0)
V = App.Vector
MOST = 280
FIELDS = ("ViewAzimuth", "ViewElevation", "ViewRoll")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.25):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def main():
    return Gui.getMainWindow()


def panel():
    for w in main().findChildren(QtWidgets.QWidget, "ViewDirection"):
        if w.isVisible():
            return w
    return None


def part_of(name):
    return panel().findChild(QtWidgets.QWidget, name)


def values():
    return tuple(part_of(n).property("rawValue") for n in FIELDS)


def type_in(name, text):
    box = part_of(name)
    box.setFocus()
    box.selectAll()
    QtTest.QTest.keyClicks(box, text)
    QtTest.QTest.keyClick(box, Qt.Key_Return)
    settle(0.1)


def look(azimuth, elevation, roll):
    for name, value in zip(FIELDS, (azimuth, elevation, roll)):
        type_in(name, "%.10g" % value)


def rotation(azimuth, elevation, roll):
    """The camera for these angles, said here once more"""
    x, z = V(1, 0, 0), V(0, 0, 1)
    return (App.Rotation(z, azimuth).multiply(App.Rotation(x, 90 - elevation))
            .multiply(App.Rotation(z, roll)))


def far(one, other):
    """The largest difference of two rotations' axes"""
    return max((one.multVec(a) - other.multVec(a)).Length for a in (V(1, 0, 0), V(0, 0, 1)))


def apart(a, b):
    return abs(math.remainder(a - b, 360.0))


def camera(gview):
    c = gview.getCameraNode()
    size = c.height if c.isOfType(coin.SoOrthographicCamera.getClassTypeId()) else c.heightAngle
    return (tuple(c.position.getValue().getValue()) + tuple(c.orientation.getValue().getValue())
            + (size.getValue(),))


def same(one, other, by=1e-3):
    return all(abs(a - b) < by for a, b in zip(one, other))


def on_screen(gview, point):
    """Where a point is in the picture, in heights of it from its middle"""
    c = gview.getCameraNode()
    eye = V(*c.position.getValue().getValue())
    rot = gview.getCameraOrientation()
    to = point - eye
    x, y, deep = (to.dot(rot.multVec(a)) for a in (V(1, 0, 0), V(0, 1, 0), V(0, 0, -1)))
    if c.isOfType(coin.SoOrthographicCamera.getClassTypeId()):
        high = c.height.getValue()
    else:
        high = 2 * deep * math.tan(c.heightAngle.getValue() / 2)
    return x / high, y / high


def mark(gview):
    """Where the mark of the rotation center stands, None without one"""
    root = gview.getViewer().getSoRenderManager().getSceneGraph()
    search = coin.SoSearchAction()
    search.setName("translation")
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(True)
    search.apply(root)
    paths = search.getPaths()
    for i in range(paths.getLength()):
        node = paths[i].getTail()
        if node.isOfType(coin.SoTranslation.getClassTypeId()):
            return V(*coin.cast(node, "SoTranslation").translation.getValue().getValue())
    return None


def close():
    for box in main().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(QtWidgets.QDialogButtonBox.Close)
        if b is not None and b.isVisible():
            b.click()
            settle()
            return True
    return False


def model():
    doc = App.newDocument("ViewDirection")
    doc.UndoMode = 1
    plate = doc.addObject("Part::Box", "Plate")
    plate.Length, plate.Width, plate.Height = 60, 40, 10
    pin = doc.addObject("Part::Cylinder", "Pin")
    pin.Radius, pin.Height, pin.Angle = 8, 16, 120
    pin.Placement.Base = V(16, 13, 10)
    doc.recompute()
    doc.clearUndos()
    gview = Gui.ActiveDocument.ActiveView
    gview.setAnimationEnabled(False)
    gview.setCameraType("Orthographic")
    gview.viewIsometric()
    gview.fitAll()
    settle(0.5)
    return doc, plate, pin, gview


MIDDLE = V(30, 20, 13)


def angles(gview):
    # The fields have two decimals: half of the second is 1e-4 of a radian
    check("it opens with the 3D view's own angles", far(rotation(*values()),
          gview.getCameraOrientation()) < 2e-4 and abs(values()[0] - 45) < 1e-3
          and abs(values()[2]) < 1e-3, values())
    worst, shown = 0.0, 0.0
    for azimuth in (0, 90, 180, -90, 37.5, 142.5, -37.5, -142.5):
        for elevation in (0, 30, -30, 90, -90):
            for roll in (0, 25):
                look(azimuth, elevation, roll)
                want = rotation(azimuth, elevation, roll)
                worst = max(worst, far(want, gview.getCameraOrientation()))
                now = values()
                shown = max(shown, apart(now[0], azimuth), abs(now[1] - elevation),
                            apart(now[2], roll))
    check("the fields turn the 3D view, in all quadrants and from above and below",
          worst < 1e-5, worst)
    check("and have what was typed, at 90 too", shown < 1e-9, shown)

    worst = 0.0
    for azimuth in (0, 45, 135, 180, -135, -45):
        for elevation in (0, 35, -35, 88):
            for roll in (0, -70):
                gview.setCameraOrientation(rotation(azimuth, elevation, roll).Q)
                settle(0.05)
                now = values()
                worst = max(worst, apart(now[0], azimuth), abs(now[1] - elevation),
                            apart(now[2], roll))
    check("turned by a script, the fields follow", worst < 2e-3, worst)
    gview.setCameraOrientation(rotation(70, 90, 0).Q)
    settle(0.1)
    check("straight from above they say so, the azimuth how it is turned about",
          apart(values()[0], 70) < 1e-3 and values()[1:] == (90.0, 0.0), values())

    for command, want in (("Std_ViewFront", (0, 0, 0)), ("Std_ViewRight", (90, 0, 0)),
                          ("Std_ViewTop", (0, 90, 0)), ("Std_ViewLeft", (-90, 0, 0)),
                          ("Std_ViewRear", (180, 0, 0)), ("Std_ViewBottom", None)):
        look(20, 30, 10)
        Gui.runCommand(command, 0)
        settle(0.3)
        now = values()
        if want is None:
            check(command + " is below", now[1] == -90.0, now)
        else:
            check(command + " is at %s" % (want,),
                  max(apart(a, b) for a, b in zip(now, want)) < 1e-3, now)
    look(20, 30, 10)
    part_of("ViewStartFront").click()
    settle(0.1)
    check("Start from Front", values() == (0, 0, 0)
          and far(rotation(0, 0, 0), gview.getCameraOrientation()) < 1e-6, values())
    part_of("ViewStartTop").click()
    settle(0.1)
    check("Start from Top", values() == (0, 90, 0)
          and far(rotation(0, 90, 0), gview.getCameraOrientation()) < 1e-6, values())


def animated(gview):
    """A turn that takes a while: the fields go along, and do not hold it up"""
    look(20, 30, 0)
    # Long enough for some pictures of it where the screen sleeps and there are few
    PREFS.SetInt("AnimationDuration", 2500)
    gview.setAnimationEnabled(True)
    seen = []
    box = part_of("ViewAzimuth")
    timer = QtCore.QTimer()
    timer.timeout.connect(lambda: seen.append(box.property("rawValue")))
    timer.start(30)
    Gui.runCommand("Std_ViewRight", 0)
    settle(3.5)
    timer.stop()
    check("an animated turn arrives", far(rotation(90, 0, 0), gview.getCameraOrientation()) < 1e-5
          and max(apart(a, b) for a, b in zip(values(), (90, 0, 0))) < 1e-3, values())
    between = [a for a in seen if 21 < a < 89]
    check("the azimuth goes along with it", len(between) >= 3, [round(a, 1) for a in seen])
    # One begun, then a field: the field has the last word
    Gui.runCommand("Std_ViewLeft", 0)
    settle(0.15)
    look(10, 20, 0)
    settle(3)
    check("a field typed into stops a turn that goes on",
          far(rotation(10, 20, 0), gview.getCameraOrientation()) < 1e-5, values())
    # The field left has said its value: said again as it loses the focus, it turns nothing
    type_in("ViewAzimuth", "15")
    gview.setCameraOrientation(rotation(-30, 40, 0).Q)
    part_of("ViewStep").setFocus()
    settle(3)
    check("a field that is left turns nothing back",
          far(rotation(-30, 40, 0), gview.getCameraOrientation()) < 1e-5, values())
    gview.setAnimationEnabled(False)


def on_window(w, at):
    """For QTest: the window and the place in it. Given a widget its mouseMove() takes the
    desktop's own pointer along"""
    return w.window().windowHandle(), w.window().mapFromGlobal(w.mapToGlobal(at))


def cube_menu(gview):
    """The menu of the navigation cube, from the button at its lower right corner"""
    w = gview.graphicsView()
    if hasattr(w, "viewport"):
        w = w.viewport()
    found = []
    for y in range(60, 180, 10):
        for x in range(w.width() - 90, w.width() - 4, 10):
            at = QtCore.QPoint(x, y)
            window, at = on_window(w, at)
            QtTest.QTest.mouseMove(window, at)
            QtTest.QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, at)
            QtTest.QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, at)
            settle(0.03)
            menu = QtWidgets.QApplication.activePopupWidget()
            if menu:
                found = [a.text().replace("&", "") for a in menu.actions()]
                menu.close()
                settle(0.1)
                return found
    return found


def with_the_mouse(gview):
    """The left button dragged over the empty part of the 3D view, as Inventor's style turns"""
    was_style = gview.getNavigationType()
    gview.setNavigationType("Gui::InventorNavigationStyle")
    look(20, 30, 0)
    w = gview.graphicsView()
    if hasattr(w, "viewport"):
        w = w.viewport()
    window, at = on_window(w, QtCore.QPoint(w.width() // 4, w.height() * 3 // 4))
    held = mark(gview)
    QtTest.QTest.mouseMove(window, at)
    settle(0.05)
    QtTest.QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, at)
    settle(0.05)
    for i in range(1, 9):
        QtTest.QTest.mouseMove(window, at + QtCore.QPoint(6 * i, 3 * i))
        settle(0.03)
    # Held still, so that it does not go on by itself
    settle(0.4)
    QtTest.QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, at + QtCore.QPoint(48, 24))
    settle(0.3)
    now = values()
    check("the mouse turning the 3D view changes the fields",
          max(apart(a, b) for a, b in zip(now, (20, 30, 0))) > 2
          and far(rotation(*now), gview.getCameraOrientation()) < 3e-4, now)
    check("the mark is there after it", held and mark(gview), (held, mark(gview)))
    gview.setNavigationType(was_style)


def centers(gview, kind):
    """What stays where it is on the screen"""
    gview.setCameraType(kind)
    settle(0.2)
    Gui.Selection.clearSelection()
    look(30, 25, 0)
    gview.fitAll()
    # Off the middle, so that the middle of the view is none of the part's
    c = gview.getCameraNode()
    rot = gview.getCameraOrientation()
    by = rot.multVec(V(7, -4, 0))
    p = c.position.getValue().getValue()
    c.position.setValue(p[0] + by.x, p[1] + by.y, p[2] + by.z)
    settle(0.1)
    Gui.Selection.addSelection("ViewDirection", "Pin", "Face1")
    settle(0.1)
    for name, wanted in (("ViewCenterOfPart", MIDDLE), ("ViewCenterOfSelected", V(16, 13, 18)),
                         ("ViewCenterOfView", None)):
        was = camera(gview)
        part_of(name).click()
        settle(0.1)
        check(kind + ": " + name + " chosen moves nothing", same(camera(gview), was, 1e-6))
        at = mark(gview)
        if wanted is None:
            check(kind + ": " + name + " is in the middle of the picture, as deep as the part",
                  at and max(map(abs, on_screen(gview, at))) < 1e-5
                  and abs((at - MIDDLE).dot(gview.getCameraOrientation().multVec(V(0, 0, 1))))
                  < 1e-2, at)
        else:
            check(kind + ": " + name + " is where its mark is", at and (at - wanted).Length < 1e-2,
                  (at, wanted))
        if not at:
            continue
        where = on_screen(gview, at)
        worst, stood = 0.0, 0.0
        for to in ((40, 25, 0), (120, 60, 0), (-150, -20, 30), (10, 90, 0), (75, 90, 0),
                   (30, 25, 0)):
            look(*to)
            now = on_screen(gview, at)
            worst = max(worst, abs(now[0] - where[0]), abs(now[1] - where[1]))
            stood = max(stood, (mark(gview) - at).Length)
        check(kind + ": " + name + " stays where it is on the screen", worst < 1e-5, worst)
        check(kind + ": " + name + ", there and back it is the same picture",
              same(camera(gview), was, 1e-3) and stood < 1e-3, (camera(gview), was, stood))


def fits(gview):
    """The mark is no part of what a fit fits"""
    gview.setCameraType("Orthographic")
    Gui.Selection.clearSelection()
    look(30, 25, 0)
    part_of("ViewCenterOfPart").click()
    heights = []
    for up in (True, False):
        if not up:
            close()
        gview.fitAll()
        settle(0.2)
        heights.append(gview.getCameraNode().height.getValue())
    check("Fit all is the same with the mark up", abs(heights[0] - heights[1]) < 1e-3, heights)
    Gui.runCommand("Std_ViewDirection", 0)
    settle(0.6)


def reds(gview, name):
    """How many pixels of the 3D view are the mark's, set to opaque red"""
    path = os.path.join(OUT, name + ".png")
    gview.saveRenderDump(path, metadata=False)
    return reds_in(QtGui.QImage(path))


def reds_in(img):
    """All but the corner of the navigation cube, whose X axis is red"""
    img = img.convertToFormat(QtGui.QImage.Format_RGB32)
    found = 0
    for y in range(0, img.height(), 2):
        for x in range(0, img.width(), 2):
            if x > 0.6 * img.width() and y < 0.35 * img.height():
                continue
            c = QtGui.QColor(img.pixel(x, y))
            found += c.red() > 60 and c.red() > c.green() + 50 and c.red() > c.blue() + 50
    return found


def printed(gview):
    """The 3D view printed into a PDF, as a picture"""
    from PySide6 import QtPdf

    path = os.path.join(OUT, "printed.pdf")
    App.ParamGet("User parameter:BaseApp/Preferences/Dialog").SetBool("DontUseNativeDialog", True)

    def answer():
        for w in QtWidgets.QApplication.topLevelWidgets():
            if isinstance(w, QtWidgets.QFileDialog) and w.isVisible():
                w.setDirectory(OUT)
                w.selectFile("printed.pdf")
                edit = w.findChild(QtWidgets.QLineEdit, "fileNameEdit")
                if edit:
                    edit.setText("printed.pdf")
                w.accept()

    timer = QtCore.QTimer()
    timer.timeout.connect(answer)
    timer.start(300)
    Gui.runCommand("Std_PrintPdf", 0)
    timer.stop()
    settle(0.3)
    pdf = QtPdf.QPdfDocument()
    pdf.load(path)
    return pdf.render(0, QtCore.QSize(900, 640))


def pictures(doc, gview):
    """A picture for a file, a print and the document's thumbnail are without the mark"""
    Gui.Selection.clearSelection()
    look(30, 25, 0)
    part_of("ViewCenterOfPart").click()
    settle(0.2)
    check("the 3D view has the mark", reds(gview, "with-the-mark") > 20)
    path = os.path.join(OUT, "saved.png")
    gview.saveImage(path, 900, 600, "Current")
    saved = QtGui.QImage(path)
    check("a saved picture has not", not saved.isNull() and reds_in(saved) == 0, reds_in(saved))
    page = printed(gview)
    # What is printed is no empty sheet
    page = page.convertToFormat(QtGui.QImage.Format_RGB32)
    dark = sum(QtGui.QColor(page.pixel(x, y)).lightness() < 100
               for y in range(0, page.height(), 3) for x in range(0, page.width(), 3))
    check("nor has a print", dark > 50 and reds_in(page) == 0, (dark, reds_in(page)))
    prefs = App.ParamGet("User parameter:BaseApp/Preferences/Document")
    prefs.SetBool("SaveThumbnail", True)
    prefs.SetInt("ThumbnailSize", 512)
    prefs.SetBool("AddThumbnailLogo", False)
    path = os.path.join(OUT, "thumbnail.FCStd")
    doc.saveCopy(path)
    with zipfile.ZipFile(path) as archive:
        names = [n for n in archive.namelist() if n.lower().endswith("thumbnail.png")]
        image = QtGui.QImage.fromData(archive.read(names[0])) if names else QtGui.QImage()
    check("nor has the thumbnail", not image.isNull() and reds_in(image) == 0,
          (names, reds_in(image) if not image.isNull() else None))
    # What is laid over the scene is handed over with a frame, for the next one
    settle(0.5)
    seen = reds(gview, "with-the-mark-still")
    check("and the 3D view has it again by itself", seen > 20, seen)


def selected(doc, gview):
    """What the middle of the selected is, and that it follows"""
    part_of("ViewCenterOfSelected").click()
    Gui.Selection.clearSelection()
    settle(0.1)
    name = part_of("ViewCenterName")
    check("nothing selected: it says so and takes the part",
          name.toolTip() == "nothing yet" and (mark(gview) - MIDDLE).Length < 1e-2,
          (name.toolTip(), mark(gview)))
    pin = doc.Pin.Shape
    arc = next("Edge%d" % (i + 1) for i, e in enumerate(pin.Edges)
               if e.Curve.TypeId == "Part::GeomCircle" and e.CenterOfMass.z > 25)
    round_one = next("Face%d" % (i + 1) for i, f in enumerate(pin.Faces)
                     if f.Surface.TypeId == "Part::GeomCylinder")
    for sub, want in ((arc, V(16, 13, 26)), (round_one, V(16, 13, 18))):
        was = camera(gview)
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection("ViewDirection", "Pin", sub)
        settle(0.1)
        check("%s of a pin that is a third of a round is its axis" % sub[:4],
              (mark(gview) - want).Length < 1e-3, (mark(gview), want))
        check("%s: its name is beside it" % sub[:4], name.toolTip() == "Pin, " + sub,
              name.toolTip())
        check("%s selected moves nothing" % sub[:4], same(camera(gview), was, 1e-6))
        seen = reds(gview, "mark-" + sub)
        check("%s selected: the mark standing in it is seen" % sub[:4], seen > 20, seen)
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection("ViewDirection", "Plate", "Face6")
    settle(0.1)
    check("a flat face is its middle", (mark(gview) - V(30, 20, 10)).Length < 1e-3, mark(gview))
    Gui.Selection.addSelection("ViewDirection", "Pin", arc)
    settle(0.1)
    check("two of them: it says so", name.toolTip() == "2 things", name.toolTip())
    # View front face, from the panel's 3D view
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection("ViewDirection", "Plate", "Face6")
    look(30, 25, 0)
    Gui.runCommand("Std_ViewSelectionFront", 0)
    settle(0.2)
    check("View front face changes the fields", values()[1] == 90.0, values())
    # Moved, the middle of it is another one
    look(30, 25, 0)
    doc.Plate.Placement.Base = V(0, 0, 4)
    settle(0.1)
    type_in("ViewAzimuth", "31")
    check("the selected moved: the center is where it is now",
          (mark(gview) - V(30, 20, 14)).Length < 1e-3, mark(gview))
    doc.Plate.Placement.Base = V(0, 0, 0)


def steps(gview):
    look(170, 20, 0)
    type_in("ViewStep", "7.5")
    box = part_of("ViewAzimuth")
    box.setFocus()
    got = []
    for _ in range(3):
        QtTest.QTest.keyClick(box, Qt.Key_Up)
        settle(0.05)
        got.append(round(values()[0], 6))
    check("an arrow turns by the step, on past half a turn", got == [177.5, -175, -167.5], got)
    type_in("ViewStep", "2")
    QtTest.QTest.keyClick(box, Qt.Key_Down)
    settle(0.05)
    check("another step", abs(values()[0] + 169.5) < 1e-6
          and far(rotation(*values()), gview.getCameraOrientation()) < 1e-5, values())
    box = part_of("ViewElevation")
    type_in("ViewElevation", "89")
    QtTest.QTest.keyClick(box, Qt.Key_Up)
    settle(0.05)
    check("no farther than straight from above", values()[1] == 90, values())


def views(doc, gview):
    """It is one 3D view's"""
    part_of("ViewCenterOfPart").click()
    look(30, 25, 0)
    # Beside the first, so that both are seen
    App.ParamGet("User parameter:BaseApp/Preferences/View/OpenView").SetString(
        "DocViewTarget", "Split")
    Gui.runCommand("Std_ViewCreate", 0)
    settle(1.0)
    second = Gui.ActiveDocument.ActiveView
    second.setAnimationEnabled(False)
    if not check("there is a second 3D view", second != gview):
        return
    was_first, was_second = camera(gview), camera(second)
    Gui.runCommand("Std_ViewDirection", 0)
    settle(0.6)
    check("asked for in another 3D view, the panel is that one's",
          panel() and mark(second) and mark(gview) is None, (mark(second), mark(gview)))
    if not panel():
        return
    counts = (reds(second, "its-3d-view"), reds(gview, "the-other-3d-view"))
    check("the mark is seen in its own 3D view alone", counts[0] > 20 and counts[1] == 0, counts)
    check("what it turns about is as it was chosen last",
          part_of("ViewCenterOfPart").isChecked()
          and abs(part_of("ViewStep").property("rawValue") - 2) < 1e-9,
          part_of("ViewStep").property("rawValue"))
    look(-60, 10, 0)
    check("it turns that one alone", same(camera(gview), was_first, 1e-6)
          and not same(camera(second), was_second), camera(gview))
    second.close() if hasattr(second, "close") else Gui.runCommand("Std_CloseActiveWindow", 0)
    settle(0.8)
    check("its 3D view closed, the panel is gone", panel() is None
          and not Gui.Control.activeDialog())


def run():
    main().resize(1300, 900)
    doc, plate, pin, gview = model()
    check("the command is there", "Std_ViewDirection" in Gui.listCommands())
    if "Std_ViewDirection" not in Gui.listCommands():
        return
    # The search goes by the commands' texts, and these by the menus
    menus = [a.text().replace("&", "") for m in main().menuBar().actions() if m.menu()
             and m.text().replace("&", "") == "View" for a in m.menu().actions()]
    check("it is in the View menu", any("View Direction" in t for t in menus), menus)
    menus = cube_menu(gview)
    check("it is in the menu of the navigation cube", any("View Direction" in t for t in menus),
          menus)
    gview.setCameraOrientation(rotation(45, 35.2643897, 0).Q)
    gview.fitAll()
    settle()
    modified = Gui.ActiveDocument.Modified
    Gui.runCommand("Std_ViewDirection", 0)
    settle(0.6)
    if not check("the panel opens", panel() is not None):
        return
    wide = panel().minimumSizeHint().width()
    check("it is at most %d wide" % MOST, wide <= MOST, wide)
    angles(gview)
    animated(gview)
    with_the_mouse(gview)
    steps(gview)
    for kind in ("Orthographic", "Perspective"):
        centers(gview, kind)
    fits(gview)
    pictures(doc, gview)
    check("the document is not touched", doc.UndoCount == 0
          and Gui.ActiveDocument.Modified == modified
          and not [o.Name for o in doc.Objects if "Touched" in o.State],
          (doc.UndoCount, modified))
    selected(doc, gview)
    views(doc, gview)
    Gui.ActiveDocument = Gui.getDocument("ViewDirection")
    Gui.runCommand("Std_ViewDirection", 0)
    settle(0.6)
    was = camera(gview)
    look(33, 44, 0)
    turned = camera(gview)
    check("Close leaves the 3D view as it was turned", close() and panel() is None
          and same(camera(gview), turned, 1e-6) and not same(turned, was))
    check("the mark is gone with it", mark(gview) is None, mark(gview))
    App.closeDocument("ViewDirection")
    settle()


def start():
    try:
        run()
    except Exception:
        note("FAIL the script | " + traceback.format_exc())
    note("DONE")
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    QtCore.QTimer.singleShot(200, main().close)


QtCore.QTimer.singleShot(1500, start)
