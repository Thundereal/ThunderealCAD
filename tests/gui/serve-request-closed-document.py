"""A request sent to a document that keeps no log does not outlive the
document (Gui/SceneRequests.cpp). Such a request -- a file a served client
sent to be merged -- is written to <temp>/BrowserRequests and listed in a
registry of this process, keyed by the document's NAME. It was removed only
when the owner brought it in or deleted it unread: a document closed with a
request waiting left the file in the temp folder for good, and left the
entry listed -- under whatever document was opened next with that name,
offering one person's sent file under a different document (found by
reading, 2026-11-30, and run here first).

Driven through the control ops from the host's Python
(FreeCADGui.FormWidgets.control), so it needs no browser. Asserted:

  - a log-less document's request is the process's (not a row of a log),
    its file in BrowserRequests;
  - the document closed: the request is listed nowhere, and its file is gone;
  - a new document of the same name lists no request;
  - one waiting as the script quits is removed by the quit -- which the
    run's temp guard (gui-test.sh) judges, "0 left".
"""
import base64
import json
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOCP = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
REQUESTS = os.path.join(FreeCAD.getTempPath(), "BrowserRequests")
NAME = "SentTo"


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


def send(doc, name, data):
    return control({"op": "requests.send", "doc": doc.Name, "name": name,
                    "data": base64.b64encode(data).decode()})


def run():
    DOCP.SetInt("TransactionLog", 0)
    doc = FreeCAD.newDocument(NAME)
    check("the document is named as asked", doc.Name == NAME, doc.Name)
    reply = send(doc, "theirs.FCStd", b"someone else's file " * 64)
    listed = FreeCADGui.serveRequests(NAME)
    check("a log-less document's request is the process's, not a row of a log (%r)" % (reply,),
          reply.get("ok") is True and len(listed) == 1 and not listed[0]["inLog"], listed)
    path = listed[0]["path"] if listed else ""
    check("its file is in BrowserRequests", bool(path) and os.path.isfile(path)
          and os.path.dirname(os.path.abspath(path)) == os.path.abspath(REQUESTS), path)

    FreeCAD.closeDocument(NAME)
    QtCore.QCoreApplication.processEvents()
    check("the document closed: its request is listed nowhere",
          FreeCADGui.serveRequests() == [], FreeCADGui.serveRequests())
    check("the document closed: the request's file is gone", not os.path.exists(path), path)

    again = FreeCAD.newDocument(NAME)
    check("a new document of the same name lists no request",
          again.Name == NAME and FreeCADGui.serveRequests(NAME) == [],
          (again.Name, FreeCADGui.serveRequests(NAME)))
    FreeCAD.closeDocument(again.Name)

    # Left waiting as the script quits: the quit removes it.
    last = FreeCAD.newDocument("SentAtQuit")
    reply = send(last, "left.FCStd", b"left waiting " * 64)
    check("a request left waiting as the script quits (%r)" % (reply.get("ok"),),
          reply.get("ok") is True and len(FreeCADGui.serveRequests(last.Name)) == 1)
    note("INFO the quit is to remove what waits in %s; the run's temp guard says whether it did"
         % REQUESTS)


def main():
    had = "TransactionLog" in DOCP.GetInts()
    mode = DOCP.GetInt("TransactionLog", 2)
    try:
        run()
    except Exception:
        note("FAIL exception\n" + traceback.format_exc())
    if had:
        DOCP.SetInt("TransactionLog", mode)
    else:
        DOCP.RemInt("TransactionLog")
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1000, main)
