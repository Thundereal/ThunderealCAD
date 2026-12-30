# SPDX-License-Identifier: LGPL-2.1-or-later
"""The translation tools of src/Tools (updatets.py, tsmerge.py, tscheck.py, tslib.py), on
tiny .ts files in a temporary folder. FreeCAD is not started, and nothing is installed.

What is checked (docs/TranslationRefresh.md tells what the tools are for):

  tsmerge.py
  - a translation marked as the fork's own (<translatorcomment>fork-own...) stays, though
    upstream has another; upstream's is taken where the tree's entry is not marked;
  - upstream's translation with a broken placeholder, and one with the wrong number of plural
    forms, are refused, the tree's entries stay, and both are in the report; one with a lost
    accelerator is taken and listed;
  - a text that left the English file is dropped, a new text comes in only with a translation;
  - the file keeps its shape: the result is, byte for byte, the old file with exactly the
    expected lines changed, with LF and with CRLF line endings;
  - a second run changes nothing, and --add-untranslated puts in every text;
  - an upstream file that is not XML stops the run with status 1 and nothing written.
  - --create-missing makes a language file upstream has and the tree lacks, only for a
    language the program offers (one src/Gui/Language has a file for) and only where there
    is a translation to take; the made file is listed in the module's .qrc where that lists
    .qm files by name, written as its neighbours are, and not in a .qrc that names none;
  - a module that keeps .qm files in the tree gets the .qm of each changed or made file
    written beside the kept ones, a module that keeps none gets none; without lrelease, or
    with an lrelease that fails, the run ends with status 1 and nothing is written. These
    rows use a stand-in for lrelease, so they run everywhere.
  tscheck.py
  - each kind of fault is found, and sound translations are not flagged.
  updatets.py
  - the module list is made from the tree, and a folder without translations is named;
  - qApp->translate( is respelled within its line, and nothing else is;
  - a text that would leave the .ts while a translate call still asks for it is told apart
    from one that left the code and from one of a generated file;
  - a tool that crashes, fails or hangs stops the run;
  - the file a build makes of a cog template is made in the copy, named as the CMakeLists.txt
    names it, and nothing in the tree; a template that fails or gives nothing stops the run.
    With cogapp (else skipped, and said so): its text is in the copy lupdate reads.
  With lupdate of Qt 6 on PATH (else these rows are skipped, and say so): the vanish check
  stops a real run and leaves the .ts as it was; the same run with the respelling keeps the
  text; and the own mark comes through lupdate, lconvert and lrelease. With lrelease on
  PATH: the .qm written beside a kept one is a real one, and a broken .ts fails the step.

Run it as: python3 tests/scripts/translation_tools_test.py
Exit 0 when every row passes.
"""

import contextlib
import io
import os
import shutil
import signal
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "src", "Tools"))
sys.dont_write_bytecode = True

import tscheck  # noqa: E402
import tslib  # noqa: E402
import tsmerge  # noqa: E402
import updatets  # noqa: E402

FAILED = []
ROWS = 0


def row(name, ok, detail=""):
    global ROWS
    ROWS += 1
    # what a failing row tells may hold any script; the console may not
    detail = detail.encode("ascii", "backslashreplace").decode("ascii")
    print(("ok    " if ok else "FAIL  ") + name + ("" if ok or not detail else "\n      " + detail))
    if not ok:
        FAILED.append(name)


def skip(name, why):
    print("skip  " + name + " (" + why + ")")


def write(path, text, newline="\n"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(text.replace("\n", newline).encode("utf-8"))


def read(path):
    with open(path, "rb") as f:
        return f.read()


def quiet(function, *args):
    """Runs function; returns (its result or the SystemExit, what it printed)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            result = function(*args)
        except SystemExit as e:
            result = e
    return result, out.getvalue()


# ---- the tiny files ---------------------------------------------------------------------

FOLDER = "src/Mod/Tiny/Resources/translations"

ENGLISH = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.1" sourcelanguage="en">
<context>
    <name>Tiny</name>
    <message>
        <location filename="../../tiny.cpp" line="3"/>
        <source>Open file</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../../tiny.cpp" line="4"/>
        <source>Close</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../../tiny.cpp" line="5"/>
        <source>Copy %1 to %2</source>
        <translation type="unfinished"></translation>
    </message>
    <message numerus="yes">
        <location filename="../../tiny.cpp" line="6"/>
        <source>%n file(s)</source>
        <translation type="unfinished">
            <numerusform></numerusform>
            <numerusform></numerusform>
        </translation>
    </message>
    <message>
        <location filename="../../tiny.cpp" line="7"/>
        <source>Save</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../../tiny.cpp" line="8"/>
        <source>A new text</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../../tiny.cpp" line="9"/>
        <source>&amp;Print</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../../tiny.cpp" line="10"/>
        <source>Another new text</source>
        <translation type="unfinished"></translation>
    </message>
</context>
<context>
    <name>Other</name>
    <message>
        <location filename="../../other.py" line="2"/>
        <source>It&apos;s &quot;fine&quot;</source>
        <translation type="unfinished"></translation>
    </message>
</context>
</TS>
"""

# The tree's German file, in the shape Crowdin writes: two spaces, quotes as they are.
OURS = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.1" language="de" sourcelanguage="en">
  <context>
    <name>Tiny</name>
    <message>
      <location filename="../../tiny.cpp" line="30"/>
      <source>Open file</source>
      <translatorcomment>fork-own: the wording of our manual</translatorcomment>
      <translation>Datei aufmachen</translation>
    </message>
    <message>
      <location filename="../../tiny.cpp" line="40"/>
      <source>Close</source>
      <translation>Zu</translation>
    </message>
    <message>
      <location filename="../../tiny.cpp" line="45"/>
      <source>Gone text</source>
      <translation>Weg</translation>
    </message>
    <message>
      <location filename="../../tiny.cpp" line="50"/>
      <source>Copy %1 to %2</source>
      <translation type="unfinished">Copy %1 to %2</translation>
    </message>
    <message numerus="yes">
      <location filename="../../tiny.cpp" line="60"/>
      <source>%n file(s)</source>
      <translation>
        <numerusform>%n Datei</numerusform>
        <numerusform>%n Dateien</numerusform>
      </translation>
    </message>
    <message>
      <location filename="../../tiny.cpp" line="70"/>
      <source>Save</source>
      <translation>Speichern</translation>
    </message>
    <message>
      <location filename="../../tiny.cpp" line="90"/>
      <source>&amp;Print</source>
      <translation type="unfinished">&amp;Print</translation>
    </message>
    <message>
      <location filename="../../tiny.cpp" line="95"/>
      <source>Gone and own</source>
      <translatorcomment>fork-own</translatorcomment>
      <translation>Weg und unser</translation>
    </message>
  </context>
  <context>
    <name>Other</name>
    <message>
      <location filename="../../other.py" line="2"/>
      <source>It's "fine"</source>
      <translation>Das ist "gut"</translation>
    </message>
  </context>
</TS>
"""

UPSTREAM = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.1" language="de" sourcelanguage="en">
  <context>
    <name>Tiny</name>
    <message>
      <source>Open file</source>
      <translation>Datei \u00f6ffnen</translation>
    </message>
    <message>
      <source>Close</source>
      <translation>Schlie\u00dfen</translation>
    </message>
    <message>
      <source>Copy %1 to %2</source>
      <translation>Kopiere %1</translation>
    </message>
    <message numerus="yes">
      <source>%n file(s)</source>
      <translation>
        <numerusform>%n Dateien</numerusform>
      </translation>
    </message>
    <message>
      <source>Save</source>
      <translation>Speichern</translation>
    </message>
    <message>
      <source>A new text</source>
      <translation>Ein neuer "Text"</translation>
    </message>
    <message>
      <source>&amp;Print</source>
      <translation>Drucken</translation>
    </message>
    <message>
      <source>Only upstream has this</source>
      <translation>Nur dort</translation>
    </message>
  </context>
  <context>
    <name>Other</name>
    <message>
      <source>It's "fine"</source>
      <translation>Das ist "gut"</translation>
    </message>
  </context>
</TS>
"""

# What the merge must make of OURS: these edits and no other byte.
EDITS = [
    ("      <translation>Zu</translation>\n", "      <translation>Schlie\u00dfen</translation>\n"),
    (
        "    <message>\n"
        '      <location filename="../../tiny.cpp" line="45"/>\n'
        "      <source>Gone text</source>\n"
        "      <translation>Weg</translation>\n"
        "    </message>\n",
        "",
    ),
    (
        "      <translation>Speichern</translation>\n    </message>\n",
        "      <translation>Speichern</translation>\n    </message>\n"
        "    <message>\n"
        '      <location filename="../../tiny.cpp" line="8"/>\n'
        "      <source>A new text</source>\n"
        '      <translation>Ein neuer "Text"</translation>\n'
        "    </message>\n",
    ),
    (
        '      <translation type="unfinished">&amp;Print</translation>\n',
        "      <translation>Drucken</translation>\n",
    ),
    (
        "    <message>\n"
        '      <location filename="../../tiny.cpp" line="95"/>\n'
        "      <source>Gone and own</source>\n"
        "      <translatorcomment>fork-own</translatorcomment>\n"
        "      <translation>Weg und unser</translation>\n"
        "    </message>\n",
        "",
    ),
]


def expected():
    text = OURS
    for old, new in EDITS:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    return text


def make_trees(top, newline="\n"):
    tree = os.path.join(top, "tree")
    upstream = os.path.join(top, "upstream")
    for folder in (tree, upstream):
        shutil.rmtree(folder, ignore_errors=True)
    write(os.path.join(tree, FOLDER, "Tiny.ts"), ENGLISH)
    write(os.path.join(tree, FOLDER, "Tiny_de.ts"), OURS, newline)
    write(os.path.join(upstream, FOLDER, "Tiny_de.ts"), UPSTREAM)
    os.makedirs(os.path.join(tree, "src", "Mod", "NoTexts", "App"))
    return tree, upstream


def merge(tree, upstream, report, *more):
    return quiet(
        tsmerge.main, ["--tree", tree, "--upstream", upstream, "--report", report] + list(more)
    )


def test_tsmerge(top):
    report = os.path.join(top, "report.txt")
    tree, upstream = make_trees(top)
    ours = os.path.join(tree, FOLDER, "Tiny_de.ts")
    status, said = merge(tree, upstream, report)
    row("tsmerge: the run ends with status 0", status == 0, said)
    result = read(ours).decode("utf-8")
    row(
        "tsmerge: the own translation stays, upstream has another",
        "<translatorcomment>fork-own: the wording of our manual</translatorcomment>\n"
        "      <translation>Datei aufmachen</translation>" in result
        and "Datei \u00f6ffnen" not in result,
    )
    row(
        "tsmerge: upstream's translation is taken where the entry is not marked",
        "<translation>Schlie\u00dfen</translation>" in result and ">Zu<" not in result,
    )
    row(
        "tsmerge: a broken placeholder is refused, the tree's entry stays",
        '<translation type="unfinished">Copy %1 to %2</translation>' in result
        and "Kopiere" not in result,
    )
    row(
        "tsmerge: a wrong number of plural forms is refused, the tree's entry stays",
        "<numerusform>%n Datei</numerusform>\n        <numerusform>%n Dateien</numerusform>"
        in result,
    )
    row(
        "tsmerge: a gone text is dropped, a text only upstream has is not taken",
        "Gone text" not in result and "Only upstream" not in result,
    )
    row(
        "tsmerge: a new text comes in with its translation, an untranslated one does not",
        "Ein neuer" in result and "Another new text" not in result,
    )
    row(
        "tsmerge: the file is the old one with the expected edits, byte for byte",
        result == expected(),
    )
    lines = read(report).decode("utf-8").splitlines()

    def listed(title, *fields):
        start = [i for i, x in enumerate(lines) if x.startswith("# == " + title)]
        if not start:
            return False
        block = []
        for x in lines[start[0] + 1 :]:
            if x.startswith("# =="):
                break
            block.append(x)
        return any(all(f in x.split("\t") for f in fields) for x in block)

    row(
        "tsmerge: the report lists the two refused translations with their faults",
        listed("REFUSED", "placeholder", "Copy %1 to %2", "Kopiere %1")
        and listed("REFUSED", "plural", "%n file(s)"),
    )
    row(
        "tsmerge: the report lists the translation taken with a soft fault",
        listed("TAKEN with a SOFT fault", "accel_lost", "&Print", "Drucken"),
    )
    row(
        "tsmerge: the report lists the own translation kept and the one that went",
        listed("OWN: marked", "Open file", "Datei aufmachen", "Datei \u00f6ffnen")
        and listed("OWN and gone", "Gone and own", "Weg und unser"),
    )
    status, said = merge(tree, upstream, report)
    row(
        "tsmerge: a second run changes nothing",
        status == 0 and read(ours).decode("utf-8") == expected() and "0 changed" in said,
        said,
    )

    tree, upstream = make_trees(top, "\r\n")
    ours = os.path.join(tree, FOLDER, "Tiny_de.ts")
    status, said = merge(tree, upstream, report)
    row(
        "tsmerge: the same with CRLF line endings, byte for byte",
        status == 0 and read(ours) == expected().replace("\n", "\r\n").encode("utf-8"),
        said,
    )

    tree, upstream = make_trees(top)
    ours = os.path.join(tree, FOLDER, "Tiny_de.ts")
    out = os.path.join(top, "out")
    status, said = merge(tree, upstream, report, "--add-untranslated", "--out", out)
    made = tslib.TsFile(os.path.join(out, FOLDER, "Tiny_de.ts"))
    english = tslib.TsFile(os.path.join(tree, FOLDER, "Tiny.ts"))
    added = made.index().get(("Tiny", "Another new text", ""))
    row(
        "tsmerge: --add-untranslated puts in every text, --out leaves the tree alone",
        status == 0
        and set(made.index()) == set(english.index())
        and added is not None
        and not added.finished
        and read(ours).decode("utf-8") == OURS,
        said,
    )

    write(os.path.join(upstream, FOLDER, "Tiny_de.ts"), UPSTREAM.replace("</context>", "", 1))
    status, said = merge(tree, upstream, report)
    row(
        "tsmerge: an upstream file that is not XML stops the run, nothing is written",
        status == 1 and "not well-formed" in said and read(ours).decode("utf-8") == OURS,
        said,
    )


# ---- made files, .qrc lists and kept .qm files --------------------------------------------

QM_MAGIC = b"\x3c\xb8\x64\x18"  # how a .qm file made by lrelease begins

KEPT_QRC = """<RCC>
    <qresource>
        <file>icons/Kept.svg</file>
        <file>translations/Kept_de.qm</file>
        <file>ui/kept.ui</file>
    </qresource>
</RCC>
"""

BUILT_QRC = """<RCC>
    <qresource>
        <file>icons/Built.svg</file>
    </qresource>
</RCC>
"""


def english_ts(sources):
    messages = "".join(
        "    <message>\n"
        '        <location filename="../../x.cpp" line="%d"/>\n'
        "        <source>%s</source>\n"
        '        <translation type="unfinished"></translation>\n'
        "    </message>\n" % (i + 1, source)
        for i, source in enumerate(sources)
    )
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE TS>\n'
        '<TS version="2.1" sourcelanguage="en">\n<context>\n    <name>Ctx</name>\n'
        + messages
        + "</context>\n</TS>\n"
    )


def language_ts(lang, pairs):
    """pairs: (source, translation or None for an unfinished entry)."""
    messages = "".join(
        "    <message>\n      <source>%s</source>\n      %s\n    </message>\n"
        % (
            source,
            (
                '<translation type="unfinished"></translation>'
                if translation is None
                else "<translation>%s</translation>" % translation
            ),
        )
        for source, translation in pairs
    )
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE TS>\n'
        '<TS version="2.1" language="%s" sourcelanguage="en">\n  <context>\n    <name>Ctx</name>\n'
        % lang
        + messages
        + "  </context>\n</TS>\n"
    )


def make_qm_trees(top):
    """A tree whose program offers de, fr and it; a module that keeps .qm files and lists
    them in its .qrc; a module whose .qm are made by the build. Upstream has fr and it for
    both, and da, which the program does not offer; its Italian is not translated."""

    tree = os.path.join(top, "qtree")
    upstream = os.path.join(top, "qupstream")
    for folder in (tree, upstream):
        shutil.rmtree(folder, ignore_errors=True)
    gui = os.path.join(tree, "src", "Gui", "Language")
    write(os.path.join(gui, "FreeCAD.ts"), english_ts(["Window"]))
    for lang in ("de", "fr", "it"):
        write(os.path.join(gui, "FreeCAD_%s.ts" % lang), language_ts(lang, [("Window", "W")]))
    kept = os.path.join(tree, "src", "Mod", "Kept", "Resources")
    built = os.path.join(tree, "src", "Mod", "Built", "Gui", "Resources")
    sources = ["Open file", "Close"]
    for name, folder in (("Kept", kept), ("Built", built)):
        there = os.path.join(folder, "translations")
        write(os.path.join(there, name + ".ts"), english_ts(sources))
        write(os.path.join(there, name + "_de.ts"), language_ts("de", [("Close", "Zu")]))
        theirs = os.path.join(upstream, os.path.relpath(there, tree))
        write(os.path.join(theirs, name + "_de.ts"), language_ts("de", [("Close", "Schluss")]))
        write(os.path.join(theirs, name + "_fr.ts"), language_ts("fr", [("Close", "Fermer")]))
        write(os.path.join(theirs, name + "_da.ts"), language_ts("da", [("Close", "Luk")]))
        write(os.path.join(theirs, name + "_it.ts"), language_ts("it", [("Close", None)]))
    write(os.path.join(kept, "Kept.qrc"), KEPT_QRC)
    write(os.path.join(built, "Built.qrc"), BUILT_QRC)
    with open(os.path.join(kept, "translations", "Kept_de.qm"), "wb") as f:
        f.write(b"the old qm")
    return tree, upstream, os.path.join(kept, "translations"), os.path.join(built, "translations")


def stand_in_qm(lrelease, ts_bytes, filename):
    """In place of tsmerge.make_qm where lrelease may be absent: tells what it was given."""
    return b"qm of " + filename.encode("ascii") + b" " + str(len(ts_bytes)).encode("ascii")


def snapshot(folder):
    """{path from folder: bytes} of every file under it."""
    found = {}
    for root, dirs, files in os.walk(folder):
        for f in files:
            path = os.path.join(root, f)
            found[os.path.relpath(path, folder).replace(os.sep, "/")] = read(path)
    return found


def test_made_and_qm(top):
    report = os.path.join(top, "report2.txt")
    real_find, real_make = tsmerge.find_lrelease, tsmerge.make_qm
    try:
        tsmerge.find_lrelease = lambda: "stand-in"
        tsmerge.make_qm = stand_in_qm

        tree, upstream, kept, built = make_qm_trees(top)
        status, said = merge(tree, upstream, report)
        de = read(os.path.join(kept, "Kept_de.ts"))
        row(
            "tsmerge: without --create-missing no file is made, the lacking ones are named",
            status == 0
            and sorted(os.listdir(kept)) == ["Kept.ts", "Kept_de.qm", "Kept_de.ts"]
            and sorted(os.listdir(built)) == ["Built.ts", "Built_de.ts"]
            and "Kept: upstream has languages this tree has no file for: da, fr, it" in said,
            said,
        )
        row(
            "tsmerge: the .qm of a changed file is written beside the kept one",
            b"Schluss" in de
            and read(os.path.join(kept, "Kept_de.qm")) == stand_in_qm(None, de, "Kept_de.ts"),
        )

        tree, upstream, kept, built = make_qm_trees(top)
        status, said = merge(tree, upstream, report, "--create-missing")
        names = sorted(os.listdir(kept)) + sorted(os.listdir(built))
        row(
            "tsmerge: --create-missing makes the file of an offered language, with its .qm"
            " where the module keeps them",
            status == 0
            and sorted(os.listdir(kept))
            == ["Kept.ts", "Kept_de.qm", "Kept_de.ts", "Kept_fr.qm", "Kept_fr.ts"]
            and sorted(os.listdir(built)) == ["Built.ts", "Built_de.ts", "Built_fr.ts"],
            repr(names) + said,
        )
        row(
            "tsmerge: no file is made for a language the program does not offer",
            not [n for n in names if "_da." in n] and "file for: da" in said,
            repr(names) + said,
        )
        row(
            "tsmerge: no file is made where upstream has no translation to take",
            not [n for n in names if "_it." in n] and "Kept_it.ts: not made" in said,
            repr(names) + said,
        )
        made = read(os.path.join(kept, "Kept_fr.ts")).decode("utf-8")
        row(
            "tsmerge: the made file has the language, the translated text and no other",
            'language="fr"' in made
            and "<translation>Fermer</translation>" in made
            and "Open file" not in made
            and read(os.path.join(kept, "Kept_fr.qm"))
            == stand_in_qm(None, made.encode("utf-8"), "Kept_fr.ts"),
            made,
        )
        wanted_qrc = KEPT_QRC.replace(
            "        <file>translations/Kept_de.qm</file>\n",
            "        <file>translations/Kept_de.qm</file>\n"
            "        <file>translations/Kept_fr.qm</file>\n",
        )
        kept_qrc = os.path.join(os.path.dirname(kept), "Kept.qrc")
        built_qrc = os.path.join(os.path.dirname(built), "Built.qrc")
        row(
            "tsmerge: the made file is listed in the .qrc that lists .qm files by name",
            read(kept_qrc).decode("utf-8") == wanted_qrc
            and "src/Mod/Kept/Resources/Kept.qrc" in read(report).decode("utf-8"),
            read(kept_qrc).decode("utf-8"),
        )
        row(
            "tsmerge: a .qrc that names no .qm is left alone",
            read(built_qrc).decode("utf-8") == BUILT_QRC,
        )
        before = snapshot(tree)
        status, said = merge(tree, upstream, report, "--create-missing")
        row(
            "tsmerge: a second run with --create-missing changes nothing",
            status == 0 and snapshot(tree) == before and "0 changed" in said,
            said,
        )
        crlf = KEPT_QRC.replace("\n", "\r\n")
        row(
            "tsmerge: a .qrc with CRLF line endings gets its new line with CRLF",
            tsmerge.qrc_with(crlf, "Kept", "fr") == wanted_qrc.replace("\n", "\r\n")
            and tsmerge.qrc_with(wanted_qrc, "Kept", "fr") is None,
        )

        tree, upstream, kept, built = make_qm_trees(top)
        before = snapshot(tree)
        tsmerge.find_lrelease = lambda: None
        status, said = merge(tree, upstream, report, "--create-missing")
        row(
            "tsmerge: without lrelease the run stops and nothing is written",
            status == 1 and "lrelease" in said and snapshot(tree) == before,
            said,
        )

        def failing(lrelease, ts_bytes, filename):
            raise tsmerge.MergeError("lrelease failed on " + filename)

        tsmerge.find_lrelease = lambda: "stand-in"
        tsmerge.make_qm = failing
        status, said = merge(tree, upstream, report, "--create-missing")
        row(
            "tsmerge: an lrelease that fails stops the run and nothing is written",
            status == 1 and "lrelease failed on Kept_" in said and snapshot(tree) == before,
            said,
        )
    finally:
        tsmerge.find_lrelease, tsmerge.make_qm = real_find, real_make

    lrelease = tsmerge.find_lrelease()
    if not lrelease:
        for name in (
            "tsmerge: with lrelease, a real .qm is written beside the kept one",
            "tsmerge: with lrelease, a broken .ts fails the step",
        ):
            skip(name, "no lrelease on PATH")
        return
    tree, upstream, kept, built = make_qm_trees(top)
    status, said = merge(tree, upstream, report, "--create-missing")
    row(
        "tsmerge: with lrelease, a real .qm is written beside the kept one",
        status == 0
        and read(os.path.join(kept, "Kept_de.qm")).startswith(QM_MAGIC)
        and read(os.path.join(kept, "Kept_fr.qm")).startswith(QM_MAGIC)
        and not [n for n in os.listdir(built) if n.endswith(".qm")],
        said,
    )
    broken = language_ts("de", [("Close", "Zu")]).replace("</context>", "").encode("utf-8")
    try:
        tsmerge.make_qm(lrelease, broken, "Kept_de.ts")
        told = ""
    except tsmerge.MergeError as e:
        told = str(e)
    row(
        "tsmerge: with lrelease, a broken .ts fails the step",
        "lrelease failed on Kept_de.ts" in told,
        told,
    )


def test_tscheck():
    check = tscheck.check
    cases = [
        ("a sound translation has no fault", check("Open %1", ["Oeffne %1"]) == []),
        ("placeholder: a Qt argument is missing", "placeholder" in check("%1 of %2", ["%1"])),
        ("pyformat: a Python field is missing", "pyformat" in check("{} of {}", ["{}"])),
        ("pyformat: %s followed by a letter is still %s", check("in %s.", ["in %sx."]) == []),
        ("html: a tag is not closed", "html" in check("<b>Note</b>", ["<b>Hinweis"])),
        (
            "html: the source's own unbalanced tags are no fault",
            check("<b>Note</b> x</p>", ["<b>Hinweis</b> y</p>"]) == [],
        ),
        (
            "html_differ: a dropped wrapper is a soft fault",
            check("<html><body><p>N</p></body></html>", ["<p>H</p>"]) == ["html_differ"],
        ),
        ("accel_lost is found", check("&File", ["Datei"]) == ["accel_lost"]),
        ("an accelerator in brackets counts", check("&File", ["Datei(&F)"]) == []),
        ("ws_trail is found", check("Name: ", ["Name:"]) == ["ws_trail"]),
        ("newlines is found", check("a\nb", ["a b"]) == ["newlines"]),
        ("plural: one form where German has two", "plural" in check("%n", ["%n"], True, "de")),
        ("two plural forms for German are sound", check("%n", ["1", "%n"], True, "de") == []),
        ("empty is found", check("x", [" "]) == ["empty"]),
        ("ctrl is found", "ctrl" in check("x", ["y\x01"])),
        ("XML entities are no accelerators", check("a &amp; b", ["c &amp; d"]) == []),
        (
            "hard and soft are told apart",
            tscheck.is_hard(["plural"]) and not tscheck.is_hard(["accel_lost", "newlines"]),
        ),
    ]
    for name, ok in cases:
        row("tscheck: " + name, ok)


CPP = """#include <QApplication>
// qApp->translate("Tiny", "In a comment")
void f() {
    qApp->translate("Tiny", "Asked for");
    QCoreApplication::instance()->translate("Tiny", "Also " "asked", "comment");
    QCoreApplication::translate("Tiny", "Plain");
    static const char* t = QT_TRANSLATE_NOOP("Tiny", "Marked\\n");
    object->translate(1, 2);
}
"""

PY = """from PySide.QtCore import QT_TRANSLATE_NOOP
# translate("Tiny", "In a comment")
a = translate('Tiny', 'Python text')
b = QT_TRANSLATE_NOOP("App::Property",
    "A property's "
    "tooltip")
"""

OLD_TS = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.1" language="en_US">
<context>
    <name>Tiny</name>
    <message>
        <location filename="../../tiny.cpp" line="4"/>
        <source>Asked for</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../../old.cpp" line="9"/>
        <source>Left the code</source>
        <translation type="unfinished"></translation>
    </message>
    <message>
        <location filename="../../TinyParams.inl" line="12"/>
        <source>From a generated file</source>
        <translation type="unfinished"></translation>
    </message>
</context>
</TS>
"""


def test_updatets(top):
    tree = os.path.join(top, "tree2")
    module = os.path.join(tree, "src", "Mod", "Tiny")
    ts = os.path.join(module, "Resources", "translations", "Tiny.ts")
    write(os.path.join(module, "tiny.cpp"), CPP)
    write(os.path.join(module, "tiny.py"), PY)
    write(os.path.join(module, "selftest.py"), "translate('Tiny', 'Never read')\n")
    write(os.path.join(module, "TinyParams.cog.cpp"), "// the template of TinyParams.inl\n")
    write(ts, OLD_TS)
    os.makedirs(os.path.join(tree, "src", "Mod", "NoTexts", "App"))

    modules, without = updatets.find_modules(tree)
    row(
        "updatets: the module list is made from the tree",
        modules
        == [{"tsname": "Tiny", "workingdir": "./src/Mod/Tiny", "tsdir": "Resources/translations"}]
        and without == ["NoTexts"],
        repr((modules, without)),
    )

    respelled, count = updatets._rewrite(CPP.encode(), "cpp")
    row(
        "updatets: the two arrow spellings are respelled, each within its line",
        count == 3  # the one in the comment too; lupdate reads no comment
        and respelled.count(b"\n") == CPP.count("\n")
        and b'    QCoreApplication::translate("Tiny", "Asked for");' in respelled
        and b'    QCoreApplication::translate("Tiny", "Also " "asked", "comment");' in respelled
        and b"    object->translate(1, 2);" in respelled
        and b"qApp" not in respelled,
        repr(respelled),
    )
    row(
        "updatets: a Python file is not respelled",
        updatets._rewrite(b"qApp->translate('a', 'b')", "py")[1] == 0,
    )
    row(
        "updatets: the translate calls of C++ are read",
        updatets.calls_in(CPP, False)
        == {("Tiny", "Asked for"), ("Tiny", "Also asked"), ("Tiny", "Plain"), ("Tiny", "Marked\n")},
        repr(updatets.calls_in(CPP, False)),
    )
    row(
        "updatets: the translate calls of Python are read",
        updatets.calls_in(PY, True)
        == {("Tiny", "Python text"), ("App::Property", "A property's tooltip")},
        repr(updatets.calls_in(PY, True)),
    )

    here = os.getcwd()
    cog = list(updatets.COG)
    saved = dict(updatets.EXCLUDED_FILES)
    os.chdir(tree)
    try:
        before = updatets.read_texts(ts)
        calls = updatets.asked_for(["src/Mod/Tiny/tiny.cpp", "src/Mod/Tiny/tiny.py"])
        asked, generated, gone = updatets.check_vanished(before, {}, calls, os.path.dirname(ts))
        row(
            "updatets: a vanished text the code asks for is told from the other two kinds",
            [pair for pair, where in asked] == [("Tiny", "Asked for")]
            and asked[0][1] == ["src/Mod/Tiny/tiny.cpp"]
            and [pair for pair, where in generated] == [("Tiny", "From a generated file")]
            and gone == [("Tiny", "Left the code")],
            repr((asked, generated, gone)),
        )
        entry = modules[0]
        updatets.EXCLUDED_FILES["src/Mod/Tiny/selftest.py"] = "a reason"
        taken, left_out = updatets.list_files(entry)
        row(
            "updatets: a file of the exclusion table is left out, the others are taken in order",
            left_out == ["src/Mod/Tiny/selftest.py"]
            and taken == ["./TinyParams.cog.cpp", "./tiny.cpp", "./tiny.py"],
            repr((taken, left_out)),
        )

        def tool(code):
            return quiet(updatets.run_tool, [sys.executable, "-c", code], tree, "Tiny")

        result, said = tool("import sys; sys.exit(3)")
        row(
            "updatets: a tool that ends with a status other than 0 stops the run",
            isinstance(result, SystemExit) and "ended with status 3" in str(result),
            str(result),
        )
        # A tool that is killed. Where the system has signals the status is the
        # signal's number, negative; on Windows it is the number itself.
        result, said = tool("import os, signal; os.kill(os.getpid(), signal.SIGTERM)")
        killed = "killed by signal %d" % signal.SIGTERM
        row(
            "updatets: a tool that is killed stops the run",
            isinstance(result, SystemExit)
            and (killed in str(result) or "ended with status" in str(result)),
            str(result),
        )
        limit = updatets.TIMEOUT
        updatets.TIMEOUT = 1
        result, said = tool("import time; time.sleep(30)")
        updatets.TIMEOUT = limit
        row(
            "updatets: a tool that is not back in time stops the run",
            isinstance(result, SystemExit) and "was not back after 1 s" in str(result),
            str(result),
        )

        # cog: a stand-in that says what it was given, so these run everywhere
        write(
            os.path.join(module, "CMakeLists.txt"),
            "generate_from_cog(TinyParams.cog.cpp TinyParams.inl ${TinyParams_DEPS})\n",
        )
        stand_in = (
            "import sys; name = sys.argv[-1]; out = sys.argv[-2];"
            "open(out, 'wb').write(('// made of ' + name + chr(10)).encode())"
        )
        copy = os.path.join(top, "copy")

        def copied(code):
            shutil.rmtree(copy, ignore_errors=True)
            updatets.COG[:] = [sys.executable, "-c", code] if code else cog
            result, said = quiet(updatets.make_copy, entry, taken, copy)
            made = os.path.join(copy, "TinyParams.inl")
            return result, said, read(made).decode() if os.path.isfile(made) else None

        tree_before = snapshot(module)
        result, said, made = copied(stand_in)
        row(
            "updatets: what cog makes of a template is in the copy only, named as CMake names it",
            not isinstance(result, SystemExit)
            and result[0] == taken + ["./TinyParams.inl"]
            and made == "// made of TinyParams.cog.cpp\n"
            and not os.path.exists(os.path.join(copy, "TinyParams.inl.made"))
            and "TinyParams.inl is made of TinyParams.cog.cpp" in said
            and snapshot(module) == tree_before,
            repr((result, made)) + said,
        )
        result, said, made = copied("import sys; sys.exit('no such module')")
        row(
            "updatets: a template cog fails on stops the run and says which",
            isinstance(result, SystemExit)
            and "making TinyParams.inl of TinyParams.cog.cpp" in str(result)
            and "no such module" in str(result),
            str(result),
        )
        result, said, made = copied("import sys; open(sys.argv[-2], 'w')")
        row(
            "updatets: a template cog makes nothing of stops the run",
            isinstance(result, SystemExit)
            and "cog made nothing of TinyParams.cog.cpp" in str(result),
            str(result),
        )
        name = "updatets: with cogapp, the text a template makes is in the copy"
        p = subprocess.run([sys.executable, "-c", "import cogapp"], capture_output=True)
        if p.returncode:
            skip(name, "no cogapp for this python")
        else:
            template = os.path.join(module, "TinyParams.cog.cpp")
            plain = read(template).decode()
            write(
                template,
                "/*[[[cog\n"
                "import cog\n"
                "cog.outl('return QT_TRANSLATE_NOOP(\"Tiny\", \"Made %s\");' % 'by cog')\n"
                "]]]*/\n//[[[end]]]\n",
            )
            result, said, made = copied("")
            row(
                name,
                made is not None and 'QT_TRANSLATE_NOOP("Tiny", "Made by cog")' in made,
                str(result) + repr(made),
            )
            write(template, plain)
        updatets.COG[:] = [sys.executable, "-c", stand_in]

        lupdate = shutil.which("lupdate6") or shutil.which("lupdate")
        version = ""
        if lupdate:
            p = subprocess.run([lupdate, "-version"], capture_output=True)
            version = p.stdout.decode("ascii", "replace")
        if " 6." not in version:
            for name in (
                "updatets: with lupdate, the vanish check stops the run and the .ts stays",
                "updatets: with lupdate, the respelled call keeps its text in the .ts",
                "tslib: the own mark comes through lupdate, lconvert and lrelease",
            ):
                skip(name, "no lupdate of Qt 6 on PATH")
            return
        quiet(updatets.find_tools)
        rewrites = list(updatets.REWRITES)
        del updatets.REWRITES[:]
        result, said = quiet(updatets.update_translation, entry)
        updatets.REWRITES.extend(rewrites)
        row(
            "updatets: with lupdate, the vanish check stops the run and the .ts stays",
            isinstance(result, SystemExit)
            and "1 text(s) the code still asks for" in str(result)
            and "'Asked for'" in str(result)
            and read(ts).decode() == OLD_TS,
            str(result) + said,
        )
        result, said = quiet(updatets.update_translation, entry)
        after = updatets.read_texts(ts)
        row(
            "updatets: with lupdate, the respelled call keeps its text in the .ts",
            not isinstance(result, SystemExit)
            and after.get(("Tiny", "Asked for")) == ["../../tiny.cpp"]
            and ("Tiny", "Also asked") in after
            and ("Tiny", "Left the code") not in after
            and ("Tiny", "Never read") not in after
            and "From a generated file" in said
            and "generated files" in said
            and 'line="4"' in read(ts).decode(),
            str(result) + said,
        )

        tools = os.path.dirname(lupdate)
        lconvert = shutil.which("lconvert6") or shutil.which("lconvert")
        lrelease = shutil.which("lrelease6") or shutil.which("lrelease")
        german = os.path.join(module, "Resources", "translations", "Tiny_de.ts")
        write(german, OURS)
        mark = "<translatorcomment>fork-own: the wording of our manual</translatorcomment>"
        write(
            os.path.join(module, "own.cpp"),
            'void g() { QCoreApplication::translate("Tiny", "Open file"); }\n',
        )
        steps = [[lupdate, "own.cpp", "-ts", german]]
        if lconvert:
            steps.append([lconvert, "-i", german, "-o", german])
        if lrelease:
            steps.append([lrelease, german, "-qm", german[:-3] + ".qm"])
        fine = True
        for step in steps:
            p = subprocess.run(step, cwd=module, capture_output=True)
            fine = fine and p.returncode == 0 and mark in read(german).decode("utf-8")
        own = [(m.source, m.forms, m.finished) for m in tslib.TsFile(german).live() if m.own]
        row(
            "tslib: the own mark comes through lupdate, lconvert and lrelease",
            fine and own == [("Open file", ["Datei aufmachen"], True)] and len(steps) == 3,
            repr((own, [os.path.basename(s[0]) for s in steps], tools)),
        )
    finally:
        os.chdir(here)
        updatets.COG[:] = cog
        updatets.EXCLUDED_FILES.clear()
        updatets.EXCLUDED_FILES.update(saved)


def main():
    with tempfile.TemporaryDirectory(prefix="translation-tools-test-") as top:
        test_tsmerge(top)
        test_made_and_qm(top)
        test_tscheck()
        test_updatets(top)
    print("%d rows, %d failed" % (ROWS, len(FAILED)))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
