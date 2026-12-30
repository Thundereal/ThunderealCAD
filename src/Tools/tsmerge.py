#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later

"""tsmerge -- takes upstream's translations into the language files of this tree.

    tsmerge.py --upstream DIR [options] [module ...]

It MERGES. It never copies a file of upstream's whole: this tree has texts
upstream does not have and lacks texts upstream has, so upstream's file is
the wrong file here; and a copied file would lose the translations that are
this fork's own.

For each module that has a translations folder, and each language file
<name>_<lang>.ts in it, the texts are those of the module's English file
<name>.ts as src/Tools/updatets.py last wrote it. Run updatets.py first.

A text is (context, source text, comment). For each text of the English file:

  1. The entry of this tree is marked as the fork's own (see tslib.py: a
     <translatorcomment> that begins with "fork-own"): it stays as it is,
     whatever upstream has. Listed.
  2. Upstream has a finished translation of the very same text:
       - it is checked (tscheck.py). With a HARD fault it is REFUSED and the
         tree's entry stays as it was; with only SOFT faults it is taken.
         Both are listed.
       - else it is taken: where the tree had none, and where the tree's
         differs (upstream's is the newer one).
  3. Otherwise the tree's entry stays as it is.

And for the entries of the language file:

  4. An entry whose text is no longer in the English file is dropped
     (--keep-gone keeps it). So are obsolete entries.
  5. A text the language file does not have yet is put in only with a
     translation (rule 2). An untranslated entry adds nothing to what the
     program shows, and tens of thousands of lines to the file
     (--add-untranslated puts them in all the same).

The shape of the file stays. The file's own text is edited in place: only
<translation> elements that change, entries dropped and entries added
differ. The header, line endings, indentation, the way quotes are written,
the order of contexts and entries, and the <location> lines of the entries
that stay are byte for byte what they were (--locations refresh renews the
<location> lines from the English file; the diff is then far larger). A new
entry goes behind the one that precedes it in the English file.

Every file written was first checked: it parses as XML, has no text twice
and none that the English file lacks.

With --create-missing a language file is made where upstream has one and
the tree has none, for the languages the program offers: those that
src/Gui/Language has a file for. A file that the program would not load is
dead weight, so where the module's .qrc lists its .qm files by name, the
new file's .qm is made and listed there as well, in the same run.

Some modules keep compiled .qm files in the tree, beside their .ts files.
For those the .qm of every language file this run changes is made again
with Qt's lrelease, into the same place and name (--qm-all: all of them).
That is part of the run and not a step to remember: when lrelease is not
on PATH, or fails on one file, the run stops and writes nothing.

A report is written with every run (--report): what was done to each file,
and the lists of the refused translations, of those taken with a soft
fault, and of the own translations kept and dropped.
"""

import argparse
import collections
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tscheck  # noqa: E402
import updatets  # noqa: E402
from tslib import TsFile  # noqa: E402

# A language this tree names otherwise than upstream does: the tree's code,
# then the codes upstream's file may have. The program asks for Swedish as
# sv-SE (src/Gui/Language/Translator.cpp); upstream's files are *_sv.ts.
LANGUAGE_ALIASES = {"sv-SE": ["sv"]}

RE_ELEM = re.compile(
    r"<location\b[^>]*/>|<source>.*?</source>|<source\s*/>|<oldsource>.*?</oldsource>"
    r"|<comment>.*?</comment>|<extracomment>.*?</extracomment>"
    r"|<translatorcomment>.*?</translatorcomment>|<translation\b[^>]*?(?:/>|>.*?</translation>)",
    re.S,
)
RE_LOCS = re.compile(r"(?:[ \t]*<location\b[^>]*/>[ \t]*\r?\n)+")


class MergeError(Exception):
    """A file that cannot be merged; the run stops and writes nothing more."""


def esc(s, raw_quotes):
    s = s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    if not raw_quotes:
        s = s.replace('"', "&quot;").replace("'", "&apos;")
    return s


def restyle(raw, raw_quotes):
    """An element of the English file (&apos; &quot;) in the file's style."""
    if raw_quotes:
        return raw.replace("&apos;", "'").replace("&quot;", '"')
    return raw


class Shape:
    """How a .ts file is written: line ending, indentation, quotes."""

    def __init__(self, ts):
        t = ts.text
        self.nl = "\r\n" if ts.crlf else "\n"
        m = re.search(r"^([ \t]*)<context>", t, re.M)
        self.ctx_ind = m.group(1) if m else ""
        m = re.search(r"^([ \t]*)<name>", t, re.M)
        name_ind = m.group(1) if m else self.ctx_ind + "    "
        self.unit = name_ind[len(self.ctx_ind) :] or "    "
        # Crowdin writes ' and " as they are; lupdate and lconvert write &apos; &quot;
        self.raw_quotes = "&apos;" not in t and "&quot;" not in t


def translation_xml(forms, numerus, shape, ind):
    if numerus:
        parts = ["<translation>"]
        for f in forms:
            parts.append(
                ind + shape.unit + "<numerusform>" + esc(f, shape.raw_quotes) + "</numerusform>"
            )
        parts.append(ind + "</translation>")
        return shape.nl.join(parts)
    return "<translation>" + esc(forms[0], shape.raw_quotes) + "</translation>"


def message_xml(sm, forms, shape, lang):
    """A new <message> from the English file's message sm, in the file's
    shape. forms None: an untranslated entry."""

    ind1 = shape.ctx_ind + shape.unit
    ind2 = ind1 + shape.unit
    lines = [ind1 + "<message" + sm.attrs + ">"]
    for em in RE_ELEM.finditer(sm.body):
        e = em.group(0)
        if e.startswith("<translation"):
            continue
        lines.append(ind2 + (e if e.startswith("<location") else restyle(e, shape.raw_quotes)))
    if forms is None:
        if sm.numerus:
            n = tscheck.PLURALS.get(lang, 2)
            forms_xml = "".join(
                shape.nl + ind2 + shape.unit + "<numerusform></numerusform>" for _ in range(n)
            )
            lines.append(
                ind2
                + '<translation type="unfinished">'
                + forms_xml
                + shape.nl
                + ind2
                + "</translation>"
            )
        else:
            lines.append(ind2 + '<translation type="unfinished"></translation>')
    else:
        lines.append(ind2 + translation_xml(forms, sm.numerus, shape, ind2))
    lines.append(ind1 + "</message>")
    return shape.nl.join(lines) + shape.nl


def skeleton(lang):
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE TS>\n'
        f'<TS version="2.1" language="{lang}" sourcelanguage="en">\n</TS>\n'
    )


def merge_one(
    ours_bytes,
    src,
    theirs,
    lang,
    keep_gone=False,
    add_untranslated=False,
    take_soft=True,
    locations="keep",
):
    """Merges one language file.

    ours_bytes  the tree's file, or None to make a new one
    src         TsFile of the English file: the texts the code has now
    theirs      TsFile of upstream's file, or None when upstream has none

    Returns (bytes of the result, counters, lists). lists has "refused",
    "soft", "own_kept" and "own_gone", each a list of dicts."""

    c = collections.Counter()
    lists = {"refused": [], "soft": [], "own_kept": [], "own_gone": []}
    new_file = ours_bytes is None
    if new_file:
        ours_bytes = skeleton(lang).encode()
    ours = TsFile(data=ours_bytes)
    shape = Shape(ours)
    if new_file:
        shape.ctx_ind, shape.unit, shape.raw_quotes = "  ", "  ", True
    text = ours.text
    S = collections.OrderedDict()
    for m in src.live():
        S.setdefault(m.key, m)
    theirs_by_key = theirs.index() if theirs else {}

    def entry(sm, forms):
        return {"context": sm.ctx, "source": sm.source, "translation": forms}

    def decide(sm, om):
        """The forms to write for a text, or None to leave the tree's entry."""
        tm = theirs_by_key.get(sm.key)
        their_forms = tm.forms if tm is not None and tm.finished else None
        ours_finished = om is not None and om.finished
        if om is not None and om.own:
            c["own_kept"] += 1
            if their_forms is not None and their_forms != om.forms:
                c["own_kept_upstream_differs"] += 1
                lists["own_kept"].append(dict(entry(sm, om.forms), upstream=their_forms))
            return None
        if their_forms is None:
            return None
        if ours_finished and om.forms == their_forms:
            c["same_as_upstream"] += 1
            return None
        kinds = tscheck.check(sm.source, their_forms, sm.numerus, lang)
        if sm.numerus != tm.numerus and "plural" not in kinds:
            kinds.append("plural")
        if kinds:
            taken = take_soft and not tscheck.is_hard(kinds)
            lists["soft" if taken else "refused"].append(dict(entry(sm, their_forms), kinds=kinds))
            if not taken:
                c["refused"] += 1
                return None
            c["taken_with_soft_fault"] += 1
        if ours_finished:
            c["replaced_by_upstream"] += 1
        elif om is not None:
            c["unfinished_now_translated"] += 1
        else:
            c["added_translated"] += 1
        return their_forms

    def line_span(a, b):
        """The whole lines that hold text[a:b]."""
        start = text.rfind("\n", 0, a) + 1
        end = text.find("\n", b)
        return start, (len(text) if end < 0 else end + 1)

    # ---- the entries the file has: (start, end, replacement) edits ----------
    edits = []
    present = {}  # key -> the entry of ours that stays
    own_before = {}  # key -> the text of an own entry that stays
    ctx_of = {}  # context name -> index of its first block
    for ci, (cname, msgs) in enumerate(ours.contexts):
        cs, ce, name_end = ours.ctx_spans[ci]
        ctx_of.setdefault(cname, ci)
        stay = 0
        medits = []
        for m in msgs:
            a, b = m.span
            gone = m.key not in S
            why = None
            if m.obsolete:
                why = "dropped_obsolete"
            elif gone and not keep_gone:
                why = "dropped_gone"
            elif m.key in present:
                why = "dropped_twice_in_file"
            elif not gone and S[m.key].numerus != m.numerus:
                why = "dropped_plural_changed"
            if why:
                c[why] += 1
                if m.own and why != "dropped_obsolete":
                    c["own_dropped"] += 1
                    lists["own_gone"].append(
                        {"context": m.ctx, "source": m.source, "translation": m.forms}
                    )
                medits.append(line_span(a, b) + ("",))
                continue
            stay += 1
            if m.own:
                own_before[m.key] = text[a:b]
            if gone:
                c["kept_gone"] += 1
                continue
            present[m.key] = m
            sm = S[m.key]
            forms = decide(sm, m)
            if forms is not None and m.tr_span is not None:
                ta, tb = m.tr_span
                ind = text[text.rfind("\n", 0, ta) + 1 : ta]
                medits.append((ta, tb, translation_xml(forms, m.numerus, shape, ind)))
            if locations == "refresh" and not m.own:
                lm = RE_LOCS.search(text, a, b)
                new_locs = "".join(
                    shape.ctx_ind + shape.unit * 2 + e.group(0) + shape.nl
                    for e in RE_ELEM.finditer(sm.body)
                    if e.group(0).startswith("<location")
                )
                if lm and lm.group(0) != new_locs:
                    medits.append((lm.start(), lm.end(), new_locs))
                    c["locations_renewed"] += 1
        if stay == 0:
            # nothing of this context stays; texts new to it get a context anew
            edits.append(line_span(cs, ce) + ("",))
            c["dropped_contexts"] += 1
            if ctx_of[cname] == ci:
                del ctx_of[cname]
        else:
            edits.extend(medits)

    # ---- the texts the file lacks: put in behind their predecessor ----------
    insert_at = collections.defaultdict(list)  # position -> [xml]
    last_in_ctx = {}  # context -> where its last entry seen so far ends
    new_ctx_blocks = collections.OrderedDict()  # context -> [xml]
    ctx_order = []
    for k, sm in S.items():
        cname = k[0]
        if cname not in ctx_order:
            ctx_order.append(cname)
        if k in present:
            last_in_ctx[cname] = line_span(*present[k].span)[1]
            continue
        forms = decide(sm, None)
        if forms is None:
            if not add_untranslated:
                c["untranslated_left_out"] += 1
                continue
            c["added_untranslated"] += 1
        xml = message_xml(sm, forms, shape, lang)
        if cname in ctx_of:
            pos = last_in_ctx.get(cname)
            if pos is None:
                pos = text.find("\n", ours.ctx_spans[ctx_of[cname]][2]) + 1
            insert_at[pos].append(xml)
        else:
            new_ctx_blocks.setdefault(cname, []).append(xml)
    # a new context goes behind the nearest context before it in the English
    # file that this file has, else in front of the first
    for cname, blocks in new_ctx_blocks.items():
        c["added_contexts"] += 1
        pos = None
        for prev in reversed(ctx_order[: ctx_order.index(cname)]):
            if prev in ctx_of:
                pos = line_span(*ours.ctx_spans[ctx_of[prev]][:2])[1]
                break
        if pos is None:
            if ours.ctx_spans:
                pos = text.rfind("\n", 0, ours.ctx_spans[0][0]) + 1
            else:
                pos = text.rfind("\n", 0, text.rfind("</TS>")) + 1
        xml = (
            shape.ctx_ind
            + "<context>"
            + shape.nl
            + shape.ctx_ind
            + shape.unit
            + "<name>"
            + esc(cname, shape.raw_quotes)
            + "</name>"
            + shape.nl
            + "".join(blocks)
            + shape.ctx_ind
            + "</context>"
            + shape.nl
        )
        insert_at[pos].append(xml)
    for pos, xs in insert_at.items():
        edits.append((pos, pos, "".join(xs)))

    # ---- apply ---------------------------------------------------------------
    edits.sort(key=lambda e: (e[0], e[1]))
    out = []
    pos = 0
    for a, b, rep in edits:
        if a < pos:
            # inside a span already taken out (a dropped context): what is to
            # be put in there is still written
            if a == b and rep:
                out.append(rep)
            continue
        out.append(text[pos:a])
        out.append(rep)
        pos = b
    out.append(text[pos:])
    res = "".join(out).encode("utf-8")

    # ---- the result is checked before anybody gets it ------------------------
    try:
        ET.fromstring(res)
    except ET.ParseError as e:
        raise MergeError(f"the merged file would not be well-formed XML ({e})")
    result = TsFile(data=res)
    keys = [m.key for m in result.live()]
    if len(keys) != len(set(keys)):
        raise MergeError("the merged file would have a text twice")
    if not keep_gone and set(keys) - set(S):
        raise MergeError("the merged file would have a text the English file lacks")
    if add_untranslated and not keep_gone and set(keys) != set(S):
        raise MergeError("the merged file would lack a text of the English file")
    own_after = {m.key: result.text[m.span[0] : m.span[1]] for m in result.live() if m.own}
    if own_before != own_after:
        raise MergeError("an own translation would not come through as it was")
    c["texts_in_english"] = len(S)
    c["entries_out"] = len(keys)
    c["finished_out"] = sum(1 for m in result.live() if m.finished)
    return res, c, lists


def one_line(s):
    return tscheck.one_line(s)


def write_report(path, head, per_file, lists):
    """The report of a run: plain text, fields separated by tabs."""

    titles = [
        ("refused", "REFUSED: upstream's translation has a HARD fault; the tree's entry stays"),
        ("soft", "TAKEN with a SOFT fault"),
        ("own_kept", "OWN: marked fork-own and kept, upstream has another translation"),
        ("own_gone", "OWN and gone: marked fork-own, dropped because its text left the code"),
    ]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for line in head:
            f.write("# " + line + "\n")
        f.write("#\n# == what was done, per file ==\n")
        for rel, counters in per_file:
            f.write(rel + "\t" + " ".join(f"{k}={v}" for k, v in sorted(counters.items())) + "\n")
        for key, title in titles:
            rows = lists[key]
            f.write(f"#\n# == {title}: {len(rows)} ==\n")
            if key in ("refused", "soft"):
                f.write("# file\tfaults\tcontext\tsource\tupstream's translation\n")
            elif key == "own_kept":
                f.write("# file\tcontext\tsource\tthe tree's translation\tupstream's\n")
            else:
                f.write("# file\tcontext\tsource\tthe translation dropped\n")
            for rel, e in rows:
                row = [rel]
                if "kinds" in e:
                    row.append(",".join(e["kinds"]))
                row += [e["context"], e["source"], " | ".join(e["translation"])]
                if "upstream" in e:
                    row.append(" | ".join(e["upstream"]))
                f.write("\t".join(one_line(x) for x in row) + "\n")


def commit_of(folder):
    """The commit a folder is checked out at, for the report; words when git
    is not there or the folder is not the top of a checkout."""
    try:
        p = subprocess.run(
            ["git", "-C", folder, "rev-parse", "--show-toplevel", "HEAD"],
            capture_output=True,
        )
    except OSError:
        return "commit not known (no git)"
    lines = p.stdout.decode("utf-8", "replace").split()
    if p.returncode != 0 or len(lines) != 2:
        return "not a git checkout"
    if os.path.realpath(lines[0]) != os.path.realpath(folder):
        return "not the top of a git checkout"
    return lines[1]


def languages_in(folder, name):
    """{language code: file name} of the files <name>_<code>.ts in a folder."""
    found = {}
    if os.path.isdir(folder):
        for f in sorted(os.listdir(folder)):
            if f.startswith(name + "_") and f.endswith(".ts"):
                found[f[len(name) + 1 : -3]] = f
    return found


def qm_entry(name):
    """Matches a line of a .qrc that lists a .qm of the module by name:
    indentation, folder in front of the file name, language code."""
    return re.compile(
        r"^([ \t]*)<file>((?:[^<]*/)?)" + re.escape(name) + r"_([A-Za-z-]+)\.qm</file>[ \t]*$"
    )


def qrc_listing(folder, name):
    """The .qrc files that list the module's .qm files by name, as
    {path: text}. They lie in the folder above the translations folder. A
    module whose .qm are made when FreeCAD is built has a .qrc there too,
    but that one names no .qm: the build writes a list of its own."""

    above = os.path.dirname(folder)
    entry = qm_entry(name)
    found = {}
    for f in sorted(os.listdir(above)):
        if not f.endswith(".qrc"):
            continue
        path = os.path.join(above, f)
        with open(path, "rb") as h:
            text = h.read().decode("utf-8")
        if any(entry.match(line) for line in text.splitlines()):
            found[path] = text
    return found


def qrc_with(text, name, lang):
    """The text of a .qrc with <name>_<lang>.qm listed, behind the last .qm of
    the module it lists and written as that one is (indentation, folder,
    line ending). None when it is listed already."""

    entry = qm_entry(name)
    lines = text.splitlines(keepends=True)
    last = None
    for i, line in enumerate(lines):
        m = entry.match(line.rstrip("\r\n"))
        if m:
            if m.group(3) == lang:
                return None
            last = (i, m)
    i, m = last
    ending = lines[i][len(lines[i].rstrip("\r\n")) :] or "\n"
    new = f"{m.group(1)}<file>{m.group(2)}{name}_{lang}.qm</file>{ending}"
    if not lines[i].endswith(("\r", "\n")):
        lines[i] += ending
    return "".join(lines[: i + 1] + [new] + lines[i + 1 :])


def find_lrelease():
    """Qt's lrelease, under the name Qt gives it or the one beside another Qt."""
    return shutil.which("lrelease6") or shutil.which("lrelease")


def make_qm(lrelease, ts_bytes, filename):
    """The .qm that lrelease makes of a .ts file, as bytes. lrelease works in
    a temporary folder; a status other than 0, no file, or no answer within
    updatets.py's time limit is a MergeError."""

    with tempfile.TemporaryDirectory(prefix="tsmerge-") as scratch:
        ts = os.path.join(scratch, filename)
        qm = ts[:-3] + ".qm"
        with open(ts, "wb") as f:
            f.write(ts_bytes)
        try:
            p = subprocess.run(
                [lrelease, ts, "-qm", qm], capture_output=True, timeout=updatets.TIMEOUT
            )
        except subprocess.TimeoutExpired:
            raise MergeError(f"lrelease was not back after {updatets.TIMEOUT} s on {filename}")
        except OSError as e:
            raise MergeError(f"lrelease could not be started on {filename} ({e})")
        if p.returncode != 0 or not os.path.isfile(qm):
            said = (p.stderr + p.stdout).decode("utf-8", "replace").strip().splitlines()[-3:]
            raise MergeError(
                f"lrelease failed on {filename} (status {p.returncode}): " + " / ".join(said)
            )
        with open(qm, "rb") as f:
            return f.read()


def read_ts(path):
    """A .ts file that is well-formed XML, or the run stops."""
    with open(path, "rb") as f:
        data = f.read()
    try:
        ET.fromstring(data)
    except ET.ParseError as e:
        raise MergeError(f"{path} is not well-formed XML ({e})")
    return TsFile(path, data)


def main(argv=None):
    here = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser(
        description="Take upstream's translations into the language files of this tree."
        " It merges and never copies a file whole; the rules are told at the top of this"
        " file. Run updatets.py first: the texts are those of each module's English .ts.",
        epilog="Ends with status 0 when every file was merged, refused translations or not"
        " (they are in the report); with status 1 and nothing written when a file is not"
        " well-formed, a merged file would not pass its checks, or a .qm kept in the tree"
        " cannot be made (lrelease missing or failing).",
    )
    parser.add_argument(
        "modules",
        nargs="*",
        metavar="module",
        help="name of a .ts file (Part, Arch, FreeCAD) or of a module's folder (BIM, Gui);"
        " every module that has a translations folder when none is named",
    )
    parser.add_argument(
        "--upstream",
        required=True,
        metavar="DIR",
        help="the top of a checkout of upstream FreeCAD; its language files are read at"
        " the same paths as this tree's",
    )
    parser.add_argument(
        "--from",
        dest="other",
        action="append",
        default=[],
        metavar="MODULE=DIR",
        help="read upstream's language files of one module from this folder (the folder"
        " that holds the .ts files), for a module that upstream keeps elsewhere, such as"
        " AddonManager in its own repository. May be given more than once",
    )
    parser.add_argument(
        "--langs",
        metavar="CODES",
        help="only these languages, by this tree's codes, separated by commas (de,zh-CN);"
        " every language file of the module when not given",
    )
    parser.add_argument(
        "--tree",
        default=os.path.dirname(os.path.dirname(here)),
        metavar="DIR",
        help="the tree to merge into (default: the one this script is in)",
    )
    parser.add_argument(
        "--out",
        metavar="DIR",
        help="write the merged files under this folder, at their paths from the top of"
        " the tree, and leave the tree as it is (default: write into the tree)",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="write no language file, only the report"
    )
    parser.add_argument(
        "--report",
        default="tsmerge_report.txt",
        metavar="FILE",
        help="where the report of the run is written (default: %(default)s in the folder"
        " the script is started in)",
    )
    parser.add_argument(
        "--create-missing",
        action="store_true",
        help="make a language file where upstream has one and this tree has none, for the"
        " languages the program offers (those src/Gui/Language has a file for) and only"
        " where upstream's file has a translation to take. Where the module's .qrc lists"
        " its .qm files by name, the new file's .qm is made and listed there too. Without"
        " the option such files are only named",
    )
    parser.add_argument(
        "--qm-all",
        action="store_true",
        help="make every .qm file kept in the tree again, also where the merge changed"
        " nothing: for .ts files changed by hand. Without it only the .qm of the language"
        " files this run changes are made, which a plain refresh needs",
    )
    parser.add_argument(
        "--keep-gone",
        action="store_true",
        help="keep the entries whose text is no longer in the English file (default: drop)",
    )
    parser.add_argument(
        "--add-untranslated",
        action="store_true",
        help="put every text of the English file into each language file, translated or"
        " not, as Qt Linguist wants it for translating (default: only translated ones)",
    )
    parser.add_argument(
        "--refuse-soft",
        action="store_true",
        help="refuse a translation with SOFT faults too (default: take it and list it)",
    )
    parser.add_argument(
        "--locations",
        choices=["keep", "refresh"],
        default="keep",
        help="keep: the <location> lines of entries that stay are left as they are (the"
        " default; a small diff). refresh: they are renewed from the English file",
    )
    args = parser.parse_args(argv)

    tree = os.path.abspath(args.tree)
    upstream = os.path.abspath(args.upstream)
    if not os.path.isdir(upstream):
        parser.error(f"--upstream: {args.upstream} is not a folder")
    other = {}
    for item in args.other:
        module, sep, where = item.partition("=")
        if not sep or not os.path.isdir(where):
            parser.error(f"--from wants MODULE=DIR with a folder that exists, not '{item}'")
        other[module] = os.path.abspath(where)
    only = set(args.langs.split(",")) if args.langs else None

    modules, _ = updatets.find_modules(tree)
    chosen = updatets.select_modules(modules, args.modules) if args.modules else modules
    for module in other:
        if module not in [m["tsname"] for m in modules]:
            parser.error(f"--from: no module '{module}' has a translations folder")
    gui = [m for m in modules if m["tsname"] == "FreeCAD"]
    gui_langs = set()
    if gui:
        gui_folder = os.path.join(tree, gui[0]["workingdir"], gui[0]["tsdir"])
        gui_langs = set(languages_in(gui_folder, "FreeCAD"))

    head = [
        "tsmerge report",
        f"upstream: {upstream} at {commit_of(upstream)}",
        "options: " + (" ".join(a for a in (argv if argv is not None else sys.argv[1:]))),
    ]
    per_file = []
    lists = {"refused": [], "soft": [], "own_kept": [], "own_gone": []}
    total = collections.Counter()
    notes = []
    pending = []  # (path from the top, bytes): written when every file has merged
    qm_jobs = []  # (path of the .qm from the top, bytes of its .ts)
    qm_made = []  # (path of the .qm from the top, its bytes)
    qrc_out = []  # (path of a .qrc from the top, its bytes with the new entries)
    made = []  # (path of a language file made, the .qrc files it was listed in)
    try:
        for entry in chosen:
            name = entry["tsname"]
            rel_folder = os.path.normpath(os.path.join(entry["workingdir"], entry["tsdir"]))
            folder = os.path.join(tree, rel_folder)
            english = os.path.join(folder, name + ".ts")
            if not os.path.isfile(english):
                raise MergeError(f"{rel_folder}/{name}.ts is missing; run updatets.py first")
            src = read_ts(english)
            their_folder = other.get(name, os.path.join(upstream, rel_folder))
            theirs_have = languages_in(their_folder, name)
            if not theirs_have:
                notes.append(
                    f"{name}: upstream has no language file in {their_folder}; nothing is"
                    " taken, gone texts are dropped all the same"
                )
            ours_have = languages_in(folder, name)
            # a module that keeps compiled .qm files in the tree, beside the .ts
            qm_have = {
                f[len(name) + 1 : -3]
                for f in os.listdir(folder)
                if f.startswith(name + "_") and f.endswith(".qm")
            }
            qrcs = qrc_listing(folder, name)
            qrcs_before = dict(qrcs)
            their_code = {}  # this tree's code -> upstream's file
            for code, fname in theirs_have.items():
                for mine, aliases in LANGUAGE_ALIASES.items():
                    if code in aliases and mine not in theirs_have:
                        their_code[mine] = fname
                their_code.setdefault(code, fname)
            missing = sorted(set(their_code) - set(ours_have))
            missing = [x for x in missing if x not in sum(LANGUAGE_ALIASES.values(), [])]
            make = [x for x in missing if x in gui_langs] if args.create_missing else []
            if set(missing) - set(make):
                notes.append(
                    f"{name}: upstream has languages this tree has no file for: "
                    + ", ".join(sorted(set(missing) - set(make)))
                )
            for lang in sorted(set(ours_have) | set(make)):
                if only is not None and lang not in only:
                    continue
                rel = f"{rel_folder}/{name}_{lang}.ts".replace(os.sep, "/")
                ours_bytes = None
                if lang in ours_have:
                    ours_bytes = read_ts(os.path.join(folder, ours_have[lang])).bytes
                theirs = None
                if lang in their_code:
                    theirs = read_ts(os.path.join(their_folder, their_code[lang]))
                try:
                    res, c, found = merge_one(
                        ours_bytes,
                        src,
                        theirs,
                        lang,
                        keep_gone=args.keep_gone,
                        add_untranslated=args.add_untranslated,
                        take_soft=not args.refuse_soft,
                        locations=args.locations,
                    )
                except MergeError as e:
                    raise MergeError(f"{rel}: {e}")
                changed = res != ours_bytes
                is_new = ours_bytes is None
                if is_new and c["finished_out"] == 0:
                    notes.append(f"{rel}: not made, upstream's file has no translation to take")
                    continue
                c["file_new"] = int(is_new)
                c["file_changed"] = int(changed)
                per_file.append((rel, c))
                total.update(c)
                for key in lists:
                    lists[key].extend((rel, e) for e in found[key])
                if changed:
                    pending.append((rel, res))
                if (qm_have or qrcs) and (changed or args.qm_all):
                    if lang in qm_have or is_new:
                        qm_jobs.append((rel[:-3] + ".qm", res))
                    else:
                        notes.append(f"{rel}: has no .qm beside it; none is made")
                if is_new:
                    # a made file is dead weight unless the module loads it: where
                    # a .qrc lists the .qm files by name, the new one is listed
                    listed_in = []
                    for path in qrcs:
                        text = qrc_with(qrcs[path], name, lang)
                        if text is not None:
                            qrcs[path] = text
                            listed_in.append(os.path.relpath(path, tree).replace(os.sep, "/"))
                    made.append((rel, listed_in))
            for path, text in qrcs.items():
                if text != qrcs_before[path]:
                    qrc_out.append(
                        (os.path.relpath(path, tree).replace(os.sep, "/"), text.encode("utf-8"))
                    )
        # The .qm files kept in the tree are made again from the merged .ts, so
        # that the step cannot be forgotten; before anything is written, so that
        # an lrelease that fails leaves the tree whole.
        lrelease = find_lrelease() if qm_jobs else None
        if qm_jobs and not lrelease:
            what = (
                f"{len(qm_jobs)} .qm file(s) kept in the tree have to be made again, and"
                " neither lrelease6 nor lrelease is on PATH"
            )
            if not args.dry_run:
                raise MergeError(what)
            notes.append(what + "; a run that writes would stop here")
        elif qm_jobs:
            for rel_qm, ts_bytes in qm_jobs:
                name_ts = os.path.basename(rel_qm)[:-3] + ".ts"
                qm_made.append((rel_qm, make_qm(lrelease, ts_bytes, name_ts)))
    except MergeError as e:
        print(f"tsmerge: ERROR: {e}\nNo file was written.", file=sys.stderr)
        return 1

    if not args.dry_run:
        # the .qm files first: a run cut short between the two is mended by the
        # next one, which finds the .ts files still to change
        for rel, data in qm_made + qrc_out + pending:
            path = os.path.join(args.out or tree, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
    head += notes
    for rel, listed_in in made:
        head.append(
            f"made: {rel}, "
            + ("listed in " + ", ".join(listed_in) if listed_in else "no .qrc lists .qm by name")
        )
    head.append(f".qm files made: {len(qm_made)}")
    head.append("total: " + " ".join(f"{k}={v}" for k, v in sorted(total.items())))
    write_report(args.report, head, per_file, lists)

    for note in notes:
        print(note)
    print(
        f"{len(per_file)} language file(s) read, {len(pending)} changed"
        + (" (dry run: none written)" if args.dry_run else f", written under {args.out or tree}")
    )
    for key in ("replaced_by_upstream", "unfinished_now_translated", "added_translated"):
        print(f"    {key}: {total[key]}")
    print(f"    taken with a SOFT fault: {len(lists['soft'])}")
    print(f"    REFUSED for a HARD fault: {len(lists['refused'])}")
    print(
        f"    own translations kept: {total['own_kept']}, dropped with their text:"
        f" {total['own_dropped']}"
    )
    print(f"    entries dropped, their text gone: {total['dropped_gone']}")
    print(f"    .qm files kept in the tree made: {len(qm_made)}")
    print(
        f"    language files made: {len(made)}, of them listed in a .qrc:"
        f" {sum(1 for rel, listed_in in made if listed_in)}"
    )
    print(f"The lists are in {args.report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
