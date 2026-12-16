# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every input the status bar's hints can show draws a picture.

Register 438. The hint bar draws each input of a hint as a picture: a key
as a key cap it paints itself, a mouse input from an SVG in Gui's
resources, named by InputHintWidget::getCustomIconPath. Those SVGs were
not in this fork: every mouse input of every hint, in every workbench,
drew a broken picture beside its text.

Claims:
  - each resource path the hint widget names for a mouse input exists in
    the resource system (the twelve below, as getCustomIconPath lists
    them);
  - a hint with each mouse input of Gui.UserInput shows a picture that is
    not empty (decoded from the hint's text, some pixel drawn);
  - every key and modifier input still draws a picture that is not empty;
  - each mouse picture is visible on the bar: the SVGs are drawn white and
    the widget recolours them to the bar's text colour, so with a light
    palette (dark text on a light bar) and a dark one (light text on a dark
    bar) the picture's drawn pixels stand clear of the bar's background
    (luminance apart by 0.35 or more, on 0..1).
"""
import base64
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
counts = {"pass": 0, "fail": 0}

# getCustomIconPath's paths, file names as the widget names them
MOUSE_ICONS = [
    "mouse", "mouse-left", "mouse-right", "mouse-move", "mouse-move-left",
    "mouse-move-middle", "mouse-move-right", "mouse-double-left", "mouse-middle",
    "mouse-scroll", "mouse-scroll-down", "mouse-scroll-up",
]


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def hint_label():
    for w in QtWidgets.QApplication.allWidgets():
        if w.objectName() in ("hintLabel", "SB_HintLabel") and hasattr(w, "text"):
            return w
    return None


def kinds():
    """Gui.UserInput's inputs, by name"""
    found = {}
    for name in dir(Gui.UserInput):
        if name.startswith("_"):
            continue
        value = getattr(Gui.UserInput, name)
        try:
            int(value)
        except (TypeError, ValueError):
            continue
        found[name] = value
    return found


def luminance(c):
    return (0.2126 * c.redF() + 0.7152 * c.greenF() + 0.0722 * c.blueF())


def image_of(kind):
    """the picture a hint with this one input shows, or None"""
    Gui.HintManager.show(Gui.InputHint("%1 probe", kind))
    settle(0.05)
    lab = hint_label()
    text = lab.text() if lab is not None else ""
    m = re.search(r'src="data:image/png;base64,([A-Za-z0-9+/=]*)"', text)
    if not m or not m.group(1):
        return None
    img = QtGui.QImage.fromData(base64.b64decode(m.group(1)), "PNG")
    if img.isNull():
        return None
    return img.convertToFormat(QtGui.QImage.Format_ARGB32)


def picture_of(kind):
    """(pixels drawn, size) of the picture a hint with this one input shows,
    or None for no picture or one that does not decode"""
    img = image_of(kind)
    if img is None:
        return None
    drawn = 0
    for y in range(img.height()):
        for x in range(img.width()):
            if QtGui.QColor(img.pixel(x, y)).alpha() > 0:
                drawn += 1
    return drawn, (img.width(), img.height())


def run():
    try:
        if not check("the hint bar is there", hint_label() is not None):
            raise RuntimeError("no hint label")
        for name in MOUSE_ICONS:
            path = ":/icons/user-input/%s.svg" % name
            check("the resource %s exists" % path, QtCore.QFile.exists(path))

        all_kinds = kinds()
        mouse = {n: v for n, v in all_kinds.items() if n.startswith("Mouse")}
        keys = {n: v for n, v in all_kinds.items() if not n.startswith("Mouse")}
        note("INFO %d mouse inputs, %d key and modifier inputs" % (len(mouse), len(keys)))
        check("Gui.UserInput has the twelve mouse inputs", len(mouse) == len(MOUSE_ICONS),
              sorted(mouse))
        for name in sorted(mouse):
            pic = picture_of(mouse[name])
            check("a hint with %s draws a picture that is not empty" % name,
                  pic is not None and pic[0] > 0, pic)
        empty = []
        for name in sorted(keys):
            pic = picture_of(keys[name])
            if pic is None or pic[0] == 0:
                empty.append(name)
        check("every key and modifier input draws a picture that is not empty "
              "(%d of them)" % len(keys), keys and not empty, empty[:20])
        lab = hint_label()
        kept = QtGui.QPalette(lab.palette())
        for theme, text, back in (("light", "#000000", "#efefef"),
                                  ("dark", "#e6e6e6", "#2b2b2b")):
            pal = QtGui.QPalette(kept)
            for role, colour in ((QtGui.QPalette.WindowText, text), (QtGui.QPalette.Text, text),
                                 (QtGui.QPalette.Window, back), (QtGui.QPalette.Base, back)):
                pal.setColor(role, QtGui.QColor(colour))
            lab.setPalette(pal)
            bg = luminance(QtGui.QColor(back))
            for name in sorted(mouse):
                img = image_of(mouse[name])
                lum = None
                if img is not None:
                    seen = [QtGui.QColor.fromRgba(img.pixel(x, y))
                            for y in range(img.height()) for x in range(img.width())]
                    seen = [c for c in seen if c.alpha() > 128]
                    if seen:
                        lum = sum(luminance(c) for c in seen) / len(seen)
                check("%s theme: the %s picture is visible on the bar" % (theme, name),
                      lum is not None and abs(lum - bg) >= 0.35,
                      "picture %s, bar %.2f" % ("none" if lum is None else "%.2f" % lum, bg))
        lab.setPalette(kept)
        Gui.HintManager.hide()
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
