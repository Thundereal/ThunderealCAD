"""Shared by no-native-qt-settings.py and qt-settings-imported-once.py: a
second start of the program, in folders of the test's own, that reports the
parameters the old Qt settings went into.

Such a start is made only where the launcher has put XDG_CONFIG_HOME,
XDG_DATA_HOME and XDG_CACHE_HOME into the test's own folder (gui-test.sh on
Linux): there Qt's "native" settings are files under XDG_CONFIG_HOME, which
the test makes and seeds, and a start with no made user home reads and writes
nothing of the account. HOME is a made folder for it as well.
"""
import json
import os
import shutil
import subprocess
from freecad import hiddenprocess
import sys

import FreeCAD
from PySide import QtCore

VENDOR = FreeCAD.ConfigGet("ExeVendor")
NAME = FreeCAD.ConfigGet("ExeName")

# what the child runs: the parameters at its top level (after the import,
# before the start's cache check), written as JSON, then it closes
CHILD = r'''
import json, os
import FreeCAD, FreeCADGui
from PySide import QtCore

def group(path):
    g = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/" + path)
    out = {}
    for kind, name, value in g.GetContents() or []:
        out[name] = value
    out["__groups__"] = sorted(g.GetGroups())
    return out

report = {
    "made": FreeCAD.ConfigGet("UserHomeMade"),
    "config": FreeCAD.getUserConfigDir(),
    "General": group("General"),
    "CacheDirectory": group("CacheDirectory"),
    "MainWindow": group("MainWindow"),
    "DownloadManager": group("DownloadManager"),
    "Download0": group("DownloadManager/Download0"),
}
with open(os.environ["QT_CHILD_REPORT"], "w", encoding="utf-8") as f:
    json.dump(report, f)
QtCore.QTimer.singleShot(1500, FreeCADGui.getMainWindow().close)
'''


def inside(path, folder):
    path = os.path.normcase(os.path.realpath(path))
    folder = os.path.normcase(os.path.realpath(folder))
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def may_start(out):
    """None where a second start is safe, else why it is not."""
    made = [os.environ.get(k, "") for k in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME")]
    if sys.platform in ("win32", "darwin") or not all(m and inside(m, out) for m in made):
        return (
            "a second start reads and writes the account's own folders unless the launcher has "
            "made XDG_CONFIG_HOME, XDG_DATA_HOME and XDG_CACHE_HOME (they are %s here)" % (made,)
        )
    return None


def program():
    home = FreeCAD.getHomePath()
    for name in (NAME, "FreeCAD"):
        path = os.path.join(home, "bin", name)
        if os.path.isfile(path):
            return path
    return None


def folders(base):
    """The folders of a second start, made anew: its XDG homes and its HOME.
    A test's output folder outlives the run (ctest uses the same one each
    time), and a profile left there by the run before holds that run's
    parameters -- the date of its cache check, its marker."""
    shutil.rmtree(base, ignore_errors=True)
    made = {}
    for key in ("config", "data", "cache", "home"):
        made[key] = os.path.join(base, key)
        os.makedirs(made[key], exist_ok=True)
    return made


def native_files(made):
    """Where that start's "native" Qt settings are: the program's own, and
    the nameless one the download manager used (no organization name is
    set, which Qt writes as "Unknown Organization")."""
    app = QtCore.QCoreApplication.applicationName()
    return (
        os.path.join(made["config"], VENDOR, NAME + ".conf"),
        os.path.join(made["config"], "Unknown Organization", app + ".conf"),
    )


def qt_group():
    major, minor = QtCore.qVersion().split(".")[:2]
    return "Qt%s.%s" % (major, minor)


def seed(made, tag):
    """Write both "native" files of a second start, by their file names.
    tag makes a second seeding differ from the first."""
    own, plain = native_files(made)
    for path in (own, plain):
        os.makedirs(os.path.dirname(path), exist_ok=True)
    s = QtCore.QSettings(own, QtCore.QSettings.NativeFormat)
    s.setValue("LastCacheCheck", QtCore.QDate(2021, 3, 4 + tag))
    s.setValue(qt_group() + "/Position", QtCore.QPoint(31 + tag, 47))
    s.setValue(qt_group() + "/Size", QtCore.QSize(801, 603))
    s.setValue(qt_group() + "/Maximized", False)
    s.setValue(qt_group() + "/StatusBar", False)
    s.sync()
    del s
    s = QtCore.QSettings(plain, QtCore.QSettings.NativeFormat)
    s.setValue("downloadmanager/removeDownloadsPolicy", "SuccessFullDownload" if tag == 0 else "Exit")
    s.setValue("downloadmanager/size", QtCore.QSize(411 + tag, 307))
    s.setValue("downloadmanager/download_0_url", QtCore.QUrl("https://example.invalid/a%d.zip" % tag))
    s.setValue("downloadmanager/download_0_location", "/nowhere/a%d.zip" % tag)
    s.setValue("downloadmanager/download_0_done", True)
    s.sync()
    del s
    return own, plain


def stamp(path):
    try:
        with open(path, "rb") as f:
            data = f.read()
        return (os.stat(path).st_mtime_ns, len(data), hash(data))
    except OSError:
        return None


def start(made, base, env_change=None, args=()):
    """Start the program in the made folders and return what it reported,
    or a dict with "error"."""
    script = os.path.join(base, "child.py")
    with open(script, "w", encoding="utf-8") as f:
        f.write(CHILD)
    report = os.path.join(base, "report-%d.json" % len(os.listdir(base)))
    env = dict(os.environ)
    for key in ("FREECAD_USER_HOME", "FREECAD_USER_DATA", "FREECAD_USER_TEMP"):
        env.pop(key, None)
    env.update(
        XDG_CONFIG_HOME=made["config"],
        XDG_DATA_HOME=made["data"],
        XDG_CACHE_HOME=made["cache"],
        HOME=made["home"],
        QT_CHILD_REPORT=report,
    )
    env.update(env_change or {})
    try:
        done = hiddenprocess.run(
            [program()] + list(args) + [script], env=env, capture_output=True, text=True, timeout=180
        )
    except subprocess.TimeoutExpired:
        return {"error": "the second start did not end in 180 s"}
    try:
        with open(report, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"error": "exit %s: %s" % (done.returncode, (done.stderr or done.stdout)[-300:])}
