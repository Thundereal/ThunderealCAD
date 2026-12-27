"""A command's shortcut is set from the omni search, by a click on it.

Register 1234, the user: "Does omni search allow user set shortcut. If not, we
shall add that", and on how: "enter runs the command. How about make the
shortcut in the tooltip clickable to allow edit then". In every list of
commands the shortcut at the right of a row can be clicked; an editor opens
under the line, by the rules of Customize > Keyboard. "/key " finds commands
by their shortcut.

Claims, with Std_SelectAll (Ctrl+A) in the Dark, Light and Classic looks:
  - the shortcut looks like a thing to click under the pointer, with a hand;
    a click on it opens the editor: the title and the default are said, the
    keys stand in the field, which has the keyboard;
  - keys go to the field and nowhere else: Ctrl+N makes no document, "/",
    Down, Shift+Return, Shift+Esc and Shift+Tab are written there;
  - Escape closes the box, and what was not set yet is not;
  - after a first key the editor says that another makes a sequence; "V, F" is
    written as one, and the command that has it is listed before it is set;
  - Tab leaves the field, which sets it: stored, and "was Ctrl+A" is said;
  - Return in the field sets it and closes the box; the keys pressed in the
    main window then run the command;
  - no text of the editor is cut, in any look.
And in one look: a click elsewhere on the row, and Enter, run the command; a
row without a shortcut offers "Set shortcut" where it is marked or pointed at,
and nowhere else; on a group's row the arrow opens the menu and the place
beside it the editor; on a greyed row the shortcut can be clicked and the rest
does nothing; the same on a recent item; "/key ctrl+a" lists what has the
keys, and no command by its title; the order changed; Backspace for none;
Reset; four keys; a click elsewhere; what sets nothing.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
Qt = QtCore.Qt
COMMAND, OTHER = "Std_SelectAll", "Std_ViewFitAll"
KEYS, IS_GROUP = Qt.UserRole + 3, Qt.UserRole + 4  # OmniSearch's roles
PREFS = "User parameter:BaseApp/Preferences/"
STORE = FreeCAD.ParamGet(PREFS + "Shortcut")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + ascii(detail) if detail != "" else ""))
    return cond


def wait(condition, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QTest.qWait(20)
        if condition():
            return True
    return condition()


def native(sequence):
    return QtGui.QKeySequence(sequence).toString(QtGui.QKeySequence.NativeText)


def same(text, sequence):
    return QtGui.QKeySequence(text) == QtGui.QKeySequence(sequence)


def named(name):
    for w in QtWidgets.QApplication.allWidgets():
        if w.objectName() == name:
            return w
    return None


def popup():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QAbstractItemView) and w.isVisible() and w.model() is not None:
            return w
    return None


def row():
    """What the marked row says"""
    view = popup()
    if view is None:
        return ""
    index = view.currentIndex()
    return " | ".join(str(index.data(role)) for role in range(Qt.UserRole, Qt.UserRole + 12)
                      if index.data(role) is not None)


def stored(name=COMMAND):
    """The keys kept for the command; "none" where nothing is"""
    return STORE.GetString(name, "none")


def press(widget, sequence):
    combined = QtGui.QKeySequence(sequence)[0]
    QTest.keyClick(widget, combined.key(), combined.keyboardModifiers())
    QTest.qWait(150)


def bring_up(text):
    box = named("OmniSearchBox")
    if box is not None and box.isVisible():
        box.hide()
        QTest.qWait(600)
    # On Windows' hidden desktop (gui-test.cmd) no window is active after the box has gone,
    # and the box brought up then has the keyboard but no list
    if QtWidgets.QApplication.activeWindow() is None:
        main = FreeCADGui.getMainWindow()
        main.activateWindow()
        wait(main.isActiveWindow, 3)
    FreeCADGui.runCommand("Std_OmniSearch")
    edit = named("OmniSearchEdit")
    if not wait(edit.hasFocus):
        raise RuntimeError("the box has no keyboard")
    wait(lambda: popup() is not None, 5)
    if text:
        edit.setText(text)
        edit.textEdited.emit(text)
    wait(lambda: popup() is not None, 5)
    return edit


def put_away():
    """The box hidden, and its window's going heard of: brought up in the same turn
    it takes that, late on X11, for its own and is gone again"""
    named("OmniSearchBox").hide()
    QTest.qWait(600)


def part(name):
    return named("OmniShortcut" + name)


def editor_open():
    panel = named("OmniShortcutPanel")
    return panel is not None and panel.isVisible()


ARROW = 4 + 16 + 4  # the end of a group's row, its arrow's


def places(view, index):
    """Of a row: the middle of its shortcut's place, and of its title's"""
    r = view.visualRect(index)
    end = r.right() - (ARROW if index.data(IS_GROUP) else 0)
    return QtCore.QPoint(end - 12, r.center().y()), QtCore.QPoint(r.left() + 60, r.center().y())


def point_at(view, at):
    """The pointer there, without moving the user's"""
    vp = view.viewport()
    move = QtGui.QMouseEvent(QtCore.QEvent.MouseMove, QtCore.QPointF(at),
                             QtCore.QPointF(vp.mapToGlobal(at)), Qt.NoButton, Qt.NoButton,
                             Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, move)
    QTest.qWait(100)


def click_at(view, at):
    point_at(view, at)
    QTest.mouseClick(view.viewport(), Qt.LeftButton, Qt.NoModifier, at)
    QTest.qWait(200)


def pick(text):
    """`text` typed, and the shortcut on the marked row clicked: the field"""
    bring_up(text)
    view = popup()
    if view is None:
        return None
    click_at(view, places(view, view.currentIndex())[0])
    if not wait(editor_open, 3):
        return None
    wait(part("Keys").hasFocus, 3)
    return part("Keys")


def box_shown():
    return named("OmniSearchBox").isVisible()


def others():
    tree = part("Others")
    if not tree.isVisible():
        return []
    return [tree.topLevelItem(i).text(0) for i in range(tree.topLevelItemCount())]


def cut_texts():
    """The visible labels and buttons of the editor that have less room than
    their text needs"""
    cut = []
    # by name: findChildren() gives wrappers PySide holds for deleted labels
    # that had the same address
    for name in ("Title", "Now", "Hint", "OthersLabel", "Reset", "Up", "Down"):
        w = part(name)
        if w is None:
            cut.append((name, "not there"))
            continue
        if not w.isVisible():
            continue
        if isinstance(w, QtWidgets.QPushButton) and w.width() < w.minimumSizeHint().width():
            cut.append((w.objectName(), w.width(), w.minimumSizeHint().width()))
        if isinstance(w, QtWidgets.QLabel) and w.text():
            need = w.heightForWidth(w.width()) if w.wordWrap() else w.sizeHint().height()
            if w.height() < need or (not w.wordWrap() and w.width() < w.sizeHint().width()):
                cut.append((w.objectName(), (w.width(), w.height()), need))
    return cut


def picture_of(widget, name):
    widget.grab().save(os.path.join(OUT, name + ".png"))


def picture(name):
    named("OmniSearchBox").grab().save(os.path.join(OUT, name + ".png"))


def forget():
    for name in (COMMAND, OTHER, "Std_Undo", "Std_DrawStyle"):
        STORE.RemString(name)
        STORE.GetGroup("Priorities").RemInt(name)
    QTest.qWait(300)


def contrast(a, b):
    """WCAG's ratio of two pixels, 1 to 21"""
    def luminance(rgb):
        out = 0.0
        for shift, part_of in ((16, 0.2126), (8, 0.7152), (0, 0.0722)):
            v = ((rgb >> shift) & 255) / 255.0
            out += part_of * (v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4)
        return out
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def pale(view):
    """The descriptions and shortcuts of the rows shown that stand out from
    their ground by less than 3"""
    image = view.grab().toImage()
    scale = image.devicePixelRatio()
    port = view.viewport().mapTo(view, QtCore.QPoint(0, 0))
    out = []
    for i in range(view.model().rowCount()):
        index = view.model().index(i, 0)
        r = view.visualRect(index).translated(port)
        if r.bottom() > port.y() + view.viewport().height():
            break
        half = r.top() + r.height() // 2
        end = r.right() - (ARROW if index.data(IS_GROUP) else 0)
        for what, box in (("description", (r.left() + 38, half + 4, r.left() + 200, r.bottom() - 3)),
                          ("shortcut", (end - 20, r.top() + 4, end - 3, half - 1))):
            if what == "shortcut" and not index.data(KEYS):
                continue
            counts = {}
            for y in range(int(box[1] * scale), int(box[3] * scale)):
                for x in range(int(box[0] * scale), int(box[2] * scale)):
                    p = image.pixel(x, y) & 0xFFFFFF
                    counts[p] = counts.get(p, 0) + 1
            ground = max(counts, key=counts.get)
            best = max(contrast(p, ground) for p in counts)
            if best < 3:
                out.append((str(index.data(Qt.DisplayRole)), what, round(best, 1)))
    return out


def selected():
    return len(FreeCADGui.Selection.getSelection())


def look(theme):
    if not check("%s applies" % theme, FreeCADGui.applyTheme(theme)):
        return
    QTest.qWait(800)
    say = lambda text: "%s: %s" % (theme, text)
    text = "/cmd " + COMMAND
    bring_up(text)
    view = popup()
    keys_at, title_at = places(view, view.currentIndex())
    point_at(view, title_at)
    plain = view.grab().toImage()
    plain_shape = view.viewport().cursor().shape()
    picture_of(view, "list-" + theme)
    point_at(view, keys_at)
    pointed = view.grab().toImage()
    picture_of(view, "list-pointed-" + theme)
    check(say("the shortcut is drawn otherwise under the pointer, with a hand"),
          pointed != plain and plain_shape != Qt.PointingHandCursor
          and view.viewport().cursor().shape() == Qt.PointingHandCursor)
    field = pick(text)
    if not check(say("a click on the shortcut opens the editor"), field is not None, row()):
        return
    check(say("the list is gone and the field has the keyboard"),
          popup() is None and field.hasFocus())
    check(say("the title, the keys and the default are said"),
          part("Title").text() == "Select All" and field.text() == native("Ctrl+A")
          and native("Ctrl+A") in part("Now").text() and "was" not in part("Now").text(),
          (part("Title").text(), field.text(), part("Now").text()))
    check(say("no text is cut"), cut_texts() == [], cut_texts())
    documents = len(FreeCAD.listDocuments())
    for sequence in ("Ctrl+N", "/", "Down", "Shift+Return", "Shift+Esc", "Shift+Tab"):
        field.clear()
        press(field, sequence)
        check(say("%s is written in the field" % sequence),
              editor_open() and field.hasFocus() and same(field.text(), sequence), field.text())
    check(say("no document was made"), len(FreeCAD.listDocuments()) == documents,
          sorted(FreeCAD.listDocuments()))
    press(field, "Esc")
    check(say("Escape closes the box, and nothing is set"),
          not box_shown() and stored() == "none", (box_shown(), stored()))

    field = pick(text)
    if not check(say("the editor opens again, on the command's keys"),
                 field is not None and field.text() == native("Ctrl+A")):
        return
    press(field, "V")
    check(say("a first key takes the place of what stood there, and more can follow"),
          same(field.text(), "V") and "V, ..." in part("Hint").text(),
          (field.text(), part("Hint").text()))
    check(say("and it is not set yet"), stored() == "none", stored())
    press(field, "F")
    check(say("the second makes it a sequence"), same(field.text(), "V, F"), field.text())
    check(say("who has the keys is listed before they are set"),
          others() == [OTHER] and stored() == "none"
          and part("OthersLabel").text().startswith("Also on V, F"),
          (others(), stored(), part("OthersLabel").text()))
    check(say("one alone is in no order: no Up and Down"),
          not part("Up").isVisible() and not part("Down").isVisible())
    QTest.qWait(300)
    check(say("no text is cut with the list"), cut_texts() == [], cut_texts())
    picture("editor-" + theme)
    press(field, "Tab")
    check(say("Tab leaves the field, which sets it"),
          same(stored(), "V, F") and part("Reset").hasFocus(),
          (stored(), QtWidgets.QApplication.focusWidget().objectName()))
    check(say("what it had before is said"), "was " + native("Ctrl+A") in part("Now").text(),
          part("Now").text())
    check(say("it is the first of those that have the keys"), others() == [COMMAND, OTHER]
          and part("OthersLabel").text().startswith("On V, F"),
          (others(), part("OthersLabel").text()))
    QTest.qWait(300)
    check(say("the list begins right under its label, Up and Down beside it"),
          part("Up").isVisible() and part("Others").y() == part("Up").y()
          and part("Others").y() - part("OthersLabel").geometry().bottom() < 16,
          (part("OthersLabel").geometry().bottom(), part("Others").y(), part("Up").y()))
    picture("set-" + theme)
    press(part("Reset"), "Esc")
    check(say("Escape closes the box from the button too, and the keys stay"),
          not box_shown() and same(stored(), "V, F"), stored())
    forget()

    field = pick(text)
    press(field, "V")
    press(field, "F")
    press(field, "Return")
    QTest.qWait(300)
    check(say("Return sets it and closes the box"), not box_shown() and same(stored(), "V, F"),
          (box_shown(), stored()))
    bring_up(text)
    check(say("the row has the new keys"), native("V, F") in row(), row())
    picture_of(popup(), "row-" + theme)

    # for the eye: rows with and without a shortcut, a group's among them
    bring_up("/cmd Std_DrawStyle")
    view = popup()
    point_at(view, places(view, view.currentIndex())[1])
    picture_of(view, "group-" + theme)
    bring_up("/cmd view")
    view = popup()
    for i in range(1, min(6, view.model().rowCount())):
        index = view.model().index(i, 0)
        if not index.data(KEYS) and not index.data(IS_GROUP):
            point_at(view, places(view, index)[1])
            picture_of(view, "without-" + theme)
            faint = pale(view)
            check(say("the descriptions and the shortcuts can be read, of what can not run too"),
                  not faint, faint)
            break

    put_away()
    mw = FreeCADGui.getMainWindow()
    mw.activateWindow()
    wait(mw.isActiveWindow, 5)
    FreeCADGui.Selection.clearSelection()
    view = FreeCADGui.activeDocument().activeView().graphicsView().viewport()
    view.setFocus()
    press(view, "V")
    press(view, "F")
    check(say("the keys pressed in the main window run the command"),
          wait(lambda: selected() == 2, 5), selected())
    forget()


def the_rest():
    text = "/cmd " + COMMAND
    # what runs, and what does not
    FreeCADGui.Selection.clearSelection()
    bring_up(text)
    click_at(popup(), places(popup(), popup().currentIndex())[1])
    QTest.qWait(500)
    check("a click elsewhere on the row runs the command", selected() == 2 and not editor_open(),
          selected())
    FreeCADGui.Selection.clearSelection()
    bring_up(text)
    QTest.keyClick(popup(), Qt.Key_Return)
    QTest.qWait(500)
    check("Enter runs it, as before", selected() == 2 and not editor_open(), selected())

    # by the keys
    bring_up("/key ctrl+a")
    check("/key ctrl+a lists what has the keys", "Select All" in row(), row())
    FreeCADGui.Selection.clearSelection()
    QTest.keyClick(popup(), Qt.Key_Return)
    QTest.qWait(500)
    check("Enter runs the command there too", selected() == 2 and not editor_open(), selected())
    bring_up("/key v, f")
    check("a sequence is found as it is written", OTHER in str(popup().currentIndex().data())
          and popup().model().rowCount() == 1, popup().model().rowCount())
    bring_up("/key select")
    check("no command is found there by its title", popup() is None)
    bring_up("/key ")
    view = popup()
    bare = [view.model().index(i, 0).data(KEYS) for i in range(view.model().rowCount())]
    check("without a word it lists the commands that have a shortcut", len(bare) > 10
          and all(bare), len(bare))
    check("a shortcut is clicked open there as well", pick("/key ctrl+a") is not None)

    # a row without a shortcut
    without = []
    for words in ("/cmd view", "/cmd tree", "/cmd document", "/cmd save"):
        bring_up(words)
        view = popup()
        if view is None:
            continue
        without = [view.model().index(i, 0) for i in range(min(6, view.model().rowCount()))]
        without = [i for i in without if not i.data(KEYS) and i != view.currentIndex()
                   and not i.data(IS_GROUP)]
        if without:
            break
    if check("there is a row without a shortcut, not marked", len(without) > 0):
        index = QtCore.QPersistentModelIndex(without[0])
        at = places(view, without[0])[0]
        point_at(view, places(view, view.currentIndex())[1])
        strip = QtCore.QRect(view.viewport().mapTo(view, view.visualRect(without[0]).topLeft()),
                             view.visualRect(without[0]).size())
        strip.setLeft(strip.right() - 100)
        nothing = view.grab(strip).toImage()
        point_at(view, places(view, without[0])[1])
        offered = view.grab(strip).toImage()
        check("it offers one when pointed at, and not before", nothing != offered)
        point_at(view, places(view, view.currentIndex())[1])
        # as a finger does it: down where nothing was shown yet
        QTest.mouseClick(view.viewport(), Qt.LeftButton, Qt.NoModifier, at)
        QTest.qWait(500)
        check("a tap there, nothing shown yet, is one on the row", not editor_open())

    # a group: its arrow and its shortcut
    seen = []

    def menu_up():
        menu = QtWidgets.QApplication.activePopupWidget()
        seen.append(isinstance(menu, QtWidgets.QMenu))
        if seen[-1]:
            menu.close()

    bring_up("/cmd Std_DrawStyle")
    view = popup()
    check("a group's row has its arrow", view.currentIndex().data(IS_GROUP) is True)
    point_at(view, places(view, view.currentIndex())[0])
    r = view.visualRect(view.currentIndex())
    QtCore.QTimer.singleShot(500, menu_up)
    click_at(view, QtCore.QPoint(r.right() - 12, r.top() + 4))
    QTest.qWait(700)
    check("the arrow's place, as high as the row, opens the menu", seen == [True]
          and not editor_open(), seen)

    # a row that can not run now
    FreeCADGui.activeDocument().Document.clearUndos()
    QTest.qWait(300)
    check("Undo can not run now", not FreeCADGui.Command.get("Std_Undo").isActive())
    for name, what in (("Std_Undo", "a command that can not run now"), ("Std_DrawStyle", "a group")):
        field = pick("/cmd " + name)
        if check("%s: a click on its shortcut's place opens the editor" % what,
                 field is not None):
            press(field, "Ctrl+Shift+F9")
            press(field, "Return")
            check("%s: its shortcut is set" % what, same(stored(name), "Ctrl+Shift+F9"),
                  stored(name))
        forget()

    # among the recent items
    bring_up("")
    view = popup()
    titles = [str(view.model().index(i, 0).data()) for i in range(view.model().rowCount())]
    if check("the command run is a recent item, once", titles.count("Select All") == 1, titles):
        index = view.model().index(titles.index("Select All"), 0)
        click_at(view, places(view, index)[0])
        check("a click on its shortcut there opens the editor", editor_open()
              and part("Title").text() == "Select All")

    field = pick(text)
    press(field, "V")
    press(field, "F")
    press(field, "Tab")
    tree = part("Others")
    tree.setCurrentItem(tree.topLevelItem(0))
    QTest.mouseClick(part("Down"), Qt.LeftButton)
    QTest.qWait(500)
    check("Down puts it second, the editor stays", editor_open() and others() == [OTHER, COMMAND],
          others())
    QTest.mouseClick(part("Reset"), Qt.LeftButton)
    QTest.qWait(300)
    check("Reset gives it its own keys again, nothing stays stored, the editor stays",
          editor_open() and stored() == "none" and field.text() == native("Ctrl+A")
          and others() == [], (stored(), field.text(), others()))
    put_away()
    viewport = FreeCADGui.activeDocument().activeView().graphicsView().viewport()

    def elsewhere():
        QTest.mouseClick(viewport, Qt.LeftButton)
        QTest.qWait(500)

    pick(text)
    elsewhere()
    check("a field only entered and left sets nothing", not box_shown() and stored() == "none",
          (box_shown(), stored()))
    field = pick(text)
    for modifier in (Qt.Key_Shift, Qt.Key_Control, Qt.Key_Alt):
        QTest.keyClick(field, modifier)
    check("a modifier alone is not written", field.text() == native("Ctrl+A"), field.text())
    elsewhere()
    check("and sets nothing", stored() == "none", stored())
    field = pick("/cmd Std_DrawStyle")
    bare = field.text()
    elsewhere()
    check("nor does an empty field only entered and left", bare == ""
          and stored("Std_DrawStyle") == "none", (bare, stored("Std_DrawStyle")))

    field = pick(text)
    press(field, "Backspace")
    check("Backspace empties the field, and the editor says no shortcut",
          field.text() == "" and stored() == "none"
          and part("Hint").text().startswith("No shortcut"),
          (field.text(), stored(), part("Hint").text()))
    press(field, "Return")
    QTest.qWait(300)
    check("left empty, the command has no keys", stored() == "", stored())
    bring_up(text)
    check("its row has none", native("Ctrl+A") not in row(), row())
    forget()

    field = pick(text)
    for k in ("F9", "F10", "F11"):
        press(field, k)
    check("three keys may have a fourth", stored() == "none", stored())
    press(field, "F12")
    check("four are the most there can be, and are set", same(stored(), "F9, F10, F11, F12"),
          stored())
    forget()
    put_away()

    field = pick(text)
    press(field, "Ctrl+Shift+F9")
    QTest.mouseClick(FreeCADGui.activeDocument().activeView().graphicsView().viewport(),
                     Qt.LeftButton)
    QTest.qWait(500)
    check("a click elsewhere closes the box, and the field was left: it is set",
          not box_shown() and same(stored(), "Ctrl+Shift+F9"), (box_shown(), stored()))
    forget()


def run():
    try:
        doc = FreeCAD.newDocument("SetShortcut")
        doc.addObject("Part::Box", "Crate")
        doc.addObject("Part::Cylinder", "Pillar")
        doc.recompute()
        QTest.qWait(500)
        FreeCAD.ParamGet(PREFS + "OmniSearch/Recent").Clear()
        forget()
        for theme in ("Dark", "Light", "Classic"):
            look(theme)
            forget()
        if named("OmniShortcutPanel") is not None:
            the_rest()
        else:
            check("there is an editor to set a shortcut with", False)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        forget()
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
