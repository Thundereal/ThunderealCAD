r"""What keeps a cache at Qt's cache locations goes with a made home.

Found 2026-12-05 (g1pro): runs on a made home (FREECAD_USER_HOME) wrote the
account's own %LOCALAPPDATA%:
  - Thundereal\cache\data8 -- the Addon Manager's network cache, the folder
    made as soon as its NetworkManager is constructed;
  - Thundereal\cache\qtpipelinecache-* -- Qt Quick's pipeline cache, brought
    up by a QWebEngineView (the Web workbench's browser);
  - cache\qtshadercache-* -- Qt Gui's OpenGL program binaries, written as the
    windows are composited.
The first two take Qt's location (QStandardPaths::CacheLocation), the third
GenericCacheLocation; a made home moves neither. The renderer's compiled
shaders had the same fault and were moved by 69384650ac, and the download
manager's network cache (Gui/DownloadItem.cpp) has it too.

How it is observed without touching the account: two more starts of the
program, each with the account's profile replaced by a stand-in folder of
the test's own -- USERPROFILE, APPDATA and LOCALAPPDATA on Windows, which
Qt's AppData locations, the program's config root (CSIDL_APPDATA) and
Python's user site all follow (TMP is moved too, beside it); HOME and the
XDG homes on Linux. On macOS a stand-in is not possible: Qt's cache
location follows the account, not HOME -- with HOME and the XDG homes on
the stand-in, the child still reports CacheLocation as
~/Library/Caches/<org> of the account (the Mac mini, 2026-12-06) -- so the
test SKIPs there, saying so.

A leg runs only where the stand-in can be shown to hold everything the
child reads of the account's; elsewhere it SKIPs with the reason. The made
start reads nothing of the profile's but Qt's cache location (its config
is the made home), so it runs on Windows and -- by reading, not yet run --
on Linux. The normal start reads the profile's config and cache: on
Windows each of those follows USERPROFILE/APPDATA/LOCALAPPDATA (measured
2026-12-05). On Linux it SKIPs: there a normal start still takes
UserHomePath from the account's passwd entry (App getUserHome, getpwuid),
not HOME, and two consumers use it -- Gui/FileDialog.cpp restoreLocation
(the folder a file dialog opens in: a read) and Fem's
femsolver/settings.py get_custom_dir with femtools/objecttools.py (the
default solver working directory: a write, when a solver writes its
case). So pointing HOME and the XDG homes at a stand-in does not show that
the child reads nothing of the account's home. (The old dot-folder lookup
also uses that home, but it is reached only with
--keep-deprecated-paths, so it is not the reason; occt read main,
2026-12-05.)

On Linux nothing outside the program wrote into the stand-in, because
scripts/gui-test.sh points MESA_SHADER_CACHE_DIR at a folder of its own.
A bare run without the launcher would let Mesa write mesa_shader_cache
under XDG_CACHE_HOME, the stand-in's (inferred, not measured).

  - a start on a made home: the stand-in gains nothing of the program's
    (what the graphics driver and the system keep there for any process
    that draws -- on Windows NVIDIA\, Microsoft\, LocalLow\; on Linux
    .cache/nvidia and .cache/mesa_shader_cache -- is set aside, each entry
    present named in an INFO line, and not counted; so is whatever a
    CONTROL gains: a plain Python, not the program, started on a stand-in
    of its own made the same way, for as long as the made start ran. A box
    can run something that writes into the profile of any process --
    a managed Windows box's agent puts AppData\Roaming\<GUID>\msgs into
    each, 2026-12-06 -- and the control shows that without a list of such
    things and without reading the account's real profile), and the Addon
    Manager's and the download manager's caches are in the made home's
    cache folder (FreeCAD.getUserCachePath());
  - a normal start (no made home) on the same stand-in: those two caches are
    at Qt's location as before, which is the stand-in's -- the control that
    nothing was turned off for users -- and the stand-in's Thundereal cache
    gained the Addon Manager's network cache (data8), Qt Quick's pipeline
    cache and Qt Gui's program binary cache.

Each start opens a Web workbench browser on an inline page (no network),
constructs the Addon Manager's NetworkManager (no request is made: the
child's application proxy is a closed loopback port, and the test watches
the child's TCP connections -- one to anything but loopback fails it), and
constructs the download manager (FreeCADGui.showDownloads()), then quits.
On Windows the normal start's user.cfg in the stand-in is seeded with the
marker of the one-time Qt settings import, which would otherwise read the
account's registry key.

Before the change (afd18fa136): the made start's stand-in gains all three,
and both network caches are at Qt's location.
"""
import json
import os
import re
import shutil
import subprocess
from freecad import hiddenprocess
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore

OUT = os.environ.get("GT_OUT", ".")
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VENDOR = FreeCAD.ConfigGet("ExeVendor")
NAME = FreeCAD.ConfigGet("ExeName")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


# What each start runs: after its startup, the three things that keep a
# cache, what it then says of where they are, and it closes.
CHILD = r'''
import json, os, traceback
import FreeCAD, FreeCADGui
from PySide import QtCore, QtNetwork, QtWidgets

R = {"steps": []}
SP = QtCore.QStandardPaths
REPORT = os.environ["QC_CHILD_REPORT"]


def write():
    with open(REPORT, "w", encoding="utf-8") as f:
        json.dump(R, f)


def guarded(step):
    def run():
        try:
            step()
            R["steps"].append(step.__name__)
        except Exception:
            R.setdefault("errors", []).append(step.__name__ + ": " + traceback.format_exc()[-600:])
        write()
    return run


@guarded
def where():
    R["qt_cache"] = SP.writableLocation(SP.StandardLocation.CacheLocation)
    R["made"] = FreeCAD.ConfigGet("UserCacheMade")
    R["user_cache"] = FreeCAD.getUserCachePath()
    R["config"] = FreeCAD.getUserConfigDir()
    # nothing this start makes can leave the box: a proxy no one answers
    QtNetwork.QNetworkProxy.setApplicationProxy(
        QtNetwork.QNetworkProxy(QtNetwork.QNetworkProxy.ProxyType.HttpProxy, "127.0.0.1", 9))
    addons = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Addons")
    addons.SetBool("NoProxyCheck", True)
    addons.SetBool("SystemProxyCheck", False)
    addons.SetBool("UserProxyCheck", False)


@guarded
def browser():
    try:
        import WebGui
    except ImportError as e:
        R["web"] = "no WebGui: %s" % e
        return
    view = WebGui.openBrowserWindow("QtCacheProbe")
    view.setHtml("<p>a page of the test's own</p>", FreeCAD.getResourceDir())
    R["web"] = True


@guarded
def browser_drawn():
    names = sorted({type(w).__name__ for w in QtWidgets.QApplication.allWidgets()
                    if "WebEngine" in type(w).__name__ or "Quick" in type(w).__name__})
    R["web_widgets"] = names


@guarded
def addon_manager():
    import NetworkManager
    NetworkManager.InitializeNetworkManager()
    m = NetworkManager.AM_NETWORK_MANAGER
    R["addon_cache"] = m.diskCache.cacheDirectory()
    R["addon_requests"] = len(m.replies)


@guarded
def downloads():
    FreeCADGui.showDownloads()
    found = []
    for w in QtWidgets.QApplication.allWidgets():
        for c in w.findChildren(QtNetwork.QNetworkDiskCache):
            found.append(c.cacheDirectory())
    R["download_cache"] = sorted(set(found))


@guarded
def close_views():
    FreeCADGui.runCommand("Std_CloseAllWindows")


def finish():
    write()
    FreeCADGui.getMainWindow().close()


where()
QtCore.QTimer.singleShot(500, browser)
QtCore.QTimer.singleShot(4000, browser_drawn)
QtCore.QTimer.singleShot(4500, addon_manager)
QtCore.QTimer.singleShot(5000, downloads)
QtCore.QTimer.singleShot(6000, close_views)
QtCore.QTimer.singleShot(8000, finish)
'''

SEEDED_CFG = """<?xml version="1.0" encoding="UTF-8" standalone="no" ?>
<FCParameters>
  <FCParamGroup Name="Root">
    <FCParamGroup Name="BaseApp">
      <FCParamGroup Name="Preferences">
        <FCParamGroup Name="General">
          <FCBool Name="QtSettingsImported" Value="1"/>
        </FCParamGroup>
      </FCParamGroup>
    </FCParamGroup>
  </FCParamGroup>
</FCParameters>
"""


def program():
    for name in (NAME, "FreeCAD"):
        for ext in ("", ".exe"):
            path = os.path.join(FreeCAD.getHomePath(), "bin", name + ext)
            if os.path.isfile(path):
                return path
    return None


def inside(path, folder):
    path = os.path.normcase(os.path.realpath(path))
    folder = os.path.normcase(os.path.realpath(folder))
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def tree(folder):
    out = set()
    for top, dirs, files in os.walk(folder):
        for n in dirs + files:
            out.add(os.path.relpath(os.path.join(top, n), folder).replace("\\", "/"))
    return out


def stand_in(base, normal):
    """A fresh stand-in for the account's profile, and the environment that
    puts a start on it."""
    shutil.rmtree(base, ignore_errors=True)
    os.makedirs(base)
    env = {}
    if sys.platform == "win32":
        # the known folders follow USERPROFILE, but only where they exist
        roaming = os.path.join(base, "AppData", "Roaming")
        local = os.path.join(base, "AppData", "Local")
        os.makedirs(roaming)
        os.makedirs(local)
        env.update(USERPROFILE=base, APPDATA=roaming, LOCALAPPDATA=local)
        # Qt's temp location is TMP's; it is not the profile, but not the
        # account's either
        tmp = base + "-tmp"
        shutil.rmtree(tmp, ignore_errors=True)
        os.makedirs(tmp)
        env.update(TMP=tmp, TEMP=tmp)
        if normal:
            # the one-time import of the native Qt settings reads the
            # account's registry key: marked as done, it does not
            cfg = os.path.join(roaming, VENDOR, "user.cfg")
            os.makedirs(os.path.dirname(cfg))
            with open(cfg, "w", encoding="utf-8") as f:
                f.write(SEEDED_CFG)
    else:
        for key, sub in (("XDG_CONFIG_HOME", ".config"), ("XDG_DATA_HOME", ".local/share"),
                         ("XDG_CACHE_HOME", ".cache")):
            env[key] = os.path.join(base, sub)
            os.makedirs(env[key])
        env["HOME"] = base
    return env


# What the graphics driver and the system keep in a profile for any process
# that draws: not the program's, and not what this is about. Each entry is a
# folder relative to the stand-in, lower case.
FOREIGN_WINDOWS = ("appdata/local/microsoft", "appdata/local/nvidia", "appdata/locallow",
                   "appdata/local/amd", "appdata/local/intel", "appdata/local/d3dscache")
# Under XDG_CACHE_HOME: NVIDIA's driver cache (GLCache, written on dell
# 2026-12-06 by QtWebEngine's GPU process), and Mesa's shader cache, which
# scripts/gui-test.sh redirects but a run outside the launcher writes there.
FOREIGN_LINUX = (".cache/nvidia", ".cache/mesa_shader_cache")
# Empty, and not used: a stand-in is not possible on macOS, because Qt's
# cache location does not follow HOME (it stays the account's
# ~/Library/Caches/<org>; the Mac mini, 2026-12-06), so the test skips there
# before any of these is read.
FOREIGN_MACOS = ()
if sys.platform == "win32":
    FOREIGN = FOREIGN_WINDOWS
elif sys.platform == "darwin":
    FOREIGN = FOREIGN_MACOS
else:
    FOREIGN = FOREIGN_LINUX


def ours(gained):
    """What a start added to the stand-in, the driver's and Windows' own apart."""
    return [g for g in gained
            if not any(g.lower() == f or g.lower().startswith(f + "/") for f in FOREIGN)]


def connections(pid):
    """The child's TCP connections to anything but loopback (Windows)."""
    if sys.platform != "win32":
        return []
    try:
        text = hiddenprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True,
                                 text=True, timeout=20).stdout
    except Exception:
        return []
    bad = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[0] == "TCP" and parts[-1] == str(pid):
            remote = parts[2]
            host = remote.rsplit(":", 1)[0].strip("[]")
            if host not in ("127.0.0.1", "::1", "0.0.0.0", "::", "*") and parts[3] != "LISTENING":
                bad.append(remote + " " + parts[3])
    return bad


def start(label, normal):
    base = os.path.join(OUT, "standin-" + label)
    env = dict(os.environ)
    for key in ("FREECAD_USER_HOME", "FREECAD_USER_DATA", "FREECAD_USER_TEMP"):
        env.pop(key, None)
    env.update(stand_in(base, normal))
    made = None
    if not normal:
        made = os.path.join(OUT, "made-" + label)
        shutil.rmtree(made, ignore_errors=True)
        os.makedirs(made)
        env["FREECAD_USER_HOME"] = made
    work = os.path.join(OUT, "child-" + label)
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    script = os.path.join(work, "child.py")
    with open(script, "w", encoding="utf-8") as f:
        f.write(CHILD)
    env["QC_CHILD_REPORT"] = os.path.join(work, "report.json")
    before = tree(base)
    began = time.monotonic()
    proc = hiddenprocess.Popen([program(), script], env=env, cwd=work,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    net = []
    end = time.monotonic() + 240
    while proc.poll() is None and time.monotonic() < end:
        got = connections(proc.pid)
        if got:
            net = got
            proc.kill()
            break
        time.sleep(0.25)
    if proc.poll() is None:
        proc.kill()
        timed_out = True
    else:
        timed_out = False
    seconds = time.monotonic() - began
    try:
        out = proc.communicate(timeout=30)[0] or b""
    except Exception:
        out = b""
    with open(os.path.join(work, "child.log"), "wb") as f:
        f.write(out)
    try:
        with open(env["QC_CHILD_REPORT"], encoding="utf-8") as f:
            report = json.load(f)
    except (OSError, ValueError):
        report = {"errors": ["no report: exit %s, %s" % (proc.returncode,
                                                          out[-300:].decode(errors="replace"))]}
    report["gained"] = sorted(tree(base) - before)
    report["seconds"] = round(seconds, 1)
    report["net"] = net
    report["timed_out"] = timed_out
    report["standin"] = base
    report["made_home"] = made
    note("INFO %s start: %s" % (label, json.dumps(
        {k: v for k, v in report.items() if k != "gained"})[:1500]))
    note("INFO %s start, the stand-in gained: %s" % (label, report["gained"][:40]))
    return report


def plain_python():
    """A Python that is not the program: the interpreter this program's
    Python came from. sys.executable is the program itself here."""
    if sys.platform == "win32":
        names = [os.path.join(sys.base_prefix, "python.exe")]
    else:
        names = [os.path.join(sys.base_prefix, "bin", "python3"), shutil.which("python3") or ""]
    prog = os.path.normcase(os.path.realpath(program() or ""))
    for p in names:
        if p and os.path.isfile(p) and os.path.normcase(os.path.realpath(p)) != prog:
            return p
    return None


def control(label, normal, seconds):
    """What a plain process, not the program, gains of a stand-in made the
    same way in the same time: the box's, not the program's. None without
    a plain Python to run."""
    py = plain_python()
    if not py:
        return None
    base = os.path.join(OUT, "control-" + label)
    env = dict(os.environ)
    for key in ("FREECAD_USER_HOME", "FREECAD_USER_DATA", "FREECAD_USER_TEMP"):
        env.pop(key, None)
    env.update(stand_in(base, normal))
    before = tree(base)
    try:
        hiddenprocess.run([py, "-I", "-c", "import time; time.sleep(%.1f)" % max(seconds, 5.0)],
                          env=env, cwd=base, timeout=seconds + 120,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        note("INFO %s control: did not run as asked (%s)" % (label, e))
    return sorted(tree(base) - before)


def common(label, r):
    check("%s start: it reported every step" % label,
          not r.get("errors") and not r["timed_out"] and len(r.get("steps", [])) == 6,
          r.get("errors") or ("timed out" if r["timed_out"] else r.get("steps")))
    check("%s start: Qt's cache location is the stand-in's (the seam took)" % label,
          bool(r.get("qt_cache")) and inside(r["qt_cache"], r["standin"]), r.get("qt_cache"))
    check("%s start: no connection to anything but loopback, and no request made" % label,
          not r["net"] and r.get("addon_requests") == 0,
          "connections %s, requests %s" % (r["net"], r.get("addon_requests")))
    check("%s start: the Web browser drew through a QWebEngineView" % label,
          r.get("web") is True and any("WebEngine" in n for n in r.get("web_widgets", [])),
          "%s %s" % (r.get("web"), r.get("web_widgets")))


def run():
    if sys.platform == "darwin":
        note("SKIP the caches of a made home | a stand-in is not possible on macOS: Qt's "
             "cache location does not follow HOME (it stays the account's "
             "~/Library/Caches/<org>), so no environment can put the profile it would "
             "write into elsewhere")
        return
    if not program():
        note("SKIP the caches of a made home | the program is not found in the build")
        return

    r = start("made", normal=False)
    common("made", r)
    cache = r.get("user_cache") or ""
    check("made start: the run is on a made home (Config UserCacheMade)",
          r.get("made") == "1" and inside(cache, r["made_home"]), "%s %s" % (r.get("made"), cache))
    for f in FOREIGN:
        under = [g for g in r["gained"] if g.lower() == f or g.lower().startswith(f + "/")]
        if under:
            note("INFO made start, set aside (the driver's or the system's, not counted): "
                 "%s, %d entries" % (f, len(under)))
    gained = ours(r["gained"])
    ctl = control("made", False, r.get("seconds") or 20.0)
    if ctl is None:
        note("INFO made start: no plain Python found to run the control with; nothing is "
             "set aside by one")
    else:
        note("INFO made start: the control (a plain Python on a stand-in of its own, %.1f s) "
             "gained: %s" % (max(r.get("seconds") or 20.0, 5.0), ctl[:20]))
        theirs = [g for g in gained if g in ctl]
        if theirs:
            note("INFO made start, set aside (the control gained them too, so the box's, not "
                 "the program's): %s" % theirs[:20])
        gained = [g for g in gained if g not in ctl]
    check("made start: the stand-in gained nothing of the program's", not gained, gained[:20])
    check("made start: the Addon Manager's network cache is in the made home's cache",
          bool(r.get("addon_cache")) and inside(r["addon_cache"], cache), r.get("addon_cache"))
    dl = r.get("download_cache") or []
    check("made start: the download manager's network cache is in the made home's cache",
          bool(dl) and all(inside(d, cache) for d in dl), dl)
    made_tree = tree(cache) if os.path.isdir(cache) else set()
    check("made start: the network cache's folders are there (data8)",
          "data8" in made_tree, sorted(made_tree)[:5])

    if sys.platform != "win32":
        note("SKIP the normal start | a normal start takes UserHomePath from the passwd "
             "entry (getpwuid), not HOME, and the file dialog's default folder "
             "(Gui/FileDialog.cpp restoreLocation) and Fem's default solver directory "
             "(femsolver/settings.py get_custom_dir) use it, so a stand-in HOME does not "
             "show that the child reads nothing of the account's home")
        return
    n = start("normal", normal=True)
    common("normal", n)
    qt = n.get("qt_cache") or ""
    check("normal start: not a made home", n.get("made") != "1", n.get("made"))
    check("normal start: the Addon Manager's network cache is at Qt's location, as before",
          bool(qt) and os.path.normcase(os.path.normpath(n.get("addon_cache") or ""))
          == os.path.normcase(os.path.normpath(qt)), "%s against %s" % (n.get("addon_cache"), qt))
    dl = n.get("download_cache") or []
    check("normal start: the download manager's network cache is at Qt's location, as before",
          bool(dl) and all(os.path.normcase(os.path.normpath(d))
                           == os.path.normcase(os.path.normpath(qt)) for d in dl),
          "%s against %s" % (dl, qt))
    rel = os.path.relpath(qt, n["standin"]).replace("\\", "/") if qt else "?"
    pipeline = [g for g in n["gained"] if re.search(r"/qtpipelinecache-[^/]+$", g)]
    check("normal start: the stand-in's cache folder was made, and Qt Quick's pipeline "
          "cache is in it",
          rel in n["gained"] and any(p.startswith(rel + "/") for p in pipeline),
          "%s; pipeline %s" % (rel if rel in n["gained"] else rel + " not made", pipeline))
    check("normal start: the network cache's folders are there too (data8)",
          rel + "/data8" in n["gained"], rel + "/data8")
    # Qt Gui's program binaries: GenericCacheLocation (Windows: LOCALAPPDATA\cache,
    # elsewhere XDG_CACHE_HOME), which the made start turns off
    shader = [g for g in n["gained"] if re.search(r"(^|/)qtshadercache-[^/]+$", g)]
    check("normal start: Qt Gui's program binary cache (qtshadercache-*) is in the stand-in",
          bool(shader), shader)


def after():
    try:
        run()
    except Exception:
        note("FAIL the test did not finish | " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1000, after)
