"""A doc's tooltip is wrapped some 70 characters wide, wherever it shows.

Register 384. A setting's or a property's documentation is shown as a
tooltip by the property editor and the preference pages. It was shown as
plain text, which Qt does not wrap until it is wider than the screen: a
one-line doc of 200 characters was one line some 1,200 pixels wide, and a
doc written with breaks of its own kept them, wherever they fell. The
tooltip is now wrapped at the width of 70 'x' of the tooltip's font, the
doc's single line breaks read as spaces, a blank line kept as a paragraph.

Claims, in the Dark and in the Classic theme:
  - the property editor's tooltip of a property documented by one 200-
    character line: the Type and Name lines first, then the doc in lines no
    wider than the bound, each one full -- the next word would not fit --
    and the tip as shown no wider than the bound and its frame;
  - the same for a 398-character doc;
  - the Objects preference page: every tooltip of its settings in lines no
    wider than the bound, each one but a paragraph's last full.
The omni search's tooltips and its row are claimed by OmniSearch_Tests_run.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


WORDS = (
    "the value of this setting decides how the view draws a part when "
    "it is moved or turned and how long the program waits before it "
    "redraws the whole scene at full quality for the user"
).split()


def text_of(n):
    out = []
    while len(" ".join(out)) < n:
        out.append(WORDS[len(out) % len(WORDS)])
    return " ".join(out)[: n - 1].rstrip() + "."


def bound():
    fm = QtGui.QFontMetrics(QtWidgets.QToolTip.font())
    return fm, 70 * fm.horizontalAdvance("x")


def wrap_findings(text):
    """What makes text not wrapped at the bound: a line too wide, or a line
    that ends where the next word would still have fitted."""
    fm, limit = bound()
    bad = []
    paragraphs = text.split("\n\n")
    for para in paragraphs:
        lines = para.split("\n")
        for i, line in enumerate(lines):
            if fm.horizontalAdvance(line) > limit:
                bad.append(
                    "wider than %d px: %d px %r" % (limit, fm.horizontalAdvance(line), line[:50])
                )
            if i + 1 < len(lines) and lines[i + 1].strip():
                nxt = lines[i + 1].split(" ")[0]
                if fm.horizontalAdvance(line + " " + nxt) <= limit:
                    bad.append("not full: %r then %r" % (line[-30:], nxt))
    return bad


def shown_width(text):
    QtWidgets.QToolTip.hideText()
    settle(0.2)
    win = FreeCADGui.getMainWindow()
    QtWidgets.QToolTip.showText(win.mapToGlobal(QtCore.QPoint(20, 20)), text, win)
    settle(0.4)
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.objectName() == "qtooltip_label" and w.isVisible():
            width = w.width()
            QtWidgets.QToolTip.hideText()
            return width
    return None


def property_tooltip(obj, name):
    """The property editor's own tooltip for obj's property `name`."""
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(obj)
    settle(1.0)
    for view in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeView):
        model = view.model()
        if model is None or model.metaObject().className() != "Gui::PropertyEditor::PropertyModel":
            continue
        stack = [QtCore.QModelIndex()]
        while stack:
            parent = stack.pop()
            for r in range(model.rowCount(parent)):
                idx = model.index(r, 0, parent)
                tip = idx.data(QtCore.Qt.ToolTipRole)
                if tip and str(idx.data()).replace(" ", "").lower() == name.lower():
                    return tip
                stack.append(idx)
    return None


def claim_property(theme, obj, name, length):
    what = "%s: the property editor's tooltip of a %d-character doc" % (theme, length)
    tip = property_tooltip(obj, name)
    if not check("%s is found" % what, bool(tip)):
        return
    head, _, doc = tip.partition("\n\n")
    check("%s starts with its Type line" % what, head.startswith("Type: "), head[:60])
    bad = wrap_findings(doc)
    check("%s is wrapped at the bound" % what, not bad, bad[:3])
    fm, limit = bound()
    width = shown_width(tip)
    note(
        "INFO %s: shown %s px wide, %d lines (bound %d px)"
        % (what, width, tip.count("\n") + 1, limit)
    )
    check(
        "%s is shown no wider than the bound and its frame" % what,
        width is not None and width <= limit + 40,
        width,
    )


def claim_objects_page(theme):
    what = "%s: the Objects preference page" % theme
    found = {}

    def inspect():
        dlg = QtWidgets.QApplication.activeModalWidget()
        try:
            if dlg is None:
                found["error"] = "no dialog"
                return
            tips = {}
            for w in dlg.findChildren(QtWidgets.QWidget):
                if not w.isVisible():
                    continue
                tip = w.toolTip()
                if tip and len(tip) > 70 and not Qt_rich(tip):
                    tips["%s#%d" % (w.objectName() or type(w).__name__, len(tips))] = tip
            found["tips"] = tips
        except Exception:
            found["error"] = traceback.format_exc()
        finally:
            if dlg is not None:
                dlg.reject()

    QtCore.QTimer.singleShot(2500, inspect)
    FreeCADGui.showPreferences("General", 2)
    settle(0.5)
    if not check("%s opens and is read" % what, "tips" in found, found.get("error", "")):
        return
    tips = found["tips"]
    check("%s has settings with long tooltips" % what, len(tips) >= 3, sorted(tips)[:5])
    bad = []
    for name, tip in sorted(tips.items()):
        for b in wrap_findings(tip):
            bad.append("%s: %s" % (name, b))
    check("%s: every tooltip is wrapped at the bound" % what, not bad, bad[:4])


def Qt_rich(text):
    for ns in (getattr(QtGui, "Qt", None), QtCore.Qt):
        if ns is not None and hasattr(ns, "mightBeRichText"):
            return ns.mightBeRichText(text)
    return text.lstrip().startswith("<")


def main():
    doc = FreeCAD.newDocument("TipWrap")
    obj = doc.addObject("App::FeaturePython", "TipHolder")
    obj.addProperty("App::PropertyBool", "TipLong", "Test", text_of(200))
    obj.addProperty("App::PropertyBool", "TipLonger", "Test", text_of(398))
    doc.recompute()
    for theme in ("Dark", "Classic"):
        check("%s applies" % theme, FreeCADGui.applyTheme(theme))
        settle(2.0)
        claim_property(theme, obj, "TipLong", 200)
        claim_property(theme, obj, "TipLonger", 398)
        claim_objects_page(theme)
    FreeCAD.closeDocument(doc.Name)


try:
    main()
except Exception:
    note("ABORT " + traceback.format_exc().replace("\n", " | "))
note("DONE")
QtCore.QTimer.singleShot(500, FreeCADGui.getMainWindow().close)
