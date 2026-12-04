"""The program's Qt settings follow a made user home.

Found 2026-12-04 on three platforms: QSettings(ExeVendor, ExeName) and a
plain QSettings() were Qt's native settings, which no made user home moved
-- ~/.config/<vendor>/<name>.conf on Linux, a plist under
~/Library/Preferences on macOS, the registry on Windows. The cache size
check (Gui::ApplicationCache::periodicCheckOfSize) writes the date it ran
there as LastCacheCheck at a GUI start once its period is up, so test runs
on a made home wrote the account's own store.

Where FREECAD_USER_HOME or FREECAD_USER_DATA makes the home, the settings
are an ini file in it now (<configuration folder>/<vendor>/<name>.ini;
App::Application::ExtractUserPath); with -u alone, beside that user.cfg; a
start with neither keeps the native store.

This script runs from the command line, before the start's cache check:
what it does at its top level is before the check, what it does on a timer
after it. At the top it makes the check due INSIDE the made home -- the
period weekly, an old LastCacheCheck written into the made ini by its file
name, never through the program's own settings object (which before the
fix was the native store).

Claims:
  - the program's settings, made as the program makes them (by the default
    format; Qt's two-name constructor is the native store whatever the
    default is), are an ini file in the made configuration folder, and so
    is a plain QSettings();
  - after the start's cache check the made ini holds today's date;
  - the native store -- its file's modification time, the registry key's
    last write time on Windows, or that it is absent -- is as before the
    check;
  - by a start of the console program for each (only where the account's
    own folders are out of reach of such a start: XDG_CONFIG_HOME, _DATA_
    and _CACHE_HOME made by the launcher; elsewhere SKIP): -u alone puts
    the settings beside that user.cfg; FREECAD_USER_DATA alone, into that
    folder; neither, the native store;
  - the guard: nothing under src (3rdParty apart), C++ or Python, makes a
    QSettings by names and no format.

Before the fix, through gui-test.sh on Linux (whose made XDG_CONFIG_HOME is
where the "native store" then is, so nothing of the account is written):
the first claim fails, the ini keeps its old date, and the native store's
stamp changes.
"""
import datetime
import os
import subprocess
import sys
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore

OUT = os.environ.get("GT_OUT", ".")
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VENDOR = FreeCAD.ConfigGet("ExeVendor")
NAME = FreeCAD.ConfigGet("ExeName")
OLD = QtCore.QDate(2020, 1, 1)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def inside(path, folder):
    path = os.path.normcase(os.path.realpath(path))
    folder = os.path.normcase(os.path.realpath(folder))
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def own_settings():
    """The program's settings as the program makes them: by the default
    format (the two-name constructor is the native store whatever that is)."""
    return QtCore.QSettings(
        QtCore.QSettings.defaultFormat(), QtCore.QSettings.UserScope, VENDOR, NAME
    )


def native():
    """Where the native store is, and its stamp: None when it is not there.
    Asked for by format, read by its file or key -- nothing is written."""
    where = QtCore.QSettings(
        QtCore.QSettings.NativeFormat, QtCore.QSettings.UserScope, VENDOR, NAME
    ).fileName()
    if sys.platform == "win32":
        import winreg

        sub = "Software\\%s\\%s" % (VENDOR, NAME)
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub, 0, winreg.KEY_READ) as key:
                written = winreg.QueryInfoKey(key)[2]
            stamp = str(
                datetime.datetime(1601, 1, 1) + datetime.timedelta(microseconds=written // 10)
            )
        except FileNotFoundError:
            stamp = None
    else:
        try:
            stamp = str(datetime.datetime.fromtimestamp(os.stat(where).st_mtime))
        except OSError:
            stamp = None
    return where, stamp


# ---- before the start's cache check -------------------------------------
CONFIG = FreeCAD.getUserConfigDir()
MADE_INI = os.path.join(CONFIG, VENDOR, NAME + ".ini")
BEFORE = {}
try:
    BEFORE["own"] = own_settings().fileName()
    BEFORE["plain"] = QtCore.QSettings().fileName()
    BEFORE["native"] = native()
    # the check due, inside the made home
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/CacheDirectory").SetInt("Period", 2)
    os.makedirs(os.path.dirname(MADE_INI), exist_ok=True)
    seed = QtCore.QSettings(MADE_INI, QtCore.QSettings.IniFormat)
    seed.setValue("LastCacheCheck", OLD)
    seed.sync()
    del seed
    BEFORE["native"] = native()
except Exception:
    note("FAIL the test could not be set up | " + traceback.format_exc().replace("\n", " | "))


def console():
    home = FreeCAD.getHomePath()
    for name in (NAME + "Cmd", "FreeCADCmd"):
        for ext in ("", ".exe"):
            path = os.path.join(home, "bin", name + ext)
            if os.path.isfile(path):
                return path
    return None


def asked(args, env_change):
    """Start the console program and ask it where its Qt settings are."""
    code = (
        "from PySide import QtCore; import FreeCAD; "
        "s = QtCore.QSettings(QtCore.QSettings.defaultFormat(), QtCore.QSettings.UserScope, "
        "FreeCAD.ConfigGet('ExeVendor'), FreeCAD.ConfigGet('ExeName')); "
        "print('QS|%s|%s|%s' % (s.fileName(), QtCore.QSettings().fileName(), "
        "FreeCAD.ConfigGet('QtSettingsPath')))"
    )
    env = dict(os.environ)
    for key in ("FREECAD_USER_HOME", "FREECAD_USER_DATA", "FREECAD_USER_TEMP"):
        env.pop(key, None)
    env.update(env_change)
    done = subprocess.run(
        [console()] + args + ["-c", code], env=env, capture_output=True, text=True, timeout=120
    )
    for line in done.stdout.splitlines():
        if line.startswith("QS|"):
            return line.split("|")[1:]
    return ["?", "?", "exit %s: %s" % (done.returncode, (done.stderr or done.stdout)[-200:])]


def other_starts():
    made = [os.environ.get(k, "") for k in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME")]
    if sys.platform in ("win32", "darwin") or not all(m and inside(m, OUT) for m in made):
        note(
            "SKIP the starts with -u alone, with FREECAD_USER_DATA alone and with neither | "
            "such a start reads and writes the account's own folders unless the launcher has "
            "made XDG_CONFIG_HOME, XDG_DATA_HOME and XDG_CACHE_HOME (they are %s here)" % (made,)
        )
        return
    if not console():
        note("SKIP the starts of the console program | it is not found in the build")
        return
    base = os.path.join(OUT, "starts")
    cfgdir = os.path.join(base, "alone")
    datadir = os.path.join(base, "data")
    os.makedirs(cfgdir, exist_ok=True)
    os.makedirs(datadir, exist_ok=True)
    own, plain, told = asked(["-u", os.path.join(cfgdir, "user.cfg")], {})
    check(
        "a start with -u alone: the program's Qt settings are an ini file beside that user.cfg",
        inside(own, cfgdir) and own.endswith(".ini") and inside(plain, cfgdir),
        "QSettings(vendor, name) %s; QSettings() %s; QtSettingsPath %s" % (own, plain, told),
    )
    own, plain, told = asked([], {"FREECAD_USER_DATA": datadir})
    check(
        "a start with FREECAD_USER_DATA alone: they are an ini file in that folder",
        inside(own, datadir) and own.endswith(".ini") and inside(plain, datadir),
        "QSettings(vendor, name) %s; QSettings() %s; QtSettingsPath %s" % (own, plain, told),
    )
    own, plain, told = asked([], {})
    check(
        "a start with neither: the native store, as before",
        own == BEFORE["native"][0] and told == "",
        "QSettings(vendor, name) %s; the native store %s; QtSettingsPath %r"
        % (own, BEFORE["native"][0], told),
    )


def source_root():
    """The tree this script is in. The script's own path is in sys.argv when
    the program is given it, but gui-test.cmd runs a test through
    scripts/gui-test-guard.py, which executes its text with __file__ set and
    names it in GT_SCRIPT -- sys.argv holds only the guard there."""
    given = list(sys.argv) + [os.environ.get("GT_SCRIPT", ""), globals().get("__file__", "")]
    for arg in given:
        if arg and arg.replace("\\", "/").endswith("tests/gui/qsettings-in-user-home.py"):
            root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(arg))))
            if os.path.isdir(os.path.join(root, "src", "Gui")):
                return root
    return None


def no_two_name_settings():
    """The guard: nothing in the program's source makes a QSettings by two
    names and no format -- that form is Qt's native store whatever a made
    home has set, which is the hole this test is about."""
    import re

    root = source_root()
    if root is None:
        note("SKIP no QSettings is made by two names and no format | the source tree is not "
             "beside this script")
        return
    cpp = re.compile(r"\bQSettings\s+\w+\s*[({]([^;]*)[)}]\s*;|\bQSettings\s*\(([^;]*)\)")
    py = re.compile(r"\bQSettings\s*\(([^)]*)\)")
    bad = []
    seen = 0
    for top in ("src",):
        for folder, dirs, files in os.walk(os.path.join(root, top)):
            dirs[:] = [d for d in dirs if d not in ("3rdParty", "__pycache__")]
            for name in files:
                if not name.endswith((".cpp", ".h", ".py")):
                    continue
                path = os.path.join(folder, name)
                try:
                    text = open(path, encoding="utf-8", errors="replace").read()
                except OSError:
                    continue
                if "QSettings" not in text:
                    continue
                for number, line in enumerate(text.splitlines(), 1):
                    code = line.split("//")[0] if not name.endswith(".py") else line.split("#")[0]
                    for match in (py if name.endswith(".py") else cpp).finditer(code):
                        args = next((g for g in match.groups() if g is not None), "")
                        seen += 1
                        # a format named, or no name at all, is not the hole
                        if "Format" in args or not args.strip():
                            continue
                        if "," in args:
                            bad.append("%s:%d: %s" % (os.path.relpath(path, root), number, line.strip()))
    check(
        "nothing under src (3rdParty apart) makes a QSettings by names and no format",
        not bad,
        "%d constructions looked at; %s" % (seen, bad or "none of that form"),
    )


def after():
    try:
        note(
            "INFO the made configuration folder %s; QSettings(ExeVendor, ExeName) %s; the native "
            "store %s, stamp %s" % (CONFIG, BEFORE.get("own"), BEFORE["native"][0], BEFORE["native"][1])
        )
        check(
            "the program's Qt settings are an ini file in the made configuration folder",
            inside(BEFORE["own"], CONFIG) and BEFORE["own"].endswith(".ini"),
            BEFORE["own"],
        )
        check(
            "a plain QSettings() is in the made configuration folder too",
            inside(BEFORE["plain"], CONFIG),
            BEFORE["plain"],
        )
        got = QtCore.QSettings(MADE_INI, QtCore.QSettings.IniFormat).value("LastCacheCheck")
        got = got.toString(QtCore.Qt.ISODate) if hasattr(got, "toString") else str(got)
        today = QtCore.QDate.currentDate().toString(QtCore.Qt.ISODate)
        check(
            "after the start's cache check the made ini holds today's date",
            got == today,
            "LastCacheCheck %s in %s; today %s" % (got, MADE_INI, today),
        )
        now = native()
        check(
            "the native store is as before the start's cache check",
            now == BEFORE["native"],
            "before %s, after %s" % (BEFORE["native"], now),
        )
        other_starts()
        no_two_name_settings()
    except Exception:
        note("FAIL the test did not finish | " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


# after delayedStartup has returned, and with it the cache check
QtCore.QTimer.singleShot(1500, after)
