"""An expression that reads another object's view property follows it on
the next recompute, and the object read from is not recomputed for it.

g1pro, 2026-12-07: Reader.setExpression('Seen', 'Box.ViewObject.Transparency')
read 40 right; after Box.ViewObject.Transparency = 15 and doc.recompute()
neither object was touched and Seen stayed 40. Three things kept it there:
ViewObject is an Output property, so the touch every view change gives it
(ViewProviderDocumentObject::onChanged) never touched Box; dependents are
only reached through an object that recomputed; and the reference was
recorded as one on all of Box, through the ViewObject pseudo-property,
rather than on Box.ViewObject. Now the reference is recorded on
Box.ViewObject, and a view change touches the objects that read it that
way -- not Box, whose execute a colour has no business re-running.

The whole-object record broke hiddenref() too, since 1257cdee5f made
ViewObject a pseudo-property: a hidden reference to a whole object is
filed under "Doc#Box." and looked up as "Doc#Box", so it never fired. On
the ViewObject property it is filed and looked up as "Doc#Box.ViewObject",
as it was before.

Claims:
- a plain reference to Box's view property follows it on recompute;
- before that recompute the reader is touched and Box is not, and the
  recompute does not execute Box;
- a view change on an object nobody reads touches and executes nothing;
- hiddenref() follows at once, without a recompute (its reader is touched
  as any object whose property is written).
"""
import os
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool(
    "AutoSaveEnabled", False)

EXECUTED = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


class Counted:
    """A shape feature that counts its executes."""

    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        EXECUTED[obj.Name] = EXECUTED.get(obj.Name, 0) + 1
        obj.Shape = Part.makeBox(10, 10, 10)

    def dumps(self):
        return None

    def loads(self, state):
        return None


def counted(doc, name):
    obj = doc.addObject("Part::FeaturePython", name)
    Counted(obj)
    return obj


def reader(doc, name):
    obj = doc.addObject("App::FeaturePython", name)
    obj.addProperty("App::PropertyFloat", "Seen", "Test", "the value read")
    return obj


def touched(doc):
    return sorted(o.Name for o in doc.Objects if "Touched" in o.State)


def run():
    doc = FreeCAD.newDocument("ViewObjectExpression")
    box = counted(doc, "Box")
    other = counted(doc, "Other")
    plain = reader(doc, "Reader")
    hidden = reader(doc, "Hidden")
    doc.recompute()
    box.ViewObject.Transparency = 40
    plain.setExpression("Seen", "Box.ViewObject.Transparency")
    hidden.setExpression("Seen", "hiddenref(Box.ViewObject.Transparency)")
    doc.recompute()
    check("a plain reference reads Box's transparency", plain.Seen == 40, plain.Seen)
    check("hiddenref() reads Box's transparency", hidden.Seen == 40, hidden.Seen)

    before = dict(EXECUTED)
    box.ViewObject.Transparency = 15
    check("hiddenref() follows the change at once, without a recompute",
          hidden.Seen == 15, hidden.Seen)
    check("the change touches the readers, not Box",
          touched(doc) == ["Hidden", "Reader"], touched(doc))
    doc.recompute()
    check("the plain reference follows on recompute", plain.Seen == 15, plain.Seen)
    check("the recompute does not execute Box", EXECUTED == before,
          "%s -> %s" % (before, EXECUTED))
    check("nothing is left touched", touched(doc) == [], touched(doc))

    before = dict(EXECUTED)
    other.ViewObject.Transparency = 60
    check("a view change on an object nobody reads touches nothing",
          touched(doc) == [], touched(doc))
    doc.recompute()
    check("and executes nothing", EXECUTED == before, "%s -> %s" % (before, EXECUTED))
    check("the readers keep their values", (plain.Seen, hidden.Seen) == (15, 15),
          (plain.Seen, hidden.Seen))

    # a data change on Box still reaches the plain reader as it always did
    before = dict(EXECUTED)
    box.touch()
    doc.recompute()
    check("a data change on Box still recomputes Box",
          EXECUTED.get("Box", 0) == before.get("Box", 0) + 1, EXECUTED)


def main():
    try:
        run()
    except Exception:  # pylint: disable=broad-except
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1000, main)
