# SPDX-License-Identifier: LGPL-2.1-or-later

"""tslib -- reads Qt Linguist .ts files as text, for tsmerge.py and tscheck.py.

Plain Python, nothing to install. The reader keeps where every message and
every <translation> element stands in the file, so that a tool can change a
few of them and leave every other byte as it was. That is what keeps the
diff of a merge small: a .ts file written anew by an XML library differs
from the old one in indentation, escaping and attribute order on every line.

A .ts file is regular enough to be read this way:

    <?xml ...?> <!DOCTYPE TS> <TS version=.. language=..>
      <context> <name>..</name>
        <message [numerus="yes"]>
           <location .../>*  <source>..</source>
           [<comment>..</comment>] [<extracomment>..] [<translatorcomment>..]
           <translation [type="unfinished|obsolete|vanished"]>
               text | <numerusform>..</numerusform>+
           </translation>
        </message>*
      </context>*
    </TS>

A text is known by (context, source, comment): the comment is the one given
in the code to tell two equal source texts apart.

THE FORK'S OWN TRANSLATIONS. A translation the fork wants to keep although
upstream has another is marked in the language file, in the message itself:

    <translatorcomment>fork-own: why ours differs</translatorcomment>

The comment begins with the word in OWN_MARK; what follows is free. It is
the field Qt Linguist shows as "Translator comments". lupdate and lconvert
keep it and lrelease accepts it (tried with Qt 6.11.2), and tsmerge.py does
not touch a message that carries it.

Run as a program it counts what the files given hold.
"""

import argparse
import html
import re

OWN_MARK = "fork-own"

RE_CONTEXT = re.compile(r"<context\b[^>]*>.*?</context>", re.S)
RE_NAME = re.compile(r"<name>(.*?)</name>", re.S)
RE_MESSAGE = re.compile(r"<message\b([^>]*)>(.*?)</message>", re.S)
RE_SOURCE = re.compile(r"<source>(.*?)</source>", re.S)
RE_COMMENT = re.compile(r"<comment>(.*?)</comment>", re.S)
RE_TRANSLATORCOMMENT = re.compile(r"<translatorcomment>(.*?)</translatorcomment>", re.S)
RE_TRANSLATION = re.compile(r"<translation\b([^>]*?)(?:/>|>(.*?)</translation>)", re.S)
RE_NUMERUSFORM = re.compile(r"<numerusform\b[^>]*?(?:/>|>(.*?)</numerusform>)", re.S)
RE_TYPE = re.compile(r'\btype="([^"]*)"')
RE_NUMERUS = re.compile(r'\bnumerus="yes"')
RE_LANG = re.compile(r'<TS\b[^>]*\blanguage="([^"]*)"')


def unescape(s):
    """XML text -> string (&lt; &amp; &#xNN; &apos; &quot;)."""
    return html.unescape(s) if "&" in s else s


class Message:
    """One <message>. span and tr_span are the places of the message and of
    its <translation> element in the file's text."""

    __slots__ = (
        "ctx",
        "attrs",
        "body",
        "source",
        "comment",
        "translatorcomment",
        "ttype",
        "numerus",
        "tr_raw",
        "forms_raw",
        "tr_span",
        "span",
    )

    @property
    def key(self):
        return (self.ctx, self.source, self.comment)

    @property
    def forms(self):
        """The translation as a list: the plural forms, or the one text."""
        if self.numerus:
            return [unescape(f) for f in self.forms_raw]
        return [unescape(self.tr_raw)]

    @property
    def finished(self):
        """Translated and not marked unfinished."""
        if self.ttype is not None:
            return False
        if self.numerus:
            return bool(self.forms_raw) and all(f != "" for f in self.forms_raw)
        return self.tr_raw != ""

    @property
    def obsolete(self):
        return self.ttype in ("obsolete", "vanished")

    @property
    def own(self):
        """Marked as the fork's own translation (see the module's text)."""
        return self.translatorcomment.lstrip().startswith(OWN_MARK)


class TsFile:
    """A .ts file: text, the messages in file order, the contexts."""

    def __init__(self, path=None, data=None):
        self.path = path
        if data is None:
            with open(path, "rb") as f:
                data = f.read()
        self.bytes = data
        self.crlf = b"\r\n" in data
        self.text = data.decode("utf-8")
        m = RE_LANG.search(self.text[:2000])
        self.language = m.group(1) if m else None
        self.messages = []
        self.contexts = []  # (name, [messages])
        self.ctx_spans = []  # (start, end, end of the <name> element) per context
        self._parse()

    def _parse(self):
        for cm in RE_CONTEXT.finditer(self.text):
            ctext = cm.group(0)
            base = cm.start()
            nm = RE_NAME.search(ctext)
            cname = unescape(nm.group(1)) if nm else ""
            self.ctx_spans.append((cm.start(), cm.end(), base + (nm.end() if nm else 0)))
            msgs = []
            for mm in RE_MESSAGE.finditer(ctext):
                m = Message()
                m.ctx = cname
                m.attrs = mm.group(1)
                body = mm.group(2)
                m.body = body
                m.span = (base + mm.start(), base + mm.end())
                found = RE_SOURCE.search(body)
                m.source = unescape(found.group(1)) if found else ""
                found = RE_COMMENT.search(body)
                m.comment = unescape(found.group(1)) if found else ""
                found = RE_TRANSLATORCOMMENT.search(body)
                m.translatorcomment = unescape(found.group(1)) if found else ""
                m.numerus = bool(RE_NUMERUS.search(m.attrs))
                m.tr_raw = ""
                m.forms_raw = []
                tm = RE_TRANSLATION.search(body)
                if tm:
                    ty = RE_TYPE.search(tm.group(1))
                    m.ttype = ty.group(1) if ty else None
                    inner = tm.group(2) or ""
                    off = base + mm.start(2)
                    m.tr_span = (off + tm.start(), off + tm.end())
                    if m.numerus:
                        m.forms_raw = [(x or "") for x in RE_NUMERUSFORM.findall(inner)]
                    else:
                        m.tr_raw = inner
                else:
                    m.ttype = "unfinished"
                    m.tr_span = None
                msgs.append(m)
                self.messages.append(m)
            self.contexts.append((cname, msgs))

    def live(self):
        """The messages that are not obsolete."""
        return [m for m in self.messages if not m.obsolete]

    def index(self):
        """{key: message} of the live messages; the first of equal keys."""
        d = {}
        for m in self.live():
            d.setdefault(m.key, m)
        return d


def stats(ts):
    live = ts.live()
    return {
        "texts": len(live),
        "finished": sum(1 for m in live if m.finished),
        "unfinished": sum(1 for m in live if not m.finished),
        "obsolete": sum(1 for m in ts.messages if m.obsolete),
        "own": sum(1 for m in live if m.own),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Count what .ts files hold: texts, finished and unfinished translations,"
        " obsolete entries, and translations marked as the fork's own"
        f" (<translatorcomment>{OWN_MARK}...)."
    )
    parser.add_argument("files", nargs="+", metavar="file.ts", help="a .ts file to read")
    args = parser.parse_args(argv)
    for path in args.files:
        ts = TsFile(path)
        print(path + ": " + " ".join(f"{k}={v}" for k, v in stats(ts).items()))


if __name__ == "__main__":
    main()
