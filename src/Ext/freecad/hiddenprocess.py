# SPDX-License-Identifier: LGPL-2.1-or-later
"""Start another program without giving it a console window of its own.

On Windows the GUI program is a GUI-subsystem executable: it has no console,
so a console program it starts through subprocess gets a NEW console, and the
user sees a window flash -- or stay, when the program waits or fails. Where
the system hands new consoles to Windows Terminal, that window can even open
on the user's desktop while FreeCAD runs on another one.

run(), Popen(), call() and check_output() are subprocess's own, with one
difference on Windows: when this process has no console of its own, they add
CREATE_NO_WINDOW to the creation flags, so the program runs with no console
window at all. Its piped output still arrives. A program that is not a
console program is not affected.

The flag is NOT added:
  - where this process has a console (FreeCADCmd in a terminal): the program
    shares that console, as before, and its output still reaches it;
  - where the caller asks for a console of its own (CREATE_NEW_CONSOLE) or
    for none at all (DETACHED_PROCESS): the caller's flags are kept as given;
  - anywhere but Windows: there everything passes straight to subprocess.

This is the rule Qt's QProcess follows on Windows, so a program started
either way behaves the same.
"""

import subprocess
import sys

__all__ = ["run", "Popen", "call", "check_output", "hidden"]

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
_CONSOLE_FLAGS = getattr(subprocess, "CREATE_NEW_CONSOLE", 0x00000010) | getattr(
    subprocess, "DETACHED_PROCESS", 0x00000008
)

# Read at each call, so a test can stand in for another system.
_windows = sys.platform == "win32"


def _hasConsole():
    """True where this process has a console window of its own."""
    try:
        import ctypes

        return bool(ctypes.windll.kernel32.GetConsoleWindow())
    except Exception:
        return False


def hidden(kwargs):
    """The keyword arguments of a subprocess call, with CREATE_NO_WINDOW added
    to its creationflags where the rule above says so. A new dict is returned;
    the one given is not changed."""
    if not _windows:
        return kwargs
    flags = kwargs.get("creationflags", 0) or 0
    if flags & _CONSOLE_FLAGS or _hasConsole():
        return kwargs
    kwargs = dict(kwargs)
    kwargs["creationflags"] = flags | CREATE_NO_WINDOW
    return kwargs


def Popen(args, **kwargs):
    """subprocess.Popen(args, **kwargs), with no console window of its own."""
    return subprocess.Popen(args, **hidden(kwargs))


def run(args, **kwargs):
    """subprocess.run(args, **kwargs), with no console window of its own."""
    return subprocess.run(args, **hidden(kwargs))


def call(args, **kwargs):
    """subprocess.call(args, **kwargs), with no console window of its own."""
    return subprocess.call(args, **hidden(kwargs))


def check_output(args, **kwargs):
    """subprocess.check_output(args, **kwargs), with no console window of its own."""
    return subprocess.check_output(args, **hidden(kwargs))
