"""No GUI test reads the screen itself (register 1269).

On Windows a GUI test runs on a hidden desktop, and a read of the screen there --
QScreen.grabWindow() with 0 for the window, or with none -- is a picture of the
desktop on display: the user's own, with whatever is on it. A test takes the
picture of its own window: by tests/gui/window_picture.py, which never reads the
screen on Windows, or by grabWindow() with the window's id.

  gui_tests_read_no_screen_test.py [folder]

Reads the scripts under tests/gui (or the folder given), runs none of them. Claims:
  - no script but window_picture.py calls grabWindow() with 0 or with nothing;
  - the reader finds such a call where there is one, however it is laid out.
"""
import ast
import os
import sys

# The one that may: elsewhere than on Windows, where the screen is the test's own
ALLOWED = {"window_picture.py"}


def screen_reads(text):
    """The lines of the calls that read the screen itself"""
    lines = []
    for node in ast.walk(ast.parse(text)):
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "attr", getattr(node.func, "id", ""))
        if name != "grabWindow":
            continue
        window = node.args[0] if node.args else next(
            (k.value for k in node.keywords if k.arg in ("window", None)), None)
        if window is None or (isinstance(window, ast.Constant) and not window.value):
            lines.append(node.lineno)
    return lines


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    folder = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "..", "gui")
    failed = []

    found = screen_reads("a.grabWindow(0)\nb.screen().grabWindow(\n    0, 1, 2)\n"
                         "c.grabWindow()\nd.grabWindow(int(w.winId()))\n# e.grabWindow(0)\n")
    if found != [1, 2, 4]:
        failed.append("the reader finds a call that reads the screen, and no other: %s" % found)

    read = 0
    for path, _, names in os.walk(folder):
        for name in sorted(n for n in names if n.endswith(".py") and n not in ALLOWED):
            script = os.path.join(path, name)
            with open(script, encoding="utf-8-sig") as f:
                text = f.read()
            read += 1
            if "grabWindow" in text:
                failed += ["%s:%d reads the screen, the user's own on Windows: take the "
                           "window's picture by window_picture.py"
                           % (os.path.relpath(script, folder), line)
                           for line in screen_reads(text)]
    if read < 100:
        failed.append("only %d scripts under %s" % (read, folder))
    for line in failed:
        print("FAIL " + line)
    print("%d scripts read, %d faults" % (read, len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
