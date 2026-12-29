# SPDX-License-Identifier: LGPL-2.1-or-later
# ***************************************************************************
# *   Copyright (c) 2026 FreeCAD Project Association                        *
# *                                                                         *
# *   This file is part of FreeCAD.                                         *
# *                                                                         *
# *   FreeCAD is free software: you can redistribute it and/or modify it    *
# *   under the terms of the GNU Lesser General Public License as           *
# *   published by the Free Software Foundation, either version 2.1 of the  *
# *   License, or (at your option) any later version.                       *
# *                                                                         *
# *   FreeCAD is distributed in the hope that it will be useful, but        *
# *   WITHOUT ANY WARRANTY; without even the implied warranty of            *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU     *
# *   Lesser General Public License for more details.                       *
# *                                                                         *
# *   You should have received a copy of the GNU Lesser General Public      *
# *   License along with FreeCAD. If not, see                               *
# *   <https://www.gnu.org/licenses/>.                                      *
# *                                                                         *
# ***************************************************************************
"""The host file and code chokepoints (F1, docs/Sandbox.md 7.14 and 7.29).

A guest's `Gui.runCommand(name, index)` runs ANY host command under the
single `gui` permission, and some host commands read a file or run code
from one with no picker -- so a session or an addon reached host Python
and host files by name.  The answer is not a list of command names (the
pre-sandbox trap) but a check inside the PRIMITIVE each of them ends up
calling, keyed on the scope stack: `fs.read` at the file readers,
`fs.write` at the writers, `host.exec` at `MacroManager::run` and the
`runFile` seam under it.

What this gate pins, command by command:
  - `Std_DlgMacroExecuteDirect` from the guest runs the editor's macro
    through `MacroManager::run`: refused as `host.exec`, the macro's
    side effect absent, one audit line naming the path.  A session grant
    for that path lets the same command run, and the side effect lands.
  - `Std_RecentFiles` from the guest opens a recent file with no picker:
    refused as `fs.read`, the document not opened.
  - `Std_Open` from the guest, with this gate's timer choosing a path in
    the HOST picker, opens it: the dialog ran inside the guest's scope,
    so the path the user chose is blessed and passes with no grant.
    That is what keeps consent a capability rather than a list.
  - a DOCUMENT principal resolves all three to deny, and the catalog
    does not offer to lift it (the C++ suite pins not-promptable).
  - the document's own file is the one it was read from or last saved to:
    a save to any other is `fs.write`, as saveAs() to it is, and the file
    is left as it was.
  - what says where a document lives -- FileName, TransientDir, Uid -- and
    the picture its file takes in, ThumbnailFile, are read only in the
    sandbox, by whatever call they are written.  A save, an open and a new
    document allowed there still set them.
  - a save from the guest whose file another process has written since
    brings that in from a copy the program makes of it: the copy is read
    with no grant (register 1344), and nothing else is -- a file the
    copy's content links to is refused, and so is the copy's own path
    when the guest asks for it.
  - a file given to a property that takes it into the document, or that
    names it to be read later, is `fs.read` of the guest that gives it.
  - the same calls made by this test itself -- host code under no
    principal -- are unchanged: no refusal, no prompt, no audit line.

Needs the GUI: run it through scripts/sandbox-gui-gate.py under Xvfb.
Skips headless, on a build without the sandbox host, and when the image
cannot boot."""

import os
import shutil
import sys
import tempfile
import time
import unittest
import zipfile

import FreeCAD

PARAMS = "User parameter:BaseApp/Preferences/Expression/Sandbox"


def names(pending, path):
    """Whether a pending row is about `path`.  The row's target is the
    stored form, links resolved (/var/... is /private/var/... on macOS,
    and every mkdtemp path is under it), and `shown` is the spelling it
    was asked for by: a test that looked for its own spelling in the
    target alone would never find the row, and its "nothing pending"
    would hold whatever was pending."""
    return os.path.realpath(path) in pending["target"] or path in pending.get("shown", "")
RECENT_FILES = "User parameter:BaseApp/Preferences/RecentFiles"

# A host command that THROWS while it runs through the guest's
# `gui.cmd.run` used to stall these four cases.  Named under gdb
# 2026-09-17: the throw was not unwinding at all -- Command::_invoke
# caught it and popped a modal QMessageBox (Command.cpp:666) inside the
# op.  Two distinct things were wrong.  The refusal was SWALLOWED, so
# gui.cmd.run replied ok(true) and the guest was told a refused command
# had run -- true whether or not anyone answers the dialog.  And under
# Xvfb nobody answers, so the run also sat.  _invoke now rethrows while
# a principal scope is active.  A modal a command raises as its normal
# work is untouched: test_d drives Std_Open's picker on purpose.

# The guest side: a command whose Activated runs one named task as the
# SESSION principal -- the principal that, before F1, reached host files
# and host Python by command name.
GUEST = r'''
import FreeCAD
import FreeCADGui
import _fcx

App = FreeCAD

params = {}
results = {}
errors = {}


def _err(e):
    return "%s: %s" % (type(e).__name__, e)


class Probe:
    """A guest command: its Activated runs as the session principal."""

    def __init__(self):
        self.task = None

    def GetResources(self):
        return {"MenuText": "Fcx host files probe", "ToolTip": "probe"}

    def Activated(self):
        task, self.task = self.task, None
        try:
            results[task] = TASKS[task](self)
        except Exception as e:
            errors[task] = _err(e)

    def IsActive(self):
        return True


probe = Probe()
FreeCADGui.addCommand("Fcx_HostFilesProbe", probe)


def run(task):
    """Arm `task` for the next activation (the host runs the command)."""
    probe.task = task
    errors.pop(task, None)
    results.pop(task, None)


def _run_command(name, index=None):
    """Run a host command by name and say how it went.  A command's own
    error handling may swallow the refusal, so the gate judges by effect
    and by the audit line as well as by this."""
    try:
        if index is None:
            FreeCADGui.runCommand(name)
        else:
            FreeCADGui.runCommand(name, index)
    except Exception as e:
        return _err(e)
    return "ran"


def t_macro_direct(cmd):
    """Std_DlgMacroExecuteDirect: the editor's macro file, run through
    the macro manager.  No picker, so nothing is blessed."""
    return _run_command("Std_DlgMacroExecuteDirect")


def t_recent_file(cmd):
    """Std_RecentFiles: a recent file opened by index.  No picker."""
    return _run_command("Std_RecentFiles", 0)


def t_open_picked(cmd):
    """Std_Open: the HOST's picker runs inside this guest's scope, so
    the path the user chooses there is blessed and opens."""
    return _run_command("Std_Open")


def t_names(cmd):
    """params["name"] of the active document written to params["value"] by
    every call that writes a property; what each answered."""
    doc = FreeCAD.ActiveDocument
    name, value = params["name"], params["value"]
    said = {}

    def attempt(how, call):
        try:
            call()
            said[how] = "done"
        except Exception as e:
            said[how] = _err(e)

    def status():
        doc.setPropertyStatus(name, ["-ReadOnly", "-Immutable"])
        setattr(doc, name, value)

    def expression():
        doc.setExpression(name, "<<%s>>" % value)
        doc.recompute()

    def content():
        doc.restorePropertyContent(name, params["content"])

    def step():
        doc.openTransaction("names")
        try:
            setattr(doc, name, value)
        finally:
            doc.commitTransaction()

    attempt("attribute", lambda: setattr(doc, name, value))
    attempt("status", status)
    attempt("expression", expression)
    attempt("content", content)
    attempt("step", step)
    attempt("undo", lambda: FreeCADGui.runCommand("Std_Undo"))
    attempt("redo", lambda: FreeCADGui.runCommand("Std_Redo"))
    return said


def t_take_files(cmd):
    """params["name"] given to a property that takes the file in, and to one
    that names it; what each answered."""
    owner = FreeCAD.ActiveDocument.getObject("Owner")
    said = {}
    for prop, value in (
        ("Included", params["name"]),
        ("Included", (params["name"], "renamed.txt")),
        ("Named", params["name"]),
    ):
        try:
            setattr(owner, prop, value)
            said.setdefault(prop, []).append("done")
        except Exception as e:
            said.setdefault(prop, []).append(_err(e))
    return said


def t_list_files(cmd):
    """params["name"] listed as a file of the VRML object's scene."""
    try:
        FreeCAD.ActiveDocument.getObject("Scene").Urls = [params["name"]]
    except Exception as e:
        return _err(e)
    return "listed"


def t_library(cmd):
    """A folder named by the document's own LibraryPaths, and a link to a
    file in it."""
    doc = FreeCAD.ActiveDocument
    said = []
    try:
        doc.LibraryPaths = {"FcxLib": params["folder"]}
        said.append("named")
        doc.getObject("Owner").Linked = (params["name"], "Hidden")
        said.append("linked")
    except Exception as e:
        said.append(_err(e))
    return said


def t_load(cmd):
    try:
        FreeCAD.ActiveDocument.load(params["name"])
    except Exception as e:
        return _err(e)
    return "loaded"


def t_new_and_save(cmd):
    """A new document, and the active one saved: both allowed."""
    name = FreeCAD.ActiveDocument.Name
    try:
        made = FreeCAD.newDocument("SandboxHostFilesNew")
        said = [made.TransientDir, made.Uid]
        FreeCAD.closeDocument(made.Name)
        FreeCAD.setActiveDocument(name)
        FreeCAD.ActiveDocument.save()
    except Exception as e:
        return _err(e)
    return said


def t_save(cmd):
    """The active document written to its own file."""
    try:
        FreeCAD.ActiveDocument.save()
    except Exception as e:
        return _err(e)
    return "saved"


def t_undo(cmd):
    return _run_command("Std_Undo")


def t_save_as_picked(cmd):
    """Std_SaveAs: the path is the user's, chosen in the host's picker."""
    return _run_command("Std_SaveAs")


TASKS = {
    "undo": t_undo,
    "save_as_picked": t_save_as_picked,
    "save": t_save,
    "names": t_names,
    "load": t_load,
    "take_files": t_take_files,
    "library": t_library,
    "list_files": t_list_files,
    "new_and_save": t_new_and_save,
    "macro_direct": t_macro_direct,
    "recent_file": t_recent_file,
    "open_picked": t_open_picked,
}
'''

MACRO = """\
import FreeCAD

FreeCAD.ParamGet("User parameter:BaseApp/Preferences/FcxHostFiles").SetString(
    "MacroRan", "yes")
"""


def mark(what):
    """Say where the run is, flushed, so a hang names its own step: the
    case line unittest prints only lands once the case AND its teardown
    are done, which is no help when one of them blocks."""
    sys.stderr.write("SandboxHostFiles: %s\n" % what)
    sys.stderr.flush()


class SandboxHostFilesTest(unittest.TestCase):
    def setUp(self):
        if not FreeCAD.GuiUp:
            self.skipTest("needs the GUI")
        info = FreeCAD.ExpressionSandbox.imageInfo()
        if not info["host"]:
            self.skipTest("this build has no sandbox host")
        self.S = FreeCAD.ExpressionSandbox
        self.Sec = FreeCAD.ExpressionSecurity
        if not self.Sec.enforced():
            self.skipTest("expression permission enforcement is off")
        params = FreeCAD.ParamGet(PARAMS)
        self._routing = params.GetBool("Evaluate", True)
        params.SetBool("Evaluate", True)
        self.S.setRouting(True)
        if not self.S.available():
            params.SetBool("Evaluate", self._routing)
            self.skipTest("the sandbox image did not boot")
        self.opts = self.S.OptionCallFrame | self.S.OptionPythonMode
        self.tmp = tempfile.mkdtemp(prefix="fcx-hostfiles-")
        self.granted = []
        self.marker_grp = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/FcxHostFiles")
        self.clear_marker()
        # a macro whose only job is to leave a mark the host can see
        self.macro = os.path.join(self.tmp, "fcx_hostfiles.FCMacro")
        with open(self.macro, "w", encoding="utf-8") as f:
            f.write(MACRO)
        # a document for the guest to be asked to open, and an owner for
        # the document-principal reads
        self.doc = FreeCAD.newDocument("SandboxHostFilesA")
        self.owner = self.doc.addObject("App::FeaturePython", "Owner")
        self.doc.recompute()
        self.target = os.path.join(self.tmp, "target.FCStd")
        self.doc.saveAs(self.target)
        self.audit_mark = len(self.audit_lines())
        try:
            self.guest(
                "fcx_hostfiles.params.clear()\n"
                "fcx_hostfiles.results.clear()\n"
                "fcx_hostfiles.errors.clear()\n",
                session=True,
            )
        except Exception:
            self.S.exec(GUEST, "fcx_hostfiles")
        self.settle()

    def tearDown(self):
        mark("tearDown: start")
        for principal, perm, target in self.granted:
            self.Sec.revoke(principal, perm, target)
            self.Sec.clearPending(principal, perm, target)
        self.Sec.clearOnce()
        # close whatever a case opened, editors included
        for name in list(FreeCAD.listDocuments()):
            if name.startswith("SandboxHostFiles") or name.startswith("target"):
                FreeCAD.closeDocument(name)
        self.close_editors()
        self.clear_marker()
        FreeCAD.ParamGet(PARAMS).SetBool("Evaluate", self._routing)
        shutil.rmtree(self.tmp, ignore_errors=True)
        self.settle()
        mark("tearDown: done")

    # ---- harness ------------------------------------------------------

    def clear_marker(self):
        """Drop the macro's mark; RemString on an unset key is fine, but
        the group may not exist at all on a fresh user home."""
        try:
            self.marker_grp.RemString("MacroRan")
        except Exception:
            pass

    def marker(self):
        """What the macro left, or "" when it did not run."""
        return self.marker_grp.GetString("MacroRan", "")

    def guest(self, expr, module="fcx_hostfiles", session=False):
        if session:
            return self.S.exec("import %s\n%s" % (module, expr))
        return self.S.evaluate(self.owner, "import %s; %s" % (module, expr), self.opts)

    def read(self, expr):
        self.guest("fcx_hostfiles.results['_r'] = %s" % expr, session=True)
        return self.guest("fcx_hostfiles.results['_r']")

    def activate(self, task, read=True):
        """Arm `task` and run the guest command from the host: its
        Activated is the session principal.

        There is deliberately no modal watchdog here.  A repeating timer
        that truth-tested and rejected whatever widget was modal
        segfaulted the process (a SIGSEGV under QObject::event, inside
        shiboken's import hook, on a widget already being destroyed):
        the cure was worse than the hang.  The one case that raises a
        modal on purpose answers it in drive(); anything else that
        blocks is caught by the gate script's own timeout, which reports
        it instead of hiding it."""
        import FreeCADGui

        mark("activate(%s): arming" % task)
        self.guest("fcx_hostfiles.run(%r)" % task, session=True)
        mark("activate(%s): running the guest command" % task)
        FreeCADGui.runCommand("Fcx_HostFilesProbe")
        mark("activate(%s): command returned" % task)
        self.settle()
        mark("activate(%s): settled" % task)
        if not read:
            return None
        got = self.outcome(task)
        mark("activate(%s): read back" % task)
        return got

    def outcome(self, task, context=""):
        err = self.read("fcx_hostfiles.errors.get(%r)" % task)
        self.assertIsNone(err, "task %s raised in the guest: %s%s" % (task, err, context))
        return self.read("fcx_hostfiles.results.get(%r)" % task)

    def drive(self, task, action, timeout=5.0, grace=25.0, read=True):
        """Run the guest's `task` while `action(dialog)` answers the host
        modal from a timer inside the nested loop.

        The poll keeps watching for the whole grace window even after it
        has given up answering: a modal that appears late must still be
        rejected, or the guest sits in that dialog's nested event loop
        until the gate script is killed and takes the run with it."""
        from PySide import QtCore, QtWidgets

        outcome = []
        t0 = time.perf_counter()

        def poll():
            w = QtWidgets.QApplication.activeModalWidget()
            elapsed = time.perf_counter() - t0
            if w is None or not w.isVisible():
                if elapsed >= timeout and not outcome:
                    outcome.append("no modal")
                if elapsed < timeout + grace:
                    QtCore.QTimer.singleShot(30, poll)
                return
            if outcome and outcome[0] == "no modal":
                # too late to answer, but it must not stay up
                w.reject()
                return
            try:
                action(w)
                outcome.append("ok")
            except Exception as e:
                outcome.append(repr(e))
                w.reject()

        QtCore.QTimer.singleShot(30, poll)
        # The action answers Qt's own dialog (QFileDialog's name field), so
        # the task gets Qt's own: a native one -- the NSSavePanel and
        # NSOpenPanel on macOS -- is no QWidget, nothing here can answer
        # it, and the run waits in it until the gate is killed.  Restored
        # after, whatever happened.
        attr = QtCore.Qt.ApplicationAttribute.AA_DontUseNativeDialogs
        was = QtCore.QCoreApplication.testAttribute(attr)
        QtCore.QCoreApplication.setAttribute(attr, True)
        try:
            self.activate(task, read=False)
        finally:
            QtCore.QCoreApplication.setAttribute(attr, was)
        if not read:
            # The read-back evaluates under self.owner, and a case that
            # closed its document has no live owner left: the evaluation
            # would fall back to the session and ask host.import for the
            # guest module.  Such a case judges by effect and audit.
            return outcome, None
        got = self.outcome(task, " (dialog drive: %s)" % outcome)
        return outcome, got

    @staticmethod
    def settle():
        from PySide import QtCore, QtWidgets

        for _ in range(100):
            QtWidgets.QApplication.processEvents()
            if QtWidgets.QApplication.overrideCursor() is None:
                return
            loop = QtCore.QEventLoop()
            QtCore.QTimer.singleShot(20, loop.quit)
            loop.exec()

    @staticmethod
    def close_editors():
        import FreeCADGui
        from PySide import QtCore, QtWidgets

        mw = FreeCADGui.getMainWindow()
        for sub in mw.findChildren(QtWidgets.QMdiSubWindow):
            mark("closing editor window %r" % sub.windowTitle())
            # a modified editor asks whether to save, and nothing would
            # answer it: drop the claim to the document first
            sub.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
            sub.close()
            mark("closed")

    @staticmethod
    def audit_lines():
        import json

        path = os.path.join(FreeCAD.getUserAppDataDir(), "security", "audit.log")
        if not os.path.exists(path):
            return []
        with open(path, "r", encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]

    def new_audit(self, permission=None, contains=None):
        """The audit lines this case added, optionally filtered."""
        out = []
        for line in self.audit_lines()[self.audit_mark :]:
            if permission is not None and line.get("permission") != permission:
                continue
            if contains is not None and contains not in line.get("target", ""):
                continue
            out.append(line)
        return out

    def grant(self, principal, permission, target, allow=True, scope="session"):
        self.Sec.grant(principal, permission, target, allow, scope)
        self.granted.append((principal, permission, target))

    def open_in_editor(self, path):
        """The host opens a macro in the editor (host code, no principal:
        this itself must not be refused).

        The editor's presence is checked through Qt, not by asking the
        view: there is no Python binding for the "has message" query, and
        sending "Run" from here would run the macro as HOST code -- the
        very thing this case must not do."""
        import FreeCADGui
        from PySide import QtWidgets

        FreeCADGui.open(path)
        self.settle()
        name = os.path.basename(path)
        titles = [
            sub.windowTitle()
            for sub in FreeCADGui.getMainWindow().findChildren(QtWidgets.QMdiSubWindow)
        ]
        self.assertTrue(
            any(name in (t or "") for t in titles),
            "the macro did not open in an editor window (windows: %r)" % titles,
        )

    # ---- 1. host code from a guest: host.exec --------------------------

    def test_a_macro_from_guest_refused(self):
        # Answer the session's decision up front, as a DENY.  The catalog
        # makes host.exec PROMPT for a session, and an unanswered prompt
        # is a question with nobody at the keyboard: this gate is about
        # whether the primitive stops the guest, not about the prompt UX,
        # so the answer is given and the refusal is what is measured.
        self.grant("session", "host.exec", self.macro, allow=False)
        self.open_in_editor(self.macro)
        got = self.activate("macro_direct")
        # the macro did not run: no mark, whatever the command reported
        self.assertEqual(self.marker(), "", "the guest ran a host macro file (got %r)" % got)
        lines = self.new_audit("host.exec", os.path.basename(self.macro))
        self.assertTrue(lines, "no host.exec audit line naming the macro; got %r" % got)
        self.assertEqual(lines[0]["principal"], "session")
        self.assertEqual(lines[0]["decision"], "deny")
        # Nothing is left pending, and that is the design: a pending row is
        # the PROMPT path's record for the panel (Runtime::check calls
        # addPending only when the decision is promptable), and this case
        # answered for the session up front with a deny.  The refusal is
        # measured by the effect and the audit line above.
        pend = [
            p
            for p in self.Sec.pending()
            if p["permission"] == "host.exec" and names(p, self.macro)
        ]
        self.assertFalse(pend, "an answered deny still queued a question: %r" % pend)

    def test_b_macro_runs_once_granted(self):
        self.open_in_editor(self.macro)
        self.activate("macro_direct")
        self.assertEqual(self.marker(), "")
        # the user answers for this path, this session
        self.grant("session", "host.exec", self.macro)
        self.activate("macro_direct")
        self.assertEqual(self.marker(), "yes", "a granted host.exec did not let the macro run")

    # ---- 2. a host file read from a guest: fs.read ---------------------

    def test_c_recent_file_from_guest_refused(self):
        # seed the recent list; the action observes its group and restores
        grp = FreeCAD.ParamGet(RECENT_FILES)
        grp.SetString("MRU0", self.target)
        grp.SetInt("RecentFiles", 20)
        self.settle()
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = None
        self.settle()
        opened_before = set(FreeCAD.listDocuments())
        got = self.activate("recent_file", read=False)
        self.settle()
        opened = set(FreeCAD.listDocuments()) - opened_before
        self.assertFalse(opened, "the guest opened a recent file: %r (%r)" % (opened, got))
        self.assertTrue(
            self.new_audit("fs.read", os.path.basename(self.target)),
            "no fs.read audit line naming the recent file",
        )

    # ---- 3. consent is a capability: a picked path passes --------------

    def test_d_open_picked_is_blessed(self):
        from PySide import QtWidgets

        FreeCAD.closeDocument(self.doc.Name)
        self.doc = None
        self.settle()

        def pick_it(w):
            self.assertIsInstance(w, QtWidgets.QFileDialog)
            edit = w.findChild(QtWidgets.QLineEdit, "fileNameEdit")
            self.assertIsNotNone(edit, "no file name field in the host picker")
            edit.setText(self.target)
            w.accept()

        outcome, got = self.drive("open_picked", pick_it, read=False)
        if outcome == ["no modal"]:
            self.skipTest("Std_Open showed no modal on this box")
        self.assertEqual(outcome, ["ok"], "driving the picker failed: %r" % outcome)
        self.settle()
        # the path the user chose in the guest's own nested modal opened,
        # with no grant of any kind
        # the document takes its name from the file it was saved as, not
        # from the name it carried when it was built
        self.assertIn("target", FreeCAD.listDocuments(), "a blessed path was refused (%r)" % got)
        self.assertFalse(
            [
                p
                for p in self.Sec.pending()
                if p["permission"] == "fs.read" and names(p, self.target)
            ],
            "a blessed path still asked for fs.read",
        )

    # ---- 4. a document principal, and host code ------------------------

    def test_e_document_principal_denied(self):
        principal = self.Sec.principalOf(self.doc.Name)
        for perm in ("fs.read", "fs.write", "host.exec"):
            self.assertEqual(
                self.Sec.resolve(principal, perm, self.target),
                "deny",
                "a document principal is not denied %s" % perm,
            )
            # the session and an addon are asked instead, naming the path
            self.assertEqual(self.Sec.resolve("session", perm, self.target), "prompt", perm)
            self.assertEqual(self.Sec.resolve("addon:Fcx", perm, self.target), "prompt", perm)

    def test_f_host_code_unchanged(self):
        """Host code runs under no principal, so none of this applies to
        it: the user's own click is not a sandbox guest."""
        import FreeCADGui

        mark = len(self.audit_lines())
        # open a macro in the editor, open a document, write one
        self.open_in_editor(self.macro)
        second = os.path.join(self.tmp, "second.FCStd")
        self.doc.saveAs(second)
        self.assertTrue(os.path.isfile(second))
        FreeCAD.closeDocument(self.doc.Name)
        self.doc = None
        reopened = FreeCAD.openDocument(second)
        self.assertIsNotNone(reopened)
        FreeCADGui.open(self.macro)
        self.settle()
        new = [
            line
            for line in self.audit_lines()[mark:]
            if line.get("permission") in ("fs.read", "fs.write", "host.exec")
        ]
        self.assertFalse(new, "host code was gated: %r" % new)

    # ---- 5. where a document lives is the program's to say -------------

    def write_names(self, name, value):
        """`name` of the document written in the sandbox by every call;
        what each said, the value being the one it had."""
        doc = self.doc
        was = str(getattr(doc, name))
        other = FreeCAD.newDocument("SandboxHostFilesValue")
        other_was = other.TransientDir
        other.setPropertyStatus(name, "-ReadOnly")
        setattr(other, name, value)
        content = bytes(other.dumpPropertyContent(name))
        if name != "TransientDir":
            FreeCAD.closeDocument(other.Name)
        else:
            # not closed with a folder that is not its own
            other.TransientDir = other_was
        self.guest(
            "fcx_hostfiles.params.update(name=%r, value=%r, content=%r)" % (name, value, content),
            session=True,
        )
        FreeCAD.setActiveDocument(doc.Name)
        said = self.activate("names")
        self.assertEqual(str(getattr(doc, name)), was, "%s was written: %r" % (name, said))
        self.assertNotEqual(said["attribute"], "done", said)
        self.assertTrue(self.new_audit("doc.write.self", name), said)
        return said

    def other_file(self):
        """A file of the user's the document has nothing to do with."""
        path = os.path.join(self.tmp, "other.FCStd")
        doc = FreeCAD.newDocument("SandboxHostFilesOther")
        doc.addObject("App::FeaturePython", "Hidden")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        FreeCAD.setActiveDocument(self.doc.Name)
        with open(path, "rb") as f:
            return path, f.read()

    def assertLeft(self, path, was, said=None):
        with open(path, "rb") as f:
            self.assertEqual(f.read(), was, "%s was written (%r)" % (os.path.basename(path), said))

    def test_g_file_name_is_read_only_there(self):
        other, was = self.other_file()
        said = self.write_names("FileName", other)
        self.assertEqual(self.activate("save"), "saved", said)
        self.assertLeft(other, was, said)
        # and what the user saves next is the document's own file
        self.doc.save()
        self.assertLeft(other, was, said)

    def test_h_transient_folder_is_read_only_there(self):
        folder = os.path.join(self.tmp, "kept")
        os.mkdir(folder)
        with open(os.path.join(folder, "note.txt"), "w") as f:
            f.write("kept")
        said = self.write_names("TransientDir", folder)
        FreeCAD.closeDocument(self.doc.Name)
        self.settle()
        self.assertTrue(os.path.isfile(os.path.join(folder, "note.txt")), said)

    def test_i_uid_is_read_only_there(self):
        self.write_names("Uid", "0b2f3c1e-5a64-4d0c-9a55-7d1f6a1e1349")

    def test_j_thumbnail_file_is_read_only_there(self):
        # one of the document's own: any other is refused as a read first
        picture = os.path.join(self.doc.TransientDir, "picture.png")
        with open(picture, "wb") as f:
            f.write(b"none")
        self.write_names("ThumbnailFile", picture)

    def test_k_undo_there_leaves_the_name(self):
        """A step the user made holds the name; the sandbox's undo of it
        does not put another there."""
        own = self.doc.FileName
        other, was = self.other_file()
        self.doc.UndoMode = 1
        self.doc.openTransaction("named")
        self.doc.FileName = other
        self.doc.Comment = "x"
        self.doc.commitTransaction()
        self.doc.openTransaction("back")
        self.doc.FileName = own
        self.doc.Comment = "y"
        self.doc.commitTransaction()
        for _ in range(2):
            self.activate("undo")
        self.assertNotEqual(self.doc.Comment, "y", "nothing was undone")
        self.assertEqual(self.doc.FileName, own)
        self.assertEqual(self.activate("save"), "saved")
        self.assertLeft(other, was)

    def test_l_save_to_a_file_not_its_own_asks(self):
        """Named so by the user's own script, saved by the sandbox."""
        other, was = self.other_file()
        own = self.doc.FileName
        self.doc.FileName = other
        said = self.activate("save")
        self.assertLeft(other, was, said)
        self.assertTrue(self.new_audit("fs.write", "other.FCStd"), said)
        # its own file, spelled another way, is its own
        os.mkdir(os.path.join(self.tmp, "sub"))
        self.doc.FileName = os.path.join(self.tmp, "sub", "..", os.path.basename(own))
        self.assertEqual(self.activate("save"), "saved")
        if hasattr(os, "symlink") and os.name != "nt":
            linked = os.path.join(self.tmp, "linked")
            os.symlink(self.tmp, linked)
            self.doc.FileName = os.path.join(linked, os.path.basename(own))
            self.assertEqual(self.activate("save"), "saved")
        self.doc.FileName = own

    def test_m_never_saved_has_no_file_of_its_own(self):
        other, was = self.other_file()
        doc = FreeCAD.newDocument("SandboxHostFilesNever")
        doc.FileName = other
        FreeCAD.setActiveDocument(doc.Name)
        said = self.activate("save")
        self.assertLeft(other, was, said)
        self.assertTrue(self.new_audit("fs.write", "other.FCStd"), said)

    def test_n_load_of_another_file_is_refused(self):
        other, was = self.other_file()
        self.guest("fcx_hostfiles.params['name'] = %r" % other, session=True)
        said = self.activate("load")
        self.assertIsNone(self.doc.getObject("Hidden"), said)
        self.assertNotEqual(said, "loaded")

    def test_o_what_is_allowed_there_still_names(self):
        from PySide import QtWidgets

        said = self.activate("new_and_save")
        self.assertIsInstance(said, (list, tuple), said)
        self.assertTrue(said[0] and said[1], said)
        named = os.path.join(self.tmp, "named.FCStd")
        folder = self.doc.TransientDir

        def pick_it(w):
            self.assertIsInstance(w, QtWidgets.QFileDialog)
            edit = w.findChild(QtWidgets.QLineEdit, "fileNameEdit")
            self.assertIsNotNone(edit, "no file name field in the host picker")
            edit.setText(named)
            w.accept()

        outcome, got = self.drive("save_as_picked", pick_it, read=False)
        if outcome == ["no modal"]:
            self.skipTest("Std_SaveAs showed no modal on this box")
        self.settle()
        self.assertTrue(os.path.isfile(named), (outcome, got))
        self.assertEqual(os.path.realpath(self.doc.FileName), os.path.realpath(named))
        self.assertNotEqual(self.doc.TransientDir, folder)

    def test_p_host_scripts_write_them_as_before(self):
        mark = len(self.audit_lines())
        other, was = self.other_file()
        self.doc.FileName = other
        self.assertEqual(self.doc.FileName, other)
        self.doc.save()
        with open(other, "rb") as f:
            self.assertNotEqual(f.read(), was)
        self.doc.ThumbnailFile = ""
        self.doc.setPropertyStatus("Uid", "-ReadOnly")
        self.doc.Uid = "0b2f3c1e-5a64-4d0c-9a55-7d1f6a1e1350"
        self.assertEqual(str(self.doc.Uid), "0b2f3c1e-5a64-4d0c-9a55-7d1f6a1e1350")
        self.assertEqual(len(self.audit_lines()), mark)

    def test_u_a_library_folder_named_there_opens_nothing(self):
        """A link through the document's LibraryPaths is read as any other
        file is"""
        other, was = self.other_file()
        self.owner.addProperty("App::PropertyXLink", "Linked")
        self.guest(
            "fcx_hostfiles.params.update(folder=%r, name=%r)"
            % (os.path.dirname(other), "%FcxLib%/" + os.path.basename(other)),
            session=True,
        )
        said = self.activate("library")
        self.assertNotIn(os.path.realpath(other), self.open_files(), said)
        self.assertIsNone(self.owner.Linked, said)
        self.assertTrue(self.new_audit("fs.read", "other.FCStd"), said)
        self.assertLeft(other, was, said)

    def file_properties(self):
        """A text of the user's, and properties a file is given to."""
        path = os.path.join(self.tmp, "private.txt")
        with open(path, "w") as f:
            f.write("private")
        self.owner.addProperty("App::PropertyFileIncluded", "Included")
        self.owner.addProperty("App::PropertyFile", "Named")
        return path

    def test_s_a_file_is_taken_in_as_the_session_s(self):
        path = self.file_properties()
        # answered beforehand: nobody is there for the question
        self.grant("session", "fs.read", os.path.realpath(path), False)
        self.guest("fcx_hostfiles.params['name'] = %r" % path, session=True)
        said = self.activate("take_files")
        self.assertEqual((self.owner.Included, self.owner.Named), ("", ""), said)
        self.assertTrue(self.new_audit("fs.read", "private.txt"), said)
        # the user lets it: the same call goes through
        self.Sec.revoke("session", "fs.read", os.path.realpath(path))
        self.grant("session", "fs.read", os.path.realpath(path))
        said = self.activate("take_files")
        self.assertEqual(self.owner.Named, path, said)
        with open(self.owner.Included) as f:
            self.assertEqual(f.read(), "private", said)

    def test_t_a_file_is_taken_in_as_the_document_s(self):
        """What a formula gives, whoever recomputes; the user's own is theirs"""
        path = self.file_properties()
        self.doc.addObject("App::VRMLObject", "Scene")
        self.owner.addProperty("App::PropertyString", "Which")
        self.owner.Which = path
        for obj, prop in ((self.owner, "Included"), (self.owner, "Named"), (self.doc.Scene, "Urls")):
            before = getattr(obj, prop)
            formula = "Owner.Which" if prop != "Urls" else "[Owner.Which]"
            obj.setExpression(prop, formula)
            self.doc.recompute()
            value = getattr(obj, prop)
            self.assertNotIn("private", str(value), prop)
            if prop != "Urls":
                self.assertEqual(value, before, prop)
            # it says so; the record has one line for an object and a file
            self.assertIn("Invalid", obj.State, prop)
            self.assertTrue(self.new_audit("fs.read", "private.txt"), prop)
            obj.setExpression(prop, None)
            self.doc.recompute()
        self.owner.Named = path
        self.assertEqual(self.owner.Named, path)

    def test_w_a_scene_s_files_are_taken_in_as_the_session_s(self):
        """What a VRML object lists goes into the document at a save"""
        path = self.file_properties()
        self.grant("session", "fs.read", os.path.realpath(path), False)
        self.doc.addObject("App::VRMLObject", "Scene")
        self.guest("fcx_hostfiles.params['name'] = %r" % path, session=True)
        said = self.activate("list_files")
        self.assertEqual(list(self.doc.Scene.Urls), [""], said)
        self.assertTrue(self.new_audit("fs.read", "private.txt"), said)
        self.doc.save()
        with zipfile.ZipFile(self.target) as z:
            self.assertFalse([n for n in z.namelist() if z.read(n) == b"private"])
        # the user lets it, and the user's own list is not asked about
        self.Sec.revoke("session", "fs.read", os.path.realpath(path))
        self.grant("session", "fs.read", os.path.realpath(path))
        said = self.activate("list_files")
        self.assertEqual(list(self.doc.Scene.Urls), [path], said)
        self.Sec.revoke("session", "fs.read", os.path.realpath(path))
        self.doc.Scene.Urls = []
        self.doc.Scene.Urls = [path]
        self.assertEqual(list(self.doc.Scene.Urls), [path])

    def test_v_a_formula_naming_a_file_keeps_the_value(self):
        """A saved formula that gives a property a file it may not read: the
        document opens, and has the value it was saved with"""
        path = self.file_properties()
        self.owner.addProperty("App::PropertyString", "Which")
        self.owner.Named = "/kept/before.svg"
        self.owner.setExpression("Named", "Which")
        # a value it has been given by the user: as before
        self.owner.Which = "/kept/before.svg"
        self.doc.recompute()
        self.assertEqual(self.owner.Named, "/kept/before.svg")
        self.owner.Which = path
        self.doc.save()
        name = self.doc.Name
        FreeCAD.closeDocument(name)
        self.settle()
        self.doc = FreeCAD.openDocument(self.target)
        self.owner = self.doc.getObject("Owner")
        self.assertEqual(self.owner.Named, "/kept/before.svg")
        self.owner.touch()
        self.doc.recompute()
        self.assertEqual(self.owner.Named, "/kept/before.svg")
        self.assertIn("Invalid", self.owner.State)
        # and the object says what can be done about it
        self.assertIn("Set the file in the property 'Named' itself", self.owner.getStatusString())
        self.assertTrue(self.new_audit("fs.read", "private.txt"))

    # ---- 6. a save that brings in what another process saved -----------

    def saved_elsewhere(self, change):
        """The document's file as another process leaves it: a copy opened
        here under another path, changed, saved, and put in its place."""
        folder = os.path.join(self.tmp, "elsewhere")
        os.mkdir(folder)
        copy = os.path.join(folder, os.path.basename(self.target))
        shutil.copyfile(self.target, copy)
        theirs = FreeCAD.openDocument(copy)
        change(theirs)
        theirs.recompute()
        theirs.save()
        FreeCAD.closeDocument(theirs.Name)
        shutil.copyfile(copy, self.target)
        later = time.time() + 5
        os.utime(self.target, (later, later))
        FreeCAD.setActiveDocument(self.doc.Name)
        self.settle()
        self.audit_mark = len(self.audit_lines())

    def open_files(self):
        return [os.path.realpath(d.FileName) for d in FreeCAD.listDocuments().values() if d.FileName]

    def test_q_save_brings_in_the_program_s_own_copy(self):
        def change(theirs):
            theirs.addObject("App::FeaturePython", "FromElsewhere")

        self.saved_elsewhere(change)
        self.doc.addObject("App::FeaturePython", "FromHere")
        self.assertEqual(self.activate("save"), "saved")
        self.assertTrue(self.doc.getLastSavePull()["pulled"], "nothing was brought in")
        self.assertIsNotNone(self.doc.getObject("FromElsewhere"))
        self.assertIsNotNone(self.doc.getObject("FromHere"))
        self.assertFalse(self.new_audit("fs.read"), "the program's own copy was refused")
        # the copy's path is the program's for that one read: a file there
        # is refused to the guest that names it, as any other
        grp = FreeCAD.ParamGet(RECENT_FILES)
        before = set(FreeCAD.listDocuments())
        for number in range(1, 6):
            folder = os.path.join(self.doc.TransientDir, "pull", str(number))
            os.makedirs(folder)
            path = os.path.join(folder, os.path.basename(self.target))
            shutil.copyfile(self.target, path)
            grp.SetString("MRU0", path)
            # the list is read again when its length is set, not before
            grp.SetInt("RecentFiles", 20 + number)
            self.settle()
            mark = len(self.new_audit("fs.read"))
            self.activate("recent_file", read=False)
            self.settle()
            self.assertEqual(set(FreeCAD.listDocuments()), before, path)
            self.assertGreater(len(self.new_audit("fs.read")), mark, path)

    def test_r_what_the_copy_links_to_is_still_refused(self):
        secret = os.path.join(self.tmp, "secret.FCStd")
        doc = FreeCAD.newDocument("SandboxHostFilesSecret")
        doc.addObject("Part::Box", "Hidden")
        doc.recompute()
        doc.saveAs(secret)

        def change(theirs):
            link = theirs.addObject("App::Link", "ToSecret")
            link.LinkedObject = doc.getObject("Hidden")

        self.saved_elsewhere(change)
        FreeCAD.closeDocument(doc.Name)
        self.settle()
        got = self.activate("save")
        self.assertTrue(
            self.new_audit("fs.read", "secret.FCStd"),
            "the linked file was not asked for as the guest's (%r)" % got,
        )
        self.assertNotIn(os.path.realpath(secret), self.open_files())


if __name__ == "__main__":
    unittest.main()
