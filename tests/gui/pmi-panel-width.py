"""How narrow an annotation's panel can be.

The panel of a 3D annotation was wider than the dock it lives in wants to be:
a dimension's 347 px, a tolerance's 409, set by long words in a spin box, on
buttons and in combo boxes (register 1115). Their texts are short now, the
whole of each in the tooltip; a combo box and the row that says what an
annotation is on cut their text and show it whole in the tooltip.

A PartDesign Body -- a box with a hole -- with a width, a diameter that
stands with a position tolerance, a note, a datum and that tolerance, cited
to the datum. In the Classic and in the Dark theme, for each kind's panel:

  - its least width (minimumSizeHint, what the dock can be narrowed to) is
    at most 240 px;
  - nothing that cannot cut its text is narrower than its text at that
    width: every button, check box and label asks for no more than it gets;
  - a short text has its full words in the tooltip, on the label and on the
    field: the deviations, the decimals' lowest setting, Apply to all,
    Automatic, the tolerance's material condition and modifiers;
  - what it is on stands under "Reference", and a tooltip says what it says
    in a line of at most 80 letters (the user on stage 33: the one of Pick
    was too long; register 1136);
  - a text that grows -- a longer word in a translation, a long name of
    what the annotation is on, a long entry of a combo box -- does not widen
    the panel where the widget can cut it: the least width stays.

  scripts/gui-test.sh tests/gui/pmi-panel-width.py /tmp/pmi-panel-width
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("UseSpinningAnimations", False)
VIEW.SetBool("ShowNaviCube", False)
Qt = QtCore.Qt
V = App.Vector
state = {"done": False}
reported = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if level in ("Error", "Critical") or "Traceback" in msg:
        reported.append("%s: %s" % (level, msg.strip()[-300:]))


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def settle(seconds=0.2):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def face_at(shape, point):
    for i, face in enumerate(shape.Faces):
        if face.isInside(point, 1e-6, True):
            return "Face%d" % (i + 1)
    raise AssertionError("no face at %s" % point)


def pick(doc, body, tip, *points):
    Gui.Selection.clearSelection()
    for p in points:
        Gui.Selection.addSelection(doc.Name, body.Name, "%s.%s" % (tip.Name, face_at(tip.Shape, p)))
    pump(5)


def newest(doc, type_id):
    objs = [o for o in doc.Objects if o.TypeId == type_id]
    return objs[-1] if objs else None


def shown(name):
    for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget, name):
        if w.isVisible():
            return w
    return None


def panel():
    """The annotation's panel, while it is up"""
    return shown("PMITaskCallout")


def field(kind, name):
    p = panel()
    return p.findChild(kind, name) if p is not None else None


def press(which):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            pump(20)
            return True
    return False


def double_click_object(obj):
    """What the tree does on a double click"""
    done = obj.ViewObject.doubleClicked()
    pump(20)
    return done


MOST = 240
TIP = 80
PARTS = ("PMITaskGeometricTolerance", "PMITaskCallout")


def parts():
    """The panel's widgets that are up: a tolerance's frame builder, and the
    part every annotation has"""
    main = Gui.getMainWindow()
    return [w for name in PARTS for w in main.findChildren(QtWidgets.QWidget, name)
            if w.isVisible()]


def least():
    return max([w.minimumSizeHint().width() for w in parts()] or [0])


def child(kind, name):
    for part in parts():
        w = part.findChild(kind, name)
        if w is not None:
            return w
    return None


def label_of(field_):
    """The label of a field's row"""
    for form in field_.parentWidget().findChildren(QtWidgets.QFormLayout):
        w = form.labelForField(field_)
        if w is not None:
            return w
    return None


def says(widget, words):
    """Whether a widget's tooltip has the words"""
    return widget is not None and words in widget.toolTip()


def wide(widget):
    """Texts that ask for more room than MOST leaves them: of the buttons, check
    boxes and labels of a panel, which cannot cut theirs"""
    out = []
    for kind in (QtWidgets.QPushButton, QtWidgets.QCheckBox, QtWidgets.QLabel):
        for w in widget.findChildren(kind):
            if not w.isVisible() or "Elide" in w.metaObject().className():
                continue
            if w.minimumWidth() > 0:
                continue  # it was told how narrow it may be
            if w.minimumSizeHint().width() > MOST - 24:
                out.append((w.objectName() or w.text()[:20], w.minimumSizeHint().width()))
    return out


def run():
    try:
        App.Console.AttachObserver(observe)
        main = Gui.getMainWindow()
        main.showNormal()
        main.resize(1280, 800)
        pump(30)
        doc = App.newDocument("PMIPanelWidth")
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 40, 20, 10
        hole = body.newObjectAt("PartDesign::SubtractiveCylinder", "ThroughHoleOfTheBracket")
        hole.Radius, hole.Height = 3, 10
        hole.Placement = App.Placement(V(20, 10, 0), App.Rotation())
        doc.recompute()
        Gui.activateWorkbench("PMIWorkbench")
        pump(30)

        def make(command, kind, *points):
            pick(doc, body, hole, *points)
            Gui.runCommand(command)
            pump(20)
            made = newest(doc, kind)
            if Gui.Control.activeDialog():
                press(QtWidgets.QDialogButtonBox.Ok)
            return made

        datum = make("PMI_Datum", "PMI::Datum", V(5, 5, 0))
        position = make("PMI_GeometricTolerance", "PMI::GeometricTolerance", V(23, 10, 5))
        dia = make("PMI_Dimension", "PMI::Dimension", V(23, 10, 5))
        width = make("PMI_Dimension", "PMI::Dimension", V(0, 5, 5), V(40, 5, 5))
        text = make("PMI_Note", "PMI::Note", V(5, 5, 10))
        Gui.Selection.clearSelection()
        kinds = (("a width", width), ("a diameter with a tolerance on its hole", dia),
                 ("a note", text), ("a datum", datum), ("a tolerance", position))
        if not check("the part has the five annotations", all(k[1] is not None for k in kinds),
                     [k[1] and k[1].Name for k in kinds]):
            return
        import PMI

        position.Characteristic = "Position"
        position.DatumSystem = PMI.frame(PMI.getSet(body), ["A"])
        doc.recompute()
        pump(20)

        for theme in ("Classic", "Dark"):
            Gui.applyTheme(theme)
            settle(1.0)
            for name, obj in kinds:
                where = "%s, %s" % (theme, name)
                double_click_object(obj)
                settle(0.4)
                if not check("%s: its panel is up" % where, bool(parts()), obj.Name):
                    continue
                check("%s: its panel can be as narrow as %d px" % (where, MOST),
                      least() <= MOST,
                      [(w.objectName(), w.minimumSizeHint().width()) for w in parts()])
                too = [t for w in parts() for t in wide(w)]
                check("%s: no text that cannot be cut asks for more than that" % where,
                      not too, too)
                on = child(QtWidgets.QLabel, "reference0")
                line = [w.text() for part in parts() for w in part.findChildren(QtWidgets.QLabel)
                        if w.isVisible() and w.text() in ("On", "Reference")]
                check("%s: what it is on stands under Reference" % where,
                      on is not None and line == ["Reference"], line)
                long_ = [(w.objectName(), t) for part in parts()
                         for w in part.findChildren(QtWidgets.QWidget)
                         if w.isVisible() and not w.objectName().startswith("reference")
                         for t in w.toolTip().split("\n") if len(t) > TIP]
                check("%s: a tooltip says it in a line of at most %d letters" % (where, TIP),
                      not long_, long_)
                if obj is width:
                    upper, lower = child(QtWidgets.QWidget, "upper"), child(
                        QtWidgets.QWidget, "lower")
                    decimals = child(QtWidgets.QSpinBox, "decimals")
                    ok = (says(upper, "Upper deviation") and says(lower, "Lower deviation")
                          and says(label_of(upper), "Upper deviation")
                          and says(label_of(lower), "Lower deviation")
                          and says(decimals, "As the part's other annotations")
                          and says(child(QtWidgets.QPushButton, "applyToAll"),
                                   "Apply to all in this part")
                          and says(child(QtWidgets.QCheckBox, "autoPlace"),
                                   "Automatic position"))
                    check("%s: the short texts have their full words in the tooltips" % where,
                          ok, [w is not None and w.toolTip()[:40]
                               for w in (upper, label_of(upper) if upper else None, decimals)])
                    # a longer word, as a translation has
                    was = least()
                    decimals.setSpecialValueText("Wie die anderen Bemassungen des Teils")
                    settle(0.2)
                    check("%s: a longer word in the decimals' field does not widen the panel"
                          % where, least() <= was, (was, least()))
                    decimals.setSpecialValueText("As others")
                if obj is dia:
                    row = child(QtWidgets.QLabel, "reference0")
                    was = least()
                    full = row.text() if row is not None else ""
                    check("%s: what it is on is said whole in the tooltip" % where,
                          bool(full) and says(row, full), (full, row and row.toolTip()))
                    if row is not None:
                        row.setText(full + ", " + full + ", " + full + " -- missing")
                        settle(0.2)
                        check("%s: a long name of what it is on does not widen the panel"
                              % where, least() <= was, (was, least()))
                        row.setText(full)
                if obj is position:
                    material = child(QtWidgets.QComboBox, "material")
                    ok = (says(material, "Material condition")
                          and says(label_of(material), "Material condition")
                          and says(child(QtWidgets.QCheckBox, "free"), "Free state (F)")
                          and says(child(QtWidgets.QCheckBox, "tangent"), "Tangent plane (T)")
                          and says(child(QtWidgets.QCheckBox, "common"), "Common zone (CZ)")
                          and says(child(QtWidgets.QCheckBox, "statistical"), "Statistical")
                          and says(child(QtWidgets.QCheckBox, "projected"), "Projected"))
                    check("%s: the short texts have their full words in the tooltips" % where,
                          ok, material is not None and material.toolTip()[:60])
                    was = least()
                    for combo in ("characteristic", "zone", "material"):
                        c = child(QtWidgets.QComboBox, combo)
                        if c is None:
                            continue
                        c.blockSignals(True)
                        c.addItem("A very long entry that a translation may well bring along")
                        c.blockSignals(False)
                        # its full words, where the entry is a short one
                        whole = says(c, c.itemData(c.currentIndex(), Qt.ToolTipRole)
                                     or c.currentText())
                        settle(0.2)
                        check("%s: a long entry of the %s box does not widen the panel, and "
                              "the tooltip says what is chosen whole" % (where, combo),
                              least() <= was and whole, (was, least(), c.toolTip()[:40]))
                        c.blockSignals(True)
                        c.removeItem(c.count() - 1)
                        c.blockSignals(False)
                press(QtWidgets.QDialogButtonBox.Cancel)
                settle(0.3)
        check("nothing was reported as an error", not reported, reported[:3])
    except Exception:
        note("FAIL exception | " + traceback.format_exc())
    finally:
        try:
            Gui.applyTheme("Classic")
        except Exception:
            pass
        finish()

def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        App.Console.DetachObserver(observe)
    except Exception:
        pass
    for name in list(App.listDocuments().keys()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


def close_modals():
    # A command that refuses shows a message box, which would hang the run:
    # it is closed and said
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None:
        text = getattr(w, "text", lambda: "")()
        note("FAIL a modal dialog came up | " + str(text))
        w.close()


modal_timer = QtCore.QTimer()
modal_timer.timeout.connect(close_modals)
modal_timer.start(500)
QtCore.QTimer.singleShot(1500, run)
