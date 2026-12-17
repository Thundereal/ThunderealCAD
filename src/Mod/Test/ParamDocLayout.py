# SPDX-License-Identifier: LGPL-2.1-or-later
"""How a setting's documentation is laid out (register 384).

A setting's doc is shown wrapped, some 70 characters wide, wherever it
shows: the preferences, the parameter editor and the omni search join its
single line breaks into spaces and keep a blank line as a paragraph break.
So a doc is written as paragraphs, with no line breaks of its own, and no
word of it is too long to wrap.

The docs written before that rule are listed in ParamDocLineBreaks.txt by
path and a hash of their text: one that is changed loses its place there
and is held to the rule. The list only shrinks.
"""

import hashlib
import importlib
import os
import re
import unittest

import FreeCAD

# the libraries whose generated classes describe settings, loaded so that
# their registrars have run; one not built is skipped
LIBRARIES = (
    "FreeCADGui", "Part", "PartDesign", "Sketcher", "TechDraw", "Mesh", "Points",
    "Spreadsheet", "Fem", "CAM", "AssemblyApp", "Materials", "Start", "Inspection",
    "Import", "Surface", "Draft",
)  # fmt: skip

# a line break that is not part of a blank line
HAND_BREAK = re.compile(r"(?<!\n)\n(?!\n)")


def doc_hash(doc):
    return hashlib.sha1(doc.encode("utf-8")).hexdigest()[:10]


def all_params():
    for name in LIBRARIES:
        try:
            importlib.import_module(name)
        except ImportError:
            pass
    return FreeCAD.listParams()


def written_before():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ParamDocLineBreaks.txt")
    known = set()
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                known.add(tuple(line.rsplit(" ", 1)))
    return known


class TestParamDocLayout(unittest.TestCase):
    def test_no_line_breaks_of_its_own(self):
        """A doc's paragraphs carry no line breaks, unless it is one written
        before the rule and not changed since."""
        known = written_before()
        bad = []
        for row in all_params():
            doc = row["doc"].strip()
            if not HAND_BREAK.search(doc):
                continue
            if (row["displayPath"], doc_hash(row["doc"])) in known:
                continue
            bad.append(row["displayPath"])
        self.assertEqual(bad, [])

    def test_no_word_too_long_to_wrap(self):
        """No word of a doc is longer than the 70 characters it is wrapped at."""
        bad = []
        for row in all_params():
            for word in row["doc"].split():
                if len(word) > 70:
                    bad.append("%s: %s" % (row["displayPath"], word[:40]))
        self.assertEqual(bad, [])
