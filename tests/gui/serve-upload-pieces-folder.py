"""The folder an upload's pieces are written to (Gui/SceneRequests.cpp,
piecesDir()) does not outlive the upload. A file sent in pieces is written to
<temp>/BrowserUploads.pieces/<pid>/<n>.part as it comes (docs/TransactionLogJournal.md
sec 32.37, sec 39 G1); the temp path is the system's, shared by every process,
and the folder was never removed -- every serving process that took an upload
left one, and a process that ended with an upload arriving left its part too,
which no later process cleared (the mini's browser run, 2026-11-30).

Driven through the control ops from the host's own Python
(FreeCADGui.FormWidgets.control), as scripts/transaction-log-request-check.py
does, so it needs no browser and runs on every box. Asserted:

  - at this process's first use, a folder another process left two days ago
    is removed with its part, and one another process wrote just now is kept;
  - after an upload taken whole -- by `widgets.upload` and by
    `requests.send` -- this process's folder is gone, and the folder of them
    all with it when nothing else is in it;
  - the same after an upload cancelled, one refused when it is taken (the
    limit lowered while its pieces came), and one a connection's next
    upload replaced.

The last upload is begun and left arriving when the script quits: the
process removes it at the quit, and the run's temp guard (gui-test.sh) is
what says whether it did -- "0 left in the run's temporary folders".
"""
import base64
import json
import os
import shutil
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
SHARE = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/SceneShare")
ROOT = os.path.join(FreeCAD.getTempPath(), "BrowserUploads.pieces")
OWN = os.path.join(ROOT, str(os.getpid()))
# Two days: past the day after which another process's folder is removed
# (kStalePiecesSeconds in Gui/SceneRequests.cpp).
OLD = 2 * 24 * 60 * 60


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def control(payload, client=7):
    payload = dict(payload)
    payload.setdefault("id", 1)
    return json.loads(FreeCADGui.FormWidgets.control(json.dumps(payload), client))


def begin(data, op, client=7):
    """upload.begin and every piece of `data`; the upload's number, or None"""
    begun = control({"op": "upload.begin", "size": len(data), "for": op}, client)
    if not begun.get("ok"):
        note("INFO upload.begin refused: %r" % (begun,))
        return None
    upload, piece = begun["upload"], int(begun["piece"])
    for at in range(0, len(data), piece):
        control({"op": "upload.piece", "upload": upload, "at": at,
                 "data": base64.b64encode(data[at:at + piece]).decode()}, client)
    return upload


def listing():
    if not os.path.isdir(ROOT):
        return "no %s" % os.path.basename(ROOT)
    return sorted(os.listdir(ROOT))


def gone(what):
    check(what + ": this process's pieces folder is gone", not os.path.exists(OWN), listing())
    check(what + ": and the folder of them all, nothing else in it", not os.path.exists(ROOT),
          listing())


def run():
    data = os.urandom(4096)

    # At the first use: another process's folders, one left two days ago and
    # one written just now, each holding a part.
    stale = os.path.join(ROOT, "1999999901")
    fresh = os.path.join(ROOT, "1999999902")
    for folder in (stale, fresh):
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "1.part"), "wb") as f:
            f.write(b"x" * 16)
    then = time.time() - OLD
    os.utime(os.path.join(stale, "1.part"), (then, then))
    os.utime(stale, (then, then))
    check("before the first upload, this process has no pieces folder", not os.path.exists(OWN))
    upload = begin(data, "widgets.upload")
    check("an upload begun writes its pieces in this process's folder",
          upload is not None and os.path.isfile(os.path.join(OWN, "%d.part" % upload)),
          listing())
    check("a folder another process left two days ago is removed, with its part, at the "
          "first use", not os.path.exists(stale), listing())
    check("a folder another process wrote just now is kept",
          os.path.isfile(os.path.join(fresh, "1.part")), listing())
    shutil.rmtree(fresh, ignore_errors=True)

    # Taken whole by the panel's upload: the file moved into place.
    reply = control({"op": "widgets.upload", "name": "pieces.ttf", "upload": upload})
    check("widgets.upload takes the pieces whole (%r)" % (reply.get("size"),),
          reply.get("ok") is True and reply.get("size") == len(data))
    if reply.get("path") and os.path.isfile(reply["path"]):
        os.remove(reply["path"])
    gone("taken by widgets.upload")

    # Taken whole as a request: kept by the log or by this process.
    doc = FreeCAD.newDocument("PiecesFolder")
    upload = begin(data, "requests.send")
    reply = control({"op": "requests.send", "name": "pieces.FCStd", "upload": upload})
    check("requests.send takes the pieces whole (%r)" % (reply,),
          reply.get("ok") is True and reply.get("size") == len(data))
    for request in FreeCADGui.serveRequests(doc.Name):
        FreeCADGui.serveDropRequest(request["id"], doc.Name)
    gone("taken by requests.send")

    # Half sent, replaced by the same connection's next, and that one
    # cancelled.
    begin(data[:1024], "widgets.upload")
    second = control({"op": "upload.begin", "size": len(data), "for": "widgets.upload"})
    check("a connection's next upload replaces its last: one arriving",
          second.get("ok") is True and FreeCADGui.serveUploads()[0] == 1,
          FreeCADGui.serveUploads())
    control({"op": "upload.cancel", "upload": second.get("upload")})
    check("cancelled: nothing arriving", FreeCADGui.serveUploads() == (0, 0),
          FreeCADGui.serveUploads())
    gone("replaced, then cancelled")

    # Refused when it is taken: the limit lowered while the pieces came.
    big = os.urandom(1536 * 1024)
    SHARE.SetInt("UploadLimitMB", 2)
    upload = begin(big, "widgets.upload")
    SHARE.SetInt("UploadLimitMB", 1)
    reply = control({"op": "widgets.upload", "name": "big.ttf", "upload": upload})
    check("refused when taken, past the limit lowered (%r)" % (reply.get("code"),),
          reply.get("code") == "TooLarge")
    gone("refused when taken")

    FreeCAD.closeDocument(doc.Name)

    # Left arriving at the quit: the process removes it as it quits.
    upload = begin(data[:1024], "widgets.upload")
    check("an upload left arriving as the script quits",
          upload is not None and os.path.isfile(os.path.join(OWN, "%d.part" % upload)),
          listing())
    note("INFO the quit is to remove %s; the run's temp guard says whether it did" % OWN)


def main():
    # The panel's own folder, where widgets.upload puts what it takes: this
    # script's to remove when the script made it (and left it empty).
    panel = os.path.join(FreeCAD.getTempPath(), "BrowserUploads")
    panel_was = os.path.isdir(panel)
    limit = SHARE.GetInt("UploadLimitMB", 16)
    had_limit = "UploadLimitMB" in SHARE.GetInts()
    try:
        run()
    except Exception:
        note("FAIL exception\n" + traceback.format_exc())
    if had_limit:
        SHARE.SetInt("UploadLimitMB", limit)
    else:
        SHARE.RemInt("UploadLimitMB")
    if not panel_was and os.path.isdir(panel):
        try:
            os.rmdir(panel)
        except OSError:
            note("INFO the panel's upload folder is not empty: %r" % os.listdir(panel))
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1000, main)
