"""No GUI test reads the user's screen (registers 1269 and 1666).

QScreen.grabWindow() with 0 for the window, or with none, is a picture of the
desktop on display. On Windows a GUI test runs on a hidden desktop, and that is
the user's own screen, with whatever is on it. On macOS the test runs on the
user's desktop, and a call with a window's id reads the screen as well: Qt cuts
the window's place out of it (qcocoascreen.mm), with whatever lies in front. A
test takes the picture of its own window by tests/gui/window_picture.py, which
reads the screen on neither.

  gui_tests_read_no_screen_test.py [folder]

Reads the scripts under tests/gui and the Python ones of scripts/ (or the folder
given), runs none of them. Claims:
  - every call of grabWindow() stands in a function that has asked before for
    macOS, and for Windows too where the call names no window: by the platform's
    name, or by window_picture.reads_screen();
  - that function says no on both, and yes on Linux;
  - the reader finds a call that asks for neither, however it is laid out.
"""
import ast
import os
import sys
import types


def asked_before(function, line):
    """The platforms a function names before that line, both by reads_screen()"""
    asked = set()
    for node in ast.walk(function):
        if getattr(node, "lineno", line) >= line:
            continue
        if isinstance(node, ast.Constant) and node.value in ("win32", "darwin"):
            asked.add(node.value)
        if isinstance(node, ast.Call) and getattr(
                node.func, "attr", getattr(node.func, "id", "")) == "reads_screen":
            asked |= {"win32", "darwin"}
    return asked


def screen_reads(text):
    """The calls that may read the user's screen: (line, platforms not asked for)"""
    found = []

    def look(node, function):
        for child in ast.iter_child_nodes(node):
            inside = child if isinstance(child, (ast.FunctionDef, ast.Lambda)) else function
            if isinstance(child, ast.Call) and getattr(
                    child.func, "attr", getattr(child.func, "id", "")) == "grabWindow":
                window = child.args[0] if child.args else next(
                    (k.value for k in child.keywords if k.arg in ("window", None)), None)
                whole = window is None or (isinstance(window, ast.Constant) and not window.value)
                want = {"win32", "darwin"} if whole else {"darwin"}
                missing = want - (asked_before(function, child.lineno) if function else set())
                if missing:
                    found.append((child.lineno, sorted(missing)))
            look(child, inside)

    look(ast.parse(text), None)
    return sorted(found)


def reads_screen_on(text, platform):
    """What window_picture.reads_screen() answers on a platform, the function alone run"""
    function = next(n for n in ast.parse(text).body
                    if isinstance(n, ast.FunctionDef) and n.name == "reads_screen")
    names = {"sys": types.SimpleNamespace(platform=platform)}
    exec(compile(ast.Module([function], []), "reads_screen", "exec"), names)
    return names["reads_screen"]()


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    folders = [sys.argv[1]] if len(sys.argv) > 1 else [
        os.path.join(here, "..", "gui"), os.path.join(here, "..", "..", "scripts")]
    failed = []

    both, mac = ["darwin", "win32"], ["darwin"]
    found = screen_reads(
        "a.grabWindow(0)\nb.screen().grabWindow(\n    0, 1, 2)\n"
        "c.grabWindow()\nd.grabWindow(int(w.winId()))\n# e.grabWindow(0)\n"
        "def f():\n    if sys.platform == 'win32':\n        return None\n"
        "    return s.grabWindow(w.winId())\n"
        "def g():\n    if sys.platform in ('win32', 'darwin'):\n        return None\n"
        "    return s.grabWindow(0)\n"
        "def h():\n    if not reads_screen():\n        return None\n    return s.grabWindow()\n"
        "def i():\n    shot = s.grabWindow(w.winId())\n    return shot, 'darwin'\n")
    if found != [(1, both), (2, both), (4, both), (5, mac), (10, mac), (20, mac)]:
        failed.append("the reader finds the calls that ask for no platform, and no other: %s"
                      % found)

    read = 0
    for folder in folders:
        for path, _, names in os.walk(folder):
            for name in sorted(n for n in names if n.endswith(".py")):
                script = os.path.join(path, name)
                with open(script, encoding="utf-8-sig") as f:
                    text = f.read()
                read += 1
                if "grabWindow" in text:
                    failed += ["%s:%d reads the screen, the user's own on %s: take the "
                               "window's picture by window_picture.py"
                               % (os.path.relpath(script, folder), line,
                                  " and ".join({"win32": "Windows", "darwin": "macOS"}[p]
                                               for p in missing))
                               for line, missing in screen_reads(text)]
                if name == "window_picture.py":
                    for platform, want in (("win32", False), ("darwin", False), ("linux", True)):
                        if reads_screen_on(text, platform) is not want:
                            failed.append("%s: reads_screen() is %s on %s"
                                          % (name, not want, platform))
    if read < 100:
        failed.append("only %d scripts under %s" % (read, folders))
    for line in failed:
        print("FAIL " + line)
    print("%d scripts read, %d faults" % (read, len(failed)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
