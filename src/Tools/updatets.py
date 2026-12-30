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
   updatets

Authors:
  (c) 2010 Werner Mayer
  (c) 2019 FreeCAD Volunteers
  Licence: LGPL

Version:
  0.6
"""

import os, sys
import shutil
import subprocess
import re
import pathlib

directories = [
    {"tsname": "App", "workingdir": "./src/App", "tsdir": "Resources/translations"},
    {"tsname": "Base", "workingdir": "./src/Base", "tsdir": "Resources/translations"},
    {"tsname": "FreeCAD", "workingdir": "./src/Gui", "tsdir": "Language"},
    {
        "tsname": "AddonManager",
        "workingdir": "./src/Mod/AddonManager/",
        "tsdir": "Resources/translations",
    },
    {
        "tsname": "Arch",
        "workingdir": "./src/Mod/BIM/",
        "tsdir": "Resources/translations",
    },
    {
        "tsname": "Draft",
        "workingdir": "./src/Mod/Draft/",
        "tsdir": "Resources/translations",
    },
    {
        "tsname": "Drawing",
        "workingdir": "./src/Mod/Drawing/",
        "tsdir": "Gui/Resources/translations",
    },
    {
        "tsname": "Fem",
        "workingdir": "./src/Mod/Fem/",
        "tsdir": "Gui/Resources/translations",
    },
    {
        "tsname": "Inspection",
        "workingdir": "./src/Mod/Inspection/",
        "tsdir": "Gui/Resources/translations",
    },
    {
        "tsname": "Material",
        "workingdir": "./src/Mod/Material/",
        "tsdir": "Resources/translations",
    },
    {
        "tsname": "Mesh",
        "workingdir": "./src/Mod/Mesh/",
        "tsdir": "Gui/Resources/translations",
    },
    {
        "tsname": "MeshPart",
        "workingdir": "./src/Mod/MeshPart/",
        "tsdir": "Gui/Resources/translations",
    },
    {
        "tsname": "OpenSCAD",
        "workingdir": "./src/Mod/OpenSCAD/",
        "tsdir": "Resources/translations",
    },
    {
        "tsname": "PartDesign",
        "workingdir": "./src/Mod/PartDesign/",
        "tsdir": "Gui/Resources/translations",
    },
    {
        "tsname": "Part",
        "workingdir": "./src/Mod/Part/",
        "tsdir": "Gui/Resources/translations",
    },
    {
        "tsname": "CAM",
        "workingdir": "./src/Mod/CAM/",
        "tsdir": "Gui/Resources/translations",
    },
    {
        "tsname": "Points",
        "workingdir": "./src/Mod/Points/",
        "tsdir": "Gui/Resources/translations",
    },
    {
        "tsname": "ReverseEngineering",
        "workingdir": "./src/Mod/ReverseEngineering/",
        "tsdir": "Gui/Resources/translations",
    },
    {
        "tsname": "Robot",
        "workingdir": "./src/Mod/Robot/",
        "tsdir": "Gui/Resources/translations",
    },
    {
        "tsname": "Sketcher",
        "workingdir": "./src/Mod/Sketcher/",
        "tsdir": "Gui/Resources/translations",
    },
    {
        "tsname": "Spreadsheet",
        "workingdir": "./src/Mod/Spreadsheet/",
        "tsdir": "Gui/Resources/translations",
    },
    {
        "tsname": "StartPage",
        "workingdir": "./src/Mod/Start/",
        "tsdir": "Gui/Resources/translations",
    },
    {
        "tsname": "TechDraw",
        "workingdir": "./src/Mod/TechDraw/",
        "tsdir": "Gui/Resources/translations",
    },
    {
        "tsname": "Test",
        "workingdir": "./src/Mod/Test/",
        "tsdir": "Gui/Resources/translations",
    },
    {
        "tsname": "Tux",
        "workingdir": "./src/Mod/Tux/",
        "tsdir": "Resources/translations",
    },
    {
        "tsname": "Web",
        "workingdir": "./src/Mod/Web/",
        "tsdir": "Gui/Resources/translations",
    },
    {
        "tsname": "Help",
        "workingdir": "./src/Mod/Help/",
        "tsdir": "Resources/translations",
    },
]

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


def main(mod=None):

    find_tools()
    path = os.path.realpath(__file__)
    path = os.path.dirname(path)
    os.chdir(path)
    os.chdir("..")
    os.chdir("..")
    print("\n\n\n BEGINNING TRANSLATION EXTRACTION \n\n")
    if mod:
        for i in directories:
            if i["tsname"] == mod:
                print("WARNING - Updating", mod, "ONLY")
                update_translation(i)
                break
    else:
        for i in directories:
            update_translation(i)
    print(
        "\nIf updatets.py was run successfully, the next step is to run ./src/Tools/updatecrowdin.py"
    )
    print("stderr output from lupdate can be found in tsupdate_stderr.log")
    print("stdout output from lupdate can be found in tsupdate_stdout.log")


if __name__ == "__main__":
    if len(sys.argv[1:]) > 0:
        main(sys.argv[1])
    else:
        main()
