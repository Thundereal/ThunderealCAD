# SPDX-License-Identifier: LGPL-2.1-or-later
"""Every shipped TechDraw template's text fits its cell at the size the template asks for
(registers 578, 599).

The page draws a template's text at its true size (QGISVGTemplate::textAtItsSize: each text at
ten times its size inside a one-tenth scale; where Qt drew it at about 76%). Text placed in a
template too close to its lines, or over another text, then shows. For each template under the
given folder, offscreen, in the fonts TechDraw loads (osifont and the Y14.5 fonts): the
template's lines are drawn alone, and each text drawn alone where it stands; the template fails
where a text's ink crosses a line or lands on another text's ink, and a text within 0.2 mm of a
line is said (a near miss: fonts are drawn a little differently on other systems). No
exceptions: a template that fails is fixed.

In the fonts users get (register 667). Most templates' text asks for a generic family --
sans-serif, sans, Sans -- and the page draws a template through QSvgRenderer, so the desktop's
font matching picks the font: Tahoma on Windows, DejaVu Sans on Linux (fontconfig), Helvetica on
macOS. Offscreen there is no such matching on Windows -- no system fonts at all; the generic
families fell back to osifont, a font no Windows user sees, and the ASME ANSI B block that
overlapped its lines on every Windows desktop passed. So every template is checked once in
offscreen's own fallback (as before) and once more in each of those desktop families present on
this box -- found in the font database, or loaded from its usual file -- with the generic
families mapped to it. The families checked are said; none of them present fails the test.

Usage: python td_template_text_fit_test.py <Templates folder> [<fonts folder>]
Every template in the folder and its subfolders (all of them take about 30 s a family).
"""
import os
import re
import sys
import xml.etree.ElementTree as ET

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6 import QtCore, QtGui, QtSvg  # noqa: E402

SCALE = 10.0  # as QGISVGTemplate::textAtItsSize (kTextScale): keep the two the same
PX_PER_MM = 5.0
MARGIN_PX = 1  # 0.2 mm at 5 px/mm
NUM = re.compile(r"([-+]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[eE][-+]?[0-9]+)?)([a-zA-Z%]*)")
NAMESPACES = {
    "": "http://www.w3.org/2000/svg",
    "freecad": "https://www.freecad.org/wiki/index.php?title=Svg_Namespace",
    "xlink": "http://www.w3.org/1999/xlink",
    "inkscape": "http://www.inkscape.org/namespaces/inkscape",
    "sodipodi": "http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd",
    "cc": "http://creativecommons.org/ns#",
    "dc": "http://purl.org/dc/elements/1.1/",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
}
# The generic families the shipped templates name, and what a desktop draws them in, with the
# files to load one from where the font database lacks it (offscreen on Windows has none).
GENERIC = ("sans-serif", "sans", "Sans")
DESKTOP_FAMILIES = (
    ("Tahoma", (os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts", "tahoma.ttf"),)),
    ("DejaVu Sans", ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                     "/usr/share/fonts/dejavu/DejaVuSans.ttf",
                     "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf",
                     "/usr/share/fonts/TTF/DejaVuSans.ttf")),
    ("Helvetica", ("/System/Library/Fonts/Helvetica.ttc",)),
)


# ---- the drawing's rewrite: QGISVGTemplate::textAtItsSize, in Python ----

def scaled(value):
    def one(m):
        if m.group(2) in ("%", "em", "ex"):
            return m.group(0)
        return repr(float(m.group(1)) * SCALE) + m.group(2)
    return NUM.sub(one, value)


def font_size_of(el):
    m = re.search(r"font-size\s*:\s*([^;]+)", el.get("style", ""))
    if m:
        return m.group(1).strip()
    return el.get("font-size", "").strip()


def absolute(size):
    return bool(size) and not size.endswith(("%", "em", "ex"))


def scale_lengths(el):
    for key in ("x", "y", "dx", "dy", "font-size", "letter-spacing", "word-spacing",
                "stroke-width"):
        if key in el.attrib:
            el.set(key, scaled(el.get(key)))
    style = el.get("style")
    if style:
        def sub(m):
            if m.group(1) == "line-height" and not re.search(r"[a-zA-Z%]", m.group(2)):
                return m.group(0)
            return m.group(1) + ":" + scaled(m.group(2))
        el.set("style", re.sub(
            r"(font-size|letter-spacing|word-spacing|stroke-width|line-height)\s*:\s*([^;]+)",
            sub, style))
    for child in el:
        scale_lengths(child)


def parts_sized(el, sized):
    size = font_size_of(el)
    if size:
        sized = absolute(size)
    if (el.text or "").strip() and not sized:
        return False
    for child in el:
        if not parts_sized(child, sized) or ((child.tail or "").strip() and not sized):
            return False
    return True


def at_its_size(svg):
    for prefix, uri in NAMESPACES.items():
        ET.register_namespace(prefix, uri)
    root = ET.fromstring(svg)
    parent = {c: p for p in root.iter() for c in p}
    for el in root.iter():
        if el.tag.split("}")[-1] != "text":
            continue
        inherited, node = "", el
        while node is not None:
            size = font_size_of(node)
            if size:
                inherited = size if absolute(size) else ""
                break
            node = parent.get(node)
        if not inherited and not parts_sized(el, False):
            continue
        if inherited and not font_size_of(el):
            el.set("font-size", inherited)
        scale_lengths(el)
        transform = el.get("transform", "")
        el.set("transform", (transform + " " if transform else "") + "scale(%g)" % (1 / SCALE))
    return ET.tostring(root)


# ---- the check ----

def dark(pixel):
    return QtGui.qRed(pixel) + QtGui.qGreen(pixel) + QtGui.qBlue(pixel) < 384


def check(path):
    """the texts of the template at `path` too close to a line or over another text"""
    raw = open(path, "rb").read()
    lines_svg = re.sub(rb"<text\b.*?</text>", b"", raw, flags=re.S)
    lines_r = QtSvg.QSvgRenderer(QtCore.QByteArray(lines_svg))
    renderer = QtSvg.QSvgRenderer(QtCore.QByteArray(at_its_size(raw)))
    if not lines_r.isValid() or not renderer.isValid():
        return ["the template cannot be read"], []
    box = lines_r.viewBoxF()
    width, height = int(box.width() * PX_PER_MM), int(box.height() * PX_PER_MM)
    lines = QtGui.QImage(width, height, QtGui.QImage.Format_RGB32)
    lines.fill(QtCore.Qt.white)
    painter = QtGui.QPainter(lines)
    lines_r.render(painter, QtCore.QRectF(0, 0, width, height))
    painter.end()
    texts = QtGui.QImage(width, height, QtGui.QImage.Format_RGB32)
    texts.fill(QtCore.Qt.white)
    faults, near = [], []
    for tid in re.findall(rb'<text\b[^>]*\bid="([^"]+)"', raw):
        tid = tid.decode()
        bounds = renderer.transformForElement(tid).mapRect(renderer.boundsOnElement(tid))
        if bounds.isEmpty():
            continue
        device = QtCore.QRectF((bounds.x() - box.x()) * PX_PER_MM,
                               (bounds.y() - box.y()) * PX_PER_MM,
                               bounds.width() * PX_PER_MM, bounds.height() * PX_PER_MM)
        x0, y0 = max(0, int(device.left()) - 2), max(0, int(device.top()) - 2)
        x1, y1 = min(width, int(device.right()) + 3), min(height, int(device.bottom()) + 3)
        if x1 <= x0 or y1 <= y0:
            continue
        own = QtGui.QImage(x1 - x0, y1 - y0, QtGui.QImage.Format_RGB32)
        own.fill(QtCore.Qt.white)
        painter = QtGui.QPainter(own)
        painter.translate(-x0, -y0)
        renderer.render(painter, tid, device)
        painter.end()
        near_line = on_line = over_text = 0
        for y in range(y0, y1):
            for x in range(x0, x1):
                if not dark(own.pixel(x - x0, y - y0)):
                    continue
                if dark(texts.pixel(x, y)):
                    over_text += 1
                if dark(lines.pixel(x, y)):
                    on_line += 1
                if any(dark(lines.pixel(min(width - 1, max(0, x + dx)), min(height - 1, max(0, y + dy))))
                       for dx in range(-MARGIN_PX, MARGIN_PX + 1)
                       for dy in range(-MARGIN_PX, MARGIN_PX + 1)):
                    near_line += 1
        painter = QtGui.QPainter(texts)
        painter.setCompositionMode(QtGui.QPainter.CompositionMode_Darken)
        painter.drawImage(x0, y0, own)
        painter.end()
        words = re.search(r'<text\b[^>]*\bid="%s".*?</text>' % re.escape(tid),
                          raw.decode("utf-8", "replace"), re.S)
        words = re.sub(r"<[^>]+>|\s+", " ", words.group(0)).strip()[:30] if words else ""
        if on_line > 3:
            faults.append("text %r (%s) crosses a line (%d px)" % (words, tid, on_line))
        elif near_line > 3:
            near.append("text %r (%s) within 0.2 mm of a line (%d px)" % (words, tid, near_line))
        if over_text > 3:
            faults.append("text %r (%s) over another text (%d px)" % (words, tid, over_text))
    return faults, near


def main():
    folder = sys.argv[1]
    fonts = sys.argv[2] if len(sys.argv) > 2 else os.path.join(
        os.path.dirname(os.path.abspath(folder.rstrip("/"))), "Resources", "fonts")
    app = QtGui.QGuiApplication(sys.argv[:1])  # noqa: F841
    loaded = [f for f in sorted(os.listdir(fonts)) if f.lower().endswith((".ttf", ".otf"))
              and QtGui.QFontDatabase.addApplicationFont(os.path.join(fonts, f)) >= 0]
    if not loaded:
        print("FAIL no TechDraw fonts loaded from %s" % fonts)
        return 1
    paths = sorted(os.path.join(d, f) for d, _, fs in os.walk(folder) for f in fs
                   if f.endswith(".svg"))
    failed = 0
    # offscreen's own fallback first, before any desktop font is loaded: the check as it was
    failed += check_all(paths, folder, "offscreen's fallback, sans-serif drawn in %s"
                        % drawn_family())
    checked = []
    for family, files in DESKTOP_FAMILIES:
        if not present(family, files):
            print("INFO %s is not on this box: not checked" % family)
            continue
        map_generic(family)
        reached = probe_width("sans-serif"), probe_width(family)
        if abs(reached[0] - reached[1]) > 1e-6:
            print("FAIL %s: sans-serif mapped to it is not drawn in it (probe %.3f mm, %.3f mm)"
                  % ((family,) + reached))
            failed += 1
            continue
        checked.append(family)
        failed += check_all(paths, folder, "%s, sans-serif drawn in it" % family)
    map_generic(None)
    if not checked:
        print("FAIL none of the desktop families (%s) is on this box: the fonts users get were "
              "not checked" % ", ".join(f for f, _ in DESKTOP_FAMILIES))
        return 1
    print("desktop families checked: %s" % ", ".join(checked))
    return 1 if failed else 0


def check_all(paths, folder, label):
    """every template checked in the fonts as they stand; the count of those that fail"""
    print("-- %s" % label)
    failed = 0
    for path in paths:
        faults, near = check(path)
        name = os.path.relpath(path, folder)
        for fault in faults:
            print("FAIL %s: %s" % (name, fault))
        for miss in near:
            print("NOTE %s: %s" % (name, miss))
        failed += bool(faults)
    print("%d templates checked (%s), %d with text that does not fit" % (len(paths), label,
                                                                          failed))
    return failed


def drawn_family():
    return QtGui.QFontInfo(QtGui.QFont("sans-serif")).family()


def present(family, files):
    """whether `family` is in the font database, loading it from the first of `files` there"""
    if family in QtGui.QFontDatabase.families():
        return True
    for path in files:
        if os.path.isfile(path) and QtGui.QFontDatabase.addApplicationFont(path) >= 0:
            return family in QtGui.QFontDatabase.families()
    return False


def map_generic(family):
    """the generic families drawn in `family`, as a desktop's font matching would (None: undone)"""
    for generic in GENERIC:
        QtGui.QFont.removeSubstitutions(generic)
        if family:
            QtGui.QFont.insertSubstitution(generic, family)


def probe_width(family):
    """the width of a probe word as QSvgRenderer draws it in `family`, at its size, in mm"""
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="20mm" '
           'viewBox="0 0 100 20"><text id="t" x="10" y="10" font-family="%s" '
           'font-size="3.24"><tspan x="10" y="10">Weight Scale</tspan></text></svg>' % family)
    r = QtSvg.QSvgRenderer(QtCore.QByteArray(at_its_size(svg.encode())))
    return r.transformForElement("t").mapRect(r.boundsOnElement("t")).width()


if __name__ == "__main__":
    sys.exit(main())
