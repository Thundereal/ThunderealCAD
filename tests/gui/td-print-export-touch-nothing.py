# SPDX-License-Identifier: LGPL-2.1-or-later
"""Printing or exporting TechDraw pages changes nothing in the document, and
what it writes names each page's document and its template.

Register 496: the print and the exports hid the views' frames by setting
the page's ShowFrames and setting it back -- inside the command's
transaction an undo step ("Print pages") and a modified document -- and put
the template's text marks back by the frame state, not by their own.
Register 497: the PDF's contents page named only the first page's document
("Document Name: ...") and each page as "name / label", so pages of two
documents read "Page / Page". Register 498: an exported SVG named the
template's group after the document's copy of the template file
("<uuid>.svg"), not after the template.

Two saved documents, Alpha and Beta, each a page with a view of a box on
the A4_LandscapeTD template. Claims, the page's frames shown and then
hidden, for the page exported as PDF (its view's Export PDF), as SVG, and
printed with Beta's page to a PDF file (Print pages), each inside an open
transaction as the commands run:
  - no undo step, the document not modified;
  - the page's frames and the template's text marks as they were;
  - the same when the file cannot be written (a folder that is not there);
and of what is written:
  - the PDF's contents page names both documents, and its two lines for
    the two pages labelled "Page" differ;
  - the SVG's template group is named after the template (A4_LandscapeTD).
"""
import os
import re
import time
import traceback
import zlib

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
UT = 65536
TEXT_FIELD = UT + 160
TEMPLATE = "A4_LandscapeTD"
counts = {"pass": 0, "fail": 0}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def make(name):
    doc = FreeCAD.newDocument(name)
    doc.Label = name
    box = doc.addObject("Part::Box", "Box")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                TEMPLATE + ".svg")
    page.Template = tpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    doc.recompute()
    end = time.time() + 30
    while time.time() < end and view.waitingForResult():
        settle(0.2)
    page.ViewObject.doubleClicked()
    settle(1.5)
    doc.saveAs(os.path.join(OUT, name + ".FCStd"))
    settle(0.3)
    return doc, page


def marks(page):
    """the template's text marks shown now, out of all of them"""
    import TechDrawGui
    scene = TechDrawGui.getSceneForPage(page)
    fields = [it for it in scene.items() if it.type() == TEXT_FIELD] if scene else []
    # the mark is the line under the text; the field takes a click with the
    # frames off too (register 1303)
    lines = [k for f in fields for k in f.childItems()
             if isinstance(k, QtWidgets.QGraphicsPathItem)]
    return (sum(1 for k in lines if k.isVisible()), len(fields),
            sum(1 for f in fields if f.isVisible()))


def state(doc, page):
    return (doc.UndoCount, FreeCADGui.getDocument(doc.Name).Modified,
            page.ViewObject.ShowFrames, marks(page))


def rows(doc, page, frames, other):
    import TechDrawGui
    page.ViewObject.ShowFrames = frames
    settle(0.5)
    doc.save()
    settle(1.0)
    doc.save()
    settle(0.5)
    note("INFO %s: after the save the document reads modified %s"
         % ("frames shown" if frames else "frames hidden",
            FreeCADGui.getDocument(doc.Name).Modified))
    tag = "frames %s" % ("shown" if frames else "hidden")
    pdf = os.path.join(OUT, "%s-%s.pdf" % (doc.Name, tag.replace(" ", "-")))
    svg = os.path.join(OUT, "%s-%s.svg" % (doc.Name, tag.replace(" ", "-")))
    printed = os.path.join(OUT, "printed-%s.pdf" % tag.replace(" ", "-"))
    for what, run in (
            ("Export PDF", lambda: TechDrawGui.exportPageAsPdf(page, pdf)),
            ("Export SVG", lambda: TechDrawGui.exportPageAsSvg(page, svg)),
            ("Print pages to a PDF file", lambda: TechDrawGui.printPages([page, other], "", printed)),
            # a file that cannot be written: whatever fails, all is put back
            ("Export PDF to a folder that is not there",
             lambda: TechDrawGui.exportPageAsPdf(page, os.path.join(OUT, "no-such-folder", "x.pdf"))),
            ("Export SVG to a folder that is not there",
             lambda: TechDrawGui.exportPageAsSvg(page, os.path.join(OUT, "no-such-folder", "x.svg")))):
        before = state(doc, page)
        doc.openTransaction("Print pages")
        try:
            run()
        except Exception as e:
            note("INFO %s, %s raised %s" % (tag, what, str(e)[:120]))
        doc.commitTransaction()
        settle(0.8)
        after = state(doc, page)
        check("%s, %s: no undo step, the document not modified" % (tag, what),
              after[0] == before[0] and after[1] == before[1],
              "undo %d -> %d, modified %s -> %s" % (before[0], after[0], before[1], after[1]))
        check("%s, %s: the frames and the template's text marks as they were" % (tag, what),
              after[2] == before[2] and after[3] == before[3],
              "frames %s -> %s, marks %s -> %s" % (before[2], after[2], before[3], after[3]))
    return printed, svg


def pdf_text(path):
    """Each page's text, read from the PDF file in plain Python.

    Not QtPdf: QtPdf (pdfium) dies with SIGTRAP under the address-space
    cap the GUI suite runs with (.conda/limited.sh's RLIMIT_AS), even on a
    small file, and an external tool would not be there on every platform.
    This reads what Qt's PDF writer makes: uncompressed cross references, no
    object streams, content streams in FlateDecode, and fonts whose codes are
    mapped back to text by their ToUnicode CMaps. Words are found from where
    each glyph is drawn, and whitespace comes back as single spaces: the same
    text as QtPdf's getAllText() once its whitespace is collapsed.
    """
    with open(path, "rb") as f:
        data = f.read()
    objs = {}
    for m in re.finditer(rb"(\d+)\s+(\d+)\s+obj\b(.*?)\bendobj", data, re.S):
        objs[int(m.group(1))] = m.group(3)

    def dict_of(num):
        body = objs.get(num, b"")
        i = body.find(b"stream")
        return body[:i] if i >= 0 else body

    def stream_of(num):
        body = objs.get(num, b"")
        m = re.search(rb"stream\r?\n", body)
        if not m:
            return b""
        raw = body[m.end():body.rfind(b"endstream")]
        if b"/FlateDecode" in body[:m.start()]:
            return zlib.decompressobj().decompress(raw)
        return raw

    def ref(d, key):
        m = re.search(rb"/" + key + rb"\s+(\d+)\s+\d+\s+R", d)
        return int(m.group(1)) if m else None

    def refs(d, key):
        m = re.search(rb"/" + key + rb"\s*\[([^\]]*)\]", d)
        if m:
            return [int(n) for n in re.findall(rb"(\d+)\s+\d+\s+R", m.group(1))]
        r = ref(d, key)
        return [r] if r is not None else []

    def cmap(num):
        """code -> text, and the code width in bytes"""
        text = stream_of(num)
        table = {}
        width = 1
        m = re.search(rb"begincodespacerange\s*<([0-9A-Fa-f]+)>", text)
        if m:
            width = len(m.group(1)) // 2

        def uni(h):
            return bytes.fromhex(h.decode()).decode("utf-16-be", "replace")

        for blk in re.findall(rb"beginbfchar(.*?)endbfchar", text, re.S):
            for a, b in re.findall(rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]*)>", blk):
                table[int(a, 16)] = uni(b)
        for blk in re.findall(rb"beginbfrange(.*?)endbfrange", text, re.S):
            for a, b, rest in re.findall(
                rb"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(\[[^\]]*\]|<[0-9A-Fa-f]*>)", blk
            ):
                lo, hi = int(a, 16), int(b, 16)
                if rest.startswith(b"["):
                    for k, h in enumerate(re.findall(rb"<([0-9A-Fa-f]*)>", rest)):
                        table[lo + k] = uni(h)
                else:
                    h = rest[1:-1]
                    start = int(h, 16)
                    for k in range(hi - lo + 1):
                        n = start + k
                        table[lo + k] = uni(("%0*X" % (len(h), n)).encode())
        return table, width

    def fonts_of(page):
        res = ref(page, b"Resources")
        rd = dict_of(res) if res is not None else page
        m = re.search(rb"/Font\s*<<(.*?)>>", rd, re.S)
        if m:
            fd = m.group(1)
        else:
            fr = ref(rd, b"Font")
            fd = dict_of(fr) if fr is not None else b""
        fonts = {}
        for name, num in re.findall(rb"/([^\s/<>\[\]()]+)\s+(\d+)\s+\d+\s+R", fd):
            fdict = dict_of(int(num))
            tu = ref(fdict, b"ToUnicode")
            table, width = cmap(tu) if tu is not None else ({}, 1)
            fonts[name] = (table, width, widths(fdict))
        return fonts

    def widths(fdict):
        """code -> advance in 1/1000 of the font size, and the default"""
        out = {}
        d = fdict
        kids = refs(fdict, b"DescendantFonts")
        if kids:
            d = dict_of(kids[0])
        m = re.search(rb"/DW\s+([\d.]+)", d)
        dw = float(m.group(1)) if m else 1000.0
        m = re.search(rb"/W\s*\[(.*)\]", d, re.S)
        if m:
            items = re.findall(rb"\[[^\]]*\]|[\d.]+", m.group(1))
            k = 0
            while k < len(items):
                first = int(float(items[k]))
                if k + 1 < len(items) and items[k + 1].startswith(b"["):
                    for j, w in enumerate(re.findall(rb"[\d.]+", items[k + 1])):
                        out[first + j] = float(w)
                    k += 2
                elif k + 2 < len(items):
                    for c in range(first, int(float(items[k + 1])) + 1):
                        out[c] = float(items[k + 2])
                    k += 3
                else:
                    break
        m = re.search(rb"/FirstChar\s+(\d+)", fdict)
        mw = re.search(rb"/Widths\s*\[([^\]]*)\]", fdict)
        if m and mw:
            for j, w in enumerate(re.findall(rb"[\d.]+", mw.group(1))):
                out[int(m.group(1)) + j] = float(w)
        return out, dw

    def literal(s, i):
        """a (string) from s[i] == '(' -> (bytes, end)"""
        out = bytearray()
        depth = 0
        i += 1
        esc = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12}
        while i < len(s):
            c = s[i]
            if c == 0x5C:  # backslash
                i += 1
                c = s[i]
                if c in esc:
                    out.append(esc[c])
                elif 0x30 <= c <= 0x37:
                    j = i
                    while j < len(s) and j < i + 3 and 0x30 <= s[j] <= 0x37:
                        j += 1
                    out.append(int(s[i:j], 8) & 0xFF)
                    i = j - 1
                elif c in (10, 13):
                    if c == 13 and i + 1 < len(s) and s[i + 1] == 10:
                        i += 1
                else:
                    out.append(c)
            elif c == 0x28:
                depth += 1
                out.append(c)
            elif c == 0x29:
                if depth == 0:
                    return bytes(out), i + 1
                depth -= 1
                out.append(c)
            else:
                out.append(c)
            i += 1
        return bytes(out), i

    def tokens(s):
        i = 0
        n = len(s)
        while i < n:
            c = s[i:i + 1]
            if c.isspace():
                i += 1
            elif c == b"%":
                while i < n and s[i:i + 1] not in (b"\n", b"\r"):
                    i += 1
            elif c == b"(":
                v, i = literal(s, i)
                yield ("str", v)
            elif s[i:i + 2] == b"<<" or s[i:i + 2] == b">>":
                yield ("op", s[i:i + 2])
                i += 2
            elif c == b"<":
                j = s.index(b">", i)
                h = re.sub(rb"\s", b"", s[i + 1:j])
                if len(h) % 2:
                    h += b"0"
                yield ("str", bytes.fromhex(h.decode()))
                i = j + 1
            elif c in (b"[", b"]"):
                yield (c.decode(), c)
                i += 1
            elif c == b"/":
                m = re.match(rb"/[^\s/<>\[\]()%{}]*", s[i:])
                yield ("name", m.group(0)[1:])
                i += m.end()
            else:
                m = re.match(rb"[^\s/<>\[\]()%{}]+", s[i:])
                if not m:
                    i += 1
                    continue
                w = m.group(0)
                i += m.end()
                try:
                    yield ("num", float(w))
                except ValueError:
                    yield ("op", w)

    NOFONT = ({}, 1, ({}, 1000.0))

    def decode(b, font):
        """(text, advance in 1/1000 of the font size)"""
        table, width, (ws, dw) = font
        out = []
        adv = 0.0
        for k in range(0, len(b) - width + 1, width):
            code = int.from_bytes(b[k:k + width], "big")
            out.append(table.get(code, "") if table else chr(code))
            adv += ws.get(code, dw)
        return "".join(out), adv

    def page_text(page):
        """Glyphs are joined into words by where they are drawn: Qt places each
        glyph with its own Td, so a step wider than the glyph before it, a new
        line or a new text block starts a new word."""
        fonts = fonts_of(page)
        content = b"".join(stream_of(c) + b"\n" for c in refs(page, b"Contents"))
        text = []
        font = NOFONT
        size = 1.0
        line = [0.0, 0.0]
        x = 0.0
        end = None  # where the last glyph drawn ended, or None: a new word

        def sep():
            if text and text[-1] != " ":
                text.append(" ")

        def show(b):
            nonlocal end
            t, adv = decode(b, font)
            if end is not None and x - end > 0.15 * size:
                sep()
            text.append(t)
            end = x + adv * size / 1000.0

        stack = []
        arr = None
        for kind, v in tokens(content):
            if kind == "[":
                arr = []
            elif kind == "]":
                stack.append(("arr", arr))
                arr = None
            elif arr is not None:
                arr.append((kind, v))
            elif kind == "op":
                nums = [n for k, n in stack if k == "num"]
                if v == b"BT":
                    line = [0.0, 0.0]
                    x = 0.0
                    end = None
                    sep()
                elif v == b"Tf" and len(stack) >= 2 and stack[-2][0] == "name":
                    font = fonts.get(stack[-2][1], NOFONT)
                    size = abs(stack[-1][1]) if stack[-1][0] == "num" and stack[-1][1] else 1.0
                elif v in (b"Td", b"TD") and len(nums) >= 2:
                    if nums[-1] != 0:
                        end = None
                        sep()
                    line = [line[0] + nums[-2], line[1] + nums[-1]]
                    x = line[0]
                elif v == b"Tm" and len(nums) >= 6:
                    line = [nums[-2], nums[-1]]
                    x = line[0]
                    end = None
                    sep()
                elif v in (b"T*", b"'", b'"'):
                    end = None
                    sep()
                    x = line[0]
                    if v != b"T*" and stack and stack[-1][0] == "str":
                        show(stack[-1][1])
                elif v == b"Tj" and stack and stack[-1][0] == "str":
                    show(stack[-1][1])
                elif v == b"TJ" and stack and stack[-1][0] == "arr":
                    for k, item in stack[-1][1]:
                        if k == "str":
                            show(item)
                            x = end
                        elif k == "num":
                            x -= item / 1000.0 * size
                stack = []
            else:
                stack.append((kind, v))
        return re.sub(r"\s+", " ", "".join(text)).strip()

    def pages(num, seen):
        if num is None or num in seen:
            return []
        seen.add(num)
        d = dict_of(num)
        if re.search(rb"/Type\s*/Page\b", d):
            return [d]
        out = []
        for k in refs(d, b"Kids"):
            out += pages(k, seen)
        return out

    root = None
    for m in re.finditer(rb"/Root\s+(\d+)\s+\d+\s+R", data):
        root = int(m.group(1))
    cat = dict_of(root) if root is not None else b""
    return [page_text(p) for p in pages(ref(cat, b"Pages"), set())]


def run():
    try:
        import TechDrawGui  # noqa: F401
        alpha, page_a = make("Alpha")
        beta, page_b = make("Beta")
        printed = svg = None
        for frames in (True, False):
            printed, svg = rows(alpha, page_a, frames, page_b)
        # what is written
        texts = pdf_text(printed) if printed and os.path.exists(printed) else []
        contents = texts[0] if texts else ""
        note("INFO the contents page reads %r" % contents[:300])
        check("the printed PDF's contents page names both documents",
              "Alpha" in contents and "Beta" in contents, contents[:200])
        # the page's text comes back as one run: each page's line is found
        # by its document's label before its own
        check("... and its lines for the two pages labelled Page differ, each naming "
              "its document", "Alpha: Page" in contents and "Beta: Page" in contents,
              contents[:200])
        ids = []
        if svg and os.path.exists(svg):
            with open(svg, encoding="utf-8") as f:
                ids = re.findall(r'<g[^>]*\bid="([^"]*)"', f.read())
        check("the SVG's template group is named after the template",
              TEMPLATE in ids, [i for i in ids if "svg" in i or i == TEMPLATE][:5])
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
