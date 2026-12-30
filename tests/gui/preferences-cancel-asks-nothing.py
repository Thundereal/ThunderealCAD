"""The preferences opened and cancelled, nothing touched: no setting is written, Cancel asks nothing.

The dialog copies the user parameters when it opens and takes ANY
parameter written while it is open for a change: Cancel then asks "Do you
want to revert back to previous settings before exit?". A page that writes
while it merely loads therefore puts that question to a user who changed
nothing. One did: Part's Measure page made "defaultFont" the current entry
of its font box after the restore, and with preferences applied as they
are made (the default) the box stored the key at once.

Preference widgets save on a change of their value when preferences are
applied at once, so a page must not set a widget's value after its restore
without blocking the widget's signals -- and a page that does shows up
here, whichever it is.

Writing is not the question, though: Cancel asks about a change the USER
made. It compares the parameters with the copy the dialog took when it
opened -- a registered or widget-bound entry that differs or is gone, one
added that is not its default; an entry nothing describes only where
Apply's save wrote it -- so a page storing the default it shows, and the
program's own state, ask nothing.

Claims, on a fresh profile, after the start has settled:

  - with the preferences open for three seconds and nothing touched, no
    key below Preferences is written (the keys are named when one is);
  - Cancel closes the dialog and asks nothing.

Then with every workbench loaded, so that every page is there:

  - every page visited, nothing touched: nothing is written below
    Preferences while the dialog is open (no page stores what it merely
    shows; what is written at close is named, as INFO), and Cancel asks
    nothing;
  - a check box clicked as soon as the dialog shows is stored, and Cancel
    asks about it;
  - a check box, a list, a number, a colour and a path each changed, alone:
    Cancel asks, once, and Yes puts the entry back;
  - a check box changed and changed back: Cancel asks nothing.

Scored against the tree before the change: see the commit message.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
KEEP = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.005)


def path_of(group):
    names = []
    try:
        for _ in range(20):
            if group is None:
                break
            names.append(group.GetGroupName())
            group = group.Parent()
    except Exception:
        names.append("?")
    return "/".join(reversed([n for n in names if n]))


class Watch:
    """Every parameter written, by the manager's own signal: the one the dialog listens to."""

    def __init__(self):
        self.seen = []

    def slotParamChanged(self, param, tp, name, value):
        self.seen.append("%s/%s = %s" % (path_of(param), name, str(value)[:60]))


def open_and_cancel(watch):
    """Opens the preferences, leaves them alone for three seconds, presses Cancel.

    Returns what was written with the dialog open and the texts of the boxes
    Cancel raised. A click is always sent from a timer of its own: a box
    raised by the click is a nested event loop, and the timer that looks for
    the box does not fire while its own slot is still inside one. The button
    is looked up when that timer fires, from the dialog: a button taken from
    a button box that is no longer referenced is a dead object to PySide.
    """
    state = {"ticks": 0, "cancelled": 0, "open": [], "boxes": []}
    timer = QtCore.QTimer()

    def click(owner, find):
        QtCore.QTimer.singleShot(0, lambda: find(owner).click())

    def act():
        state["ticks"] += 1
        widget = QtWidgets.QApplication.activeModalWidget()
        if widget is None:
            return
        if isinstance(widget, QtWidgets.QMessageBox):
            state["boxes"].append(widget.text())
            click(widget, lambda box: box.button(QtWidgets.QMessageBox.No))
            return
        if state["ticks"] < 6:
            return
        if not state["cancelled"]:
            state["open"] = list(watch.seen)
        if state["cancelled"] % 10 == 0:
            click(
                widget,
                lambda dialog: dialog.findChild(QtWidgets.QDialogButtonBox).button(
                    QtWidgets.QDialogButtonBox.Cancel
                ),
            )
        state["cancelled"] += 1

    timer.timeout.connect(act)
    timer.start(500)
    FreeCADGui.showPreferences()
    timer.stop()
    settle(0.5)
    return state["open"], state["boxes"]


def snapshot():
    """Every entry below Preferences: {path/name: (type, value)}."""
    out = {}

    def walk(group, prefix):
        for item in group.GetContents() or []:
            out["%s/%s" % (prefix, item[1])] = (item[0], str(item[2]))
        for sub in group.GetGroups():
            walk(group.GetGroup(sub), prefix + "/" + sub)

    walk(FreeCAD.ParamGet("User parameter:BaseApp/Preferences"), "Preferences")
    return out


def changed_keys(before, after):
    return sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))


def drive(steps, answer=QtWidgets.QMessageBox.No, wait_ticks=3, interval=300):
    """Opens the preferences and runs `steps` on the dialog, one per tick.

    A step takes the dialog and returns True when it is done; the last one
    presses a button. Boxes raised meanwhile are recorded and answered with
    `answer`. Clicks go from timers of their own and widgets are looked up
    when those fire (see open_and_cancel).
    """
    state = {"step": 0, "boxes": [], "ticks": 0}
    timer = QtCore.QTimer()

    def act():
        state["ticks"] += 1
        widget = QtWidgets.QApplication.activeModalWidget()
        if widget is None:
            return
        if isinstance(widget, QtWidgets.QMessageBox):
            state["boxes"].append(widget.text())
            QtCore.QTimer.singleShot(0, lambda: widget.button(answer).click())
            return
        if state["ticks"] < wait_ticks:
            return
        if state["step"] < len(steps):
            try:
                if steps[state["step"]](widget):
                    state["step"] += 1
            except Exception:
                note("INFO a step failed | " + traceback.format_exc().replace("\n", " | "))
                state["step"] = len(steps) + 1
                press_cancel(widget)
        elif state["ticks"] % 10 == 0:
            press_cancel(widget)

    timer.timeout.connect(act)
    timer.start(interval)
    FreeCADGui.showPreferences()
    timer.stop()
    settle(0.5)
    return state["boxes"], state["step"] == len(steps)


def press_cancel(dialog):
    QtCore.QTimer.singleShot(
        0,
        lambda: dialog.findChild(QtWidgets.QDialogButtonBox)
        .button(QtWidgets.QDialogButtonBox.Cancel)
        .click(),
    )
    return True


def pages_of(dialog):
    tree = dialog.findChild(QtWidgets.QTreeView, "groupsTreeView")
    model = tree.model()
    pages = []
    for r in range(model.rowCount()):
        group = model.index(r, 0)
        if model.rowCount(group) == 0:
            pages.append(group)
        for c in range(model.rowCount(group)):
            pages.append(model.index(c, 0, group))
    return tree, pages


def visit_every_page(record):
    """A step per tick: clicks the next page and notes what was written since."""
    progress = {"i": 0, "last": None, "name": None}

    def step(dialog):
        tree, pages = pages_of(dialog)
        now = snapshot()
        if progress["name"] is not None:
            written = changed_keys(progress["last"], now)
            if written:
                record.append((progress["name"], written))
        if progress["i"] >= len(pages):
            record.append(("pages", len(pages)))
            record.append(("inside", now))
            return True
        index = pages[progress["i"]]
        progress["name"] = "%s / %s" % (index.parent().data() or "", index.data())
        progress["last"] = now
        tree.clicked.emit(index)
        progress["i"] += 1
        return False

    return step


def show_page_of(found):
    """A step: clicks the pages until the widget `found` names is shown."""
    progress = {"i": 0}

    def step(dialog):
        if refind(dialog, found).isVisible():
            return True
        tree, pages = pages_of(dialog)
        if progress["i"] >= len(pages):
            raise RuntimeError("no page shows " + found["key"])
        tree.clicked.emit(pages[progress["i"]])
        progress["i"] += 1
        return False

    return step


def entry_of(widget):
    path = bytes(widget.property("prefPath") or b"").decode().strip("/")
    entry = bytes(widget.property("prefEntry") or b"").decode()
    return "Preferences/%s/%s" % (path, entry)


def first(dialog, class_name, usable=lambda w: True):
    for w in dialog.findChildren(QtWidgets.QWidget):
        if (
            w.metaObject().className() == class_name
            and w.property("prefEntry")
            and w.isEnabled()
            and usable(w)
        ):
            return w
    return None


def refind(dialog, found):
    """The widget `found` names, looked up afresh: a wrapper kept from an
    earlier tick can be a dead object to PySide."""
    for w in dialog.findChildren(QtWidgets.QWidget):
        if w.metaObject().className() == found["class"] and entry_of(w) == found["key"]:
            return w
    raise RuntimeError("lost " + found["key"])


def toggle(w):
    w.setChecked(not w.isChecked())


def next_item(w):
    w.setCurrentIndex((w.currentIndex() + 1) % w.count())


def step_number(w):
    up = w.value() + w.singleStep()
    w.setValue(up if up <= w.maximum() else w.value() - w.singleStep())


def other_colour(w):
    # through the meta object: PySide knows the button as a QPushButton
    colour = w.property("color")
    w.setProperty(
        "color", QtGui.QColor(255 - colour.red(), 255 - colour.green(), 255 - colour.blue())
    )
    QtCore.QMetaObject.invokeMethod(w, "changed")


def other_path(w):
    path = os.path.join(OUT, "chosen-path")
    w.setFileName(path)
    w.fileNameSelected.emit(path)


# class, how to change it, what makes one usable for the claim
CHANGES = (
    ("Gui::PrefCheckBox", toggle, lambda w: True),
    ("Gui::PrefComboBox", next_item, lambda w: w.count() > 1),
    # a line pattern of the Sketcher's, an entry whose items have no text (1503)
    ("Gui::PrefComboBox", next_item, lambda w: entry_of(w).endswith("/GridLinePattern")),
    ("Gui::PrefSpinBox", step_number, lambda w: w.maximum() > w.minimum()),
    ("Gui::PrefColorButton", other_colour, lambda w: True),
    ("Gui::PrefFileChooser", other_path, lambda w: True),
)


def change_and_cancel(class_name, change, usable, back=False):
    """Changes the first usable widget of the class, Cancel, Yes to revert."""
    found = {}

    def find(dialog):
        w = first(dialog, class_name, usable)
        if w is None:
            raise RuntimeError("no usable " + class_name)
        found["class"] = class_name
        found["key"] = entry_of(w)
        found["before"] = snapshot().get(found["key"])
        return True

    def act(dialog):
        change(refind(dialog, found))
        return True

    def wait(dialog):
        # the auto-save stores a change 100 ms after it
        return True

    def undo(dialog):
        if back:
            change(refind(dialog, found))
        return True

    steps = [find, show_page_of(found), act, wait, wait]
    if back:
        steps += [undo, wait, wait]
    steps.append(press_cancel)
    boxes, done = drive(steps, answer=QtWidgets.QMessageBox.Yes)
    found["after"] = snapshot().get(found.get("key"))
    return found, boxes, done


def load_every_workbench():
    """Every workbench activated once, as a user who has used them has: a
    module's pages are in the dialog only once it is loaded. A welcome box
    one of them shows is closed."""
    start = FreeCADGui.activeWorkbench().name()
    guard = QtCore.QTimer()

    def shut():
        modal = QtWidgets.QApplication.activeModalWidget()
        if modal is not None:
            note("INFO closed at a workbench's first start: %s" % modal.windowTitle())
            modal.reject() if hasattr(modal, "reject") else modal.close()

    guard.timeout.connect(shut)
    guard.start(1000)
    for name in sorted(FreeCADGui.listWorkbenches()):
        try:
            FreeCADGui.activateWorkbench(name)
        except Exception as e:
            note("INFO workbench %s not loaded: %s" % (name, e))
        settle(0.2)
    FreeCADGui.activateWorkbench(start)
    guard.stop()
    settle(2.0)


def every_page_and_changes():
    load_every_workbench()
    record = []
    before = snapshot()
    boxes, done = drive([visit_every_page(record), press_cancel])
    pages = dict(r for r in record if r[0] == "pages").get("pages", 0)
    check("every page was visited", done and pages >= 70, pages)
    for name, written in record:
        if name not in ("pages", "inside"):
            note("INFO page %s wrote %s" % (name, written))
    inside = dict(r for r in record if r[0] == "inside").get("inside", {})
    written = changed_keys(before, inside)
    check(
        "every page visited, nothing touched: nothing is written while the dialog is open",
        done and not written,
        written[:12],
    )
    note("INFO written when the dialog closed: %s" % changed_keys(inside, snapshot())[:12])
    check("every page visited, nothing touched: Cancel asks nothing", not boxes, boxes)

    # A change the user makes as soon as the dialog shows is still stored:
    # the pages store nothing they show while they load, and that holds
    # until the dialog's first turn of the event loop, not past it.
    found = {}

    def click_first(dialog):
        for w in dialog.findChildren(QtWidgets.QWidget):
            if (
                w.metaObject().className() == "Gui::PrefCheckBox"
                and w.property("prefEntry")
                and w.isVisible()
                and w.isEnabled()
            ):
                found["class"] = "Gui::PrefCheckBox"
                found["key"] = entry_of(w)
                found["before"] = snapshot().get(found["key"])
                toggle(w)
                return True
        raise RuntimeError("no check box on the page shown first")

    def stored_now(dialog):
        # (a turn of the event loop or two later, which takes its time on a
        # slow computer: asked until it is there, 2 s at most)
        found.setdefault("asked", time.monotonic())
        found["stored"] = snapshot().get(found["key"])
        waited = time.monotonic() - found["asked"]
        return found["stored"] not in (None, found["before"]) or waited > 2

    boxes, done = drive(
        [click_first, lambda d: True, lambda d: True, stored_now, press_cancel],
        answer=QtWidgets.QMessageBox.Yes,
        wait_ticks=0,
        interval=50,
    )
    check(
        "a check box clicked as the dialog shows is stored",
        done and found.get("stored") not in (None, found.get("before")),
        (found.get("key"), found.get("before"), found.get("stored")),
    )
    check("and Cancel asks about it", len(boxes) == 1, boxes)
    check(
        "and Yes puts it back",
        snapshot().get(found.get("key")) == found.get("before"),
        (found.get("key"), found.get("before"), snapshot().get(found.get("key"))),
    )

    for class_name, change, usable in CHANGES:
        found, boxes, done = change_and_cancel(class_name, change, usable)
        key = found.get("key")
        check(
            "%s changed: Cancel asks once" % class_name,
            done and len(boxes) == 1,
            (key, found.get("before"), boxes),
        )
        check(
            "%s changed: Yes puts it back" % class_name,
            found.get("after") == found.get("before"),
            (key, found.get("before"), found.get("after")),
        )

    found, boxes, done = change_and_cancel("Gui::PrefCheckBox", toggle, lambda w: True, back=True)
    # the entry may stay stored, at the value it had: what reads it reads
    # what it read before
    check(
        "a check box changed and changed back: Cancel asks nothing",
        done and not boxes,
        (found.get("key"), found.get("before"), found.get("after"), boxes),
    )


def run():
    try:
        # A module's pages are in the dialog only once the module is loaded.
        # Fem's are here because one of them stored a setting when it was
        # shown: its VTK page saved the export level where it meant to load it.
        try:
            __import__("FemGui")
        except ImportError as e:
            note("INFO not loaded: FemGui (%s)" % e)
        watch = Watch()
        root = FreeCAD.ParamGet("User parameter:BaseApp")
        root.AttachManager(watch)
        KEEP.extend([root, watch])
        # The start writes for a while: the window's geometry, the dock
        # windows, the workbench. None of that is the dialog's.
        settle(4.0)
        note("INFO written while the start settled: %d" % len(watch.seen))
        del watch.seen[:]

        written, boxes = open_and_cancel(watch)
        settings = [w for w in written if w.startswith("BaseApp/Preferences/")]
        check("the preferences open and untouched write no setting", not settings, settings[:8])
        if len(written) != len(settings):
            note(
                "INFO written outside Preferences meanwhile: %s"
                % [w for w in written if w not in settings][:8]
            )
        check("Cancel asks nothing", not boxes, boxes)

        del watch.seen[:]
        written, boxes = open_and_cancel(watch)
        settings = [w for w in written if w.startswith("BaseApp/Preferences/")]
        check("nor does a second time", not settings and not boxes, (settings[:8], boxes))

        every_page_and_changes()
    except Exception:
        note("FAIL the test ran | " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
