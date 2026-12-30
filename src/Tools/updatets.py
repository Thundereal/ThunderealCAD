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
   updatets [--list] [module ...]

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


# Exclude these files from consideration
excluded_files = [
    ("Path", "UtilsArguments.py"),  # Causes lupdate to hang
    ("Path", "refactored_centroid_post.py"),  # lupdate bug causes failure on line 245
    ("Path", "refactored_grbl_post.py"),  # lupdate bug causes failure on line 212
    ("Path", "refactored_linuxcnc_post.py"),  # lupdate bug causes failure on line 178
    ("Path", "refactored_mach3_mach4_post.py"),  # lupdate bug causes failure on line 186
    ("Path", "refactored_test_post.py"),  # lupdate bug causes failure on lines 42 and 179
]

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


def update_translation(entry):

    global LUPDATE, LCONVERT
    cur = os.getcwd()
    os.chdir(entry["workingdir"])
    tsBasename = os.path.join(entry["tsdir"], entry["tsname"])

    # lupdate scans the source files itself, in every language it knows, so it is a
    # single call. For Windows compatibility, do most of the work in Python:
    with open("files_to_translate.txt", "w", encoding="utf-8") as file_list:
        for root, dirs, files in os.walk("./"):
            for f in files:
                skip = False
                for exclusion in excluded_files:
                    if entry["tsname"] == exclusion[0] and f == exclusion[1]:
                        print(
                            f"    (NOTE: Excluding file {f} because it is in the excluded_files list)"
                        )
                        skip = True
                        break
                if not skip and pathlib.Path(f).suffix[1:] in EXTENSIONS:
                    file_list.write(os.path.join(root, f) + "\n")

    try:
        p = subprocess.run(
            [
                LUPDATE,
                "@files_to_translate.txt",
                "-I",
                "./",
                "-recursive",
                "-no-sort",
                "-ts",
                f"{tsBasename}.ts",
            ],
            capture_output=True,
            timeout=60,
            encoding="utf-8",
        )
        if not p:
            raise RuntimeError("No return result from lupdate")
        if not p.stdout:
            raise RuntimeError("No stdout from lupdate")
    except Exception as e:
        print("*" * 80)
        print("*" * 80)
        print("*" * 80)
        print(f"ERROR RUNNING lupdate -- TRANSLATIONS FOR {entry['tsname']} PROBABLY FAILED...")
        print(str(e))
        print("*" * 80)
        print("*" * 80)
        print("*" * 80)
        os.chdir(cur)
        return

    with open(f"{cur}/tsupdate_stdout.log", "a", encoding="utf-8") as f:
        f.write(p.stdout)
        print(p.stdout, flush=True)

    with open(f"{cur}/tsupdate_stderr.log", "a", encoding="utf-8") as f:
        f.write(p.stderr)

    # Strip out obsolete strings, and make sure there are no translations in the main *.ts file
    subprocess.run(
        [
            LCONVERT,
            "-drop-translations",
            "-i",
            f"{tsBasename}.ts",
            "-o",
            f"{tsBasename}.ts",
        ]
    )

    os.chdir(cur)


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
    args = parser.parse_args()
    main(args.modules, list_only=args.list)
