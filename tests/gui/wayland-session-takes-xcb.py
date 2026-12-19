# gui-test: wayland-session
"""On a Wayland session with an X server beside it, the program takes xcb.

Natively on Wayland the program starts and draws (GuiWaylandDesktopGL), but
it has been looked at far less than through Xwayland (docs/DevEnvironment.md,
"Native Wayland"), so Gui::preAppSetup puts QT_QPA_PLATFORM=xcb when
WAYLAND_DISPLAY and DISPLAY are both set and QT_QPA_PLATFORM is not -- on any
Linux session, as it already did under WSL.

Run by gui-test.sh on a private headless GNOME Shell inside Xvfb's display
(`# gui-test: wayland-session`): WAYLAND_DISPLAY and DISPLAY both set,
XDG_SESSION_TYPE=wayland, QT_QPA_PLATFORM the caller's.

  - QT_QPA_PLATFORM unset: the platform is xcb, and the process's own
    environment says QT_QPA_PLATFORM=xcb -- the program put it there.
  - QT_QPA_PLATFORM=wayland (GuiWaylandSessionAskedWayland): the platform is
    wayland -- an explicit choice is the way back to native Wayland.

Before the change the first leg runs on wayland. Off Linux the launcher says
SKIP; a run without both displays says SKIP here, and so does one handed
another platform by its caller (QT_QPA_PLATFORM=offscreen exported to a
direct gui-test.sh run: the ctest rows clear or set it themselves).
"""
import ctypes
import os
import traceback

import FreeCAD
from PySide import QtCore, QtGui

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def process_env(name):
    """the process's environment now, not Python's copy of it from the start"""
    libc = ctypes.CDLL(None)
    libc.getenv.restype = ctypes.c_char_p
    value = libc.getenv(name.encode())
    return value.decode() if value is not None else None


def run():
    if not (os.environ.get("WAYLAND_DISPLAY") and os.environ.get("DISPLAY")):
        note("SKIP this test needs a Wayland display and an X display both"
             " (WAYLAND_DISPLAY %r, DISPLAY %r)"
             % (os.environ.get("WAYLAND_DISPLAY"), os.environ.get("DISPLAY")))
        return
    platform = QtGui.QGuiApplication.platformName()
    asked = os.environ.get("QT_QPA_PLATFORM")
    if asked not in (None, "xcb", "wayland"):
        # the caller chose another platform -- a direct gui-test.sh run with
        # one exported; the ctest rows set theirs, so this is not the choice
        # the test is about
        note("SKIP the caller set QT_QPA_PLATFORM=%r (platform %r); this test"
             " needs it unset, or wayland" % (asked, platform))
        return
    # An explicit QT_QPA_PLATFORM is left as it is; without one, the program
    # writes xcb there itself -- so "wayland" here can only be the caller's.
    if os.environ.get("QT_QPA_PLATFORM") == "wayland":
        check("with QT_QPA_PLATFORM=wayland the platform is wayland",
              platform == "wayland", "platform %r" % platform)
    else:
        check("with QT_QPA_PLATFORM unset the platform is xcb (Xwayland)",
              platform == "xcb", "platform %r" % platform)
        check("the program put QT_QPA_PLATFORM=xcb in its environment itself",
              process_env("QT_QPA_PLATFORM") == "xcb",
              "QT_QPA_PLATFORM %r" % process_env("QT_QPA_PLATFORM"))


def main():
    try:
        run()
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finally:
        if not state["done"]:
            state["done"] = True
            note("DONE")
            QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, main)
