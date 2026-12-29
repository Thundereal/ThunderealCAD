# SPDX-License-Identifier: LGPL-2.1-or-later

"""A module and a class in it that a file names

A document, or a file imported, names the class of an object or the function
that edits it by its module and its name. They are found here in the modules of
the program and of the installed addons, in a Mod folder (register 1353).
"""

import ast
import importlib
import importlib.util
import os
import re
import sys
import types

import FreeCAD


class RefusedName(ValueError):
    """The name does not stand for what may be used; str() says why"""


def _folders(spec_or_module):
    """Where a module is: its file, or the folders of a package without one"""
    spec = getattr(spec_or_module, "__spec__", None) or spec_or_module
    found = []
    for where in (getattr(spec_or_module, "__file__", None), getattr(spec, "origin", None)):
        if where and where not in ("built-in", "frozen", "namespace"):
            found.append(where)
    if not found:
        found = list(getattr(spec, "submodule_search_locations", None) or [])
    return found


def _in_a_mod_folder(paths):
    """Whether every one of `paths` is in the folder of a module or an addon"""

    def ways(path):
        return {
            os.path.normcase(os.path.abspath(path)),
            os.path.normcase(os.path.realpath(path)),
        }

    roots = set()
    for folder in FreeCAD.__ModDirs__:
        roots |= ways(folder)
    return bool(paths) and all(
        any(way.startswith(root.rstrip(os.sep) + os.sep) for way in ways(path) for root in roots)
        for path in paths
    )


def _below_its_mod_folder(path):
    """The folders a file of a module or an addon is in, from the module's own"""
    path = os.path.abspath(path)
    for folder in FreeCAD.__ModDirs__:
        folder = os.path.abspath(folder)
        if os.path.normcase(path).startswith(os.path.normcase(folder) + os.sep):
            below = os.path.relpath(os.path.dirname(path), folder).split(os.sep)
            return [os.path.basename(folder), *below]
    return []


def module(name):
    """The module `name` of the program or of an installed addon, imported if it
    is not yet; RefusedName if there is none"""
    parts = name.split(".") if isinstance(name, str) else []
    if not parts or not all(part.isidentifier() for part in parts):
        raise RefusedName("%r is not the name of a module" % (name,))
    for level in range(1, len(parts) + 1):
        part = ".".join(parts[:level])
        known = sys.modules.get(part)
        if known is None:
            try:
                known = importlib.util.find_spec(part)
            except (ImportError, ValueError, AttributeError):
                known = None
            if known is None:
                raise RefusedName("there is no module '%s'" % name)
            allowed = _in_a_mod_folder(_folders(known))
        else:
            # a package loaded already is taken, the module is looked at
            allowed = level < len(parts) or _in_a_mod_folder(_folders(known))
        if not allowed:
            raise RefusedName(
                "'%s' is not a module of the program or of an installed addon" % name
            )
    return importlib.import_module(name)


def _defined(module_name, name, kind, what):
    found = vars(module(module_name)).get(name) if isinstance(name, str) else None
    home = sys.modules.get(getattr(found, "__module__", None) or "")
    # Its own, or one it passes on from another module that may be named as
    # well -- Draft's _Wire, as an older program wrote it, is in draftobjects
    # today -- and not what it imports from elsewhere for its own use
    if (
        not isinstance(found, kind)
        or home is None
        or not _in_a_mod_folder(_folders(home))
    ):
        raise RefusedName("'%s' has no %s '%s'" % (module_name, what, name))
    return found


def cls(module_name, name, base=object):
    """The class `name` of the module, one of `base`"""
    found = _defined(module_name, name, type, "class")
    if not issubclass(found, base):
        raise RefusedName("'%s.%s' is not a %s" % (module_name, name, base.__name__))
    return found


def function(module_name, name):
    """The function `name` of the module"""
    return _defined(module_name, name, types.FunctionType, "function")


def ours(module_name):
    """Whether the module, loaded already, is one of the program or of an
    installed addon"""
    known = sys.modules.get(module_name)
    return known is not None and _in_a_mod_folder(_folders(known))


# The names of modules, and of folders, of tests
_TESTS = re.compile(r"Test.*|tests?|tests?_.*|.*_tests?|.*tests|.*Tests?|femtest")


def _of_tests(names):
    return any(_TESTS.fullmatch(name) for name in names)


# In a worker: the modules of tests the asking process has loaded, told with
# the copy of a document (WorkerPool.cpp, takeRefusals())
tests_there = []

# Whether a module loaded is one of tests, by its name
_known_tests = {}


def loaded_tests():
    """The modules of tests loaded in this process, for its workers"""
    found = []
    for name, loaded in list(sys.modules.items()):
        file = getattr(loaded, "__file__", None)
        if not file:
            continue
        if name not in _known_tests:
            below = _below_its_mod_folder(file)
            _known_tests[name] = bool(below) and _of_tests([*name.split("."), *below])
        if _known_tests[name]:
            found.append(name)
    return found


def holds(module_name, name, _seen=()):
    """Whether a module that is not loaded has something called `name`, by its
    source, so that one without it need not be imported to be told so. Yes where
    the source does not say -- there is none, or it makes its names as it runs.
    A module of tests is a document's only while the tests that run have loaded
    it"""
    tests = module_name not in tests_there
    # By the name first: to look for a module imports the packages it is in
    if tests and _of_tests(module_name.split(".")):
        return False
    try:
        spec = importlib.util.find_spec(module_name)
    except (ImportError, ValueError, AttributeError):
        spec = None
    path = getattr(spec, "origin", None)
    if not path or not path.endswith(".py"):
        # what a module passes on with "import *" is looked for in sources only
        return not _seen
    if tests and _of_tests(_below_its_mod_folder(path)):
        return False
    if module_name.rpartition(".")[2] in ("Init", "InitGui"):
        # the program's start has them, no object's class is in them
        return False
    try:
        with open(path, "rb") as f:
            source = f.read()
        if re.search(rb"^class\s+%s\b" % re.escape(name.encode("utf-8")), source, re.MULTILINE):
            return True
        tree = ast.parse(source)
    except (OSError, SyntaxError, ValueError):
        return True
    seen = {module_name, *_seen}
    package = module_name if spec.submodule_search_locations else module_name.rpartition(".")[0]
    return _binds(tree.body, name, package, seen)


def _binds(body, name, package, seen):
    for node in body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            if node.name in (name, "__getattr__"):
                return True
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                if alias.name == "*":
                    source = "." * node.level + (node.module or "")
                    try:
                        source = importlib.util.resolve_name(source, package)
                    except (ImportError, ValueError):
                        continue
                    if source in sys.modules:
                        if hasattr(sys.modules[source], name):
                            return True
                    elif source not in seen and holds(source, name, seen):
                        return True
                elif (alias.asname or alias.name) == name:
                    return True
        else:
            for part in ast.walk(node):
                if (
                    isinstance(part, ast.Name)
                    and part.id == name
                    and isinstance(part.ctx, ast.Store)
                ):
                    return True
                # globals().update(...), globals()[...] = ...
                if (
                    isinstance(part, (ast.Attribute, ast.Subscript))
                    and isinstance(part.value, ast.Call)
                    and getattr(part.value.func, "id", None) == "globals"
                ):
                    return True
            for inner in ("body", "orelse", "finalbody"):
                if _binds(getattr(node, inner, None) or [], name, package, seen):
                    return True
            for handler in getattr(node, "handlers", None) or []:
                if _binds(handler.body, name, package, seen):
                    return True
    return False
