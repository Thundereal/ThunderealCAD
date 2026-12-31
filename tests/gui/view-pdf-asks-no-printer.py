# SPDX-License-Identifier: LGPL-2.1-or-later
"""A view saved as a PDF file asks no printer (register 1554).

A QPrinter asks the print system for its printers as it is made. Where the
print server gives no answer that is a wait of a minute with the window
frozen, for a file that needs no printer. Drawing pages went without one
before (988); this is the 3D view, a spreadsheet, a text, a picture, the
dependency graph, and Gui.export() of each.

The row has the print server of td-pdf-export-asks-no-printer.py beside it: it
notes who asks, holds each one half a second and hangs up. Claims, each view:
  - its PDF is written, one page, and nobody was asked;
  - the page is A4, upright or across, as it was where there is no printer;
  - the picture of the 3D view fills it but for 10 points at each side, as it did;
  - the title is in the file: the document's, the sheet's, the file's name
    without its folder.
A QPrinter made by the row itself is the control: where that asks nobody, the
claims of who asks say nothing, and the row says so.

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb).
"""
import os

_here = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(_here, "td-pdf-export-asks-no-printer.py"), encoding="utf-8").read()
# its print server, and how it finds who asked
exec(compile(_src[: _src.index("def make():")], "td-pdf-export-asks-no-printer.py", "exec"))

# A4, in points
UPRIGHT, ACROSS = (595, 842), (842, 595)


def size_and_pages(path):
    """The page's size in points and the number of pages, or None"""
    if not os.path.isfile(path):
        return None, 0
    with open(path, "rb") as f:
        data = f.read()
    box = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([0-9.]+)\s+([0-9.]+)", data)
    pages = len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", data))
    return (tuple(round(float(v)) for v in box.groups()) if box else None), pages


def picture_on(path):
    """The largest picture in the file, in points: it is painted dot for dot at the
    screen's resolution"""
    with open(path, "rb") as f:
        data = f.read()
    found = [(int(w), int(h)) for w, h in
             re.findall(rb"/Width\s+(\d+)\s*/Height\s+(\d+)", data)]
    if not found:
        return None
    dots = QtGui.QGuiApplication.primaryScreen().logicalDotsPerInchY()
    return tuple(round(v * 72.0 / round(dots), 1) for v in max(found))


def fills_the_sheet(what, path, sheet):
    got = picture_on(path) if os.path.isfile(path) else None
    check("%s: the picture fills the sheet but for 10 points at each side" % what,
          got is not None and all(abs(g - (s - 20)) <= 2 for g, s in zip(got, sheet)),
          (got, sheet))


def title_of(path):
    """The title in the file's own notes: UTF-16 as Qt writes it"""
    with open(path, "rb") as f:
        data = f.read()
    at = data.find(b"/Title (")
    if at < 0:
        return None
    raw, i = bytearray(), at + 8
    while data[i:i + 1] != b")":
        if data[i:i + 1] == b"\\":
            i += 1
        raw += data[i:i + 1]
        i += 1
    return bytes(raw).decode("utf-16") if raw[:2] in (b"\xfe\xff", b"\xff\xfe") else raw.decode()


results = []


def saved(what, size, title, call, path):
    """`call` writes `path`; what is claimed of it, once the control is known"""
    before = len(asked())
    start = time.monotonic()
    said = None
    try:
        call(path)
    except Exception as e:
        said = "%s: %s" % (type(e).__name__, e)
    took = time.monotonic() - start
    settle(0.3)
    held = len(asked()) - before
    got, pages = size_and_pages(path)
    results.append((what, held, took, pages))
    check("%s: the PDF is written, one page" % what, said is None and pages == 1, (said, pages))
    # Qt rounds the sheet its own way
    check("%s: the page's size and direction" % what,
          got is not None and all(abs(a - b) <= 1 for a, b in zip(got, size)), (got, size))
    if title and pages:
        check("%s: the title is in the file" % what, title_of(path) == title,
              (title_of(path), title))


def file_of(name):
    return os.path.join(OUT, name + ".pdf")


def shown(name):
    """The view of that class in front"""
    main = FreeCADGui.getMainWindow()
    for w in main.findChildren(QtWidgets.QWidget):
        if w.metaObject().className() == name:
            return w
    return None


def export(obj):
    """Gui.export() of the view in front"""
    return lambda path: FreeCADGui.export([obj], path)


def run():
    try:
        no_server = start_server()
        doc = FreeCAD.newDocument("NoPrinterView")
        doc.Label = "Label of it"
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        gdoc = FreeCADGui.getDocument(doc.Name)
        three = gdoc.mdiViewsOfType("Gui::View3DInventor")[0]
        three.fitAll()
        settle(1.0)
        main = FreeCADGui.getMainWindow()
        saved("3D view", ACROSS, "Label of it", three.printPdf, file_of("3d"))
        fills_the_sheet("3D view", file_of("3d"), ACROSS)
        saved("3D view by Gui.export()", UPRIGHT, "Label of it", export(box), file_of("3d-export"))
        fills_the_sheet("3D view by Gui.export()", file_of("3d-export"), UPRIGHT)

        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
        sheet.set("A1", "text")
        sheet.set("B2", "=1 + 1")
        doc.recompute()
        sheet.ViewObject.doubleClicked()
        settle(1.0)
        view = gdoc.mdiViewsOfType("SpreadsheetGui::SheetView")[0]
        main.setActiveWindow(view)
        settle(0.3)
        saved("spreadsheet", ACROSS, "Sheet", view.printPdf, file_of("sheet"))
        saved("spreadsheet by Gui.export()", UPRIGHT, "Sheet", export(sheet),
              file_of("sheet-export"))

        text = os.path.join(OUT, "a-text.py")
        with open(text, "w", encoding="utf-8") as f:
            f.write("# a line\nprint('another')\n")
        FreeCADGui.open(text)
        settle(1.0)
        saved("text", UPRIGHT, "a-text.py", main.getActiveWindow().printPdf, file_of("text"))

        picture = os.path.join(OUT, "a-picture.png")
        img = QtGui.QImage(300, 200, QtGui.QImage.Format_RGB32)
        img.fill(QtGui.QColor(200, 40, 40))
        img.save(picture)
        opened = open_picture(picture)
        if opened:
            saved("picture", UPRIGHT, "a-picture.png", main.getActiveWindow().printPdf, file_of("picture"))
        check("the picture's view opened", opened)

        page = doc.addObject("TechDraw::DrawPage", "Page")
        template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        template.Template = os.path.join(
            FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
        page.Template = template
        doc.recompute()
        page.ViewObject.show()
        settle(2.0)
        main.setActiveWindow(gdoc.mdiViewsOfType("TechDrawGui::MDIViewPage")[0])
        settle(0.3)
        saved("drawing page by Gui.export()", ACROSS, None, export(page), file_of("page-export"))

        # the control: a printer made here asks the server of this row
        from PySide6 import QtPrintSupport

        before = len(asked())
        printer = QtPrintSupport.QPrinter(QtPrintSupport.QPrinter.ScreenResolution)
        settle(0.3)
        control = len(asked()) - before
        del printer
        for what, held, took, pages in results:
            note("INFO %s: %d asked, %.2f s" % (what, held, took))
        if no_server:
            note("SKIP the print server of this row did not come up (%s): "
                 "the claims of who asks say nothing" % no_server)
        elif not control:
            note("SKIP a printer made here asks no server of this row: "
                 "the claims of who asks say nothing")
        else:
            note("INFO the control: a printer made here asks the row's server, %d times" % control)
            for what, held, took, pages in results:
                check("%s: no printer is asked for" % what, held == 0 and pages > 0,
                      "%d asked, %d pages written" % (held, pages))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        if state["server"]:
            state["server"].kill()
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


def open_picture(path):
    """The picture in a view of its own, by the menu's entry, its file dialog answered"""
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Dialog").SetBool(
        "DontUseNativeDialog", True)
    timer = QtCore.QTimer()

    def answer():
        dlg = QtWidgets.QApplication.activeModalWidget()
        if isinstance(dlg, QtWidgets.QFileDialog):
            dlg.findChild(QtWidgets.QLineEdit, "fileNameEdit").setText(path)
            dlg.accept()
        elif dlg is not None:
            dlg.reject()

    timer.timeout.connect(answer)
    timer.start(200)
    FreeCADGui.runCommand("Std_ViewLoadImage")
    settle(1.0)
    timer.stop()
    return shown("Gui::ImageView") is not None


QtCore.QTimer.singleShot(1500, run)
