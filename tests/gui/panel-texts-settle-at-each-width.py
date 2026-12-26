"""A narrow PartDesign panel comes to rest at each width (register 1178).

A panel gives its texts their whole width as its room allows. The room was read
from the view inside the scroll bars, and what was given moved the bars: with
the Revolution's axis button beginning to blink, held wider than it was measured
at, the page got a bar across, that took the height the page just fitted in, so
a bar down came too and took a bar's width of the room; fewer texts were whole
then, both bars went, and all of it began again. No timer had its turn between,
and the program stood still for good.

The Revolution docked, the main window as high as leaves its page less than a
bar's thickness of free height. The dock goes from its least width to the one
it has by itself in steps of one pixel; at each the axis button is made to stop
and to begin to blink. Claims:
  - no step holds the program: a thread ends the test after 10 s of one;
  - the view inside the bars takes its width in a few turns at each step;
  - at rest there is no bar across, and the page is no wider than its room.
And the same with a label that wraps in the form: that page's height goes with
its width, over the bar's edge and back.
"""
import os
import threading

_here = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(_here, "panel-texts-whole-while-room.py"), encoding="utf-8").read()
# that test's helpers: the features, the task area, the dock's edge dragged
exec(compile(_src[: _src.index("def run():")], "panel-texts-whole-while-room.py", "exec"))

HELD = 10       # s one step may take before the thread ends the test
TURNS = 8       # changes of the view's size one step may take

step = {"name": "", "since": None}
tag = ""


def watch():
    while True:
        time.sleep(0.5)
        since = step["since"]
        if since is not None and time.time() - since > HELD:
            note("FAIL %s: the program stands still, %d changes of the view's size in %d s"
                 % (step["name"], turns.count, HELD))
            note("DONE")
            os._exit(1)


class Turns(QtCore.QObject):
    """Counts the changes of the view's size"""

    count = 0

    def eventFilter(self, watched, event):
        if event.type() == QtCore.QEvent.Resize:
            self.count += 1
        return False


turns = Turns()


def do(name, what, wait, rest=None):
    """One step with the thread's eye on it, waited for until it is at rest"""
    step["name"], step["since"] = name, time.time()
    what()
    settle(wait)
    if rest is not None and not rest():
        until(rest, 3)
    step["since"] = None


def wrapping_label(button):
    """A label that wraps, put at the end of the form the button is in"""
    form = button.parentWidget()
    while form is not None and not isinstance(form.layout(), QtWidgets.QVBoxLayout):
        form = form.parentWidget()
    if form is None:
        return None
    label = QtWidgets.QLabel("The axis the sketch turns about: a line of the sketch, an edge "
                             "of the body, or one of the axes of its origin", form)
    label.setWordWrap(True)
    form.layout().addWidget(label)
    settle(1)
    return label


def held_wide(button):
    return button.minimumWidth() >= button.sizeHint().width()


def begin(button):
    """The axis button pressed, until it is held as wide as a button likes to be
    for the wider of its two texts: that is at the blinker's next turn, up to half
    a second later. The panel gives it a little more before, for its text alone"""
    button.click()
    end = time.time() + 1.5
    while not held_wide(button) and time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def set_height(area, high, slack):
    """The main window as high as gives the page `high` px and less than `slack` more"""
    w = mw()
    if w.isMaximized() or w.isFullScreen():
        size = w.size()
        w.showNormal()
        settle(0.5)
        w.resize(size.width() - 40, size.height() - 60)
        settle(0.8)
    for _ in range(4):
        free = area.maximumViewportSize().height() - high
        if 0 <= free < slack:
            break
        w.resize(w.width(), w.height() - free + slack // 4)
        settle(0.8)
    return check(tag + "precondition: the page's height is at the bar's edge", 0 <= free < slack,
                 (high, free, slack, w.height()))


def widths(f, wraps):
    global tag
    tag = "a label that wraps: " if wraps else ""
    show_tasks()
    # not waiting for a pick yet: the thread is on from the edit's begin
    do("the edit begins", lambda: FreeCADGui.getDocument(DOC).setEdit(f, 0), 2.5)
    d = combo_dock()
    by_itself = d.width()
    area = task_area()
    button = next((b for b in area.widget().findChildren(QtWidgets.QPushButton)
                   if b.objectName() == "buttonAxis" and b.isVisible()), None)
    if not check(tag + "precondition: the axis button is shown", button is not None):
        return
    if wraps and not check(tag + "precondition: the form has one",
                           wrapping_label(button) is not None
                           and area.widget().layout().hasHeightForWidth()):
        return
    least = task_view().minimumSizeHint().width() + d.width() - task_view().width()
    # an edge once dragged: the width is the user's from here
    do("the dock dragged to its least width", lambda: drag_edge(d, least - d.width() - 60), 0.5)
    check(tag + "precondition: the dock is at its least width", abs(d.width() - least) <= 2,
          (d.width(), least))
    page = area.widget()
    if wraps:
        # higher than its room when narrow, and not when wide
        narrow, wide = (page.layout().totalHeightForWidth(area.viewport().width() + more)
                        for more in (0, 60))
        if not check(tag + "precondition: narrow it is higher than wide", narrow > wide + 4,
                     (narrow, wide)):
            return
        ready = set_height(area, (narrow + wide) // 2, 4)
    else:
        ready = set_height(area, page.minimumSizeHint().height(),
                           area.horizontalScrollBar().sizeHint().height())
    if not ready:
        return
    note("INFO %sdock by itself %d, least %d; page %dx%d, view at most %dx%d" % (
        tag, by_itself, least, page.minimumSizeHint().width(), page.minimumSizeHint().height(),
        area.maximumViewportSize().width(), area.maximumViewportSize().height()))
    if button.isDown() or button.property("widgetBlinks"):
        do("the axis button pressed", button.click, 0.5)
    area.viewport().installEventFilter(turns)
    restless, across, wide, missed, held, loose = [], [], [], [], 0, 0

    def fits():
        # a bar across may show for a moment as the button is held wider, 27 ms at most
        # where it was measured, and longer where few frames are composed
        return (not area.horizontalScrollBar().isVisible()
                and area.widget().width() <= area.viewport().width())

    last = max(by_itself, least + 60)
    for width in range(least, last + 1):
        name = tag + "dock %d" % width
        do(name + " set", lambda: mw().resizeDocks([d], [width], Qt.Horizontal), 0.15)
        if abs(d.width() - width) > 1:
            missed.append((width, d.width()))
        for what in ("begins to blink", "stops"):
            turns.count = 0
            if what == "begins to blink":
                do("%s, the axis button %s" % (name, what), lambda: begin(button), 0.3, fits)
                held += held_wide(button)
            else:
                do("%s, the axis button %s" % (name, what), button.click, 0.25, fits)
                loose += not held_wide(button)
            view = area.viewport().width()
            if turns.count > TURNS:
                restless.append((d.width(), what, turns.count))
            if area.horizontalScrollBar().isVisible():
                across.append((d.width(), what, area.widget().minimumSizeHint().width(), view))
            if area.widget().width() > view:
                wide.append((d.width(), what, area.widget().width(), view))
    area.viewport().removeEventFilter(turns)
    # no drag, so the task view may take the dock back to the dragged width
    check(tag + "precondition: the dock had the widths asked for", len(missed) <= 3,
          (len(missed), missed[:6]))
    check(tag + "precondition: the axis button was held wider at each width, and let go",
          held == loose == last + 1 - least, (held, loose, last + 1 - least))
    check(tag + "at each width the view is at rest within %d turns" % TURNS, not restless,
          (len(restless), restless[:6]))
    check(tag + "at each width there is no bar across", not across, (len(across), across[:6]))
    check(tag + "at each width the page is no wider than its room", not wide, (len(wide), wide[:6]))
    picture("Revolution-settled%s" % ("-wraps" if wraps else ""))
    end()


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        check("the Classic look is applied", FreeCADGui.applyTheme("Classic"))
        settle(2.5)
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle(2)
        threading.Thread(target=watch, daemon=True).start()
        doc, body, box, sk = make()
        f = feature(doc, body, box, sk, "Revolution")
        widths(f, False)
        widths(f, True)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        step["since"] = None
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            FreeCADGui.getDocument(name).resetEdit()
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
