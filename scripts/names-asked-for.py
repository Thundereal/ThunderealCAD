# SPDX-License-Identifier: LGPL-2.1-or-later
"""Which names our Python code asks for do not exist in the program it runs in.

A name that is gone (a renamed function, a method of Qt 5) fails only when its line is
reached, and a try around it hides even that. This reads the syntax tree of every Python
file under src/ and looks each name up in the running program:

  - what is asked of a module, of a class, or of what a call is known to give
    ("QtCore.QDateTime.fromTime_t", "FreeCADGui.ActiveDocument.ActiveView.x");
  - which attribute names occur nowhere at all: in no class, module, property, form or
    source file ("anything.exportAsFile").

It imports modules and calls nothing of them. A name found is not yet a fault: read the
line. Those read and found harmless are in names-asked-for.known, one to a line with the
reason, and are not told again; "in:src/Mod/X/" there is for attribute names in that
folder which the program cannot know, as those of an IFC file's entities.

Run it in the window program as any GUI test, from a source tree of the same commit:
  scripts/gui-test.sh scripts/names-asked-for.py      (gui-test.cmd on Windows)
result.txt has a line "MISSING name | file:line | the line" for each. It takes some
minutes. Tests are not read: they ask for what is not there on purpose. Modules that
cannot be loaded are named; what is asked of those is not judged.
"""

import ast
import collections
import enum
import importlib
import inspect
import os
import re
import sys
import time
import traceback
import types

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("NAMES_ROOT", os.path.dirname(HERE))
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
# Vendored or generated code, and what does not run in this program
LEFT_OUT = re.compile(r"(^|/)(3rdParty|templates|Doc|Tools|PyodideHost|SCL_output|node_modules|deps"
                      r"|ExpressionImage)/|[Tt]est")
OTHER_SOURCES = (".cpp", ".h", ".hpp", ".inl", ".ui", ".xml", ".json", ".yml", ".yaml", ".csv",
                 ".fctb")
UNKNOWN = object()


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def chain(node):
    """a.b().c -> ["a", ".b", "()", ".c"], or None where it does not start with a name"""
    out = []
    while True:
        if isinstance(node, ast.Attribute):
            out.append("." + node.attr)
            node = node.value
        elif isinstance(node, ast.Call):
            out.append("()")
            node = node.func
        elif isinstance(node, ast.Subscript):
            out.append("[]")
            node = node.value
        elif isinstance(node, ast.Name):
            return [node.id] + out[::-1]
        else:
            return None


class Asked:
    """What all files ask for"""

    def __init__(self):
        self.chains = collections.defaultdict(list)  # "module .a () .b" -> [(file, line, how)]
        self.attributes = collections.defaultdict(list)
        self.stored = set()  # "module .a": what our own code puts there
        self.imported = collections.defaultdict(set)  # file -> modules
        self.known = set()  # names our own code defines, sets or writes as a text


class Reader(ast.NodeVisitor):
    def __init__(self, path, asked):
        self.path = path
        self.asked = asked
        self.scopes = [{}]
        self.tries = 0
        self.guarded = set()  # names asked for by hasattr() or getattr() in this file
        self.found = []

    def look(self, name):
        for scope in reversed(self.scopes):
            # what a class has is not seen in its methods; there "" marks it
            if name in scope and ("" not in scope or scope is self.scopes[-1]):
                return scope[name]
        return None

    def add(self, where, key, node):
        self.found.append((where, key, node.lineno, "try" if self.tries else ""))

    def close(self):
        for where, key, line, how in self.found:
            if key.split(" ")[-1].lstrip(".") in self.guarded:
                how = "asked"
            where[key].append((self.path, line, how))

    def visit_Import(self, node):
        for a in node.names:
            self.asked.imported[self.path].add(a.name)
            first = a.name.split(".")[0]
            self.scopes[-1][a.asname or first] = [a.name if a.asname else first]

    def visit_ImportFrom(self, node):
        if node.level or not node.module:
            return
        self.asked.imported[self.path].add(node.module)
        for a in node.names:
            if a.name != "*":
                self.scopes[-1][a.asname or a.name] = [node.module, "." + a.name]
                self.add(self.asked.chains, node.module + " ." + a.name, node)

    def visit_Try(self, node):
        self.tries += 1
        for n in node.body:
            self.visit(n)
        self.tries -= 1
        for n in node.handlers + node.orelse + node.finalbody:
            self.visit(n)

    def visit_FunctionDef(self, node):
        self.asked.known.add(node.name)
        self.scopes[-1][node.name] = None
        self.scopes.append({})
        self.generic_visit(node)
        self.scopes.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        self.asked.known.add(node.name)
        self.scopes[-1][node.name] = None
        self.scopes.append({"": None})
        self.generic_visit(node)
        self.asked.known.update(self.scopes.pop())

    def visit_arguments(self, node):
        for a in node.args + node.kwonlyargs + node.posonlyargs:
            self.scopes[-1][a.arg] = None
        self.generic_visit(node)

    def resolved(self, node):
        """The chain from its module on, through a name that was given one before"""
        parts = chain(node)
        base = self.look(parts[0]) if parts else None
        return base + parts[1:] if base else None

    def visit_Assign(self, node):
        self.generic_visit(node)
        value = None
        if isinstance(node.value, (ast.Attribute, ast.Call, ast.Name)):
            value = self.resolved(node.value)
            called = node.value.func if isinstance(node.value, ast.Call) else None
            if getattr(called, "attr", getattr(called, "id", "")) == "LazyLoader":
                last = node.value.args[-1]
                value = [last.value] if isinstance(last, ast.Constant) else None
        for target in node.targets:
            for n in ast.walk(target):
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                    self.scopes[-1][n.id] = value if n is target else None

    def visit_AnnAssign(self, node):
        self.generic_visit(node)
        if isinstance(node.target, ast.Name):
            self.scopes[-1][node.target.id] = None

    def visit_For(self, node):
        for n in ast.walk(node.target):
            if isinstance(n, ast.Name):
                self.scopes[-1][n.id] = None
        self.generic_visit(node)

    def visit_withitem(self, node):
        for n in ast.walk(node.optional_vars) if node.optional_vars else ():
            if isinstance(n, ast.Name):
                self.scopes[-1][n.id] = None
        self.generic_visit(node)

    def visit_Constant(self, node):
        if isinstance(node.value, str) and len(node.value) < 80:
            self.asked.known.update(re.findall(r"\w+", node.value))
            if node.value.startswith("--"):  # an option of a command line
                self.asked.known.add(node.value[2:].replace("-", "_"))

    def visit_Call(self, node):
        if getattr(node.func, "id", "") in ("hasattr", "getattr") and len(node.args) > 1:
            if isinstance(node.args[1], ast.Constant):
                self.guarded.add(str(node.args[1].value))
        self.generic_visit(node)

    def visit_Attribute(self, node):
        if isinstance(node.ctx, ast.Load):
            self.add(self.asked.attributes, node.attr, node)
            parts = self.resolved(node)
            if parts:
                self.add(self.asked.chains, " ".join(parts), node)
        else:
            self.asked.known.add(node.attr)
            parts = self.resolved(node)
            if parts:
                self.asked.stored.add("".join(parts))
        self.generic_visit(node)


def sources():
    top = os.path.join(ROOT, "src")
    for base, _, files in os.walk(top):
        for name in files:
            path = os.path.relpath(os.path.join(base, name), ROOT).replace("\\", "/")
            if not LEFT_OUT.search(path):
                yield path


def text_of(path):
    with open(os.path.join(ROOT, path), encoding="utf-8-sig", errors="replace") as f:
        return f.read()


def read_all():
    asked = Asked()
    words = set()
    count = 0
    for path in sources():
        if path.endswith(".py"):
            count += 1
            try:
                reader = Reader(path, asked)
                reader.visit(ast.parse(text_of(path)))
                reader.close()
            except SyntaxError as e:
                note("UNREAD %s: %s" % (path, e))
        elif path.endswith(OTHER_SOURCES):
            words.update(re.findall(r"[A-Za-z_]\w+", text_of(path)))
    note("INFO %d Python files, %d chains, %d attribute names"
         % (count, len(asked.chains), len(asked.attributes)))
    return asked, words


class Missing(Exception):
    pass


class Of:
    """Some object of this class: there is none at hand"""

    def __init__(self, kind):
        self.kind = kind


class Program:
    """What the running program has"""

    def __init__(self, own, stored):
        self.own = own
        self.stored = stored
        self.modules = {}
        self.failed = {}
        doc = FreeCAD.newDocument("Names")
        self.box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        settle()
        gui = FreeCADGui.getDocument(doc.Name)
        view = gui.ActiveView
        self.objects = [doc, gui, view, self.box, self.box.ViewObject, FreeCADGui.getMainWindow(),
                        FreeCADGui.Selection, FreeCADGui.Control, FreeCADGui.activeWorkbench()]
        self.gives = {
            "FreeCAD.newDocument": doc, "FreeCAD.getDocument": doc, "FreeCAD.openDocument": doc,
            "FreeCAD.activeDocument": doc, "FreeCAD.ParamGet": FreeCAD.ParamGet("User parameter:X"),
            "FreeCADGui.getDocument": gui, "FreeCADGui.activeDocument": gui,
            "FreeCADGui.activeView": view, "FreeCADGui.ActiveDocument.activeView": view,
            "FreeCADGui.getMainWindow": FreeCADGui.getMainWindow(),
        }

    def module(self, name):
        if name not in self.modules and name not in self.failed:
            try:
                self.modules[name] = importlib.import_module(name)
            except BaseException as e:  # a module may end the interpreter when imported
                self.failed[name] = "%s: %s" % (type(e).__name__, str(e)[:120])
        return self.modules.get(name)

    def called(self, thing, path):
        if path in self.gives:
            return self.gives[path]
        if isinstance(thing, type):
            return Of(thing)
        try:  # Qt's methods tell what they return
            told = inspect.signature(thing).return_annotation
        except (TypeError, ValueError):
            return UNKNOWN
        return Of(told) if isinstance(told, type) and told is not inspect._empty else UNKNOWN

    def attribute(self, thing, name):
        if isinstance(thing, Of):
            if thing.kind.__module__.startswith("pivy") or any(
                    isinstance(vars(k).get("__init__"), types.FunctionType)
                    for k in thing.kind.__mro__):
                return UNKNOWN  # what it has is made with it
            if not hasattr(thing.kind, name):
                if name in self.own or name == "__dict__":
                    return UNKNOWN
                raise Missing
            value = getattr(thing.kind, name)
            # PySide finds QPalette.Window for the class, but not for a palette
            if isinstance(value, enum.Enum) and not issubclass(thing.kind, enum.Enum):
                raise Missing
            return UNKNOWN if inspect.isdatadescriptor(value) else value
        try:
            return getattr(thing, name)
        except AttributeError:
            pass
        except Exception:
            return UNKNOWN
        if isinstance(thing, types.ModuleType):
            found = self.module(thing.__name__ + "." + name)
            if found:
                return found
        elif name in self.own and not isinstance(thing, type):
            return UNKNOWN
        raise Missing

    def lacks(self, parts):
        """The part of this chain that is not there, or None"""
        path = parts[0]
        thing = self.module(path)
        for part in parts[1:] if thing else ():
            if part == "[]":
                return None
            if part == "()":
                thing = self.called(thing, path)
            else:
                try:
                    thing = self.attribute(thing, part[1:])
                except Missing:
                    return None if path + part in self.stored else path + part
            if thing is UNKNOWN or thing is None:
                return None
            path += part if part != "()" or path not in self.gives else ""
        return None

    def all_names(self):
        """Every attribute name of every class, module and kind of object"""
        names = set(self.own)
        doc = self.box.Document
        for kind in doc.supportedTypes():
            try:
                made = doc.addObject(kind, "T")
            except Exception:
                continue
            for thing in (made, getattr(made, "ViewObject", None)):
                if thing is not None:
                    names.update(dir(thing))
                    names.update(thing.PropertiesList)
        for thing in self.objects + list(sys.modules.values()):
            try:
                names.update(dir(thing))
            except Exception:
                pass
        seen = set()
        stack = [object]
        while stack:
            kind = stack.pop()
            if kind not in seen:
                seen.add(kind)
                names.update(dir(kind))
                stack.extend(type.__subclasses__(kind))
        return names


def settle(seconds=1.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def harmless():
    """The names, or beginnings of names or files, that were looked at"""
    out = []
    path = os.path.join(HERE, "names-asked-for.known")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.strip() and not line.startswith("#"):
                    out.append(line.split()[0])
    return out


def look():
    asked, words = read_all()
    program = Program(asked.known, asked.stored)
    missing = {}
    for key, where in asked.chains.items():
        name = program.lacks(key.split(" "))
        if name:
            missing.setdefault(name, []).extend(where)
    nowhere = {n: w for n, w in asked.attributes.items() if n not in words}
    names = program.all_names()
    names.update(n.rsplit(".", 1)[-1] for n in missing)  # told once is enough
    for name, where in nowhere.items():
        # Of a file that needs a module which is not here, nothing can be said
        where = [w for w in where if not asked.imported[w[0]] & set(program.failed)]
        if name not in names and where:
            missing.setdefault("*." + name, []).extend(where)
    note("INFO modules not here, and what is asked of them not judged: "
         + ", ".join(sorted(program.failed)))

    known = harmless()
    used = set()
    told = 0
    for name, where in sorted(missing.items(), key=lambda x: x[1][0]):
        places = [w for w in where if w[2] != "asked"]  # asked for with hasattr: no fault
        entries = [k for k in known if k == name or k.endswith("*") and name.startswith(k[:-1])]
        for folder in (k for k in known if k.startswith("in:")):
            left = [w for w in places if not w[0].startswith(folder[3:])]
            if name.startswith("*.") and len(left) < len(places):
                used.add(folder)
                places = left
        used.update(entries)
        if entries or not places:
            continue
        told += 1
        for path, line, how in sorted(set(places))[:3]:
            text = text_of(path).split("\n")[line - 1].strip()[:110]
            note("MISSING %s | %s:%d %s| %s" % (name, path, line, how + " " if how else "", text))
    for name in known:
        if name not in used:
            note("INFO no longer found, of names-asked-for.known: %s" % name)
    note("INFO names missing: %d, and %d known" % (told, len(used)))


def run():
    try:
        look()
    except Exception:
        note("FAIL the script ran | " + traceback.format_exc()[-1500:])
    note("DONE")
    os._exit(0)


QtCore.QTimer.singleShot(1500, run)
