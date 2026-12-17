# SPDX-License-Identifier: LGPL-2.1-or-later
"""The build tree's TechDraw templates, hatch patterns and symbols are the source's, after any
build (register 600).

They reached the build tree by steps run after TechDraw's library was linked, so a file edited,
with no C++ change to relink the library, kept its old copy in the build tree, and the program
and the tests run from there read the old one. Every file of the three folders is checked: a
template the build brands (a title block carrying FreeCAD's logo or name, as
Branding/BrandTemplates.cmake picks them) is there; any other file is byte for byte the source's.

Usage: python td_resources_in_build_test.py <source Mod/TechDraw> <build Mod/TechDraw>
"""
import os
import re
import sys

# the templates the build writes again with Thundereal's logo and name: the pattern
# src/Mod/TechDraw/CMakeLists.txt installs them by
BRANDED = re.compile(rb'<g id="freecad-logo"|d="m-161\.05 23\.812|<t(?:span|ext)[^>]*>[^<]*FreeCAD')


def main():
    source_root, build_root = sys.argv[1], sys.argv[2]
    stale, missing, checked = [], [], 0
    for kind in ("Templates", "Patterns", "Symbols"):
        source = os.path.join(source_root, kind)
        for folder, _, files in os.walk(source):
            for name in files:
                src = os.path.join(folder, name)
                rel = os.path.join(kind, os.path.relpath(src, source))
                dst = os.path.join(build_root, rel)
                checked += 1
                if not os.path.isfile(dst):
                    missing.append(rel)
                    continue
                data = open(src, "rb").read()
                if kind == "Templates" and folder == source and BRANDED.search(data):
                    continue  # written again by the branding, after the copy
                if open(dst, "rb").read() != data:
                    stale.append(rel)
    for rel in missing:
        print("FAIL %s: not in the build tree" % rel)
    for rel in stale:
        print("FAIL %s: the build tree has an old copy" % rel)
    print("%d files checked, %d missing, %d old" % (checked, len(missing), len(stale)))
    return 1 if missing or stale else 0


if __name__ == "__main__":
    sys.exit(main())
