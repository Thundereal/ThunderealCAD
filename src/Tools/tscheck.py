#!/usr/bin/env python3
# SPDX-License-Identifier: LGPL-2.1-or-later

"""tscheck -- says whether a translation is broken against its source text.

Used by tsmerge.py on every translation it would take from upstream; run as
a program it checks the finished translations of the .ts files given.

    check(source, forms, numerus, lang) -> list of kinds

HARD kinds: the text would be wrong or garbled when the program runs.
tsmerge.py never takes such a translation.

  placeholder  the Qt arguments (%1 %2 .. %L1) are not the source's, or a
               plural text has %n in no form
  pyformat     the Python fields ({} {0} {name} %s %d %(x)s) are not the
               source's
  plural       not as many plural forms as the language has (PLURALS)
  html         HTML tags that are not balanced: opened and not closed,
               closed and not opened, or closed in the wrong order. Not
               flagged when the tags are the source's own in the source's
               order: some source texts are unbalanced themselves
  empty        a finished translation that is empty or only white space
  ctrl         a control character other than line break and tab

SOFT kinds: a matter of looks. tsmerge.py takes the translation and lists it.

  html_differ  balanced, but not the tags of the source (translators often
               drop the <html><head/><body> wrapper)
  accel_lost   the source has a keyboard accelerator (&X), the translation
               has none
  accel_added  the translation has one, the source none
  ws_lead      the white space in front differs
  ws_trail     the white space at the end differs
  newlines     the number of line breaks differs

PLURALS was measured with lupdate 6.11.2: for each language code a .ts file
with that language and one plural text, counting the <numerusform> elements
lupdate wrote. A language that is not in the table is not checked for the
number of its forms.
"""

import argparse
import os
import re
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tslib import TsFile  # noqa: E402

# fmt: off
PLURALS = {
    "af": 2, "ar": 6, "be": 3, "bg": 2, "ca": 2, "cs": 3, "da": 2, "de": 2, "el": 2,
    "es-AR": 2, "es-ES": 2, "eu": 2, "fi": 2, "fil": 2, "fr": 2, "ga-IE": 3, "gl": 2,
    "he": 2, "hr": 3, "hu": 1, "id": 1, "it": 2, "ja": 1, "ka": 2, "kab": 1, "ko": 1,
    "lo": 2, "lt": 3, "ms": 1, "nl": 2, "no": 2, "pl": 3, "pt-BR": 2, "pt-PT": 2,
    "ro": 3, "ru": 3, "sk": 3, "sl": 4, "sr-CS": 3, "sr": 3, "sv": 2, "sv-SE": 2,
    "ta": 2, "tr": 1, "uk": 3, "val-ES": 1, "vi": 1, "zh-CN": 1, "zh-TW": 1,
}
# fmt: on

HARD = ("placeholder", "pyformat", "plural", "html", "empty", "ctrl")
SOFT = ("html_differ", "accel_lost", "accel_added", "ws_lead", "ws_trail", "newlines")

RE_QT = re.compile(r"%(L?\d{1,2})")
RE_N = re.compile(r"%L?n")
RE_PY = re.compile(
    r"%\([A-Za-z_]\w*\)[sdifr]|%[sd]|%[if](?![A-Za-z])|\{[A-Za-z0-9_]*(?:[!:][^{}]*)?\}"
)
RE_ACCEL = re.compile(r"(?<!&)&(?!&)(?=\w)(?!#?\w+;)")
RE_TAG = re.compile(r"<(/?)([A-Za-z][A-Za-z0-9]*)\b[^<>]*?(/?)>")
RE_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
VOID = {"br", "hr", "img", "meta", "input", "link"}
# fmt: off
HTML_TAGS = {
    "html", "head", "body", "p", "span", "b", "i", "u", "a", "br", "hr", "img", "meta",
    "ul", "ol", "li", "table", "tr", "td", "th", "h1", "h2", "h3", "h4", "h5", "tt",
    "pre", "code", "strong", "em", "font", "div", "style", "sub", "sup", "center",
    "small", "big", "nobr", "title", "s", "kbd",
}
# fmt: on


def _tags(s):
    out = []
    for m in RE_TAG.finditer(s):
        name = m.group(2).lower()
        if name in HTML_TAGS:
            out.append((m.group(1) == "/", name, m.group(3) == "/"))
    return out


def _balanced(tags):
    stack = []
    for closing, name, selfclose in tags:
        if name in VOID or selfclose:
            continue
        if not closing:
            stack.append(name)
        elif not stack or stack.pop() != name:
            return False
    return not stack


def _lead(s):
    return s[: len(s) - len(s.lstrip())]


def _trail(s):
    return s[len(s.rstrip()) :]


def check(source, forms, numerus=False, lang=None):
    """The kinds of fault of a translation; an empty list when it has none.
    forms: the translation as a list (one item unless it is a plural text)."""

    kinds = []

    def flag(kind):
        if kind not in kinds:
            kinds.append(kind)

    if numerus:
        want = PLURALS.get(lang)
        if want is not None and len(forms) != want:
            flag("plural")
    if not forms or any(f.strip() == "" for f in forms):
        if source.strip() != "":
            flag("empty")
            return kinds
    src_qt = set(RE_QT.findall(source))
    src_py = Counter(RE_PY.findall(source))
    src_tags = _tags(source)
    src_tag_count = Counter((c, n) for c, n, _ in src_tags)
    src_accel = len(RE_ACCEL.findall(source)) if not src_tags else 0
    has_n = bool(RE_N.search(source))
    any_n = False
    for f in forms:
        if set(RE_QT.findall(f)) != src_qt:
            flag("placeholder")
        if RE_N.search(f):
            any_n = True
            if not has_n:
                flag("placeholder")
        if Counter(RE_PY.findall(f)) != src_py:
            flag("pyformat")
        tags = _tags(f)
        if (src_tags or tags) and "html" not in kinds:
            if [x[:2] for x in tags] == [x[:2] for x in src_tags]:
                pass  # the very tags of the source, in its order
            elif not _balanced(tags):
                flag("html")
                if "html_differ" in kinds:
                    kinds.remove("html_differ")
            elif Counter((c, n) for c, n, _ in tags) != src_tag_count:
                flag("html_differ")
        if RE_CTRL.search(f):
            flag("ctrl")
        if not src_tags:
            accel = len(RE_ACCEL.findall(f))
            if src_accel and not accel:
                flag("accel_lost")
            if accel and not src_accel:
                flag("accel_added")
        if _lead(f) != _lead(source):
            flag("ws_lead")
        if _trail(f) != _trail(source):
            flag("ws_trail")
        if f.count("\n") != source.count("\n"):
            flag("newlines")
    if has_n and numerus and not any_n:
        flag("placeholder")
    return kinds


def is_hard(kinds):
    return any(k in HARD for k in kinds)


def language_of(ts, path):
    """The language of a .ts file: its header's, else the code in its name."""
    if ts.language:
        return ts.language.replace("_", "-")
    name = os.path.basename(path)
    return name[name.find("_") + 1 : -3] if "_" in name else None


def one_line(s):
    return s.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t").replace("\r", "\\r")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Check the finished translations of .ts files against their source"
        " texts. Prints one line per faulty translation: file, kinds, context, source,"
        " translation, separated by tabs. Ends with status 1 when a HARD fault was found.",
        epilog="HARD: " + ", ".join(HARD) + ". SOFT: " + ", ".join(SOFT) + ". What each"
        " kind means is told at the top of this file.",
    )
    parser.add_argument("files", nargs="+", metavar="file.ts", help="a language file to check")
    parser.add_argument(
        "--hard-only", action="store_true", help="do not print the translations with SOFT faults"
    )
    parser.add_argument(
        "--lang",
        metavar="CODE",
        help="the language, for the number of plural forms (default: the language the file's"
        " header names, else the code in the file's name)",
    )
    parser.add_argument(
        "--own",
        action="store_true",
        help="print the translations marked as the fork's own instead, and check nothing",
    )
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        # translations are in every script; the list is UTF-8 whatever the console is
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    hard = soft = own = 0
    for path in args.files:
        ts = TsFile(path)
        lang = args.lang or language_of(ts, path)
        for m in ts.live():
            if args.own:
                if m.own:
                    own += 1
                    row = [path, m.ctx, m.source, " | ".join(m.forms), m.translatorcomment]
                    print("\t".join(one_line(x) for x in row))
                continue
            if not m.finished:
                continue
            kinds = check(m.source, m.forms, m.numerus, lang)
            if not kinds:
                continue
            if is_hard(kinds):
                hard += 1
            else:
                soft += 1
                if args.hard_only:
                    continue
            row = [path, ",".join(kinds), m.ctx, m.source, " | ".join(m.forms)]
            print("\t".join(one_line(x) for x in row))
    if args.own:
        print(f"tscheck: {own} own translation(s) in {len(args.files)} file(s)", file=sys.stderr)
        return 0
    print(
        f"tscheck: {hard} translation(s) with a HARD fault, {soft} with SOFT faults only,"
        f" in {len(args.files)} file(s)",
        file=sys.stderr,
    )
    return 1 if hard else 0


if __name__ == "__main__":
    sys.exit(main())
