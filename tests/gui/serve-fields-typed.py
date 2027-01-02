"""A number typed into a panel in a browser is read by the program's own field
(register 1736).

The page read it itself: it took the first number and dropped the rest. With
English numbers 1,5 was 15, 2 in was 2 mm, 1/2 in was 1 mm and 10 mm + 5 mm was
10 mm, without a word.

alice, served with PerViewEdit on, has Pad1 in edit in a panel of her own, on a
page the desktop does not show; three more fields are put into it. She types as
the page does, with the request "typed". Claims, for a length, the older field,
Qt's own number field and the one for whole numbers:
  1. what is typed is what the desktop's field makes of it: units, a sum;
  2. the other decimal sign is refused: the value stays, the text stays, and the
     model has the sentence, for the page to show;
  3. OK of the panel does not go through then, and Cancel does;
  4. typed anew, the sentence is gone;
  5. with German numbers the same the other way round.
"""
import json
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

import serve_pd_multi_user as m
from serve_pd_multi_user import ALICE, User, check, does, settle, field_under, own_panel

GENERAL = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")


def state_of(field):
    return FreeCADGui.FormWidgets.snapshot(field)["state"]


def told(user, field, since):
    """What her page was sent of the field from then on: what it can show"""
    user.ws.drain(0.3)
    got = {}
    for text in user.ws.pushes[since:]:
        try:
            frame = json.loads(text)
        except ValueError:
            continue
        if frame.get("id") == field and frame.get("method") == "update":
            got.update(frame.get("content") or {})
    return got


class Typist:
    def __init__(self, user, root, name, form, prop):
        self.user, self.name, self.form, self.prop = user, name, form, prop
        self.field = field_under(root, name)

    @property
    def widget(self):
        """Looked up anew: a wrapper kept goes with the loader that made the widget"""
        return self.form.findChild(QtWidgets.QWidget, self.name)

    def value(self):
        v = self.widget.property(self.prop)
        return round(getattr(v, "Value", v), 6)

    def type(self, text):
        mark = len(self.user.ws.pushes)
        self.was_red = bool(state_of(self.field).get("q_refusal"))
        reply = does(self.user, "widgets.custom",
                     {"target": self.field, "content": {"event": "typed", "args": [text]}})
        settle(500)
        self.told = told(self.user, self.field, mark)
        return bool(reply and reply.get("ok"))

    def takes(self, text, expected):
        sent = self.type(text)
        says = state_of(self.field).get("q_refusal")
        check("%s: %s is %s" % (self.name, text, expected),
              sent and self.value() == expected and says == "", (self.value(), says))
        if self.was_red:
            check("%s: %s, and she is told that nothing is wrong any more" % (self.name, text),
                  self.told.get("q_refusal") == "", self.told)

    def refuses(self, text, says):
        before = self.value()
        sent = self.type(text)
        got = state_of(self.field).get("q_refusal") or ""
        check("%s: %s is refused, and why" % (self.name, text),
              sent and self.value() == before and says in got, (before, self.value(), got))
        check("%s: %s, and her page is told why" % (self.name, text),
              got and self.told.get("q_refusal") == got, self.told)
        edit = self.widget if isinstance(self.widget, QtWidgets.QLineEdit) \
            else self.widget.findChild(QtWidgets.QLineEdit)
        check("%s: the text stays as it was typed" % self.name, edit.text() == text, edit.text())


def into(form, kind, name, prop, value):
    widget = FreeCADGui.UiLoader().createWidget(kind, form)
    widget.setObjectName(name)
    if kind.startswith("Gui::"):
        widget.setProperty("unit", "mm")
        value = FreeCAD.Units.Quantity(value, FreeCAD.Units.Length)
    else:
        widget.setRange(0, 1000)
    widget.setProperty(prop, value)
    form.layout().addWidget(widget)


def steps(alice, root, pad):
    form = [w for w in QtWidgets.QApplication.allWidgets() if w.objectName() == "lengthEdit"][0]
    page = form.parentWidget()
    made = [("lengthEdit", "value")]
    for kind, name, prop, value in (("Gui::InputField", "older", "quantity", 7.0),
                                    ("QDoubleSpinBox", "plain", "value", 7.0),
                                    ("QSpinBox", "whole", "value", 7)):
        into(page, kind, name, prop, value)
        made.append((name, prop))
    settle(1500)
    fields = {name: Typist(alice, root, name, page, prop) for name, prop in made}
    if not check("the four fields are in her panel", all(f.field for f in fields.values()),
                 {n: f.field for n, f in fields.items()}):
        return
    check("on a page the desktop does not show", not form.isVisible())
    for name in ("lengthEdit", "older"):
        f = fields[name]
        f.takes("12.5", 12.5)
        f.takes("2 in", 50.8)
        f.takes("1/2 in", 12.7)
        f.takes("10 mm + 5 mm", 15.0)
        f.refuses("1,5", "1.5")
        f.takes("1.5", 1.5)
    check("the pad has the length typed", abs(pad.Length.Value - 1.5) < 1e-9, pad.Length.Value)
    fields["plain"].takes("12.5", 12.5)
    fields["plain"].refuses("1,5", "1.5")
    fields["plain"].takes("3", 3.0)
    fields["whole"].takes("12", 12)
    fields["whole"].refuses("1,5", "")
    fields["whole"].takes("3", 3)

    fields["lengthEdit"].refuses("2,5", "2.5")
    does(alice, "widgets.custom", {"target": root, "content": {"event": "accept"}})
    settle(1500)
    check("OK with a field that refuses its text: the panel stays",
          own_panel(alice) == root and abs(pad.Length.Value - 1.5) < 1e-9, pad.Length.Value)

    GENERAL.SetString("Language", "German")
    settle(1500)
    fields["lengthEdit"].takes("1,5", 1.5)
    fields["lengthEdit"].refuses("1.5", "1,5")
    fields["plain"].takes("2,5", 2.5)
    fields["plain"].refuses("1.5", "1,5")
    does(alice, "widgets.custom", {"target": root, "content": {"event": "reject"}})
    settle(1500)
    check("Cancel closes it all the same", own_panel(alice) != root)
    check("and the pad is as it was", abs(pad.Length.Value - 15) < 1e-9, pad.Length.Value)


def run():
    users = []
    try:
        m.state["log"] = m.DOCP.GetInt("TransactionLog", 2)
        m.VIEW.SetBool("PerViewEdit", True)
        m.PART.SetBool("PreviewOnEdit", True)
        GENERAL.SetString("Language", "English")
        GENERAL.SetInt("UseLocaleFormatting", 1)
        settle(500)
        doc = FreeCAD.newDocument("FieldsTyped")
        body = doc.addObject("PartDesign::Body", "Body")
        pad = body.newObject("PartDesign::Pad", "Pad1")
        pad.Profile = m.rectangle(body, "Sketch1", 0, 0, 10, 0)
        pad.Length = 15
        doc.recompute()
        doc.saveAs(os.path.join(m.made_temp(prefix="fc-fields-typed-"), "p.TStd"))
        settle(1000)
        port = m.free_port()
        if not check("the document is served", FreeCADGui.serveDocument(doc, port)):
            return
        FreeCADGui.serveSetGrants([{"identity": ALICE, "access": 0}, {"access": 1}])
        alice = User(port, "alice", ALICE)
        users = [alice]
        alice.start()
        does(alice, "join")
        entered = does(alice, "edit", {"obj": "Pad1"})
        root = own_panel(alice)
        if check("alice's Pad1 in edit, her own panel", (entered or {}).get("ok") and root,
                 (entered, root)):
            steps(alice, root, pad)
    except Exception:
        m.note("FAIL run:\n" + traceback.format_exc())
    finally:
        for u in users:
            u.jobs.put(("stop", None))
        m.finish()


QtCore.QTimer.singleShot(1500, run)
