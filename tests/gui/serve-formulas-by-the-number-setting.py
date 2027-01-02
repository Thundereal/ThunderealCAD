"""Formulas and cells typed in a browser go by the number setting (register 1730).

alice, served with PerViewEdit on, has Pad1 in edit in a panel of her own, and a
sheet beside it. She types as the page does. Claims, with a point set (English) and
with a comma set (German):
  1. the formula of a field is stored with a point, and she is shown it by the
     setting; the dialog's preview takes it as well and says what it comes to;
  2. the sign that is not set is refused with what to write, by the preview and as it
     is set, and the formula stays;
  3. the same for a cell of the sheet; a text that is one number with the other sign
     is told how to keep it as text;
  4. a number a program sends, not a text, is taken as it is;
  5. the page can ask how a cell's text would be stored, and is told the sign.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore

import serve_pd_multi_user as m
from serve_pd_multi_user import ALICE, User, check, does, settle, field_under, own_panel

GENERAL = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
SETTINGS = {
    "English": {
        "sign": ".",
        "formula": ("min(1.5 mm, 2 mm)", "min(1.5 mm, 2 mm)"),
        "value": "1.50 mm",
        "wrong": [("1,5 mm * 2", ": 1.5")],
        "cells": [("1.5", "1.5", "1.5"), ("=min(1.5, 2)", "=min(1.5, 2)", "=min(1.5, 2)")],
        "cells wrong": [("1,5", ": 1.5"), ("=1,5 * 2", ": 1.5")],
    },
    "German": {
        "sign": ",",
        "formula": ("min(1,5 mm;2 mm)", "min(1,5 mm; 2 mm)"),
        "value": "1,50 mm",
        "wrong": [("1.5 mm * 2", ": 1,5"), ("min(1,5,2)", ": min(1,5; 2)")],
        "cells": [("1,5", "1.5", "1,5"), ("=min(1,5; 2)", "=min(1.5, 2)", "=min(1,5; 2)")],
        "cells wrong": [("1.5", ": 1,5"), ("=min(1.5; 2)", ": 1,5")],
    },
}
STORED = "min(1.5 mm, 2 mm)"


def error_of(reply):
    """(code, message) of a refusal, whatever the reply has beside it"""
    error = (reply or {}).get("error")
    if isinstance(error, dict):
        return error.get("code"), error.get("message") or ""
    return (reply or {}).get("code"), (reply or {}).get("message") or ""


def formulas(obj):
    return [e for _, e in obj.ExpressionEngine]


def the_field(language, alice, pad, root):
    s = SETTINGS[language]
    field = field_under(root, "lengthEdit")
    typed, shown = s["formula"]
    asked = does(alice, "widgets.expression", {"target": field, "text": typed, "preview": True})
    check("%s, the preview of %s" % (language, typed),
          asked.get("severity") == "ok" and asked.get("result") == s["value"], asked)
    reply = does(alice, "widgets.expression", {"target": field, "text": typed})
    settle(800)
    check("%s, %s: stored" % (language, typed), formulas(pad) == [STORED], (reply, formulas(pad)))
    state = FreeCADGui.FormWidgets.snapshot(field)["state"]
    if "q_expression" in state:
        check("%s: she is shown it by the setting" % language, state["q_expression"] == shown,
              state["q_expression"])
    for text, end in s["wrong"]:
        asked = does(alice, "widgets.expression", {"target": field, "text": text, "preview": True})
        check("%s, the preview of %s: what to write" % (language, text),
              asked.get("severity") == "error" and asked.get("message", "").endswith(end), asked)
        reply = does(alice, "widgets.expression", {"target": field, "text": text})
        settle(300)
        check("%s, %s: refused, the formula stays" % (language, text),
              error_of(reply)[1].endswith(end) and formulas(pad) == [STORED],
              (reply, formulas(pad)))


def cell_of(reply, address):
    return [c for c in reply.get("cells", []) if c["a"] == address][0]


def the_sheet(language, alice, sheet):
    s = SETTINGS[language]
    for typed, stored, shown in s["cells"]:
        where = "%s, a cell, %s" % (language, typed)
        read = does(alice, "sheet.read", {"obj": "Sheet", "cell": "B2", "text": typed})
        check(where + ": how it would be stored",
              (read.get("stored"), read.get("refusal")) == (stored, ""), read)
        reply = does(alice, "sheet.set", {"obj": "Sheet", "cell": "A1", "content": typed})
        check(where + ": stored", reply.get("ok") and sheet.getContents("A1") == stored,
              (reply, sheet.getContents("A1")))
        got = does(alice, "sheet.get", {"obj": "Sheet"})
        check(where + ": she is shown it by the setting",
              (cell_of(got, "A1").get("f"), got.get("decimal")) == (shown, s["sign"]),
              (cell_of(got, "A1").get("f"), got.get("decimal")))
        reply = does(alice, "sheet.set", {"obj": "Sheet", "cell": "A1", "content": shown})
        check(where + ": sent back as shown it stays", sheet.getContents("A1") == stored,
              sheet.getContents("A1"))
    does(alice, "sheet.set", {"obj": "Sheet", "cell": "A1", "content": 2.5})
    check("%s, a cell, the number 2.5" % language, sheet.getContents("A1") == "2.5",
          sheet.getContents("A1"))
    for text, end in s["cells wrong"]:
        reply = does(alice, "sheet.set", {"obj": "Sheet", "cell": "A1", "content": text})
        code, says = error_of(reply)
        first, _, second = says.partition("\n")
        check("%s, a cell, %s: refused, and what to write" % (language, text),
              code == "EditFailed" and first.endswith(end)
              and bool(second) != text.startswith("=")
              and sheet.getContents("A1") == "2.5", (reply, sheet.getContents("A1")))


def run():
    users = []
    try:
        m.state["log"] = m.DOCP.GetInt("TransactionLog", 2)
        m.VIEW.SetBool("PerViewEdit", True)
        m.PART.SetBool("PreviewOnEdit", True)
        GENERAL.SetString("Language", "English")
        GENERAL.SetInt("UseLocaleFormatting", 1)
        settle(500)
        doc = FreeCAD.newDocument("FormulasTyped")
        body = doc.addObject("PartDesign::Body", "Body")
        pad = body.newObject("PartDesign::Pad", "Pad1")
        pad.Profile = m.rectangle(body, "Sketch1", 0, 0, 10, 0)
        pad.Length = 15
        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
        sheet.set("A1", "1")
        doc.recompute()
        doc.saveAs(os.path.join(m.made_temp(prefix="fc-formulas-typed-"), "p.TStd"))
        settle(1000)
        port = m.free_port()
        if not check("the document is served", FreeCADGui.serveDocument(doc, port)):
            return
        FreeCADGui.serveSetGrants([{"identity": ALICE, "access": 0}, {"access": 1}])
        alice = User(port, "alice", ALICE)
        users = [alice]
        alice.start()
        does(alice, "join")
        for language in SETTINGS:
            GENERAL.SetString("Language", language)
            settle(1500)
            the_sheet(language, alice, sheet)
            does(alice, "edit", {"obj": "Pad1"})
            root = own_panel(alice)
            if check("%s: alice's Pad1 in edit, her own panel" % language, bool(root), root):
                the_field(language, alice, pad, root)
                does(alice, "widgets.custom", {"target": root, "content": {"event": "reject"}})
                settle(1500)
    except Exception:
        m.note("FAIL run:\n" + traceback.format_exc())
    finally:
        for u in users:
            u.jobs.put(("stop", None))
        m.finish()


QtCore.QTimer.singleShot(1500, run)
