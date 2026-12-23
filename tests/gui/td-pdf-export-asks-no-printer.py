"""A drawing page exported as PDF asks no printer, and Print waits visibly (register 988).

A QPrinter asks the print system for its printers as it is made. Where the
print server gives no answer -- a server named in the settings that is away,
a laptop off its office network -- that is a wait of a minute, with the window
frozen. "All pages to PDF" made a QPrinter for a file that needs none, so every
such export froze; Print and Print preview need one, and waited with nothing
to show for it.

The row brings its own print server: a process beside it that notes who asks,
holds each one half a second and hangs up. CUPS_SERVER names it before
anything of the program has printed. Claims:
  - a page exported as PDF by exportPageAsPdf() asks no printer;
  - all pages to one PDF by printPages() ask none either, and the file has
    its two pages, the list of pages and the page;
  - on Linux, where the print dialogs are Qt's own: Print and Print preview
    ask, with the wait cursor up while they do, and without it once their
    dialog is there.
A QPrinter made by the row itself is the control: where that asks nobody
(Windows has no such server) the claims above say nothing, and the row says so,
in a line of its own for each reason: the row's server did not come up, or the
printer made here asks none.

That the wait cursor is gone once the dialog is there needs no print server,
and is looked at elsewhere too. Print preview's dialog is Qt's own everywhere.
Print's is the system's on Windows, with a loop of its own that the timer
which takes the cursor away has to fire in: the row finds that dialog's window,
looks at the cursor while it is up, and closes it. The print panel of macOS
the row cannot close, and says so.

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb).
"""

import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback

import FreeCAD
import FreeCADGui
from freecad import hiddenprocess
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ASKED = os.path.join(OUT, "asked.txt")
HOLD = 0.5

# A process of its own: the program asks from inside calls that let no Python
# of this one run. A line for its port, then two for each one who asks.
SERVER = r"""
import socket, sys, time
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.bind(("127.0.0.1", 0))
s.listen(16)
out = open(sys.argv[1], "a", buffering=1)
out.write("port %d\n" % s.getsockname()[1])
while True:
    peer, _ = s.accept()
    out.write("open %.3f\n" % time.time())
    time.sleep(float(sys.argv[2]))
    peer.close()
    out.write("shut %.3f\n" % time.time())
"""
state = {"server": None, "sampling": False}
samples = []


def cursor():
    """The shape of the cursor the program has put over everything, or None"""
    over = QtWidgets.QApplication.overrideCursor()
    return None if over is None else over.shape()


def plain_python():
    """A Python that is not the program: sys.executable is the program here"""
    if sys.platform == "win32":
        names = [os.path.join(sys.base_prefix, "python.exe")]
    else:
        names = [os.path.join(sys.base_prefix, "bin", "python3"), shutil.which("python3") or ""]
    for p in names:
        if p and os.path.isfile(p):
            return p
    return None


def start_server():
    """The print server of this row, named to the program: why there is none,
    or nothing"""
    py = plain_python()
    if not py:
        return "no Python beside the program to run it"
    script = os.path.join(OUT, "server.py")
    with open(script, "w", encoding="utf-8") as f:
        f.write(SERVER)
    # an earlier run's notes name a server that is gone
    if os.path.isfile(ASKED):
        os.remove(ASKED)
    state["server"] = hiddenprocess.Popen(
        [py, script, ASKED, str(HOLD)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL
    )
    end = time.monotonic() + 20
    while time.monotonic() < end:
        for line in lines():
            if line[0] == "port":
                os.environ["CUPS_SERVER"] = "127.0.0.1:%s" % line[1]
                return ""
        time.sleep(0.05)
    return "it named no port within 20 s"


def lines():
    if not os.path.isfile(ASKED):
        return []
    with open(ASKED, encoding="utf-8") as f:
        return [line.split() for line in f.read().splitlines() if line.strip()]


def asked():
    """When each one who asked was held: (from, to)"""
    opened = [float(v) for k, v in lines() if k == "open"]
    shut = [float(v) for k, v in lines() if k == "shut"]
    return list(zip(opened, shut + [time.time()] * (len(opened) - len(shut))))


def sample():
    """What the user sees while the program is inside its question; runs
    where the program is in a call of its own, off Python"""
    while state["sampling"]:
        samples.append((time.time(), cursor()))
        time.sleep(0.02)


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
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def make():
    doc = FreeCAD.newDocument("NoPrinter")
    box = doc.addObject("Part::Box", "Box")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg"
    )
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.X, view.Y = 120.0, 110.0
    doc.recompute()
    page.ViewObject.doubleClicked()
    settle(2.5)
    return page


def pages_of(path):
    with open(path, "rb") as f:
        data = f.read()
    return data[:5], len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", data))


def with_dialog(command):
    """The command run as its menu entry runs it, with no Python around it, so
    that the server's thread sees the cursor while the program asks; its dialog
    closed as soon as it is up. Gives the cursors seen while it asked, and the
    cursor over the dialog."""
    action = None
    for a in FreeCADGui.getMainWindow().findChildren(QtGui.QAction):
        if a.objectName() == command:
            action = a
            break
    if action is None or not action.isEnabled():
        return None, None, "no entry to run"
    before = len(asked())
    del samples[:]
    seen = {"dialog": None, "over": "no dialog"}
    state["sampling"] = True
    sampler = threading.Thread(target=sample, daemon=True)
    sampler.start()

    def close():
        box = QtWidgets.QApplication.activeModalWidget()
        if box is not None:
            if seen["dialog"] is None:
                seen["dialog"] = type(box).__name__
                seen["over"] = cursor()
            box.reject()

    timer = QtCore.QTimer()
    timer.timeout.connect(close)
    timer.start(200)
    QtCore.QMetaObject.invokeMethod(action, "trigger", QtCore.Qt.QueuedConnection)
    end = time.monotonic() + 90
    while seen["dialog"] is None and time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)
    # a box that came behind the first one is closed too
    settle(0.5)
    timer.stop()
    state["sampling"] = False
    sampler.join(5)
    # what was seen while somebody was held, the first and last moments left out
    held = asked()[before:]
    during = [c for t, c in samples if any(a + 0.1 < t < b - 0.1 for a, b in held)]
    return (len(held), during), seen["over"], seen["dialog"]


def system_dialogs():
    """The windows of the system's own dialogs in this process (Windows)"""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32")
    each_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user32.EnumWindows.argtypes = [each_type, wintypes.LPARAM]
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    found = []

    def each(window, _):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(window, ctypes.byref(owner))
        if owner.value == os.getpid() and user32.IsWindowVisible(window):
            name = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(window, name, 64)
            if name.value == "#32770":
                found.append(window)
        return True

    user32.EnumWindows(each_type(each), 0)
    return found


def close_system_dialogs():
    """Cancel, then close, then No, to each of them; how many stay"""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32")
    user32.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
    command, shut, cancel, no = 0x0111, 0x0010, 2, 7
    for message, which in ((command, cancel), (shut, 0), (command, no)):
        for window in system_dialogs():
            user32.PostMessageW(window, message, which, 0)
        end = time.monotonic() + 5
        while time.monotonic() < end and system_dialogs():
            time.sleep(0.05)
        if not system_dialogs():
            break
    return len(system_dialogs())


def watch_system_dialog(seen):
    """Runs beside the program, which is inside the system's dialog and its
    loop: waits for the dialog, looks at the cursor while it is up, closes it"""
    end = time.monotonic() + 30
    while time.monotonic() < end and not system_dialogs():
        time.sleep(0.05)
    if not system_dialogs():
        return
    seen["dialog"] = True
    # the timer that takes the cursor away has had its turn by now
    time.sleep(0.5)
    end = time.monotonic() + 1.0
    while time.monotonic() < end:
        seen["over"].append(cursor())
        time.sleep(0.02)
    seen["left"] = close_system_dialogs()
    if seen["left"]:
        # the program stays inside the dialog: nobody else can say it
        note("FAIL Print: the row could not close the system's dialog, the row ends by its timeout")


def with_system_dialog(command):
    """The command whose dialog is the system's own (Windows): whether the
    dialog came, and the cursors seen over it"""
    action = None
    for a in FreeCADGui.getMainWindow().findChildren(QtGui.QAction):
        if a.objectName() == command:
            action = a
            break
    if action is None or not action.isEnabled():
        return None
    seen = {"dialog": False, "over": [], "left": 0}
    watcher = threading.Thread(target=watch_system_dialog, args=(seen,), daemon=True)
    watcher.start()
    QtCore.QMetaObject.invokeMethod(action, "trigger", QtCore.Qt.QueuedConnection)
    while watcher.is_alive():
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)
    settle(0.5)
    return seen


def run():
    try:
        import TechDrawGui

        no_server = start_server()
        served = not no_server
        page = make()

        one = os.path.join(OUT, "one.pdf")
        t = time.monotonic()
        TechDrawGui.exportPageAsPdf(page, one)
        settle(0.3)
        one_asked = len(asked())
        note("INFO a page as PDF: %.1f s" % (time.monotonic() - t))

        every = os.path.join(OUT, "all.pdf")
        t = time.monotonic()
        TechDrawGui.printPages([page], "", every)
        took = time.monotonic() - t
        settle(0.3)
        all_asked = len(asked()) - one_asked
        head, count = pages_of(every)
        check("all pages to PDF: the file has its two pages", (head, count) == (b"%PDF-", 2), count)
        note("INFO all pages to PDF: %d bytes, %.1f s" % (os.path.getsize(every), took))

        # the control: a printer made here asks the server of this row
        from PySide6 import QtPrintSupport

        before = len(asked())
        printer = QtPrintSupport.QPrinter(QtPrintSupport.QPrinter.HighResolution)
        settle(0.3)
        control = len(asked()) - before
        del printer
        if not served:
            note(
                "SKIP the print server of this row did not come up (%s): "
                "the claims of who asks say nothing" % no_server
            )
        elif control == 0:
            note(
                "SKIP a printer made here asks no server of this row, the print system "
                "here takes none by name: the claims of who asks say nothing"
            )
        else:
            note("INFO the control: a printer made here asks the row's server, %d times" % control)
            check("a page exported as PDF asks no printer", one_asked == 0, "%d asked" % one_asked)
            check("all pages to PDF ask no printer", all_asked == 0, "%d asked" % all_asked)
        linux = sys.platform.startswith("linux")
        if not (linux and served and control):
            note(
                "SKIP the wait cursor while the printers are asked for: looked at only on "
                "Linux with the row's print server, which tells when they are asked for"
            )
        if not linux:
            # that it is gone over the dialog needs no print server
            seen, over, dialog = with_dialog("Std_PrintPreview")
            if seen is None:
                check("Print preview: its entry is there", False, dialog)
            else:
                check("Print preview: its dialog came", dialog not in (None, "no dialog"), dialog)
                check("Print preview: no wait cursor over its dialog", over is None, over)
            if sys.platform == "win32":
                seen = with_system_dialog("Std_Print")
                if seen is None:
                    check("Print: its entry is there", False)
                elif not seen["dialog"]:
                    note(
                        "SKIP Print: no dialog of the system came within 30 s "
                        "(a box without a printer?): nothing looked at"
                    )
                else:
                    cursors = seen["over"]
                    check(
                        "Print: no wait cursor over its dialog, the system's own",
                        len(cursors) > 0 and all(c is None for c in cursors),
                        "%d looks, the cursors %s" % (len(cursors), sorted(set(map(str, cursors)))),
                    )
            else:
                note(
                    "SKIP Print: no wait cursor over its dialog: the row cannot close "
                    "the print panel of this system"
                )
        if linux and served and control:
            for command, name in (("Std_Print", "Print"), ("Std_PrintPreview", "Print preview")):
                seen, over, dialog = with_dialog(command)
                if seen is None:
                    check("%s: its entry is there" % name, False, dialog)
                    continue
                held, during = seen
                check("%s: its dialog came" % name, dialog not in (None, "no dialog"), dialog)
                check("%s: it asked for the printers" % name, held > 0, held)
                check(
                    "%s: the wait cursor is up while the printers are asked for" % name,
                    len(during) > 0 and all(c == QtCore.Qt.WaitCursor for c in during),
                    "%d looks, the cursors %s" % (len(during), sorted(set(map(str, during)))),
                )
                check("%s: no wait cursor over its dialog" % name, over is None, over)
        check("no cursor is left over the window", cursor() is None, cursor())
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        state["sampling"] = False
        if state["server"] is not None:
            state["server"].kill()
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
