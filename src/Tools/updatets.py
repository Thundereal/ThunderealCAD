#!/usr/bin/python3

# SPDX-License-Identifier: LGPL-2.1-or-later
# ***************************************************************************
# *                                                                         *
# *   Copyright (c) 2010 Werner Mayer <wmayer@users.sourceforge.net>        *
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
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU      *
# *   Lesser General Public License for more details.                       *
# *                                                                         *
# *   You should have received a copy of the GNU Lesser General Public      *
# *   License along with FreeCAD. If not, see                               *
# *   <https://www.gnu.org/licenses/>.                                      *
# *                                                                         *
# ***************************************************************************

# Changelog:
# 0.6 Qt 6 only; lupdate and lconvert are found as lupdate6 and lconvert6 too
#     The list of modules is made from the tree
#     A crash or a hang of lupdate, or a module without a result, stops the run
#     qApp->translate() is read; no text the code asks for may leave a .ts
# 0.5 Add support for Qt 6 lupdate (which fixes MANY bugs and should be preferred)
# 0.4 Refactor to always try both C++ and Python translations
# 0.3 User-friendly output
#     Corrections
#     Added Changelog
# 0.2 Add Qt5 support
#     Add "no obsolete" flags in order to fix 'ghost strings' in Crowdin
# 0.1 Initial Release


Usage = """updatets - update all .ts files found in the source directories

Usage:
   updatets [--list] [--timeout SECONDS] [--extra MODULE=PATH] [module ...]

Authors:
  (c) 2010 Werner Mayer
  (c) 2019 FreeCAD Volunteers
  Licence: LGPL

Version:
  0.6
"""

import argparse
import os, sys
import shutil
import subprocess
import re
import pathlib
import tempfile
import xml.etree.ElementTree as ET

# Where a module keeps its translations, from the module's folder.
TS_FOLDERS = ["Resources/translations", "Gui/Resources/translations"]


def find_modules(top="."):
    """Makes the list of modules from what is in the tree, so that a module
    cannot be forgotten: a module is taken when it HAS a translations folder.

    Looked at are src/App, src/Base and every folder of src/Mod, each for
    Resources/translations and Gui/Resources/translations, and src/Gui for
    Language. The English file of a folder is the one .ts whose name has no
    language code (no "_"); its name is the module's name here, which is not
    always the folder's (Arch in BIM, StartPage in Start, FreeCAD in Gui). A
    translations folder without any such file gets one named as the module's
    folder.

    Returns the list, and the names of the src/Mod folders that have no
    translations folder: those are named in the output and are no error."""

    modules = []
    without = []
    places = [("src/App", TS_FOLDERS), ("src/Base", TS_FOLDERS), ("src/Gui", ["Language"])]
    mod_root = os.path.join(top, "src", "Mod")
    for name in sorted(os.listdir(mod_root)):
        if os.path.isdir(os.path.join(mod_root, name)):
            places.append(("src/Mod/" + name, TS_FOLDERS))
    for workingdir, tsdirs in places:
        found = False
        for tsdir in tsdirs:
            folder = os.path.join(top, workingdir, tsdir)
            if not os.path.isdir(folder):
                continue
            found = True
            english = sorted(
                f[:-3] for f in os.listdir(folder) if f.endswith(".ts") and "_" not in f
            )
            if len(english) > 1:
                raise SystemExit(
                    f"updatets: {workingdir}/{tsdir} has more than one .ts file without a"
                    f" language code: {', '.join(english)}"
                )
            tsname = english[0] if english else os.path.basename(workingdir)
            modules.append({"tsname": tsname, "workingdir": "./" + workingdir, "tsdir": tsdir})
        if not found and workingdir.startswith("src/Mod/"):
            without.append(os.path.basename(workingdir))
    return modules, without


def select_modules(modules, names):
    """The entries asked for by name: the name of the .ts file (Arch) or of
    the module's folder (BIM). A name that fits none stops the run."""

    chosen = []
    for name in names:
        fits = [
            m
            for m in modules
            if name in (m["tsname"], os.path.basename(m["workingdir"].rstrip("/")))
        ]
        if not fits:
            known = ", ".join(m["tsname"] for m in modules)
            raise SystemExit(f"updatets: no module '{name}' has a translations folder ({known})")
        chosen.extend(m for m in fits if m not in chosen)
    return chosen


# Files lupdate is not given, by their path from the top of the repository,
# each with the reason. Keep the list short and the reasons true: a file here
# is read by nobody, so it must hold no text to translate. Take an entry out
# when the reason is gone, and the file's entry when the file is.
EXCLUDED_FILES = {
    "src/Mod/BIM/nativeifc/ifc_selftest.py": "lupdate 6.11.2 dies on it with a segmentation"
    " fault, and with it the whole module's run; it holds no text to translate",
}

# Seconds one lupdate call may take (--timeout). The largest module, the Gui,
# takes a few seconds; a call that is not back by then hangs.
TIMEOUT = 120

# The kinds of file lupdate is given. Qt 6's lupdate reads all of them itself:
# C and C++, Qt Designer forms, Java, JavaScript and QML, resource lists, Python.
EXTENSIONS = [
    "java",
    "jui",
    "ui",
    "c",
    "c++",
    "cc",
    "cpp",
    "cxx",
    "ch",
    "h",
    "h++",
    "hh",
    "hpp",
    "hxx",
    "js",
    "qs",
    "qml",
    "qrc",
    "py",
]

# Spellings of a translate call that lupdate (6.11.2) does not read, and what
# lupdate is given in their place. The sources are NOT changed and need not
# be: lupdate reads a copy of the module in a temporary folder, in which only
# these spellings are replaced, each within its line, so that the files and
# line numbers the .ts records are the real ones. How a text has to be marked
# is unchanged; this only adds the forms below to the ones lupdate takes.
REWRITES = [
    (
        re.compile(rb"\bqApp[ \t]*->[ \t]*translate[ \t]*\("),
        b"QCoreApplication::translate(",
    ),
    (
        re.compile(rb"\bQ(?:Core|Gui)?Application::instance\(\)[ \t]*->[ \t]*translate[ \t]*\("),
        b"QCoreApplication::translate(",
    ),
]

# The kinds of file the replacements above are made in (C and C++), and the
# kind an extra input may have beside EXTENSIONS: text written at build time
# for an #include.
C_KINDS = ["c", "c++", "cc", "cpp", "cxx", "ch", "h", "h++", "hh", "hpp", "hxx", "inl"]
EXTRA_KINDS = ["inl"]

# Files a build writes beside the sources that say again what a source file
# says; never taken from an extra input folder.
BY_PRODUCTS = ("moc_", "ui_", "qrc_")

# What makes the file of a cog template (name.cog.cpp), as the build does it
# (generate_from_cog() in cMake/FreeCadMacros.cmake). The configure of the
# program needs cogapp too, so it is there wherever the tree is built. -B: the
# tables it reads leave no compiled copy in the source tree.
COG = [sys.executable, "-B", "-m", "cogapp", "-d"]
GENERATES = re.compile(r"^[ \t]*generate_from_cog\(\s*([^\s()]+)\s+([^\s()]+)", re.M)

# Extra input per module (--extra NAME=PATH), for text that is not in the
# source tree: files a build generates by other means than cog, whose files
# are made here. Empty unless asked for. PATH is a file, read as if it lay at the top of the
# module's folder, or a folder that stands for the module's folder in another
# tree (build/src/Gui for src/Gui): its files of the kinds in EXTENSIONS and
# EXTRA_KINDS are laid over the copy, by-products and names the source tree
# has excepted.
EXTRA_INPUTS = {}

# A call that names its context: translate("Context", "text" ...) in C++ and
# Python, and the QT_TRANSLATE_NOOP family. tr("text") takes its context from
# the class around it, which only a parser knows; it is not looked for.
CALL = re.compile(r"\b(?:translate|QT_TRANSLATE_N?_?NOOP3?(?:_UTF8)?)\s*\(")
LITERAL = re.compile(r"\s*((?:u8|[uUbBrRfFL])*)(\"\"\"|'''|\"|')")
ESCAPE = re.compile(r"\\(x[0-9a-fA-F]{1,2}|u[0-9a-fA-F]{4}|[0-7]{1,3}|\n|.)", re.S)
ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b", "f": "\f", "v": "\v"}

LUPDATE = ""
LCONVERT = ""


def find_tools():
    """Finds lupdate and lconvert of Qt 6, under the names Qt gives them
    (lupdate, lconvert) or the ones distributions give them beside another Qt
    (lupdate6, lconvert6). Any other Qt is refused: its lupdate needs a
    project file and a second tool for Python, and this script no longer
    drives those."""

    print(Usage + "\nFirst, lets find all necessary tools on your system")
    global LUPDATE, LCONVERT

    LUPDATE = shutil.which("lupdate6") or shutil.which("lupdate")
    if not LUPDATE:
        raise SystemExit("updatets: cannot find lupdate6 or lupdate")
    p = subprocess.run([LUPDATE, "-version"], check=True, stdout=subprocess.PIPE)
    lupdate_version = p.stdout.decode()
    result = re.search(r"\b(\d+)\.(\d+)\.(\d+)", lupdate_version)
    if not result:
        raise SystemExit(f"updatets: cannot read a version from '{lupdate_version.strip()}'")
    if int(result.group(1)) != 6:
        raise SystemExit(f"updatets: {LUPDATE} is of Qt {result.group(0)}; Qt 6 is needed")
    print(f"Found Qt {result.group(0)}")

    LCONVERT = shutil.which("lconvert6") or shutil.which("lconvert")
    if not LCONVERT:
        raise SystemExit("updatets: cannot find lconvert6 or lconvert")
    print(
        "\nAll Qt tools have been found!\n",
        "\t" + LUPDATE + "\n",
        "\t" + LCONVERT + "\n",
    )
    print("==============================================\n")


def fail(message):
    """Stops the run. Nothing this script finds wrong is passed over in
    silence: the exit status is not zero and the message says what and where."""

    raise SystemExit("updatets: ERROR: " + message)


def list_files(entry):
    """The files of a module lupdate is given, as paths from the module's
    folder, and the ones left out by EXCLUDED_FILES."""

    top = os.getcwd()
    start = os.path.join(top, entry["workingdir"])
    taken = []
    left_out = []
    for root, dirs, files in os.walk(start):
        dirs.sort()
        for f in sorted(files):
            if pathlib.Path(f).suffix[1:] not in EXTENSIONS:
                continue
            full = os.path.join(root, f)
            from_top = os.path.relpath(full, top).replace(os.sep, "/")
            if from_top in EXCLUDED_FILES:
                left_out.append(from_top)
                continue
            taken.append("./" + os.path.relpath(full, start).replace(os.sep, "/"))
    return taken, left_out


def run_tool(command, cwd, what):
    """Runs lupdate or lconvert and stops the run when it does not end well:
    not back in time, killed by a signal (a crash), or a status that is not 0."""

    try:
        p = subprocess.run(
            command,
            cwd=cwd,
            capture_output=True,
            timeout=TIMEOUT,
            encoding="utf-8",
            errors="replace",
        )
    except subprocess.TimeoutExpired:
        fail(f"{what}: {os.path.basename(command[0])} was not back after {TIMEOUT} s (--timeout)")
    if p.returncode != 0:
        how = (
            f"was killed by signal {-p.returncode} (it crashed)"
            if p.returncode < 0
            else f"ended with status {p.returncode}"
        )
        last = "\n".join(p.stderr.strip().splitlines()[-5:])
        fail(f"{what}: {os.path.basename(command[0])} {how}\n{last}")
    return p


def _unescape(m):
    e = m.group(1)
    if e == "\n":
        return ""
    if e[0] in "xu" and len(e) > 1:
        return chr(int(e[1:], 16))
    if e[0] in "01234567":
        return chr(int(e, 8))
    return ESCAPES.get(e, e)


def read_literal(text, pos, python):
    """The string literal at pos, or the row of literals (C++ and Python join
    literals that follow each other). Returns its value and where it ends, or
    None and pos when what stands there is no literal."""

    parts = []
    while True:
        m = LITERAL.match(text, pos)
        if not m:
            break
        prefix, quote = m.group(1), m.group(2)
        i = m.end()
        if not python and "R" in prefix:
            # C++ raw literal: R"delim( ... )delim"
            d = re.compile(r"([^()\\\s]{0,16})\(").match(text, i)
            if not d:
                break
            close = ")" + d.group(1) + '"'
            end = text.find(close, d.end())
            if end < 0:
                break
            parts.append(text[d.end() : end])
            pos = end + len(close)
            continue
        raw = python and "r" in prefix.lower()
        start = i
        while i < len(text) and not text.startswith(quote, i):
            if text[i] == "\\":
                i += 1
            elif text[i] == "\n" and len(quote) == 1:
                return None, pos
            i += 1
        if i >= len(text):
            return None, pos
        value = text[start:i]
        parts.append(value if raw else ESCAPE.sub(_unescape, value))
        pos = i + len(quote)
    if not parts:
        return None, pos
    return "".join(parts), pos


def _commented(text, pos, python):
    line = text[text.rfind("\n", 0, pos) + 1 : pos]
    if python:
        return line.lstrip().startswith("#")
    cut = line.find("//")
    if cut >= 0 and line[:cut].count('"') % 2 == 0:
        return True
    return text.rfind("/*", 0, pos) > text.rfind("*/", 0, pos)


def calls_in(text, python):
    """The (context, text) pairs of the translate calls in a source text that
    name their context with a literal. Calls in a comment are passed over;
    calls under #if 0 are not, lupdate reads those too."""

    found = set()
    for m in CALL.finditer(text):
        if _commented(text, m.start(), python):
            continue
        context, pos = read_literal(text, m.end(), python)
        if context is None:
            continue
        comma = re.compile(r"\s*,").match(text, pos)
        if not comma:
            continue
        source, pos = read_literal(text, comma.end(), python)
        if source:
            found.add((context, source))
    return found


def asked_for(paths):
    """What the code asks for, by this script's own reading of the sources:
    {(context, text): [files]} over the files given (paths from the top)."""

    calls = {}
    for path in paths:
        kind = pathlib.Path(path).suffix[1:]
        if kind != "py" and kind not in C_KINDS:
            continue
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
        for pair in calls_in(text, kind == "py"):
            calls.setdefault(pair, []).append(path)
    return calls


def read_texts(tsfile):
    """{(context, source): [location files]} of a .ts file; obsolete entries
    are not texts. An absent file has none."""

    texts = {}
    if not os.path.isfile(tsfile):
        return texts
    for context in ET.parse(tsfile).getroot().iter("context"):
        name = context.findtext("name") or ""
        for message in context.iter("message"):
            translation = message.find("translation")
            if translation is not None and translation.get("type") in ("obsolete", "vanished"):
                continue
            pair = (name, message.findtext("source") or "")
            places = [loc.get("filename") or "" for loc in message.findall("location")]
            texts.setdefault(pair, []).extend(places)
    return texts


def is_generated(place, tsfolder):
    """Whether a location recorded in a .ts is a file that a build writes: a
    cog template itself (name.cog.ext), or a file that is not in the source
    tree while a template name.cog.* lies where it would be."""

    name = os.path.basename(place)
    if ".cog." in name:
        return True
    full = os.path.normpath(os.path.join(tsfolder, place))
    if os.path.exists(full):
        return False
    folder = os.path.dirname(full)
    stem = name.split(".")[0]
    return os.path.isdir(folder) and any(f.startswith(stem + ".cog.") for f in os.listdir(folder))


def check_vanished(before, after, calls, tsfolder):
    """Sorts the texts that were in the .ts and are not in the new one.

    Returns (asked, generated, gone):
      asked      the code still asks for it: a translate call with this
                 context and text stands in a source file. lupdate missed
                 it. This is the error the run stops for.
      generated  all its recorded places are files a build writes
                 (is_generated), or the only calls stand in cog templates:
                 this script does not read those unless they are given
                 with --extra. Listed, no error.
      gone       the rest: the text left the code."""

    asked, generated, gone = [], [], []
    for pair in sorted(set(before) - set(after)):
        files = calls.get(pair, [])
        real = [f for f in files if ".cog." not in os.path.basename(f)]
        places = before[pair]
        if real:
            asked.append((pair, real))
        elif files or (places and all(is_generated(p, tsfolder) for p in places)):
            generated.append((pair, files or places))
        else:
            gone.append(pair)
    return asked, generated, gone


def _rewrite(data, kind):
    """The text lupdate is given for a file: REWRITES applied to C and C++."""

    count = 0
    if kind in C_KINDS:
        for pattern, replacement in REWRITES:
            data, n = pattern.subn(replacement, data)
            count += n
    return data, count


def cog_files(taken, start):
    """The cog templates among a module's files, each with the file the build
    makes of it, both as paths from the module's folder. The name is the one a
    CMakeLists.txt of the module gives it (WorkerParams.cog.cpp makes a
    WorkerParams.inl), or the template's own without the .cog."""

    names = {}
    for root, dirs, files in os.walk(start):
        if "CMakeLists.txt" in files:
            lists = os.path.join(root, "CMakeLists.txt")
            with open(lists, encoding="utf-8", errors="replace") as f:
                for template, made in GENERATES.findall(f.read()):
                    names[os.path.normpath(os.path.join(root, template))] = made
    found = []
    for rel in taken:
        folder, name = os.path.split(rel)
        if ".cog." in name:
            made = names.get(os.path.normpath(os.path.join(start, rel)))
            made = os.path.basename(made) if made else name.replace(".cog.", ".", 1)
            found.append((rel, folder + "/" + made))
    return found


def make_copy(entry, taken, folder):
    """Copies the module's files, what cog makes of its templates, and its
    extra inputs, to folder with REWRITES applied. Returns the list for lupdate
    and the number of calls that were respelled."""

    top = os.getcwd()
    start = os.path.join(top, entry["workingdir"])
    listed = list(taken)
    respelled = 0

    def put(source, rel):
        nonlocal respelled
        target = os.path.join(folder, rel)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(source, "rb") as f:
            data, n = _rewrite(f.read(), pathlib.Path(rel).suffix[1:])
        respelled += n
        with open(target, "wb") as f:
            f.write(data)

    for rel in taken:
        put(os.path.join(start, rel), rel)
    for template, rel in cog_files(taken, start):
        if os.path.exists(os.path.join(start, rel)):
            continue
        made = os.path.join(folder, rel + ".made")
        path = os.path.join(start, template)
        run_tool(
            COG + ["-o", made, os.path.basename(path)],
            os.path.dirname(path),
            f"{entry['tsname']}: making {rel[2:]} of {template[2:]} (cogapp is needed for it)",
        )
        if not os.path.isfile(made) or not os.path.getsize(made):
            fail(f"{entry['tsname']}: cog made nothing of {template[2:]}")
        put(made, rel)
        os.remove(made)
        listed.append(rel)
        print(f"    ({rel[2:]} is made of {template[2:]}, which has its texts)")
    for extra in EXTRA_INPUTS.get(entry["tsname"], []):
        if os.path.isfile(extra):
            candidates = [(extra, "./" + os.path.basename(extra))]
        elif os.path.isdir(extra):
            candidates = []
            for root, dirs, files in os.walk(extra):
                dirs.sort()
                for f in sorted(files):
                    kind = pathlib.Path(f).suffix[1:]
                    if kind in EXTENSIONS + EXTRA_KINDS and not f.startswith(BY_PRODUCTS):
                        full = os.path.join(root, f)
                        rel = "./" + os.path.relpath(full, extra).replace(os.sep, "/")
                        candidates.append((full, rel))
        else:
            fail(f"{entry['tsname']}: the extra input {extra} is neither a file nor a folder")
        for full, rel in candidates:
            if rel not in listed and not os.path.exists(os.path.join(start, rel)):
                put(full, rel)
                listed.append(rel)
                print(f"    (extra input: {full} read as {rel[2:]})")
    return listed, respelled


def update_translation(entry):
    """Renews the English .ts of one module. lupdate works on a copy in a
    temporary folder; the tree gets the new file only when every check held."""

    global LUPDATE, LCONVERT
    cur = os.getcwd()
    name = entry["tsname"]
    tsfile = os.path.join(entry["tsdir"], name + ".ts")
    tree_ts = os.path.join(cur, entry["workingdir"], tsfile)

    taken, left_out = list_files(entry)
    for f in left_out:
        print(f"    (NOTE: {f} is left out: {EXCLUDED_FILES[f]})")
    if not taken:
        fail(f"{name}: no source file found under {entry['workingdir'][2:]}")

    with tempfile.TemporaryDirectory(prefix="updatets-") as scratch:
        workingdir = os.path.join(scratch, entry["workingdir"])
        listed, respelled = make_copy(entry, taken, workingdir)
        if respelled:
            print(f"    ({respelled} qApp->translate() calls given to lupdate in its own spelling)")
        os.makedirs(os.path.join(workingdir, entry["tsdir"]), exist_ok=True)
        if os.path.isfile(tree_ts):
            shutil.copyfile(tree_ts, os.path.join(workingdir, tsfile))
        with open(os.path.join(workingdir, "files_to_translate.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(listed) + "\n")

        # lupdate scans the source files itself, in every language it knows, so it is a
        # single call.
        p = run_tool(
            [
                LUPDATE,
                "@files_to_translate.txt",
                "-I",
                "./",
                "-recursive",
                "-no-sort",
                "-ts",
                tsfile,
            ],
            workingdir,
            name,
        )
        if not p.stdout:
            fail(f"{name}: lupdate said nothing; what it wrote is not to be trusted")

        with open(f"{cur}/tsupdate_stdout.log", "a", encoding="utf-8") as f:
            f.write(p.stdout)
            print(p.stdout, flush=True)

        with open(f"{cur}/tsupdate_stderr.log", "a", encoding="utf-8") as f:
            f.write(p.stderr.replace(workingdir, os.path.join(cur, entry["workingdir"])))

        # Strip out obsolete strings, and make sure there are no translations in the main *.ts file
        run_tool([LCONVERT, "-drop-translations", "-i", tsfile, "-o", tsfile], workingdir, name)

        result = os.path.join(workingdir, tsfile)
        if not os.path.isfile(result):
            fail(f"{name}: the run made no file {entry['workingdir'][2:]}/{tsfile}")

        # No text may leave the .ts that the code still asks for. The sources are
        # read once more, by this script, the files left out included.
        before = read_texts(tree_ts)
        after = read_texts(result)
        if set(before) - set(after):
            sources = [
                os.path.normpath(os.path.join(entry["workingdir"], rel)) for rel in taken
            ] + left_out
            asked, generated, gone = check_vanished(
                before, after, asked_for(sources), os.path.dirname(tree_ts)
            )
            print(f"    {len(gone)} text(s) left the code")
            if generated:
                print(
                    f"    Texts of generated files, not read here (give the files with --extra):"
                    f" {len(generated)}"
                )
                for (context, source), where in generated:
                    print(f"        [{context}] {source!r}  ({where[0]})")
            if asked:
                lines = "\n".join(
                    f"        [{context}] {source!r}  ({where[0]})"
                    for (context, source), where in asked
                )
                fail(
                    f"{name}: {len(asked)} text(s) the code still asks for would leave"
                    f" {entry['workingdir'][2:]}/{tsfile}; lupdate did not find them."
                    f" The file in the tree is left as it was.\n{lines}"
                )

        shutil.copyfile(result, tree_ts)


def main(mod=None, list_only=False):
    """mod: nothing for every module, or one name, or a list of names."""

    path = os.path.realpath(__file__)
    path = os.path.dirname(path)
    os.chdir(path)
    os.chdir("..")
    os.chdir("..")
    modules, without = find_modules()
    names = [mod] if isinstance(mod, str) else list(mod or [])
    chosen = select_modules(modules, names) if names else modules
    if list_only:
        for m in modules:
            print(f"{m['tsname']:20s} {m['workingdir'][2:]}/{m['tsdir']}/{m['tsname']}.ts")
        print("no translations folder: " + ", ".join(without))
        return
    find_tools()
    print("\n\n\n BEGINNING TRANSLATION EXTRACTION \n\n")
    if names:
        print("WARNING - Updating", ", ".join(m["tsname"] for m in chosen), "ONLY")
    for i in chosen:
        update_translation(i)
    print("no translations folder: " + ", ".join(without))
    print(
        "\nThe English .ts files are written. The next step is ./src/Tools/tsmerge.py,"
        " which takes upstream's translations into the language files"
        " (docs/TranslationRefresh.md)."
    )
    print("stderr output from lupdate can be found in tsupdate_stderr.log")
    print("stdout output from lupdate can be found in tsupdate_stdout.log")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Update the English .ts file of every module that has a translations"
        " folder, or of the modules named."
    )
    parser.add_argument(
        "modules",
        nargs="*",
        metavar="module",
        help="name of a .ts file (Part, Arch, FreeCAD) or of a module's folder (BIM, Gui)",
    )
    parser.add_argument(
        "--list", action="store_true", help="print the modules found in the tree and stop"
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=TIMEOUT,
        metavar="SECONDS",
        help="how long one lupdate call may take before the run stops with an error"
        " (default %(default)s)",
    )
    parser.add_argument(
        "--extra",
        action="append",
        default=[],
        metavar="MODULE=PATH",
        help="one more file or folder for lupdate to read for a module, for text that is not"
        " in the source tree (files a build generates). A file is read as if it lay at the"
        " top of the module's folder; a folder stands for the module's folder in another"
        " tree (build/src/Gui for src/Gui). May be given more than once",
    )
    args = parser.parse_args()
    TIMEOUT = args.timeout
    for extra in args.extra:
        module, sep, where = extra.partition("=")
        if not sep or not where:
            parser.error(f"--extra wants MODULE=PATH, not '{extra}'")
        EXTRA_INPUTS.setdefault(module, []).append(os.path.abspath(where))
    main(args.modules, list_only=args.list)
