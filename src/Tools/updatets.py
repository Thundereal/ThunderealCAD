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
   updatets [--list] [--timeout SECONDS] [module ...]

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
        p = subprocess.run(command, cwd=cwd, capture_output=True, timeout=TIMEOUT, encoding="utf-8")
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


def update_translation(entry):

    global LUPDATE, LCONVERT
    cur = os.getcwd()
    name = entry["tsname"]
    workingdir = os.path.join(cur, entry["workingdir"])
    tsfile = os.path.join(entry["tsdir"], name + ".ts")

    taken, left_out = list_files(entry)
    for f in left_out:
        print(f"    (NOTE: {f} is left out: {EXCLUDED_FILES[f]})")
    if not taken:
        fail(f"{name}: no source file found under {entry['workingdir']}")
    with open(os.path.join(workingdir, "files_to_translate.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(taken) + "\n")

    # lupdate scans the source files itself, in every language it knows, so it is a
    # single call.
    p = run_tool(
        [LUPDATE, "@files_to_translate.txt", "-I", "./", "-recursive", "-no-sort", "-ts", tsfile],
        workingdir,
        name,
    )
    if not p.stdout:
        fail(f"{name}: lupdate said nothing; what it wrote is not to be trusted")

    with open(f"{cur}/tsupdate_stdout.log", "a", encoding="utf-8") as f:
        f.write(p.stdout)
        print(p.stdout, flush=True)

    with open(f"{cur}/tsupdate_stderr.log", "a", encoding="utf-8") as f:
        f.write(p.stderr)

    # Strip out obsolete strings, and make sure there are no translations in the main *.ts file
    run_tool([LCONVERT, "-drop-translations", "-i", tsfile, "-o", tsfile], workingdir, name)

    if not os.path.isfile(os.path.join(workingdir, tsfile)):
        fail(f"{name}: the run made no file {entry['workingdir']}/{tsfile}")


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
        "\nIf updatets.py was run successfully, the next step is to run ./src/Tools/updatecrowdin.py"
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
    args = parser.parse_args()
    TIMEOUT = args.timeout
    main(args.modules, list_only=args.list)
