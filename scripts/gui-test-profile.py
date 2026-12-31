"""What every GUI test starts from, said before the test's own script runs.

scripts/gui-test.sh hands this to FreeCAD ahead of the test. A test runs on
a profile of its own, so it sees the defaults -- and a default is not a
thing a hundred tests should lean on without knowing: when one changes,
they all move.

  - View/AntiAliasing = 0. The default is MSAA 4x since 2026-10-09
    (docs/HandsOnQueue.md entry 51). The tests that read pixels were written
    against pictures without multisampling, and a multisampled view has no
    depth to read back: getRenderStats() answers geometryPixels -1 for it.
    A test about multisampling sets the value itself, which is after this.

  - Dialog/DontUseNativeColorDialog = true. A colour dialog the platform
    draws (macOS's NSColorPanel) is no QColorDialog a test can find and
    answer: its modal loop never returns (fillet-groups-and-preview-menu
    hung on the Mac mini, finding no dialog). Every colour dialog of the
    program takes this preference, so a test drives the same Qt dialog on
    every platform. It is also the setting's default; said here so a
    changed default does not move the tests.

  - Mod/BIM/FirstTime = false. BIM's welcome is a modal box, and it comes
    with the workbench's first use in a new profile: a test that activates
    BIM stood in it until its time was up (draft-one-undo-step on the Mac
    mini, 300 s and no claim made).

  - View/UseNavigationAnimations = false. A camera move -- viewIsometric(),
    fitAll(), ViewFit -- is animated by default, and a test that pumped a
    fixed number of turns after it sometimes read the view mid-way on a
    loaded box: pd-primitive-labels-at-handle framed off its place in 2 runs
    of 10 on Windows (dwin, 2026-11-29). 169 scripts moved the camera with
    the animation on, 125 of them reading pixels or positions after. The
    cost, said plainly: the GUI suite no longer exercises an animated camera
    move anywhere but where a script turns it on itself (clock-step). A
    run on a copy of the reporter's own profile -- gui-test.cmd's GT_CLONE;
    gui-test.sh has no clone mode -- does not run this profile at all
    (GT_NO_PROFILE), so there the animation is as the user has it; the pin
    also stands down under GT_CLONE, in case the profile is ever run there
    by another route. A run says which in run.log ("gui-test-profile:
    camera animation off").

  - FC_PARAM_WORKER_STRICT=TechDraw,ThreadPool,FluidRun. A parameter read or
    written on a TechDraw projection's worker, a Base::ThreadPool task or a
    Fluid run's thread (their ParameterWorkerScopes) throws instead of being
    only logged: such a read crashed in Xerces
    (GuiTechDrawDimensionEditEndsGroupEdit, 2026-11-30), and the suite keeps
    the property once it holds. ThreadPool joined once its audit was empty
    (ctest, Python and 212 GUI scripts, 2026-11-30); FluidRun with the scope
    itself, the day the Fluid backends stopped reading preferences from the
    run (TestFluidWorkbench strict: 26 of 100 failed before, none after);
    other launchers are added so.

  - FONTCONFIG_FILE is taken out of the environment. scripts/gui-test.sh
    states FreeCAD's font with it, and Qt has read it by now; a browser a test
    starts is not FreeCAD and keeps the box's own fonts.

  - Room for the 3D view. A view is never smaller than MDIView's minimum
    size hint, 400x300; in a central area smaller than that, the rest of it
    lies under the docks, where a click through the window lands on a dock
    instead (the Mac mini: a 1280x720 screen, the window opening at 640x519
    with a central area of 226x210). Only then: the window is maximized,
    and if the area is still short, the bottom docks are made as low as
    they go, and hidden as a last resort. A run whose area holds the view
    -- Windows' 860x594 view, Linux's 1280x1024 Xvfb -- is left exactly as
    it is; each run says what was found and done as a console message
    ("gui-test-profile: ..."), in the test's run.log and as a Msg line in
    FreeCAD.log -- not on stderr, which FreeCAD.log records as an error.

  - The real pointer, parked. A test that moves it -- QCursor.setPos does
    move the pointer on the Mac mini, as Xvfb's and Windows' -- left it
    where the next test started, on the same screen: the Mac's runs started
    over the left overlay at (186, 397), where
    GuiOverlayReleaseGoesWithItsPress left it, and GuiOverlaySeeThrough
    (17 colour reads) failed 2 of 2 after it, and passed with the pointer
    parked. (GuiOverlayFoldedDockContentHidden failed there too; parking
    did not mend it, the test now places the pointer itself.) Before every
    test it is put on the menu bar, past its menus: the program's own menu
    bar where it has one (Linux, Windows), and on macOS, where the menu bar
    is the system's, that strip above the window -- (853, 12) on the Mac
    mini. No overlay or dock lies over a menu bar, a pointer resting on its
    empty stretch opens nothing and shows no tooltip, and it is away from
    the screen's edges and corners, which a desktop may act on. The status
    bar was tried first and is no such place: on the Mac it lies under the
    bottom overlay (SeeThrough failed 8 reads from there). A test that needs
    the pointer somewhere puts it there itself. Each run says where it was
    and whether it moved ("gui-test-profile: pointer parked at ...").
    NOT ON macOS: the runs there are on the screen of whoever sits at the
    computer, and the pointer is theirs. GT_PARK_POINTER=1 parks it there
    too, for a computer nobody is at (docs/Testing.md, "The GUI tests").

  - QTest.mouseMove() on a widget sets the real pointer where no button is
    held, and lets the system tell the widget. On macOS, for the same reason,
    such a move goes to the window the widget is in, at the same place: the
    widget gets it, and the pointer stays where it is. With a button held
    QTest sends the move to the widget itself, there as here. A test that
    asks where the pointer is still hears of the real one, which did not
    move, and one that wants it moved calls QCursor.setPos(). Not with
    GT_PARK_POINTER=1.

Only what is not stored yet is set. scripts/gui-test.sh starts every run
from a fresh profile, so that is what a test sees unless a --user-cfg is
handed over by some other means.
"""
import os
import sys

import FreeCAD

os.environ.pop("FONTCONFIG_FILE", None)
os.environ.setdefault("FC_PARAM_WORKER_STRICT", "TechDraw,ThreadPool,FluidRun")

_view = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
if "AntiAliasing" not in _view.GetInts():
    _view.SetInt("AntiAliasing", 0)

_dialog = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Dialog")
if "DontUseNativeColorDialog" not in _dialog.GetBools():
    _dialog.SetBool("DontUseNativeColorDialog", True)

_bim = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/BIM")
if "FirstTime" not in _bim.GetBools():
    _bim.SetBool("FirstTime", False)

if os.environ.get("GT_CLONE"):
    # a run on a copy of the reporter's own profile: the camera as they have
    # it (gui-test.cmd skips this profile there anyway, GT_NO_PROFILE)
    FreeCAD.Console.PrintMessage("gui-test-profile: camera animation as the cloned profile has it\n")
elif "UseNavigationAnimations" not in _view.GetBools():
    _view.SetBool("UseNavigationAnimations", False)
    FreeCAD.Console.PrintMessage("gui-test-profile: camera animation off\n")
else:
    FreeCAD.Console.PrintMessage(
        "gui-test-profile: camera animation as the test's profile has it (%s)\n"
        % _view.GetBool("UseNavigationAnimations"))


# the view's minimum, MDIView::minimumSizeHint()
VIEW_LEAST = (400, 300)


def _room_for_the_view():
    try:
        import FreeCADGui
        from PySide import QtCore, QtWidgets
    except ImportError:
        return
    mw = FreeCADGui.getMainWindow()
    if mw is None or mw.centralWidget() is None:
        return
    central = mw.centralWidget()

    def short():
        return central.width() < VIEW_LEAST[0] or central.height() < VIEW_LEAST[1]

    def settle(ms=400):
        loop = QtCore.QEventLoop()
        QtCore.QTimer.singleShot(ms, loop.quit)
        loop.exec()

    said = "central area %dx%d" % (central.width(), central.height())
    if not short():
        FreeCAD.Console.PrintMessage("gui-test-profile: %s holds the view: nothing done\n" % said)
        return
    done = []
    if not mw.isMaximized():
        mw.showMaximized()
        settle()
        done.append("maximized: %dx%d" % (central.width(), central.height()))
    bottom = [d for d in mw.findChildren(QtWidgets.QDockWidget)
              if d.isVisible() and not d.isFloating()
              and mw.dockWidgetArea(d) == QtCore.Qt.BottomDockWidgetArea]
    if short() and bottom:
        mw.resizeDocks(bottom, [1] * len(bottom), QtCore.Qt.Vertical)
        settle(200)
        done.append("bottom docks lowered: %dx%d" % (central.width(), central.height()))
    if short() and bottom:
        for dock in bottom:
            dock.hide()
        settle(200)
        done.append("bottom docks hidden (%s): %dx%d"
                    % (", ".join(d.objectName() for d in bottom),
                       central.width(), central.height()))
    FreeCAD.Console.PrintMessage(
        "gui-test-profile: %s, short of %dx%d; %s\n"
        % (said, VIEW_LEAST[0], VIEW_LEAST[1], "; ".join(done) or "nothing to do"))


_room_for_the_view()


def _park_the_pointer():
    """The real pointer where no test left it: on the menu bar, past its
    menus -- the program's own menu bar, or on macOS the system's, above the
    window. No overlay or dock lies over a menu bar (they live in the window's
    central area and dock areas, and on the Mac the status bar was found
    under the bottom overlay), and a pointer resting there opens nothing and
    shows no tooltip. A test that needs the pointer somewhere puts it there
    itself. Not on macOS, where it is the pointer of whoever is at the
    computer, unless GT_PARK_POINTER=1 says that nobody is."""
    if sys.platform == "darwin" and os.environ.get("GT_PARK_POINTER") != "1":
        FreeCAD.Console.PrintMessage("gui-test-profile: pointer left where it is (macOS)\n")
        return
    try:
        import FreeCADGui
        from PySide import QtCore, QtGui
    except ImportError:
        return
    mw = FreeCADGui.getMainWindow()
    if mw is None:
        return
    bar = mw.menuBar()
    spot, where = None, None
    if bar is not None and bar.isVisible() and not bar.isNativeMenuBar() and bar.width() > 40:
        last = max((bar.actionGeometry(a).right() for a in bar.actions() if a.isVisible()),
                   default=0)
        x = (last + bar.width()) // 2 if last < bar.width() - 20 else bar.width() - 10
        spot, where = bar.mapToGlobal(QtCore.QPoint(x, bar.height() // 2)), "the menu bar"
    else:
        screen = mw.screen() or QtGui.QGuiApplication.primaryScreen()
        whole, room = screen.geometry(), screen.availableGeometry()
        if room.top() - whole.top() >= 8:
            # the system's menu bar, as tall as the strip the windows leave
            spot = QtCore.QPoint(whole.left() + whole.width() * 2 // 3,
                                 (whole.top() + room.top()) // 2)
            where = "the system's menu bar"
    if spot is None:
        FreeCAD.Console.PrintMessage("gui-test-profile: pointer not parked: no menu bar found\n")
        return
    was = QtGui.QCursor.pos()
    QtGui.QCursor.setPos(spot)
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(100, loop.quit)
    loop.exec()
    now = QtGui.QCursor.pos()
    moved = abs(now.x() - spot.x()) <= 2 and abs(now.y() - spot.y()) <= 2
    FreeCAD.Console.PrintMessage(
        "gui-test-profile: pointer %s (%d, %d), %s; it was at (%d, %d), now (%d, %d)\n"
        % ("parked at" if moved else "could not be parked at", spot.x(), spot.y(), where,
           was.x(), was.y(), now.x(), now.y()))


_park_the_pointer()


def _moves_go_to_the_window():
    if sys.platform != "darwin" or os.environ.get("GT_PARK_POINTER") == "1":
        return
    from PySide6 import QtTest, QtWidgets

    test = QtTest.QTest
    own = {name: getattr(test, name) for name in (
        "mouseMove", "mousePress", "mouseRelease", "mouseClick", "mouseDClick")}
    # The buttons QTest holds down, as it counts them itself: with one held a
    # move goes to the widget as it is and sets no pointer
    held = set()

    def counted(name, holds):
        def call(target, button, *args, **kwargs):
            if holds(target):
                held.add(button)
            else:
                held.discard(button)
            return own[name](target, button, *args, **kwargs)
        return call

    def mouse_move(target, pos=None, delay=-1):
        if isinstance(target, QtWidgets.QWidget) and not held:
            top = target.window()
            if pos is None or pos.isNull():
                pos = target.rect().center()  # as QTest has it
            pos = top.mapFromGlobal(target.mapToGlobal(pos))
            top.winId()  # it has a handle from here on
            target = top.windowHandle()
        if pos is None:
            return own["mouseMove"](target)
        return own["mouseMove"](target, pos, delay)

    test.mousePress = staticmethod(counted("mousePress", lambda target: True))
    test.mouseRelease = staticmethod(counted("mouseRelease", lambda target: False))
    test.mouseClick = staticmethod(counted("mouseClick", lambda target: False))
    # on a widget it is the second press alone
    test.mouseDClick = staticmethod(
        counted("mouseDClick", lambda target: isinstance(target, QtWidgets.QWidget)))
    test.mouseMove = staticmethod(mouse_move)
    FreeCAD.Console.PrintMessage(
        "gui-test-profile: QTest.mouseMove() leaves the real pointer where it is\n")


_moves_go_to_the_window()
