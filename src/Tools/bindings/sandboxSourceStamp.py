#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later
"""The stamp of the sources the sandbox's guest image is compiled from.

The guest (the fcx_image wheel) evaluates expressions with its own copy of
the parser, the units and the math classes. A wheel built from other sources
than the program still loads, and its results may differ from the program's.
Both builds run this script and compile its answer in; the program compares
the two when the guest starts (docs/PyodideHost.md sec 12.4).

The files are those of FCX_CORE_SLICE and its companions in
src/App/ExpressionImage/ImageSources.cmake, given on the command line, and
what they include of src/, found by reading the #include lines the way the
guest's compiler does: under FC_EXPR_IMAGE and the other defines below. A
generated binding (FooPy.h, FooPy.cpp) stands for its XML and its generator.
Vendored libraries are left out: they change by whole versions.

Line ends count as one, so a checkout on Windows gives the same stamp.

A finished wheel is also read for the paths of the box that built it
(--paths, and as part of --check): the compiled module keeps the name of a
source file wherever one throws or asserts, and a wheel is published. The
guest's build maps those paths out (src/App/PyodideHost/guest).
"""

import argparse
import hashlib
import os
import re
import sys
import zipfile

DEFINED = {"FC_EXPR_IMAGE", "FC_NO_QT", "FC_EXPR_PYODIDE", "__cplusplus", "__EMSCRIPTEN__"}
UNDEFINED = {"FC_OS_WIN32", "FC_OS_WIN64", "FC_OS_MACOSX", "_WIN32", "_MSC_VER", "__APPLE__"}

# what makes the generated files
GENERATORS = [
    "src/Tools/bindings/generateSandboxFacades.py",
    "src/Tools/bindings/model/generateModel_Module.py",
    "src/Tools/bindings/templates/templateClassPyExport.py",
]

# Python 2 is what CXX/ includes for a version no guest has
LEFT_OUT = ("src/3rdParty/", "src/CXX/Python2/")

# What a path of the builder's box looks like in a wheel's entry: a source
# file by its whole path, of a Unix box or of a Windows one, as __FILE__
# gives it; and an account's folder, whatever stands in it. The names the
# guest's build leaves are relative (src/Base/Unit.cpp).
_SOURCE = rb"\.(?:c|cc|cpp|cxx|h|hh|hpp|hxx|inc|ipp|tcc)(?![A-Za-z0-9_])"
BUILD_PATHS = (
    re.compile(rb"(?<![A-Za-z0-9_.~:/\\-])/[\x21-\x7e]+/[\x21-\x7e]+" + _SOURCE),
    re.compile(rb"(?<![A-Za-z0-9])[A-Za-z]:[\\/][\x21-\x7e]+" + _SOURCE),
    re.compile(rb"/(?:home|Users)/[^/\x00-\x1f]+/"),
    re.compile(rb"[A-Za-z]:\\Users\\[^\\\x00-\x1f]+\\"),
)

XML_INCLUDE = re.compile(r'\b(?:Father)?Include="([^"]+)"')
INCLUDE = re.compile(r'^\s*#\s*include\s*[<"]([^">]+)[">]')
CONDITION = re.compile(r"^\s*#\s*(ifdef|ifndef|if|elif|else|endif)\b(.*)")
DEFINED_TERM = re.compile(r"(!?)\s*defined\s*(?:\(\s*(\w+)\s*\)|(\w+))$")


def term(text):
    """True, False, or None for what only a compiler can say."""
    m = DEFINED_TERM.match(text.strip())
    if not m:
        return None
    name = m.group(2) or m.group(3)
    if name not in DEFINED and name not in UNDEFINED:
        return None
    return (name in DEFINED) != bool(m.group(1))


def condition(kind, rest):
    rest = re.sub(r"//.*|/\*.*?\*/", "", rest).strip()
    if kind == "ifdef":
        return term("defined(%s)" % rest)
    if kind == "ifndef":
        return term("!defined(%s)" % rest)
    if "||" in rest and "&&" in rest:
        return None
    if "||" in rest:
        values = [term(t) for t in rest.split("||")]
        return True if True in values else (None if None in values else False)
    values = [term(t) for t in rest.split("&&")]
    return False if False in values else (None if None in values else True)


def includes(text):
    """The includes that may be compiled: a branch goes only when it is known
    not to be taken."""
    stack = []  # [this branch may be compiled, one before it surely was]
    for line in text.replace("\\\n", " ").split("\n"):
        m = CONDITION.match(line)
        if m:
            kind, rest = m.groups()
            if kind == "endif":
                if stack:
                    stack.pop()
            elif kind in ("if", "ifdef", "ifndef"):
                value = condition(kind, rest)
                stack.append([value is not False, value is True])
            elif stack:
                value = True if kind == "else" else condition("if", rest)
                taken = stack[-1][1]
                stack[-1] = [not taken and value is not False, taken or value is True]
            continue
        if all(s[0] for s in stack):
            m = INCLUDE.match(line)
            if m:
                yield m.group(1)


def read(path):
    with open(path, "rb") as f:
        return f.read().replace(b"\r\n", b"\n")


def resolve(root, including, name):
    src = os.path.join(root, "src")
    for base in (os.path.dirname(including), src, os.path.join(src, "App", "ExpressionImage")):
        path = os.path.normpath(os.path.join(base, name))
        if os.path.isfile(path):
            return path
        stem, ext = os.path.splitext(path)
        if ext in (".h", ".cpp") and stem.endswith("Py") and os.path.isfile(stem + ".xml"):
            return stem + ".xml"
    return None


def collect(root, sources):
    left_out = tuple(os.path.normpath(os.path.join(root, p)) + os.sep for p in LEFT_OUT)
    todo = [os.path.normpath(os.path.abspath(s)) for s in sources]
    todo += [os.path.join(root, g) for g in GENERATORS]
    seen = set()
    while todo:
        path = todo.pop()
        if path in seen or path.startswith(left_out):
            continue
        seen.add(path)
        if path.endswith(".py"):
            continue
        text = read(path).decode("utf-8", "replace")
        for name in XML_INCLUDE.findall(text) if path.endswith(".xml") else includes(text):
            found = resolve(root, path, name)
            if found and found not in seen:
                todo.append(found)
    return sorted(os.path.relpath(p, root).replace(os.sep, "/") for p in seen)


def stamp(root, files):
    whole = hashlib.sha256()
    for name in files:
        digest = hashlib.sha256(read(os.path.join(root, name))).hexdigest()
        whole.update(("%s\t%s\n" % (name, digest)).encode("utf-8"))
    return whole.hexdigest()


def carries(wheel, wanted):
    """The stamp is compiled into the wheel's module as plain text."""
    with zipfile.ZipFile(wheel) as z:
        return any(wanted.encode() in z.read(n) for n in z.namelist() if n.endswith(".so"))


def build_paths(wheel):
    """Each entry of the wheel that holds paths of the box it was built on,
    with how many: every entry is read unpacked, the compiled ones too."""
    found = {}
    with zipfile.ZipFile(wheel) as z:
        for name in z.namelist():
            data = z.read(name)
            paths = set()
            for pattern in BUILD_PATHS:
                # an account's folder inside a path already counted is that path
                for m in pattern.finditer(data):
                    if not any(m.group(0) in path for path in paths):
                        paths.add(m.group(0))
            if paths:
                found[name] = len(paths)
    return found


def tell_build_paths(wheel, kind):
    """Names the entries, not the paths: the line may be read by others."""
    found = build_paths(wheel)
    for name in sorted(found):
        print(
            "%s: the sandbox's guest %s holds paths of the box it was built on: %d in its "
            "entry %s. The guest's own build (src/App/PyodideHost/guest) leaves none."
            % (kind, wheel, found[name], name),
            file=sys.stderr,
        )
    return len(found)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--list", action="store_true", help="print the files, one in a line")
    ap.add_argument("--out", help="write the stamp to this file, for the compiler")
    ap.add_argument("--depfile", help="write the files as dependencies of --out")
    ap.add_argument("--check", metavar="WHEEL", help="fail unless the wheel has this stamp")
    ap.add_argument("--check-warn", metavar="WHEEL", help="the same, but only say so")
    ap.add_argument(
        "--paths",
        metavar="WHEEL",
        help="fail if an entry of the wheel holds a path of the box it was built on; "
        "--check and --check-warn look for that too",
    )
    ap.add_argument("sources", nargs="*", help="the files the image compiles")
    args = ap.parse_args()
    if args.paths:
        if tell_build_paths(args.paths, "error"):
            return 1
        if not args.sources:
            return 0
    if not args.sources:
        ap.error("the files the image compiles are needed")
    root = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), *[".."] * 3))
    files = collect(root, args.sources)
    if args.list:
        print("\n".join(files))
    if args.out:
        text = (
            "// Generated by src/Tools/bindings/sandboxSourceStamp.py: the sha256 over\n"
            "// the %d source files of the sandbox's guest image.\n"
            'static const char FcxSourcesHash[] = "%s";\n' % (len(files), stamp(root, files))
        )
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        if args.depfile:
            deps = [os.path.join(root, name).replace(os.sep, "/") for name in files]
            deps = [d.replace(" ", "\\ ") for d in deps]
            with open(args.depfile, "w", encoding="utf-8", newline="\n") as f:
                f.write("%s: \\\n  %s\n" % (args.out.replace(" ", "\\ "), " \\\n  ".join(deps)))
    wheel = args.check or args.check_warn
    if wheel and tell_build_paths(wheel, "error" if args.check else "warning") and args.check:
        return 1
    if wheel and not carries(wheel, stamp(root, files)):
        print(
            "%s: the sandbox's guest %s was built from other sources than this program: "
            "formulas may give other results in it. Build the wheel from this checkout "
            "(src/App/PyodideHost/guest)%s"
            % (
                "error" if args.check else "warning",
                wheel,
                (
                    ", or set FREECAD_FCX_IMAGE_WHEEL_OTHER_SOURCES=ON to ship it all the same."
                    if args.check
                    else "."
                ),
            ),
            file=sys.stderr,
        )
        return 1 if args.check else 0
    if not args.list and not args.out and not wheel:
        print(stamp(root, files))


if __name__ == "__main__":
    sys.exit(main())
