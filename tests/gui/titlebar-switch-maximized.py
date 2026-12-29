"""Switching the custom title bar on a maximized window leaves it in one place.

The custom title bar can be switched at run time -- a theme or a
preference pack does it, and so does Std_ViewTitleBar. On Windows the
switch changes the window's frame, and done in place on a maximized window
it left two accounts of where the client area is: Windows had it on the
work area and Qt 8 px away and 16 px wider. Seen by hand as a title bar
whose menu does not open under the pointer and, "sometimes", no margin at
the top; the window buttons hung off the right edge, and the normal
placement the window later returned to had moved above the screen, further
with every switch.

Claims, with the window maximized and the custom title bar on:

  - as started, Qt's geometry is the available geometry (the instrument);
  - switched off and on again, it still is, and the title bar is at the
    window's top left corner;
  - on Windows, the client area the system reports is the same rectangle;
  - back in the normal state, the window is where it was before any switch;
  - after three more switches it still is, and maximizes to the same place;
  - switched three times in the normal state, the window stays where it is: on
    X11 the platform's frame went above the upper edge the window had, and it
    was one title bar higher with every round (register 1430; seen on GNOME,
    --vdesk, for a window manager that puts a frame around the window).

Where the window cannot be maximized at all (a display with no window
manager) the test says so and claims nothing.

Scored against the tree before the change: see the commit message.
"""
# gui-test: window-manager
# (scripts/gui-test.sh, Linux under Xvfb: a window maximizes only where a
# window manager does it, so the launcher starts one for this test when it
# finds one -- GT_WM, or openbox on PATH -- and without one the note above is
# all the test says. No effect on macOS and Windows.)
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


# How long a title bar switch may take (see switch() in run()), and how long
# the window's geometry has to stay put for the switch to count as over.
SWITCH_BOUND = 30.0
STEADY = 0.5


class NothingToJudge(Exception):
    """The display cannot show what the claims are about."""


def native_client(mw):
    """The client rectangle as Windows has it, in screen coordinates."""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    hwnd = int(mw.winId())
    rect = wintypes.RECT()
    origin = wintypes.POINT(0, 0)
    user32.GetClientRect(hwnd, ctypes.byref(rect))
    user32.ClientToScreen(hwnd, ctypes.byref(origin))
    return (origin.x, origin.y, rect.right, rect.bottom)


def title_bar():
    for w in QtWidgets.QApplication.allWidgets():
        if w.metaObject().className() == "TitleBarWidget" and w.isVisible():
            return w
    return None


def run():
    params = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/MainWindow")
    try:
        mw = FreeCADGui.getMainWindow()

        def geometry():
            return mw.geometry().getRect()

        def switch(on):
            """Switch the custom title bar and wait, events running, for the
            switch to be over: the title bar there or gone as asked, the
            window maximized again if it was (on Windows a maximized window
            is put in the normal state for the switch and maximized again
            after it, MainWindow::applyTitleBarParams()), and its geometry
            unchanged for STEADY s -- bounded at SWITCH_BOUND s. A fixed 1 s
            settle stood here, which a loaded machine can outrun. Waits for
            the state, not for the geometry the claims want: a window left in
            the wrong place stays there and is judged as before."""
            maximized = mw.isMaximized()
            params.SetBool("CustomTitleBar", on)
            t0 = time.monotonic()
            over = last = since = None
            while time.monotonic() - t0 < SWITCH_BOUND:
                settle(0.05)
                now = time.monotonic()
                if (title_bar() is not None) != on or (maximized and not mw.isMaximized()):
                    over = last = None
                    continue
                if over is None:
                    over = now - t0
                if geometry() != last:
                    last, since = geometry(), now
                elif now - since >= STEADY:
                    note("NOTE switched %s: over %.1f s after it was asked, the geometry"
                         " steady from %.1f s (bound %.0f s)"
                         % ("on" if on else "off", over, since - t0, SWITCH_BOUND))
                    return
            check("the title bar switch %s is over within %.0f s" % ("on" if on else "off",
                                                                     SWITCH_BOUND), False,
                  "title bar shown %s, maximized %s (was %s), geometry %s" % (
                      title_bar() is not None, mw.isMaximized(), maximized, geometry()))

        switch(True)
        mw.showNormal()
        settle(0.5)
        mw.resize(900, 600)
        mw.move(120, 90)
        settle(0.5)
        normal = geometry()
        mw.showMaximized()
        settle(1.0)
        available = mw.screen().availableGeometry().getRect()
        if not mw.isMaximized() or geometry() != available:
            note("SKIP the window does not maximize to the available geometry here: %s of %s"
                 % (geometry(), available))
            raise NothingToJudge()
        check("as started, Qt's geometry is the available geometry", True, geometry())

        switch(False)
        switch(True)
        bar = title_bar()
        corner = bar.mapToGlobal(QtCore.QPoint(0, 0)).toTuple() if bar else None
        check("switched off and on again, it still is", geometry() == available, geometry())
        check("and the title bar is at the window's top left corner",
              corner == available[:2] and bar.width() == available[2], (corner, bar and bar.width()))
        if sys.platform == "win32":
            check("the client area the system reports is the same rectangle",
                  native_client(mw) == geometry(), (native_client(mw), geometry()))

        mw.showNormal()
        settle(0.8)
        check("back in the normal state, the window is where it was before any switch",
              geometry() == normal, (geometry(), normal))

        mw.showMaximized()
        settle(0.8)
        for _ in range(3):
            switch(False)
            switch(True)
        check("after three more switches it maximizes to the same place",
              mw.isMaximized() and geometry() == available, geometry())
        mw.showNormal()
        settle(0.8)
        check("and returns to the same normal placement", geometry() == normal,
              (geometry(), normal))
        for _ in range(3):
            switch(False)
            switch(True)
        check("switched three times in the normal state, it stays where it was",
              geometry() == normal, (geometry(), normal))
    except NothingToJudge:
        pass
    except Exception:
        note("ABORT:\n" + traceback.format_exc())

    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


# Deferred: a script handed to FreeCAD runs before the event loop is up.
QtCore.QTimer.singleShot(3000, run)
