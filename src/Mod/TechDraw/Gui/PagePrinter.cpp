/***************************************************************************
 *   Copyright (c) 2023 WandererFan <wandererfan@gmail.com>                *
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This library is free software; you can redistribute it and/or         *
 *   modify it under the terms of the GNU Library General Public           *
 *   License as published by the Free Software Foundation; either          *
 *   version 2 of the License, or (at your option) any later version.      *
 *                                                                         *
 *   This library  is distributed in the hope that it will be useful,      *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with this library; see the file COPYING.LIB. If not,    *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,         *
 *   Suite 330, Boston, MA  02111-1307, USA                                *
 *                                                                         *
 ***************************************************************************/

#include "PreCompiled.h"

#ifndef _PreComp_
#include <QApplication>
#include <QMessageBox>
#include <QPageLayout>
#include <QPageSize>
#include <QPaintEngine>
#include <QPainter>
#include <QPdfWriter>
#include <QPrintDialog>
#include <QPrintPreviewDialog>
#include <QPrinter>
#include <QStringList>
#endif

#include <functional>

#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QPainterPath>
#include <QTextItem>

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <Base/Console.h>
#include <Base/Stream.h>
#include <Base/Tools.h>
#include <Base/WriteWhole.h>
#include <Gui/Application.h>
#include <Gui/Command.h>
#include <Gui/Document.h>
#include <Gui/MainWindow.h>
#include <Gui/ViewProvider.h>

#include <Mod/TechDraw/App/DrawPage.h>
#include <Mod/TechDraw/App/DrawPagePy.h>
#include <Mod/TechDraw/App/DrawTemplate.h>
#include <Mod/TechDraw/App/Preferences.h>

#include "PagePrinter.h"
#include "QGSPage.h"
#include "Rez.h"
#include "ViewProviderPage.h"

using namespace TechDrawGui;
using namespace TechDraw;

namespace {

/** What a page is drawn through on its way to a native printer
 * (docs/HandsOnQueue.md entry 129, "used techdraw tool button print all
 * pages, used pdf printer. Every page is rasterized").
 *
 * Qt prints to a Windows printer -- "Microsoft Print to PDF" among them --
 * through GDI, and turns into an image whatever is drawn with a pen or a
 * brush it counts as transparent or "advanced", and with enough of those
 * the bounding box of them all: the whole sheet, at the printer's
 * resolution of the moment. A TechDraw page draws such things that draw
 * nothing at all: QtSvg gives a path with stroke="none" a solid-line pen
 * whose brush is empty (every letter of the template's frame), and page
 * items stroke with a fully transparent pen. This engine hands every
 * drawing call on to the printer's own painter unchanged, but for those
 * pens and brushes, which it leaves out -- the picture is the same, and
 * the printer gets lines and text.
 */
class PrintSafeEngine : public QPaintEngine
{
public:
    explicit PrintSafeEngine(QPainter* target)
        : QPaintEngine(QPaintEngine::AllFeatures), target(target)
    {}

    bool begin(QPaintDevice*) override { return true; }
    bool end() override { return true; }
    Type type() const override { return QPaintEngine::User; }

    void updateState(const QPaintEngineState& state) override
    {
        const auto flags = state.state();
        if (flags & DirtyPen)
            pen = state.pen();
        if (flags & DirtyBrush)
            brush = state.brush();
        if (flags & DirtyBrushOrigin)
            target->setBrushOrigin(state.brushOrigin());
        if (flags & DirtyFont)
            target->setFont(state.font());
        if (flags & DirtyTransform)
            target->setTransform(state.transform());
        if (flags & (DirtyClipPath | DirtyClipRegion | DirtyClipEnabled)) {
            if (!state.isClipEnabled() || state.clipOperation() == Qt::NoClip)
                target->setClipping(false);
            else if (flags & DirtyClipPath)
                target->setClipPath(state.clipPath(), state.clipOperation());
            else if (flags & DirtyClipRegion)
                target->setClipRegion(state.clipRegion(), state.clipOperation());
        }
        if (flags & DirtyHints)
            target->setRenderHints(state.renderHints());
        if (flags & DirtyOpacity)
            target->setOpacity(state.opacity());
        if (flags & DirtyCompositionMode)
            target->setCompositionMode(state.compositionMode());
        if (flags & (DirtyPen | DirtyBrush))
            applyTools();
    }

    void drawPath(const QPainterPath& path) override { target->drawPath(path); }

    void drawPolygon(const QPointF* points, int count, PolygonDrawMode mode) override
    {
        QPolygonF polygon;
        polygon.reserve(count);
        for (int i = 0; i < count; ++i)
            polygon.append(points[i]);
        switch (mode) {
            case PolylineMode:
                target->drawPolyline(polygon);
                break;
            case OddEvenMode:
                target->drawPolygon(polygon, Qt::OddEvenFill);
                break;
            default:
                target->drawPolygon(polygon, Qt::WindingFill);
                break;
        }
    }

    void drawPixmap(const QRectF& r, const QPixmap& pm, const QRectF& sr) override
    {
        target->drawPixmap(r, pm, sr);
    }

    void drawImage(const QRectF& r, const QImage& image, const QRectF& sr,
                   Qt::ImageConversionFlags flags) override
    {
        target->drawImage(r, image, sr, flags);
    }

    void drawTiledPixmap(const QRectF& r, const QPixmap& pm, const QPointF& p) override
    {
        target->drawTiledPixmap(r, pm, p);
    }

    void drawTextItem(const QPointF& p, const QTextItem& textItem) override
    {
        target->drawTextItem(p, textItem);
    }

private:
    /// The pen and the brush as drawn, but for those that draw nothing
    void applyTools()
    {
        QPen p = pen;
        if (p.style() != Qt::NoPen
            && (p.brush().style() == Qt::NoBrush || p.color().alpha() == 0))
            p = QPen(Qt::NoPen);
        target->setPen(p);
        QBrush b = brush;
        if (b.style() != Qt::NoBrush && b.gradient() == nullptr && b.texture().isNull()
            && b.color().alpha() == 0)
            b = QBrush(Qt::NoBrush);
        target->setBrush(b);
    }

    QPainter* target;
    QPen pen;
    QBrush brush;
};

/// A device with the printer's metrics whose engine is a PrintSafeEngine
class PrintSafeDevice : public QPaintDevice
{
public:
    explicit PrintSafeDevice(QPainter* target)
        : engine(target), device(target->device())
    {}
    ~PrintSafeDevice() override = default;

    QPaintEngine* paintEngine() const override { return &engine; }

protected:
    int metric(PaintDeviceMetric m) const override
    {
        switch (m) {
            case PdmWidth: return device->width();
            case PdmHeight: return device->height();
            case PdmWidthMM: return device->widthMM();
            case PdmHeightMM: return device->heightMM();
            case PdmNumColors: return device->colorCount();
            case PdmDepth: return device->depth();
            case PdmDpiX: return device->logicalDpiX();
            case PdmDpiY: return device->logicalDpiY();
            case PdmPhysicalDpiX: return device->physicalDpiX();
            case PdmPhysicalDpiY: return device->physicalDpiY();
            case PdmDevicePixelRatio: return int(device->devicePixelRatio());
            case PdmDevicePixelRatioScaled:
                return int(device->devicePixelRatio() * QPaintDevice::devicePixelRatioFScale());
#if QT_VERSION >= QT_VERSION_CHECK(6, 8, 0)
            case PdmDevicePixelRatioF_EncodedA:
            case PdmDevicePixelRatioF_EncodedB:
                return QPaintDevice::encodeMetricF(m, device->devicePixelRatio());
#endif
            default: return QPaintDevice::metric(m);
        }
    }

private:
    mutable PrintSafeEngine engine;
    QPaintDevice* device;
};

/// Whether \a painter paints on a printer of the platform's own (not Qt's
/// PDF writer, which keeps everything as it is drawn)
bool onNativePrinter(const QPainter& painter)
{
    auto printer = dynamic_cast<QPrinter*>(painter.device());
    return printer && printer->outputFormat() == QPrinter::NativeFormat;
}

[[noreturn]] void cannotWrite(const std::string& file, const QString& why)
{
    const std::string message = "Cannot write the file. " + why.toStdString() + ": ";
    THROWM(Base::FileException, message.c_str(), Base::FileInfo(file));
}

/** A PDF drawn by \a draw, whole or not at all (registers 902 and 910).
 *
 * A file that cannot be written is refused before anything is drawn: a page
 * went onto a painter that had not started, 2588 warnings and no word to the
 * user. What the exception says is the system's reason and the file.
 */
void writePdf(const std::string& file,
              const std::function<void(QPdfWriter& writer)>& layout,
              const std::function<void(QPdfWriter& writer, QPainter& painter)>& draw)
{
    PagePrinter::refuseUnwritable(file);

    Base::writeWhole(Base::FileInfo(file), [&](const std::string& path) {
        QFile out(QString::fromStdString(path));
        if (!out.open(QIODevice::WriteOnly)) {
            cannotWrite(file, out.errorString());
        }
        QPdfWriter writer(&out);
        layout(writer);
        {
            // first page does not respect page layout unless painter is created
            // after pdfWriter layout is established.
            QPainter painter;
            if (!painter.begin(&writer)) {
                cannotWrite(file, QObject::tr("The PDF writer did not start"));
            }
            draw(writer, painter);
            painter.end();
        }
        // a full disk is known here
        if (!out.flush() || out.error() != QFileDevice::NoError) {
            cannotWrite(file, out.errorString());
        }
    });
}

} // namespace

void PagePrinter::refuseUnwritable(const std::string& file)
{
    const QString name = QString::fromStdString(file);
    QFile there(name);
    if (there.exists()) {
        // for reading too, so that it is not emptied
        if (!there.open(QIODevice::ReadWrite)) {
            cannotWrite(file, there.errorString());
        }
        there.close();
    }
    else if (!QFileInfo(name).dir().exists()) {
        cannotWrite(file, QObject::tr("The folder is not there"));
    }
}

void PagePrinter::sayItFailed(const Base::Exception& e)
{
    e.ReportException();
    QMessageBox::critical(Gui::getMainWindow(), QObject::tr("Export failed"),
                          QString::fromUtf8(e.what()));
}

/* TRANSLATOR TechDrawGui::PagePrinter */

//TYPESYSTEM_SOURCE_ABSTRACT(TechDrawGui::PagePrinter)

PagePrinter::PagePrinter(ViewProviderPage* pageVp)
    : m_vpPage(pageVp), m_orientation(QPageLayout::Landscape),
      m_paperSize(QPageSize::A4), m_pagewidth(0.0), m_pageheight(0.0)
{
}

void PagePrinter::setScene(QGSPage* scene)
{
    m_scene = scene;
}

void PagePrinter::setDocumentName(const std::string& name) { m_documentName = name; }


PaperAttributes PagePrinter::getPaperAttributes(TechDraw::DrawPage* pageObject)
{
    PaperAttributes result;
    if (!pageObject) {
        return result;
    }
    auto pageTemplate(dynamic_cast<TechDraw::DrawTemplate*>(pageObject->Template.getValue()));
    if (pageTemplate) {
        result.pagewidth = pageTemplate->Width.getValue();
        result.pageheight = pageTemplate->Height.getValue();
    }
    result.paperSize = QPageSize::id(QSizeF(result.pagewidth, result.pageheight), QPageSize::Millimeter,
                                QPageSize::FuzzyOrientationMatch);
    if (result.pagewidth > result.pageheight) {
        result.orientation = QPageLayout::Landscape;
    } else {
        result.orientation = QPageLayout::Portrait;
    }
    if (result.paperSize == QPageSize::Ledger) {
        // Ledger size paper orientation is reversed inside Qt
        result.orientation =(QPageLayout::Orientation)(1 - result.orientation);
    }

    return result;
}

void PagePrinter::getPaperAttributes()
{
    PaperAttributes attr = getPaperAttributes(m_vpPage->getDrawPage());
    m_pagewidth = attr.pagewidth;
    m_pageheight = attr.pageheight;
    m_paperSize = attr.paperSize;
    m_orientation = attr.orientation;
}

/// print the Page associated with the parent MDIViewPage as a Pdf file
void PagePrinter::printPdf(std::string file)
{
//    Base::Console().Message("PP::printPdf(%s)\n", file.c_str());
    if (file.empty()) {
        Base::Console().Warning("PagePrinter - no file specified\n");
        return;
    }
    // No QPrinter: all it gave was a resolution and a layout with no
    // margins, and its constructor asks the print system for the default
    // printer -- with no CUPS daemon answering, a minute's wait for every
    // export. A full-page PDF QPrinter at HighResolution is 1200 dpi.
    const int resolution = 1200;

    PaperAttributes attr = getPaperAttributes(m_vpPage->getDrawPage());
    double width = attr.pagewidth;
    double height = attr.pageheight;

    writePdf(file,
        [&](QPdfWriter& pdfWriter) {
            QString documentName =
                QString::fromUtf8(m_vpPage->getDrawPage()->getNameInDocument());
            pdfWriter.setTitle(documentName);
            pdfWriter.setResolution(resolution);
            QPageLayout pageLayout(QPageSize(QPageSize::A4), QPageLayout::Portrait, QMarginsF());
            setPageLayout(pageLayout, m_vpPage->getDrawPage(), width, height);
            pdfWriter.setPageLayout(pageLayout);
        },
        [&](QPdfWriter&, QPainter& painter) {
            QRectF sourceRect(0.0, Rez::guiX(-height), Rez::guiX(width), Rez::guiX(height));
            double dpmm = resolution / 25.4;
            QRect targetRect(0, 0, width * dpmm, height * dpmm);
            renderPage(m_vpPage, painter, sourceRect, targetRect);
        });
}


/// print the Page associated with the parent MDIViewPage
void PagePrinter::print(QPrinter* printer)
{
//    Base::Console().Message("PP::print(printer)\n");
    QPageLayout pageLayout = printer->pageLayout();

    TechDraw::DrawPage* dp = m_vpPage->getDrawPage();
    double width = 297.0;//default to A4 Landscape 297 x 210
    double height = 210.0;
    setPageLayout(pageLayout, dp, width, height);
    printer->setPageLayout(pageLayout);

    QPainter painter;
    if (!painter.begin(printer)) {
        // also where the user closed the printer's own dialog: no box
        Base::Console().Warning("PagePrinter - printing did not start\n");
        return;
    }

    QRect targetRect = printer->pageLayout().fullRectPixels(printer->resolution());
    QRectF sourceRect(0.0, Rez::guiX(-height), Rez::guiX(width), Rez::guiX(height));
    renderPage(m_vpPage, painter, sourceRect, targetRect);
    painter.end();
}

//static routine to print all pages in a document
void PagePrinter::printAll(QPrinter* printer, App::Document* doc,
                           const std::vector<App::DocumentObject*>& pages)
{
//    Base::Console().Message("PP::printAll()\n");
    QPainter painter;
    if (!painter.begin(printer)) {
        // also where the user closed the printer's own dialog: no box
        Base::Console().Warning("PagePrinter - printing did not start\n");
        return;
    }
    QPageLayout pageLayout = printer->pageLayout();
    bool firstTime = true;
    // the pages given -- the selected ones (docs/HandsOnQueue.md entry 127)
    // -- or every page of the document
    std::vector<App::DocumentObject*> docObjs = !pages.empty()
        ? pages : doc->getObjectsOfType(TechDraw::DrawPage::getClassTypeId());
    for (auto& obj : docObjs) {
        Gui::ViewProvider* vp = Gui::Application::Instance->getViewProvider(obj);
        if (!vp) {
            continue;// can't print this one
        }
        TechDrawGui::ViewProviderPage* vpp = dynamic_cast<TechDrawGui::ViewProviderPage*>(vp);
        if (!vpp) {
            continue;// can't print this one
        }

        TechDraw::DrawPage* dp = static_cast<TechDraw::DrawPage*>(obj);
        double width = 297.0;//default to A4 Landscape 297 x 210
        double height = 210.0;
        setPageLayout(pageLayout, dp, width, height);
        printer->setPageLayout(pageLayout);

        //for some reason the first page doesn't obey the pageLayout, so we have to print
        //a sacrificial blank page, but we make it a feature instead of a bug by printing a
        //table of contents on the sacrificial page.
        // Note: if the painter(printer) occurs after the printer->setPageLayout, then the
        // first page will obey the layout.  This would mean creating the painter inside the
        // loop.
        if (firstTime) {
            firstTime = false;
            printBannerPage(printer->resolution(), painter, pageLayout, doc, docObjs);
        }

        printer->newPage();
        QRectF sourceRect(0.0, Rez::guiX(-height), Rez::guiX(width), Rez::guiX(height));
        QRect targetRect = printer->pageLayout().fullRectPixels(printer->resolution());

        renderPage(vpp, painter, sourceRect, targetRect);
    }
    painter.end();
}

//static routine to print all pages in a document to pdf
void PagePrinter::printAllPdf(QPrinter* printer, App::Document* doc,
                              const std::vector<App::DocumentObject*>& pages)
{
//    Base::Console().Message("PP::printAllPdf()\n");
    allPagesToPdf(printer->outputFileName().toStdString(), printer->resolution(),
                  printer->pageLayout(), doc, pages);
}

void PagePrinter::printAllPdf(const std::string& file, App::Document* doc,
                              const std::vector<App::DocumentObject*>& pages)
{
    // what a full-page PDF QPrinter at HighResolution has where there is no
    // printer: 1200 dpi, and a layout over the whole sheet whose margins of
    // 10 mm only say where the list of pages starts; each page then sets it
    // to its own sheet
    QPageLayout whole(QPageSize(QPageSize::A4), QPageLayout::Portrait,
                      QMarginsF(10.0, 10.0, 10.0, 10.0), QPageLayout::Millimeter);
    whole.setMode(QPageLayout::FullPageMode);
    allPagesToPdf(file, 1200, whole, doc, pages);
}

bool PagePrinter::isPdfName(const std::string& file)
{
    return QFileInfo(QString::fromStdString(file))
               .suffix()
               .compare(QLatin1String("pdf"), Qt::CaseInsensitive)
        == 0;
}

void PagePrinter::allPagesToPdf(const std::string& file, int resolution, QPageLayout pageLayout,
                                App::Document* doc,
                                const std::vector<App::DocumentObject*>& pages)
{
    double dpmm = resolution / 25.4;

    writePdf(file,
        [&](QPdfWriter& pdfWriter) {
            // setPdfVersion sets the printed PDF Version to comply with PDF/A-1b, more details under: https://www.kdab.com/creating-pdfa-documents-qt/
            // but this is not working as of Qt 5.12
            //printer->setPdfVersion(QPagedPaintDevice::PdfVersion_A1b);
            //pdfWriter.setPdfVersion(QPagedPaintDevice::PdfVersion_A1b);
            pdfWriter.setTitle(QString::fromUtf8(doc->getName()));
            pdfWriter.setResolution(resolution);
        },
        [&](QPdfWriter& pdfWriter, QPainter& painter) {
            bool firstTime = true;
            std::vector<App::DocumentObject*> docObjs = !pages.empty()
                ? pages : doc->getObjectsOfType(TechDraw::DrawPage::getClassTypeId());
            for (auto& obj : docObjs) {
                Gui::ViewProvider* vp = Gui::Application::Instance->getViewProvider(obj);
                if (!vp) {
                    continue;// can't print this one
                }
                TechDrawGui::ViewProviderPage* vpp = dynamic_cast<TechDrawGui::ViewProviderPage*>(vp);
                if (!vpp) {
                    continue;// can't print this one
                }

                TechDraw::DrawPage* dp = static_cast<TechDraw::DrawPage*>(obj);
                PaperAttributes attr = getPaperAttributes(dp);
                double width = attr.pagewidth;
                double height = attr.pageheight;
                setPageLayout(pageLayout, dp, width, height);
                pdfWriter.setPageLayout(pageLayout);

                //for some reason the first page doesn't obey the pageLayout, so we have to print
                //a sacrificial blank page, but we make it a feature instead of a bug by printing a
                //table of contents on the sacrificial page.
                // see the note about this in printAll()
                if (firstTime) {
                    firstTime = false;
                    printBannerPage(resolution, painter, pageLayout, doc, docObjs);
                }
                pdfWriter.newPage();

                QRectF sourceRect(0.0, Rez::guiX(-height), Rez::guiX(width), Rez::guiX(height));
                QRect targetRect(0, 0, width * dpmm, height * dpmm);
                renderPage(vpp, painter, sourceRect, targetRect);
            }
        });
}

//static
void PagePrinter::printBannerPage(int resolution, QPainter& painter, QPageLayout& pageLayout,
                                  App::Document* doc, std::vector<App::DocumentObject*>& docObjs)
{
    QFont savePainterFont = painter.font();
    QFont painterFont;
    painterFont.setFamily(Preferences::labelFontQString());
    int fontSizeMM = Preferences::labelFontSizeMM();
    double dpmm = resolution / 25.4;
    int fontSizePx = fontSizeMM * dpmm;
    painterFont.setPixelSize(fontSizePx);
    painter.setFont(painterFont);

    //print a header: the document, or the documents the pages come from
    // (497: the first one's name alone read as every page's)
    Q_UNUSED(doc);
    QStringList docLabels;
    for (auto& obj : docObjs) {
        const QString label = QString::fromUtf8(obj->getDocument()->Label.getValue());
        if (!docLabels.contains(label)) {
            docLabels.append(label);
        }
    }
    QString docLine = docLabels.size() == 1
        ? QObject::tr("Document Name: ") + docLabels.front()
        : QObject::tr("Documents: ") + docLabels.join(QStringLiteral(", "));
    int leftMargin = pageLayout.margins().left() * dpmm + 5 * dpmm; //layout margin + 5mm
    int verticalPos = pageLayout.margins().top() * dpmm + 20 * dpmm;//layout margin + 20mm
    int verticalSpacing = 2;                                        //double space
    painter.drawText(leftMargin, verticalPos, docLine);

    //leave some blank space between document name and page entries
    verticalPos += 2 * verticalSpacing * fontSizePx;
    for (auto& obj : docObjs) {
        //print a line for each page: its document, its label, its name
        QString pageLine = QString::fromUtf8(obj->getDocument()->Label.getValue())
            + QStringLiteral(": ") + QString::fromUtf8(obj->Label.getValue())
            + QStringLiteral(" (") + QString::fromUtf8(obj->getNameInDocument())
            + QStringLiteral(")");
        painter.drawText(leftMargin, verticalPos, pageLine);
        verticalPos += verticalSpacing * fontSizePx;
    }
    painter.setFont(savePainterFont);//restore the original font
}

//static
void PagePrinter::renderPage(ViewProviderPage* vpp, QPainter& painter, QRectF& sourceRect,
                             QRect& targetRect)
{
//    Base::Console().Message("PP::renderPage()\n");
    // a page nothing has shown yet has no items to print (QGSPage::populate)
    vpp->getQGSPage()->populate();

    {
        // frames and the template's text marks off for the render, the
        // document untouched, everything back however it ends (496)
        ViewProviderPage::RenderWithoutFrames withoutFrames(vpp);

        //scene might be drawn in light text.  we need to redraw in normal text.
        struct LightOnDark
        {
            bool was = Preferences::lightOnDark();
            ~LightOnDark() { Preferences::lightOnDark(was); }
        } lightOnDark;
        if (lightOnDark.was) {
            Preferences::lightOnDark(false);
            vpp->getQGSPage()->redrawAllViews();
        }

        vpp->getQGSPage()->refreshViews();
        if (onNativePrinter(painter)) {
            // through PrintSafeEngine, which leaves out the pens and brushes
            // that draw nothing and would make the printer rasterize the page
            painter.save();
            {
                PrintSafeDevice safe(&painter);
                QPainter through(&safe);
                through.setRenderHints(painter.renderHints());
                vpp->getQGSPage()->render(&through, targetRect, sourceRect);
                through.end();
            }
            painter.restore();
        }
        else {
            vpp->getQGSPage()->render(&painter, targetRect, sourceRect);
        }
    }

    vpp->getQGSPage()->refreshViews();
}

//static
void PagePrinter::setPageLayout(QPageLayout& pageLayout, TechDraw::DrawPage* dPage, double& width,
                                double& height)
{
    auto pageTemplate(dynamic_cast<TechDraw::DrawTemplate*>(dPage->Template.getValue()));
    if (pageTemplate) {
        width = pageTemplate->Width.getValue();
        height = pageTemplate->Height.getValue();
    }
    //Qt's page size determination assumes Portrait orientation. To get the right paper size
    //we need to ask in the proper form.
    QPageSize::PageSizeId paperSizeID =
        QPageSize::id(QSizeF(std::min(width, height), std::max(width, height)),
                      QPageSize::Millimeter, QPageSize::FuzzyOrientationMatch);
    if (paperSizeID == QPageSize::Custom) {
        pageLayout.setPageSize(QPageSize(QSizeF(std::min(width, height), std::max(width, height)),
                                         QPageSize::Millimeter));
    }
    else {
        pageLayout.setPageSize(QPageSize(paperSizeID));
    }
    pageLayout.setOrientation((QPageLayout::Orientation)dPage->getOrientation());
}

void PagePrinter::saveSVG(std::string file)
{
    if (file.empty()) {
        Base::Console().Warning("PagePrinter - no file specified\n");
        return;
    }
    QString filename = QString::fromUtf8(file.data(), file.size());
    if (m_scene) {
        m_scene->saveSvg(filename);
    }
}

void PagePrinter::saveDXF(std::string fileName)
{
    TechDraw::DrawPage* page = m_vpPage->getDrawPage();
    std::string PageName = page->getNameInDocument();
    Gui::Command::openCommand(QT_TRANSLATE_NOOP("Command", "Save page to dxf"));
    try {
        Gui::Command::doCommand(Gui::Command::Doc, "import TechDraw");
        Gui::Command::doCommand(Gui::Command::Doc,
                                "TechDraw.writeDXFPage(App.activeDocument().%s, %s)",
                                PageName.c_str(), Base::Tools::pythonLiteral(fileName).c_str());
    }
    catch (...) {
        Gui::Command::abortCommand();
        throw;
    }
    Gui::Command::commitCommand();
}

void PagePrinter::savePDF(std::string file)
{
//    Base::Console().Message("PP::savePDF(%s)\n", file.c_str());
    printPdf(file);
}

PaperAttributes::PaperAttributes()
{
    // set default values to A4 Landscape
    orientation = QPageLayout::Orientation::Landscape;
    paperSize = QPageSize::A4;
    pagewidth = 297.0;
    pageheight = 210.0;
}
