"""The omni search asked from Python, and by an agent through the MCP console.

Register 1249, docs/OmniSearch.md 3.2. FreeCADGui.searchCommands() and
resolveName() here; FreeCAD.searchObjects() and listErrors(), which need no Gui,
in BaseTests. Claims:
  - searchCommands() without a word gives every command, each once, with its
    name, title, description, shortcut and whether it is a group; "active" is
    there only when asked for;
  - the words are found in the title, the name and the shortcut, and with the
    program in another language in English as well: there too in the box's list,
    once;
  - resolveName() names the document, object, sub-object, property, view and the
    path to the value for what the box resolves, None for nothing, for a text
    that begins with a dot, and with no document open;
  - while a document is being loaded a property of a view not made yet is None,
    and asking does not have it made;
  - the tool omni_search reads a text as the box does, says how many rows there
    are and that some were left out, gives for "Box" both what it names and the
    other objects, and "active" for the rows returned alone;
  - a text that is very long or odd gives an empty answer or a Python error;
  - nothing is changed by any of it: no command run, no selection, no undo step,
    no object touched, no document modified, nothing among the recent items, and
    no command has got an action that had none.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
RECENT = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/OmniSearch/Recent")
RUNS, ASKED = [], []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + ascii(detail) if detail != "" else ""))
    return cond


class Tool:
    def GetResources(self):
        return {"MenuText": "Quarkle the &frob", "ToolTip": "Quarkles\nin two lines",
                "Accel": "Ctrl+Shift+F7"}

    def IsActive(self):
        ASKED.append(1)
        return True

    def Activated(self, *_args):
        RUNS.append(1)


class German(QtCore.QTranslator):
    """The one command in another language, whatever the translations built"""

    WORDS = {"Quarkle the &frob": "Das &Zwirbel bearbeiten",
             "Quarkles\nin two lines": "Bearbeitet es"}

    def translate(self, _context, text, _disambiguation=None, _n=-1):
        # None is no translation; "" is one, and takes every other text away
        return self.WORDS.get(text)

    def isEmpty(self):
        return False


def with_action():
    return sum(1 for n in FreeCADGui.Command.listAll() if FreeCADGui.Command.get(n).getAction())


def state():
    doc = FreeCAD.ActiveDocument
    return {
        "selection": [(s.ObjectName, s.SubElementNames) for s in FreeCADGui.Selection.getSelectionEx()],
        "undo": doc.UndoNames,
        "objects": [(o.Name, o.State) for o in doc.Objects],
        "modified": FreeCADGui.activeDocument().Modified,
        "recent": RECENT.GetContents(),
        "with an action": with_action(),
        "runs": len(RUNS),
        "documents": sorted(FreeCAD.listDocuments()),
    }


def names(rows):
    return [r["name"] for r in rows]


def commands():
    rows = FreeCADGui.searchCommands()
    every = FreeCADGui.Command.listAll()
    check("every command is there, each once", sorted(names(rows)) == sorted(every),
          (len(rows), len(every)))
    keys = {"name", "title", "description", "shortcut", "group"}
    check("with these, and no more unless asked for", all(set(r) == keys for r in rows))
    check("not one of them was asked whether it can run", ASKED == [], len(ASKED))
    row = FreeCADGui.searchCommands("Probe_Quarkle")
    check("a row", row == [{"name": "Probe_Quarkle", "title": "Quarkle the frob",
                            "description": "Quarkles\nin two lines", "shortcut": "Ctrl+Shift+F7",
                            "group": False}], row)
    for text in ("frob QUARKLE", "quarkles lines", "ctrl+shift+f7"):
        check("found by '%s'" % text, names(FreeCADGui.searchCommands(text)) == ["Probe_Quarkle"],
              names(FreeCADGui.searchCommands(text)))
    check("every word has to match", FreeCADGui.searchCommands("quarkle nosuchword") == [])
    check("a group is said to be one",
          FreeCADGui.searchCommands("Std_DrawStyle")[0]["group"] is True)
    row = FreeCADGui.searchCommands("Probe_Quarkle", active=True)
    check("whether it can run, when asked", row[0].get("active") is True and ASKED, row)


def in_german():
    app = QtWidgets.QApplication.instance()
    german = German()
    app.installTranslator(german)
    QTest.qWait(300)
    try:
        for text in ("zwirbel", "quarkle", "quarkles", "zwirbel quarkle", "bearbeitet"):
            rows = FreeCADGui.searchCommands(text)
            check("in another language, '%s' finds it, once" % text,
                  names(rows) == ["Probe_Quarkle"], names(rows))
        check("what has no translation keeps its text",
              FreeCADGui.searchCommands("Std_SelectAll")[0]["title"] == "Select All",
              FreeCADGui.searchCommands("Std_SelectAll"))
        check("its title is in that language", FreeCADGui.searchCommands("quarkle")[0]["title"]
              == "Das Zwirbel bearbeiten", FreeCADGui.searchCommands("quarkle"))
        FreeCADGui.runCommand("Std_OmniSearch")
        QTest.qWait(600)
        edit = next(w for w in app.allWidgets() if w.objectName() == "OmniSearchEdit")
        edit.setText("/cmd quarkle")
        edit.textEdited.emit("/cmd quarkle")
        QTest.qWait(600)
        view = next((w for w in app.topLevelWidgets()
                     if isinstance(w, QtWidgets.QAbstractItemView) and w.isVisible()), None)
        check("the box's list has it by the English word, once",
              view is not None and view.model().rowCount() == 1,
              None if view is None else view.model().rowCount())
        next(w for w in app.allWidgets() if w.objectName() == "OmniSearchBox").hide()
        QTest.qWait(600)
    finally:
        app.removeTranslator(german)
        QTest.qWait(300)


def resolved(document="Asked", object="", subname="", view="", property="", path=""):
    return {"document": document, "object": object, "subname": subname, "view": view,
            "property": property, "path": path}


def resolving():
    cases = {
        "Box": resolved(object="Box"),
        "Box.Length": resolved(object="Box", property="Length", path="Length"),
        "Box.Placement.Base.x": resolved(object="Box", property="Placement",
                                         path="Placement.Base.x"),
        "<<My box>>": resolved(object="Box"),
        "Asked#Box": resolved(object="Box"),
        "Box.ViewObject.Transparency": resolved(object="Box", property="Transparency",
                                                path="ViewObject.Transparency"),
        "Group.Box": resolved(object="Group", subname="Box."),
        "#.Comment": resolved(property="Comment", path="Comment"),
        "NoSuchThing": None,
        "Box.NoSuchProperty": None,
        ".Length": None,
        "": None,
    }
    for text, expected in cases.items():
        got = FreeCADGui.resolveName(text)
        check("'%s' names what it should" % text, got == expected, got)
    got = FreeCADGui.resolveName("#.ActiveView.DrawStyle")
    check("a property of the active view, by the view's own name", got is not None
          and got["view"].startswith("View") and got["property"] == "DrawStyle"
          and got["object"] == "", got)


def in_another_document():
    """Not among those that must change nothing: a second document does"""
    other = FreeCAD.newDocument("Other")
    other.addObject("App::FeaturePython", "Thing")
    check("in the document named", FreeCADGui.resolveName("Thing", document="Other")
          == resolved("Other", object="Thing"))
    FreeCAD.setActiveDocument("Asked")
    check("not in another one", FreeCADGui.resolveName("Thing") is None)
    try:
        FreeCADGui.resolveName("Thing", "Nowhere")
        check("a document that is not open is an error", False)
    except NameError as e:
        check("a document that is not open is an error", "Nowhere" in str(e), str(e))
    FreeCAD.closeDocument("Other")
    FreeCAD.setActiveDocument("Asked")


def while_loading():
    """A view asked about is not made for it: asked twice, None twice"""
    param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
    param.SetBool("ProgressiveLoad", True)
    doc = FreeCAD.newDocument("Many")
    for i in range(300):
        doc.addObject("Part::Box", "Many%d" % i)
    doc.recompute()
    path = os.path.join(OUT, "many.FCStd")
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    doc = FreeCAD.openDocument(path)
    text = "%s.ViewObject.Transparency" % doc.Objects[-1].Name
    got = [FreeCADGui.resolveName(text, doc.Name) for _ in range(2)]
    object_ = FreeCADGui.resolveName(doc.Objects[-1].Name + ".Length", doc.Name)
    check("a view not loaded yet is None, and stays so", got == [None, None], got)
    check("the object itself is there", object_ is not None, object_)
    for _ in range(100):
        QTest.qWait(200)
        got = FreeCADGui.resolveName(text, doc.Name)
        if got:
            break
    check("loaded, it is named", got is not None
          and got["path"] == "ViewObject.Transparency", got)
    FreeCAD.closeDocument(doc.Name)
    FreeCAD.setActiveDocument("Asked")


def the_tool():
    from freecad.mcp_console import server

    ask = server._omni_search
    r = ask("/cmd quarkle")
    check("the tool finds a command", r["kind"] == "cmd" and names(r["matches"]) == ["Probe_Quarkle"]
          and r["total"] == 1 and not r["truncated"] and r["resolved"] is None, r)
    r = ask("/cmd ", limit=5)
    check("rows left out are said", len(r["matches"]) == 5 and r["truncated"]
          and r["total"] == len(FreeCADGui.Command.listAll()), (len(r["matches"]), r["total"]))
    del ASKED[:]
    r = ask("/cmd quarkle", active=True)
    check("active of a row returned", r["matches"][0].get("active") is True, r["matches"])
    del ASKED[:]
    ask("/cmd ", limit=0, active=True)
    check("of those returned alone", ASKED == [], len(ASKED))
    r = ask("/key ctrl+shift+f7")
    check("a command by its shortcut", r["kind"] == "key"
          and names(r["matches"]) == ["Probe_Quarkle"], r)
    r = ask("/param autosave")
    check("a setting", r["kind"] == "param" and r["matches"] and all(
        set(m) == {"path", "title", "type", "default", "doc"} for m in r["matches"]),
        r["matches"][:1])
    for text in ("Box", "/Box", "/ Box"):
        r = ask(text)
        check("'%s': what it names, and the others with the word" % text,
              r["kind"] == "object" and r["resolved"] == resolved(object="Box")
              and names(r["matches"]) == ["Box", "Box001"], r)
    r = ask("/Box.Length")
    check("a property is resolved", r["resolved"] is not None
          and r["resolved"]["path"] == "Length", r)
    for text in ("/error", "/error ", "/error broken", "/error Asked#Broken"):
        r = ask(text)
        check("'%s': the object in error" % text, r["kind"] == "error"
              and names(r["matches"]) == ["Broken"] and "on purpose" in r["matches"][0]["error"], r)
    check("'/error Box': none", ask("/error Box")["matches"] == [])
    r = ask("/")
    check("a slash alone: the modes", r["kind"] == "choose"
          and [m["prefix"] for m in r["matches"]] == ["/ ", "/cmd ", "/param ", "/key ", "/error "],
          r)
    r = ask("/b")
    check("what begins no mode is an object", r["kind"] == "object", r["kind"])


def odd_texts():
    """Whatever is asked: an answer or a Python error, and the program goes on"""
    from freecad.mcp_console import server

    long = "x" * 10000
    texts = (long, long + "." + long, "." * 10000, "#" * 10000, "<" * 10000, "<<" + long,
             "(" * 10000, "Box." * 2500, "Box\0Length", "\0", "\ud800", "\n\t ", "<<>>", "#.",
             "#.ActiveView.", "Box[", "Box.Placement[99999999999999999999]", "Nowhere#Box", "%s%n",
             "Box.Length;1/0", "$" * 50)
    ask = {
        "searchCommands": lambda t: FreeCADGui.searchCommands(t),
        "resolveName": lambda t: [] if FreeCADGui.resolveName(t) is None else ["a name"],
        "searchObjects": lambda t: FreeCAD.searchObjects(t),
        "listErrors of a document": lambda t: FreeCAD.listErrors(t),
        "searchObjects in a document": lambda t: FreeCAD.searchObjects("", t),
        "the tool, /cmd": lambda t: server._omni_search("/cmd " + t)["matches"],
        "the tool, /key": lambda t: server._omni_search("/key " + t)["matches"],
        "the tool, /param": lambda t: server._omni_search("/param " + t)["matches"],
        "the tool, /error": lambda t: server._omni_search("/error " + t)["matches"],
        "the tool": lambda t: server._omni_search(t)["matches"],
    }
    # blanks alone are no word: they ask for everything
    everything = {"\n\t "}
    for name, call in ask.items():
        found = []
        for text in texts:
            try:
                rows = call(text)
            except (ValueError, NameError, UnicodeError):
                continue
            if rows and text not in everything:
                found.append((text[:12], len(rows)))
        check("%s: odd texts find nothing" % name, found == [], found)


class Fails:
    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, _obj):
        raise RuntimeError("it fails on purpose")

    def dumps(self):
        return None

    def loads(self, _state):
        return None


def seconds(call):
    began = time.perf_counter()
    call()
    return time.perf_counter() - began


def run():
    try:
        check("with no document open nothing is named", FreeCADGui.resolveName("Box") is None)
        FreeCADGui.addCommand("Probe_Quarkle", Tool())
        doc = FreeCAD.newDocument("Asked")
        doc.UndoMode = 1
        doc.openTransaction("made")
        box = doc.addObject("Part::Box", "Box")
        box.Label = "My box"
        doc.addObject("Part::Box", "Box")
        doc.addObject("App::Part", "Group").addObject(box)
        Fails(doc.addObject("App::FeaturePython", "Broken"))
        doc.recompute()
        doc.commitTransaction()
        FreeCADGui.Selection.addSelection(doc.Name, "Box", "Face1")
        QTest.qWait(800)
        doc.saveAs(os.path.join(OUT, "asked.FCStd"))
        check("the document is as saved", not FreeCADGui.activeDocument().Modified)
        before = state()
        for part in (commands, resolving, the_tool, odd_texts):
            part()
            after = state()
            check("%s: nothing is changed by it" % part.__name__, after == before,
                  {k: (before[k], after[k]) for k in before if before[k] != after[k]})
        in_another_document()
        in_german()
        while_loading()
        for active in (False, True):
            took = sorted(seconds(lambda: FreeCADGui.searchCommands("", active)) for _ in range(5))
            note("INFO all %d commands, active %s: %.1f ms (%.1f to %.1f)"
                 % (len(FreeCADGui.Command.listAll()), active, took[2] * 1000, took[0] * 1000,
                    took[-1] * 1000))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
