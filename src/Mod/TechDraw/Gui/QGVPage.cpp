/***************************************************************************
 *   Copyright (c) 2013 Luke Parry <l.parry@warwick.ac.uk>                 *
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

#include <Mod/TechDraw/App/TechDrawParams.h>

#include <Gui/ViewParams.h>
#ifndef _PreComp_
#include <cmath>

#include <QApplication>
#include <QBitmap>
#include <QContextMenuEvent>
#include <QLabel>
#include <QPointer>
#include <QHideEvent>
#include <QMouseEvent>
#include <QPaintEvent>
#include <QPainter>
#include <QScrollBar>
#include <QStyleHints>
#include <QTimer>
#include <QWheelEvent>
#endif

#include <App/Application.h>
#include <App/AutoTransaction.h>
#include <App/Document.h>
#include <Base/Parameter.h>
#include <Gui/Application.h>
#include <Gui/BitmapFactory.h>
#include <Gui/Command.h>
#include <Gui/Control.h>
#include <Gui/EscapeEndsEditNotice.h>
#include <Gui/WidgetBlinker.h>
#include <Gui/InputHint.h>
#include <Gui/Document.h>
#include <Gui/MainWindow.h>
#include <Gui/ViewProviderDocumentObject.h>
#include <Gui/NavigationStyle.h>
#include <Gui/OverlayScrollBars.h>
#include <Gui/Selection.h>
#include <Gui/View3DInventor.h>
#include <Gui/View3DInventorViewer.h>

#include <Mod/TechDraw/App/DrawPage.h>
#include <Mod/TechDraw/App/DrawViewClip.h>
#include <Mod/TechDraw/App/DrawViewPart.h>
#include <Mod/TechDraw/App/DrawSVGTemplate.h>

#include <algorithm>
#include <climits>
#include <map>
#include <unordered_map>
#include <vector>

#include <QGraphicsEffect>
#include <QGraphicsSceneHoverEvent>
#include <QGraphicsSvgItem>
#include <QImage>
#include <QOpenGLContext>
#include <QOpenGLFunctions>
#include <QOpenGLTextureBlitter>
#include <QOpenGLWidget>
#include <QSurfaceFormat>
#include <QPaintEngine>
#include <QStyle>
#include <QStyleOptionGraphicsItem>

#include <Gui/Renderer/Page2D.h>
#include <Gui/Renderer/Renderer.h>
#include <Mod/TechDraw/App/Preferences.h>

#include "MDIViewPage.h"
#include "PageFeed.h"
#include "HoverHolder.h"
#include "PageItemMenu.h"
#include "PagePick.h"
#include "PageSnap.h"
#include "PreferencesGui.h"
#include "QGISVGTemplate.h"
#include "QGIView.h"
#include "QGIViewClip.h"
#include "QGIViewDimension.h"
#include "QGIViewPart.h"
#include "ViewProviderDrawingView.h"
#include "QGSPage.h"
#include "QGVNavStyleBlender.h"
#include "QGVNavStyleCAD.h"
#include "QGVNavStyleGesture.h"
#include "QGVNavStyleInventor.h"
#include "QGVNavStyleMaya.h"
#include "QGVNavStyleOCC.h"
#include "QGVNavStyleOpenSCAD.h"
#include "QGVNavStyleRevit.h"
#include "QGVNavStyleSolidWorks.h"
#include "QGVNavStyleTinkerCAD.h"
#include "QGVNavStyleTouchpad.h"
#include "QGVPage.h"
#include "Rez.h"
#include "TechDrawHandler.h"
#include "ViewProviderPage.h"


// used SVG namespaces
#define CC_NS_URI "http://creativecommons.org/ns#"
#define DC_NS_URI "http://purl.org/dc/elements/1.1/"
#define RDF_NS_URI "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
#define INKSCAPE_NS_URI "http://www.inkscape.org/namespaces/inkscape"
#define SODIPODI_NS_URI "http://sodipodi.sourceforge.net/DTD/sodipodi-0.dtd"

/*** pan-style cursor *******/

#define PAN_WIDTH 16
#define PAN_HEIGHT 16
#define PAN_BYTES ((PAN_WIDTH + 7) / 8) * PAN_HEIGHT
#define PAN_HOT_X 7
#define PAN_HOT_Y 7

static unsigned char pan_bitmap[PAN_BYTES] = {
    0xc0, 0x03, 0x60, 0x02, 0x20, 0x04, 0x10, 0x08, 0x68, 0x16, 0x54, 0x2a, 0x73, 0xce, 0x01, 0x80,
    0x01, 0x80, 0x73, 0xce, 0x54, 0x2a, 0x68, 0x16, 0x10, 0x08, 0x20, 0x04, 0x40, 0x02, 0xc0, 0x03};

static unsigned char pan_mask_bitmap[PAN_BYTES] = {
    0xc0, 0x03, 0xe0, 0x03, 0xe0, 0x07, 0xf0, 0x0f, 0xe8, 0x17, 0xdc, 0x3b, 0xff, 0xff, 0xff, 0xff,
    0xff, 0xff, 0xff, 0xff, 0xdc, 0x3b, 0xe8, 0x17, 0xf0, 0x0f, 0xe0, 0x07, 0xc0, 0x03, 0xc0, 0x03};
/*** zoom-style cursor ******/

#define ZOOM_WIDTH 16
#define ZOOM_HEIGHT 16
#define ZOOM_BYTES ((ZOOM_WIDTH + 7) / 8) * ZOOM_HEIGHT
#define ZOOM_HOT_X 5
#define ZOOM_HOT_Y 7

static unsigned char zoom_bitmap[ZOOM_BYTES] = {
    0x00, 0x0f, 0x80, 0x1c, 0x40, 0x38, 0x20, 0x70, 0x90, 0xe4, 0xc0, 0xcc, 0xf0, 0xfc, 0x00, 0x0c,
    0x00, 0x0c, 0xf0, 0xfc, 0xc0, 0xcc, 0x90, 0xe4, 0x20, 0x70, 0x40, 0x38, 0x80, 0x1c, 0x00, 0x0f};

static unsigned char zoom_mask_bitmap[ZOOM_BYTES] = {
    0x00, 0x0f, 0x80, 0x1f, 0xc0, 0x3f, 0xe0, 0x7f, 0xf0, 0xff, 0xf0, 0xff, 0xf0, 0xff, 0x00, 0x0f,
    0x00, 0x0f, 0xf0, 0xff, 0xf0, 0xff, 0xf0, 0xff, 0xe0, 0x7f, 0xc0, 0x3f, 0x80, 0x1f, 0x00, 0x0f};
using namespace Gui;
using namespace TechDraw;
using namespace TechDrawGui;

class QGVPage::Private: public ParameterGrp::ObserverType
{
public:
    /// handle to the viewer parameter group
    ParameterGrp::handle hGrp;
    /// TechDraw's own General group, for the page renderer switch
    ParameterGrp::handle hGrpGeneral;
    /// TechDraw's Colors group, for the page view's ground
    ParameterGrp::handle hGrpColors;
    QGVPage* page;
    explicit Private(QGVPage* page) : page(page)
    {
        // attach parameter Observer
        hGrp = App::GetApplication().GetParameterGroupByPath(
            "User parameter:BaseApp/Preferences/View");
        hGrp->Attach(this);
        hGrpGeneral = Preferences::getPreferenceGroup("General");
        hGrpGeneral->Attach(this);
        hGrpColors = Preferences::getPreferenceGroup("Colors");
        hGrpColors->Attach(this);
    }
    void init()
    {
        page->m_atCursor = hGrp->GetBool("ZoomAtCursor", Gui::ViewParams::defaultZoomAtCursor());

        page->m_reversePan = Preferences::getPreferenceGroup("General")->GetInt("KbPan", TechDraw::TechDrawParams::defaultKbPan());
        page->m_reverseScroll = Preferences::getPreferenceGroup("General")->GetInt("KbScroll", TechDraw::TechDrawParams::defaultKbScroll());
    }
    /// Observer message from the ParameterGrp
    void OnChange(ParameterGrp::SubjectType& rCaller, ParameterGrp::MessageType Reason) override
    {
        const ParameterGrp& rGrp = static_cast<ParameterGrp&>(rCaller);
        if (strcmp(Reason, "PageRendererVg") == 0
            || strcmp(Reason, "PageRendererVgComposite") == 0
            || strcmp(Reason, "PageRendererVgVerify") == 0) {
            // Which renderer draws the page is decided in the
            // background's paint, and the background is cached: without
            // this the switch waits for whatever next invalidates it.
            page->m_vgWarmupTried = false;
            page->resetCachedContent();
            page->viewport()->update();
        }
        else if (strcmp(Reason, "PageRendererVgRoundLineWidth") == 0) {
            // every line of every view is another width now: all of them
            // are fed again at the next paint
            for (const auto& v : page->m_vgViews)
                page->m_vgDirty.insert(v.first);
            page->resetCachedContent();
            page->viewport()->update();
        }
        else if (strcmp(Reason, "Background") == 0
                 || strcmp(Reason, "BackgroundAs3DView") == 0
                 || strcmp(Reason, "Gradient") == 0
                 || strcmp(Reason, "RadialGradient") == 0
                 || strcmp(Reason, "BackgroundColor") == 0
                 || strcmp(Reason, "BackgroundColor2") == 0
                 || strcmp(Reason, "BackgroundColor3") == 0
                 || strcmp(Reason, "BackgroundColor4") == 0
                 || strcmp(Reason, "UseBackgroundColorMid") == 0) {
            // The view's ground, its own or the 3D view's
            // (QGVPage::drawBackground): painted into the cached background
            *page->bkgBrush = QBrush(page->getBackgroundColor());
            page->resetCachedContent();
            page->viewport()->update();
        }
        else if (strcmp(Reason, "HidePageScrollBars") == 0) {
            page->updateScrollBars();
        }
        else if (strcmp(Reason, "NavigationStyle") == 0) {
            std::string model =
                rGrp.GetASCII("NavigationStyle", Gui::ViewParams::defaultNavigationStyle().c_str());
            page->setNavigationStyle(model);
        }
        else if (strcmp(Reason, "ZoomAtCursor") == 0) {
            page->m_atCursor = rGrp.GetBool("ZoomAtCursor", Gui::ViewParams::defaultZoomAtCursor());
            if (page->m_atCursor) {
                page->setResizeAnchor(QGVPage::AnchorUnderMouse);
                page->setTransformationAnchor(QGVPage::AnchorUnderMouse);
            }
            else {
                page->setResizeAnchor(QGVPage::AnchorViewCenter);
                page->setTransformationAnchor(QGVPage::AnchorViewCenter);
            }
        }
    }
    void detach()
    {
        hGrp = App::GetApplication().GetParameterGroupByPath(
            "User parameter:BaseApp/Preferences/View");
        hGrp->Detach(this);
        hGrpGeneral->Detach(this);
        // ... and the third it was attached to. Left attached, the group
        // called an observer that was gone at the next write of a TechDraw
        // colour after a page view had been closed -- a theme writes them:
        // an access violation in Subject::Notify
        // (docs/HandsOnQueue.md entry 114).
        hGrpColors->Detach(this);
    }
};

QGVPage::QGVPage(ViewProviderPage* vpPage, QGSPage* scenePage, QWidget* parent)
    : QGraphicsView(parent), m_renderer(Native), drawBkg(true), m_vpPage(nullptr),
      m_scene(scenePage), balloonPlacing(false), m_showGrid(false),
      m_navStyle(nullptr), d(new Private(this))
{
    assert(vpPage);
    m_vpPage = vpPage;
    const char* name = vpPage->getDrawPage()->getNameInDocument();
    setObjectName(QString::fromLocal8Bit(name));

    setScene(scenePage);
    setMouseTracking(true);
    viewport()->setMouseTracking(true);

    m_pickTimer = new QTimer(this);
    m_pickTimer->setSingleShot(true);
    m_pickTimer->setInterval(150);
    connect(m_pickTimer, &QTimer::timeout, this, &QGVPage::syncPickScale);

    m_parentMDI = static_cast<MDIViewPage*>(parent);
    m_saveContextEvent = nullptr;

    setCacheMode(QGraphicsView::CacheBackground);
    setRenderer(Native);
    //    setRenderer(OpenGL);  //gives rotten quality, don't use this
    setRenderHints(QPainter::Antialiasing | QPainter::SmoothPixmapTransform);

    d->init();
    if (m_atCursor) {
        setResizeAnchor(AnchorUnderMouse);
        setTransformationAnchor(AnchorUnderMouse);
    }
    else {
        setResizeAnchor(AnchorViewCenter);
        setTransformationAnchor(AnchorViewCenter);
    }
    setAlignment(Qt::AlignCenter);

    //    setDragMode(ScrollHandDrag);
    setDragMode(QGraphicsView::NoDrag);
    resetCursor();
    updateScrollBars();

    bkgBrush = new QBrush(getBackgroundColor());

    balloonCursor = new QLabel(this);
    balloonCursor->setPixmap(
        prepareCursorPixmap("TechDraw_Balloon.svg", balloonHotspot = QPoint(8, 59)));
    balloonCursor->hide();

    initNavigationStyle();

    createStandardCursors(devicePixelRatio());
}

QGVPage::~QGVPage()
{
    if (m_toolHandler) {
        m_toolHandler->deactivate();
        m_toolHandler.reset();
    }
    m_retiredHandler.reset();
    if (m_vgBlitter) {
        // The blitter's GL program lives in the viewport's context;
        // destroying it needs that context current or the destructor
        // leaks with a warning.
        if (auto glvp = qobject_cast<QOpenGLWidget*>(viewport()))
            glvp->makeCurrent();
        delete m_vgBlitter;
    }
    if (m_pointModeCallback >= 0) {
        Gui::Application::Instance->commandManager().unregisterCallback(m_pointModeCallback);
    }
    if (m_pointMode) {
        Gui::getMainWindow()->hideHints();
    }
    delete bkgBrush;
    delete m_navStyle;
    d->detach();
}

void QGVPage::centerOnPage(void) { centerOn(m_vpPage->getQGSPage()->getTemplateCenter()); }

void QGVPage::initNavigationStyle()
{
    std::string navParm = getNavStyleParameter();
    setNavigationStyle(navParm);
}

void QGVPage::setNavigationStyle(std::string navParm)
{
    //    Base::Console().Message("QGVP::setNavigationStyle(%s)\n", navParm.c_str());
    if (m_navStyle) {
        delete m_navStyle;
    }

    std::size_t foundBlender = navParm.find("Blender");
    std::size_t foundCAD = navParm.find("Gui::CAD");
    std::size_t foundTouchPad = navParm.find("Touchpad");
    std::size_t foundInventor = navParm.find("Inventor");
    std::size_t foundTinker = navParm.find("TinkerCAD");
    std::size_t foundGesture = navParm.find("Gui::Gesture");
    std::size_t foundMaya = navParm.find("Gui::Maya");
    std::size_t foundOCC = navParm.find("OpenCascade");
    std::size_t foundOpenSCAD = navParm.find("OpenSCAD");
    std::size_t foundRevit = navParm.find("Revit");
    std::size_t foundSolidWorks = navParm.find("SolidWorks");

    if (foundBlender != std::string::npos) {
        m_navStyle = static_cast<QGVNavStyle*>(new QGVNavStyleBlender(this));
    }
    else if (foundCAD != std::string::npos) {
        m_navStyle = static_cast<QGVNavStyle*>(new QGVNavStyleCAD(this));
    }
    else if (foundTouchPad != std::string::npos) {
        m_navStyle = static_cast<QGVNavStyle*>(new QGVNavStyleTouchpad(this));
    }
    else if (foundInventor != std::string::npos) {
        m_navStyle = static_cast<QGVNavStyle*>(new QGVNavStyleInventor(this));
    }
    else if (foundTinker != std::string::npos) {
        m_navStyle = static_cast<QGVNavStyle*>(new QGVNavStyleTinkerCAD(this));
    }
    else if (foundGesture != std::string::npos) {
        m_navStyle = static_cast<QGVNavStyle*>(new QGVNavStyleGesture(this));
    }
    else if (foundMaya != std::string::npos) {
        m_navStyle = static_cast<QGVNavStyle*>(new QGVNavStyleMaya(this));
    }
    else if (foundOCC != std::string::npos) {
        m_navStyle = static_cast<QGVNavStyle*>(new QGVNavStyleOCC(this));
    }
    else if (foundOpenSCAD != std::string::npos) {
        m_navStyle = static_cast<QGVNavStyle*>(new QGVNavStyleOpenSCAD(this));
    }
    else if (foundRevit != std::string::npos) {
        m_navStyle = static_cast<QGVNavStyle*>(new QGVNavStyleRevit(this));
    }
    else if (foundSolidWorks != std::string::npos) {
        m_navStyle = static_cast<QGVNavStyle*>(new QGVNavStyleSolidWorks(this));
    }
    else {
        m_navStyle = new QGVNavStyle(this);
    }
}

void QGVPage::startBalloonPlacing(DrawView* parent)
{
    //    Base::Console().Message("QGVP::startBalloonPlacing(%s)\n", parent->getNameInDocument());
    balloonPlacing = true;
    m_balloonParent = parent;
#if QT_VERSION >= QT_VERSION_CHECK(5, 15, 0)
    activateCursor(
        QCursor(balloonCursor->pixmap(Qt::ReturnByValue), balloonHotspot.x(), balloonHotspot.y()));
#else
    activateCursor(QCursor(*balloonCursor->pixmap(), balloonHotspot.x(), balloonHotspot.y()));
#endif
}

void QGVPage::cancelBalloonPlacing()
{
    balloonPlacing = false;
    m_balloonParent = nullptr;
    balloonCursor->hide();
    resetCursor();
}

namespace {

/** The ground of a page view, around the sheet.
 *
 * As the 3D view's background is -- its one colour, or its gradient from top
 * to bottom or from the middle outwards, as View/Gradient and
 * View/RadialGradient have it and with the colours a theme gives them --
 * unless Colors/BackgroundAs3DView is off; then \a own, the page view's own
 * colour (docs/HandsOnQueue.md entry 112). Painted by Qt whichever way the
 * page itself is drawn: the render engine lays the page over this.
 */
QBrush pageViewGround(const QRect& area, const QBrush& own)
{
    if (!Preferences::getPreferenceGroup("Colors")->GetBool(
            "BackgroundAs3DView", TechDraw::TechDrawParams::defaultBackgroundAs3DView())) {
        return own;
    }
    auto hView = App::GetApplication().GetParameterGroupByPath(
        "User parameter:BaseApp/Preferences/View");
    auto colour = [&hView](const char* name, unsigned long preset) {
        App::Color c;
        c.setPackedValue(static_cast<uint32_t>(hView->GetUnsigned(name, preset)));
        return c.asValue<QColor>();
    };
    const QColor from = colour("BackgroundColor2", Gui::ViewParams::defaultBackgroundColor2());
    const QColor to = colour("BackgroundColor3", Gui::ViewParams::defaultBackgroundColor3());
    const QColor mid = colour("BackgroundColor4", Gui::ViewParams::defaultBackgroundColor4());
    const bool useMid = hView->GetBool("UseBackgroundColorMid",
                                       Gui::ViewParams::defaultUseBackgroundColorMid());
    if (hView->GetBool("Gradient", Gui::ViewParams::defaultGradient())) {
        QLinearGradient gradient(area.topLeft(), area.bottomLeft());
        gradient.setColorAt(0.0, from);
        if (useMid) {
            gradient.setColorAt(0.5, mid);
        }
        gradient.setColorAt(1.0, to);
        return QBrush(gradient);
    }
    if (hView->GetBool("RadialGradient", Gui::ViewParams::defaultRadialGradient())) {
        QRadialGradient gradient(QPointF(area.center()),
                                 std::hypot(area.width(), area.height()) / 2.0);
        gradient.setColorAt(0.0, from);
        if (useMid) {
            gradient.setColorAt(0.5, mid);
        }
        gradient.setColorAt(1.0, to);
        return QBrush(gradient);
    }
    return QBrush(colour("BackgroundColor", Gui::ViewParams::defaultBackgroundColor()));
}

}  // namespace

void QGVPage::drawBackground(QPainter* painter, const QRectF& exposed)
{
    // Settled anew by every paint: whether the backend's layer is the
    // page's picture this time (drawItems asks).
    m_vgDrawn = false;
    m_vgPending = VgPending::None;
    m_vgItemsCovered = 0;
    m_vgItemsPainted = 0;
    m_vgItemsListed = 0;
    m_vgItemsHeldBack = 0;
    m_vgListedByWalk = false;
    // the cover effects draw as the layer wants only in this paint
    m_vgPainter = s_vgPainting == this ? painter : nullptr;
    m_vgViewTransform = painter->worldTransform();

    //Note: Background is not part of scene()
    if (!drawBkg)
        return;

    if (!m_vpPage) {
        return;
    }

    if (!m_vpPage->getDrawPage()) {
        //        Base::Console().Message("QGVP::drawBackground - no Page Feature!\n");
        return;
    }

    painter->save();
    painter->resetTransform();
    // The sheet's outline, said rather than inherited. The cached
    // background is painted into a pixmap, whose painter starts with a
    // black pen and no antialiasing; with the cache off (the backend's
    // page layer needs it off) this is the viewport's painter, whose
    // pen is the palette's text colour and which antialiases -- a dark
    // theme then drew the outline in light grey, a pixel off.
    painter->setRenderHint(QPainter::Antialiasing, false);
    painter->setPen(QPen(Qt::black, 0));

    painter->setBrush(pageViewGround(viewport()->rect(), *bkgBrush));
    painter->drawRect(
        viewport()->rect().adjusted(-2, -2, 2, 2));//just bigger than viewport to prevent artifacts

    // Default to A3 landscape, though this is currently relevant
    // only for opening corrupt docs, etc.
    float pageWidth = 420, pageHeight = 297;

    if (m_vpPage->getDrawPage()->hasValidTemplate()) {
        pageWidth = Rez::guiX(m_vpPage->getDrawPage()->getPageWidth());
        pageHeight = Rez::guiX(m_vpPage->getDrawPage()->getPageHeight());
    }

    // Draw the white page
    QRectF paperRect(0, -pageHeight, pageWidth, pageHeight);
    QPolygon poly = mapFromScene(paperRect);

    QBrush pageBrush(PreferencesGui::pageQColor());
    painter->setBrush(pageBrush);

    painter->drawRect(poly.boundingRect());

    painter->restore();

    // The page drawn by the backend: Render::Page2D draws the views
    // and the template, and the scene items of what it drew are not
    // painted after it (drawItems) -- they stay for the mouse.
    // Runtime-gated.
    if (TechDraw::Preferences::getPreferenceGroup("General")
            ->GetBool("PageRendererVg", TechDraw::TechDrawParams::defaultPageRendererVg())) {
        drawVgPreview(painter);
        // With no IndirectPainting the template's cover effect lays the
        // layer over the template (sec 40). With no template for it to go
        // over this time -- none, hidden, out of this paint -- it goes
        // under every item, here. With IndirectPainting drawItems lays it.
        if (!(optimizationFlags() & QGraphicsView::IndirectPainting)
            && !vgTemplateTakesLayer(exposed))
            compositeVg(painter);
    }
    else if (m_vgPage) {
        // Switched off in a running session: hand the page back to Qt
        // the way the constructor set it up (queued -- this is the
        // viewport's own paint event).
        QMetaObject::invokeMethod(
            this,
            [this]() {
                if (m_vgPage
                    && !TechDraw::Preferences::getPreferenceGroup("General")
                            ->GetBool("PageRendererVg", TechDraw::TechDrawParams::defaultPageRendererVg())) {
                    leaveVgPreview();
                }
            },
            Qt::QueuedConnection);
    }
}

void QGVPage::setVgViewport(bool gl)
{
    auto glvp = qobject_cast<QOpenGLWidget*>(viewport());
    if (gl == (glvp != nullptr))
        return;
    if (glvp && m_vgBlitter) {
        // The blitter's GL program lives in the outgoing viewport's
        // context and goes with it.
        glvp->makeCurrent();
        delete m_vgBlitter;
        m_vgBlitter = nullptr;
        glvp->doneCurrent();
    }
    setRenderer(gl ? OpenGL : Native);
}

void QGVPage::leaveVgPreview()
{
    vgRemoveCoverEffects();
    setVgViewport(false);
    m_vgViews.clear();
    m_vgDirty.clear();
    m_vgState.clear();
    m_vgCovered.clear();
    m_vgInside.clear();
    m_vgSubtreeSizes.clear();
    m_vgSubtreeSizesAt = -1;
    m_vgForeignEffect = false;
    m_vgPending = VgPending::None;
    m_vgDrawn = false;
    QObject::disconnect(m_vgSceneConnection);
    QObject::disconnect(m_vgSelectionConnection);
    m_vgSelected.clear();
    m_vgPageStructure = 0;
    m_vgPage.reset();
    std::vector<uint8_t>().swap(m_vgPixels);
    m_vgWarmupTried = false;
    m_vgCompositeLogged = false;
    // every item is Qt's to paint again, the way Qt does it by itself
    setOptimizationFlag(QGraphicsView::IndirectPainting, false);
    setCacheMode(QGraphicsView::CacheBackground);
    viewport()->update();
}

void QGVPage::vgSceneChanged(const QList<QRectF>& region)
{
    if (!m_vgPage)
        return;
    m_vgResolve = true;
    bool any = false;
    for (auto& v : m_vgViews) {
        if (v.second.fedVisible < 0 || m_vgState.count(v.first))
            continue;
        for (const QRectF& rect : region) {
            // a rectangle with no area is still somewhere: the bounds
            // of a horizontal line
            if (v.second.extent.intersects(rect.adjusted(-1, -1, 1, 1))) {
                m_vgState.insert(v.first);
                any = true;
                break;
            }
        }
    }
    if (any)
        viewport()->update();
}

void QGVPage::vgSelectionChanged()
{
    if (!m_vgPage || !m_scene)
        return;
    // Each selected item under the nearest view it belongs to: an edge
    // under its view part, a dimension's label under the dimension
    std::map<std::string, std::set<const QGraphicsItem*>> now;
    for (QGraphicsItem* item : m_scene->selectedItems()) {
        for (QGraphicsItem* p = item; p; p = p->parentItem()) {
            if (auto qgiv = dynamic_cast<QGIView*>(p)) {
                now[qgiv->getViewNameAsString()].insert(item);
                break;
            }
        }
    }
    // Fed their state again: the views whose selected items differ, and
    // no other. A view deleted since is no longer tracked and is skipped.
    bool any = false;
    auto mark = [this, &any](const std::string& name) {
        if (!m_vgViews.count(name))
            return;
        ++m_vgSelectionMarks;
        if (m_vgState.insert(name).second)
            any = true;
    };
    for (const auto& v : now) {
        auto was = m_vgSelected.find(v.first);
        if (was == m_vgSelected.end() || was->second != v.second)
            mark(v.first);
    }
    for (const auto& v : m_vgSelected) {
        if (!now.count(v.first))
            mark(v.first);
    }
    m_vgSelected.swap(now);
    if (any)
        viewport()->update();
}

void QGVPage::drawItems(QPainter* painter, int numItems, QGraphicsItem* items[],
                        const QStyleOptionGraphicsItem options[])
{
    // Qt listed every one of these for this paint, whatever is done
    // with them below.
    m_vgItemsListed = numItems;
    // The layer did not reach the page this time (no device, a frame
    // that failed, the first paint after the switch): the Qt items are
    // the page then, all of them.
    //
    // PageRendererVgVerify paints them all over the layer as well, which
    // is how the layer was first looked at: where the two pictures
    // differ, the page shows both.
    if (!m_vgDrawn) {
        m_vgItemsPainted = numItems;
        QGraphicsView::drawItems(painter, numItems, items, options);
        return;
    }
    const QTransform viewTransform = painter->worldTransform();

    // The template first, whole, by Qt -- its picture through the item's
    // own cache and effects (light on dark) and its fields -- and the
    // layer laid over it: what is under the template (the sheet, the
    // backdrop) stays under it, and every view the layer draws is over
    // it, as in Qt's own stacking (sec 39).
    //
    // The template is told by its item, the scene's one QGITemplate, a
    // top-level item: a pointer compared, not a dynamic_cast of every item's
    // top-level item -- at a page's fit that was about a quarter of a frame
    // (two casts an item, tens of thousands of items). Each item's top-level
    // item is found once, here, for every pass below: finding it climbs the
    // item's parents.
    const QGraphicsItem* const templateItem = m_scene ? m_scene->getTemplate() : nullptr;
    std::vector<const QGraphicsItem*> tops((size_t)numItems);
    std::vector<QGraphicsItem*> templ;
    std::vector<QStyleOptionGraphicsItem> templOptions;
    for (int i = 0; i < numItems; ++i) {
        tops[i] = items[i]->topLevelItem();
        if (templateItem && tops[i] == templateItem) {
            templ.push_back(items[i]);
            templOptions.push_back(options[i]);
        }
    }
    if (!templ.empty()) {
        QGraphicsView::drawItems(painter, (int)templ.size(), templ.data(),
                                 templOptions.data());
        painter->setWorldTransform(viewTransform);
    }
    m_vgItemsPainted = (int)templ.size();
    compositeVg(painter);
    painter->setWorldTransform(viewTransform);

    if (TechDraw::Preferences::getPreferenceGroup("General")
            ->GetBool("PageRendererVgVerify", TechDraw::TechDrawParams::defaultPageRendererVgVerify())) {
        std::vector<QGraphicsItem*> rest;
        std::vector<QStyleOptionGraphicsItem> restOptions;
        for (int i = 0; i < numItems; ++i) {
            if (!templateItem || tops[i] != templateItem) {
                rest.push_back(items[i]);
                restOptions.push_back(options[i]);
            }
        }
        m_vgItemsPainted += (int)rest.size();
        if (!rest.empty())
            QGraphicsView::drawItems(painter, (int)rest.size(), rest.data(),
                                     restOptions.data());
        return;
    }

    // What the layer holds is not painted a second time: the items of
    // a view it was fed, and the template's picture. The rest is Qt's
    // as before -- a clip group and what is in it, a tracker, a view
    // the layer has not been fed yet.
    //
    // A top-level item with nothing of the layer's under it goes to
    // Qt whole, children, clipping and all. Under one that is the
    // layer's, an item that is not is painted by itself.
    std::unordered_map<const QGraphicsItem*, bool> mixedTop;
    std::unordered_map<const QGraphicsItem*, bool> coveredUnder;
    std::vector<QGraphicsItem*> whole;
    std::vector<QStyleOptionGraphicsItem> wholeOptions;

    auto underCoveredView = [this, &coveredUnder](const QGraphicsItem* parent) {
        auto memo = coveredUnder.find(parent);
        if (memo != coveredUnder.end())
            return memo->second;
        bool covered = false;
        for (const QGraphicsItem* p = parent; p; p = p->parentItem()) {
            if (dynamic_cast<const QGIView*>(p)) {
                covered = m_vgCovered.count(p) > 0;
                break;
            }
        }
        coveredUnder.emplace(parent, covered);
        return covered;
    };

    for (int i = 0; i < numItems; ++i) {
        QGraphicsItem* item = items[i];
        const QGraphicsItem* top = tops[i];
        if (templateItem && top == templateItem)
            continue;  // painted above, under the layer
        auto memo = mixedTop.find(top);
        if (memo == mixedTop.end()) {
            const bool mixed = m_vgCovered.count(top) > 0;
            memo = mixedTop.emplace(top, mixed).first;
        }
        if (!memo->second) {
            whole.push_back(item);
            wholeOptions.push_back(options[i]);
            ++m_vgItemsPainted;
            continue;
        }
        // under a view the layer holds
        const bool covered = m_vgCovered.count(item) > 0
            || underCoveredView(item->parentItem());
        if (covered) {
            ++m_vgItemsCovered;
            continue;
        }
        ++m_vgItemsPainted;
        painter->save();
        painter->setWorldTransform(item->deviceTransform(viewTransform));
        painter->setOpacity(item->effectiveOpacity());
        item->paint(painter, &options[i], viewport());
        painter->restore();
    }
    if (!whole.empty()) {
        painter->setWorldTransform(viewTransform);
        QGraphicsView::drawItems(painter, (int)whole.size(), whole.data(),
                                 wholeOptions.data());
    }
}

void QGVPage::compositeVg(QPainter* painter)
{
    const VgPending pending = m_vgPending;
    m_vgPending = VgPending::None;
    if (pending == VgPending::Pixels) {
        if (m_vgPixels.size() < (size_t)m_vgPendingW * m_vgPendingH * 4)
            return;
        QImage image(m_vgPixels.data(), m_vgPendingW, m_vgPendingH,
                     m_vgPendingW * 4, QImage::Format_RGBA8888_Premultiplied);
        image.setDevicePixelRatio(m_vgPendingDpr);
        painter->save();
        painter->resetTransform();
        painter->drawImage(0, 0, image);
        painter->restore();
        return;
    }
    if (pending != VgPending::Texture || !m_vgTexture)
        return;
    auto glvp = qobject_cast<QOpenGLWidget*>(viewport());
    if (!glvp || painter->paintEngine()->type() != QPaintEngine::OpenGL2)
        return;
    painter->beginNativePainting();
    auto* f = QOpenGLContext::currentContext()->functions();
    const int pw = m_vgPendingW, ph = m_vgPendingH;
    // The QPainter GL engine leaves its clip machinery on; this quad is
    // the whole viewport.
    f->glDisable(GL_SCISSOR_TEST);
    f->glDisable(GL_STENCIL_TEST);
    f->glDisable(GL_DEPTH_TEST);
    f->glViewport(0, 0, pw, ph);
    // vg blended onto a transparent clear = premultiplied.
    f->glEnable(GL_BLEND);
    f->glBlendFuncSeparate(GL_ONE, GL_ONE_MINUS_SRC_ALPHA, GL_ONE,
                           GL_ONE_MINUS_SRC_ALPHA);
    if (!m_vgBlitter)
        m_vgBlitter = new QOpenGLTextureBlitter;
    if (!m_vgBlitter->isCreated())
        m_vgBlitter->create();
    const QRect all(0, 0, pw, ph);
    m_vgBlitter->bind();
    m_vgBlitter->blit((GLuint)m_vgTexture,
                      QOpenGLTextureBlitter::targetTransform(all, all),
                      QOpenGLTextureBlitter::OriginBottomLeft);
    m_vgBlitter->release();
    f->glDisable(GL_BLEND);
    painter->endNativePainting();
}

QGVPage* QGVPage::s_vgPainting = nullptr;

int QGVPage::vgItemsListed() const
{
    if (!m_vgListedByWalk || !m_scene)
        return m_vgItemsListed;
    // Qt's walk reached every item but the ones the cover effects held
    // back. Counted when asked, not in each paint: the scene lists its
    // items sorted.
    return int(m_scene->items().size()) - m_vgItemsHeldBack;
}

// What a view the layer holds, and the template, draw in the page's own
// paint with no IndirectPainting (sec 40): Qt hands an item that has a
// graphics effect, and everything under it, to the effect.
class QGVPage::VgCoverEffect: public QGraphicsEffect
{
public:
    VgCoverEffect(QGraphicsItem* item, bool isTemplate)
        : m_item(item)
        , m_template(isTemplate)
    {}

protected:
    void draw(QPainter* painter) override
    {
        QGVPage* page = QGVPage::s_vgPainting;
        if (!page || painter != page->m_vgPainter || !page->m_vgDrawn
            || (page->optimizationFlags() & QGraphicsView::IndirectPainting)
            || page->scene() != m_item->scene()) {
            drawSource(painter);
            return;
        }
        if (m_template) {
            // the template, by Qt, and the layer over it (sec 39)
            drawSource(painter);
            page->compositeVg(painter);
            return;
        }
        if (!page->m_vgCovered.count(m_item)) {
            drawSource(painter);
            return;
        }
        const int size = page->vgSubtreeSize(m_item);
        page->m_vgItemsCovered += size;
        page->m_vgItemsHeldBack += size - 1;
        auto inside = page->m_vgInside.find(m_item);
        if (inside != page->m_vgInside.end()) {
            for (QGraphicsItem* item : inside->second)
                page->vgPaintSubtree(item, painter);
        }
    }

private:
    QGraphicsItem* m_item;
    bool m_template;
};

bool QGVPage::vgPaintsIndirect() const
{
    return m_vgForeignEffect
        || TechDraw::Preferences::getPreferenceGroup("General")
               ->GetBool("PageRendererVgVerify", TechDraw::TechDrawParams::defaultPageRendererVgVerify());
}

bool QGVPage::vgEnsureCoverEffect(QGraphicsItem* item, bool isTemplate)
{
    QGraphicsEffect* effect = item->graphicsEffect();
    if (!effect) {
        // Set inside the paint: the item is marked for one more, which
        // draws what this one does.
        item->setGraphicsEffect(new VgCoverEffect(item, isTemplate));
        return true;
    }
    if (dynamic_cast<VgCoverEffect*>(effect))
        return true;
    // Qt allows one effect an item: the page goes back to IndirectPainting
    // (drawVgPreview switches it, queued).
    if (!m_vgForeignEffect) {
        m_vgForeignEffect = true;
        viewport()->update();
    }
    return false;
}

void QGVPage::vgRemoveCoverEffects()
{
    auto remove = [](QGraphicsItem* item) {
        if (item && dynamic_cast<VgCoverEffect*>(item->graphicsEffect()))
            item->setGraphicsEffect(nullptr);
    };
    for (auto& v : m_vgViews)
        remove(v.second.qgiv.data());
    if (m_scene)
        remove(m_scene->getTemplate());
}

bool QGVPage::vgTemplateTakesLayer(const QRectF& exposed)
{
    if (!m_vgDrawn || !m_scene)
        return false;
    QGraphicsItem* templ = m_scene->getTemplate();
    if (!templ || !templ->isVisible() || templ->effectiveOpacity() <= 0.0)
        return false;
    if (!vgEnsureCoverEffect(templ, true))
        return false;
    // Qt asks the effect of an item that has children, or that is in the
    // paint; one with neither is passed over.
    return !templ->childItems().isEmpty() || templ->sceneBoundingRect().intersects(exposed);
}

int QGVPage::vgSubtreeSize(const QGraphicsItem* item)
{
    const int feeds = m_vgViewFeeds + m_vgGeometryFeeds;
    if (m_vgSubtreeSizesAt != feeds) {
        m_vgSubtreeSizes.clear();
        m_vgSubtreeSizesAt = feeds;
    }
    auto known = m_vgSubtreeSizes.find(item);
    if (known != m_vgSubtreeSizes.end())
        return known->second;
    int n = 1;
    std::vector<const QGraphicsItem*> open {item};
    while (!open.empty()) {
        const QGraphicsItem* at = open.back();
        open.pop_back();
        for (const QGraphicsItem* child : at->childItems()) {
            ++n;
            open.push_back(child);
        }
    }
    m_vgSubtreeSizes.emplace(item, n);
    return n;
}

void QGVPage::vgPaintSubtree(QGraphicsItem* item, QPainter* painter)
{
    // As drawItems painted an item under a covered view that is not the
    // layer's: by itself, in its place, with no clipping of its parent's.
    // Its children in Qt's order -- the ones that stack behind it first.
    if (!item->isVisible() || m_vgCovered.count(item))
        return;
    const QList<QGraphicsItem*> children = item->childItems();
    qsizetype i = 0;
    for (; i < children.size() && (children[i]->flags() & QGraphicsItem::ItemStacksBehindParent); ++i)
        vgPaintSubtree(children[i], painter);
    if (!(item->flags() & QGraphicsItem::ItemHasNoContents)) {
        QStyleOptionGraphicsItem option;
        option.state = QStyle::State_None;
        option.exposedRect = item->boundingRect();
        option.rect = option.exposedRect.toAlignedRect();
        if (item->isEnabled())
            option.state |= QStyle::State_Enabled;
        if (item->isSelected())
            option.state |= QStyle::State_Selected;
        if (item->hasFocus())
            option.state |= QStyle::State_HasFocus;
        if (item->isUnderMouse())
            option.state |= QStyle::State_MouseOver;
        painter->save();
        painter->setWorldTransform(item->deviceTransform(m_vgViewTransform));
        painter->setOpacity(item->effectiveOpacity());
        item->paint(painter, &option, viewport());
        painter->restore();
        ++m_vgItemsPainted;
    }
    for (; i < children.size(); ++i)
        vgPaintSubtree(children[i], painter);
}

void QGVPage::drawVgPreview(QPainter* painter)
{
    TechDraw::DrawPage* page = getDrawPage();
    if (!page)
        return;

    // The view runs with CacheBackground, which would freeze this
    // layer at its first paint; drop the cache while the preview is
    // active (queued -- this runs inside a paint event). With it, the
    // view takes the painting of the items into its own hands
    // (drawItems is only asked with IndirectPainting), and listens to
    // the scene for what changes in it.
    const bool indirect = vgPaintsIndirect();
    if (cacheMode() != QGraphicsView::CacheNone
        || bool(optimizationFlags() & QGraphicsView::IndirectPainting) != indirect
        || (!indirect && viewportUpdateMode() != QGraphicsView::FullViewportUpdate)
        || !m_vgSceneConnection) {
        // the scene is the page's view provider's, deleted with it (493):
        // held for the next turn by a guarded pointer
        QPointer<QGSPage> scene(m_scene);
        QMetaObject::invokeMethod(
            this,
            [this, scene]() {
                if (!m_vgPage)
                    return;
                setCacheMode(QGraphicsView::CacheNone);
                resetCachedContent();
                // Without IndirectPainting the items Qt skips record no
                // painted area of their own: a whole viewport is repainted
                // each time, never just what Qt last saw of an item.
                const bool indirect = vgPaintsIndirect();
                setOptimizationFlag(QGraphicsView::IndirectPainting, indirect);
                if (!indirect)
                    setViewportUpdateMode(QGraphicsView::FullViewportUpdate);
                if (!m_vgSceneConnection && scene)
                    m_vgSceneConnection =
                        connect(scene, &QGraphicsScene::changed, this,
                                &QGVPage::vgSceneChanged);
                if (!m_vgSelectionConnection && scene)
                    m_vgSelectionConnection =
                        connect(scene, &QGraphicsScene::selectionChanged, this,
                                &QGVPage::vgSelectionChanged);
                viewport()->update();
            },
            Qt::QueuedConnection);
    }

    if (!m_vgPage)
        m_vgPage = std::make_unique<Render::Page2D>();

    // Structure pass: a cheap ordered hash of the view names. On a
    // change (view added, removed or reordered -- a deleted view's
    // items would survive any re-feed) the tracked set rebuilds and
    // the retained page resets wholesale; that is the rare case. The
    // common case, an edited view, arrives through signalGuiPaint --
    // fired on the GUI thread when HLR lands, when faces land and on
    // repaint-worthy property changes -- and damages only that view.
    // A clip group and the views in it are not the layer's: their X/Y
    // are relative to the group and the layer does not clip. They are
    // left to Qt whole, so being put into a group or taken out of one
    // is a change of structure too.
    auto clipped = [](App::DocumentObject* obj) {
        if (obj->isDerivedFrom<TechDraw::DrawViewClip>())
            return true;
        auto dv = dynamic_cast<TechDraw::DrawView*>(obj);
        return dv && dv->isInClip();
    };
    size_t structure = 0;
    for (App::DocumentObject* obj : page->getAllViews()) {
        if (const char* name = obj->getNameInDocument())
            structure = (structure * 31 + std::hash<std::string> {}(name)) * 2
                + (clipped(obj) ? 1 : 0);
    }
    if (structure != m_vgPageStructure) {
        m_vgPageStructure = structure;
        m_vgPage->clear(); // drops the image registry too
        m_vgViews.clear();
        m_vgDirty.clear();
        m_vgState.clear();
        uint32_t layer = 1; // layer 0 was the template's
        for (App::DocumentObject* obj : page->getAllViews()) {
            auto dv = dynamic_cast<TechDraw::DrawView*>(obj);
            if (dv && dv->getNameInDocument() && !clipped(obj)) {
                std::string name = dv->getNameInDocument();
                VgViewTrack& track = m_vgViews[name];
                track.layer = layer;
                track.repaint = dv->signalGuiPaint.connect(
                    [this, name](const TechDraw::DrawView*) {
                        m_vgDirty.insert(name);
                        viewport()->update();
                    });
                m_vgDirty.insert(name);
            }
            ++layer;
        }
        m_vgResolve = true;
    }
    else {
        // X/Y moves purge their touch on the App side and signal
        // nothing -- and a Visibility toggle signals nothing either;
        // catch both by comparing against what was last fed.
        for (auto& v : m_vgViews) {
            if (m_vgDirty.count(v.first) || v.second.clipped)
                continue;
            auto dv = dynamic_cast<TechDraw::DrawView*>(
                page->getDocument()->getObject(v.first.c_str()));
            if (!dv)
                continue;
            auto vpd = dynamic_cast<Gui::ViewProviderDocumentObject*>(
                Gui::Application::Instance->getViewProvider(dv));
            const int8_t visNow = !vpd || vpd->isShow() ? 1 : 0;
            double pageX = 0.0, pageY = 0.0;
            PageFeed::pagePosition(dv, pageX, pageY);
            const bool framesNow =
                m_vgFramesChanged && dynamic_cast<TechDraw::DrawViewPart*>(dv)
                && (QGIView::dotsShownOf(dv) ? 1 : 0) != v.second.fedFrames;
            if ((float)pageX != v.second.fedX
                || (float)pageY != v.second.fedY
                || visNow != v.second.fedVisible
                || framesNow)
                m_vgDirty.insert(v.first);
            else if (v.second.qgiv
                     && v.second.qgiv->scenePos() != v.second.fedScenePos)
                // carried along by the view it sits on: what was read
                // off its Qt items is where they were
                m_vgState.insert(v.first);
        }
    }
    m_vgFramesChanged = false;
    // The Qt item of each view, looked for when the scene may have a
    // new one: after a change of structure, and after any change of
    // the scene while one is missing (not made yet, or gone -- a page
    // redrawn makes new ones; some views never have one). One pass
    // over the scene for all of them. A view whose item turns up is
    // read again: nothing of it was, or what was came from an item
    // that is gone.
    if (m_vgResolve && m_scene) {
        m_vgResolve = false;
        bool missing = false;
        for (auto& v : m_vgViews)
            missing = missing || !v.second.qgiv;
        if (missing) {
            std::map<std::string, QGIView*> found;
            for (QGIView* qv : m_scene->getViews())
                found.emplace(qv->getViewNameAsString(), qv);
            for (auto& v : m_vgViews) {
                if (v.second.qgiv)
                    continue;
                auto it = found.find(v.first);
                if (it == found.end())
                    continue;
                v.second.qgiv = it->second;
                v.second.clipped = false;
                for (QGraphicsItem* p = it->second->parentItem(); p;
                     p = p->parentItem()) {
                    if (dynamic_cast<QGIViewClip*>(p)) {
                        v.second.clipped = true;
                        break;
                    }
                }
                if (v.second.fedVisible >= 0)
                    m_vgState.insert(v.first);
            }
        }
    }

    // The layers in the order Qt paints the views (register 613): siblings
    // by their z -- a view's stack order -- ties by their place on the
    // page, a view nested in another (a dimension in its part view, an
    // item in its group) right over its parent. The order the views were
    // put on the page alone left the layer deaf to a stack order set
    // through the property. A view whose layer moves is fed again; its
    // ids stay, so that replaces its items.
    {
        std::map<std::string, int> onPage;
        for (App::DocumentObject* obj : page->getAllViews()) {
            if (const char* name = obj->getNameInDocument())
                onPage.emplace(name, (int)onPage.size());
        }
        auto placeOf = [&onPage](const std::string& name) {
            auto it = onPage.find(name);
            return it == onPage.end() ? INT_MAX : it->second;
        };
        using Key = std::vector<std::pair<double, int>>;
        std::vector<std::pair<Key, std::string>> order;
        order.reserve(m_vgViews.size());
        for (auto& v : m_vgViews) {
            Key key;
            if (QGIView* q = v.second.qgiv) {
                for (QGraphicsItem* p = q; p; p = p->parentItem()) {
                    if (auto pv = dynamic_cast<QGIView*>(p))
                        key.emplace_back(pv->zValue(), placeOf(pv->getViewNameAsString()));
                }
                std::reverse(key.begin(), key.end());
            }
            else {
                // no Qt item yet: its stack order, as a view of the page
                double z = 0.0;
                auto dv = page->getDocument()->getObject(v.first.c_str());
                if (auto vpdv = freecad_cast<ViewProviderDrawingView*>(
                        Gui::Application::Instance->getViewProvider(dv)))
                    z = vpdv->StackOrder.getValue();
                key.emplace_back(z, placeOf(v.first));
            }
            order.emplace_back(std::move(key), v.first);
        }
        std::sort(order.begin(), order.end());
        uint32_t layer = 1; // layer 0 was the template's
        for (const auto& o : order) {
            VgViewTrack& track = m_vgViews[o.second];
            if (track.layer != layer) {
                track.layer = layer;
                m_vgDirty.insert(o.second);
            }
            ++layer;
        }
    }

    // Feed exactly the damaged views; stable item ids confine each
    // feed to its own items. A view still computing on its worker gets
    // fed with what it has -- completion signals more damage, so there
    // is no per-paint re-feed while pending.
    if (!m_vgDirty.empty()) {
        std::set<std::string> dirty;
        dirty.swap(m_vgDirty);
        for (const std::string& name : dirty) {
            auto it = m_vgViews.find(name);
            if (it == m_vgViews.end() || it->second.clipped)
                continue;
            auto dv = dynamic_cast<TechDraw::DrawView*>(
                page->getDocument()->getObject(name.c_str()));
            if (!dv)
                continue;
            QGIView* qgiv = it->second.qgiv;
            if (auto dvp = dynamic_cast<TechDraw::DrawViewPart*>(dv)) {
                PageFeed::feedViewPart(dvp, *m_vgPage, PageFeed::Style(),
                                       it->second.layer, 0.0f);
            }
            // What is read off the Qt items: all of an annotation (the
            // capture converts the QGI subtree the Qt tier has already
            // laid out by the time this paint runs); of a part view,
            // its decorations and frame and what is preselected or
            // selected in it.
            if (qgiv) {
                PageFeed::feedViewState(qgiv, *m_vgPage, it->second.layer,
                                        0.0f);
                it->second.fedScenePos = qgiv->scenePos();
                it->second.extent = PageFeed::sceneExtent(qgiv);
            }
            m_vgState.erase(name);
            ++m_vgViewFeeds;
            ++m_vgGeometryFeeds;
            it->second.fedFrames = QGIView::dotsShownOf(dv) ? 1 : 0;
            double pageX = 0.0, pageY = 0.0;
            PageFeed::pagePosition(dv, pageX, pageY);
            it->second.fedX = (float)pageX;
            it->second.fedY = (float)pageY;
            auto vpd = dynamic_cast<Gui::ViewProviderDocumentObject*>(
                Gui::Application::Instance->getViewProvider(dv));
            it->second.fedVisible = !vpd || vpd->isShow() ? 1 : 0;
        }
    }

    // The views whose Qt items changed and nothing else: their state.
    if (!m_vgState.empty()) {
        std::set<std::string> state;
        state.swap(m_vgState);
        for (const std::string& name : state) {
            auto it = m_vgViews.find(name);
            if (it == m_vgViews.end() || !it->second.qgiv
                || it->second.clipped || it->second.fedVisible < 0)
                continue;
            QGIView* qgiv = it->second.qgiv;
            PageFeed::feedViewState(qgiv, *m_vgPage, it->second.layer, 0.0f);
            it->second.fedScenePos = qgiv->scenePos();
            it->second.extent = PageFeed::sceneExtent(qgiv);
            ++m_vgViewFeeds;
        }
    }

    // What drawItems leaves unpainted: the Qt items of the views the
    // layer holds now.
    m_vgCovered.clear();
    m_vgInside.clear();
    for (auto& v : m_vgViews) {
        if (v.second.fedVisible >= 0 && v.second.qgiv) {
            m_vgCovered.insert(v.second.qgiv.data());
            vgEnsureCoverEffect(v.second.qgiv.data(), false);
        }
    }
    // A view not fed, whose nearest view above is: drawItems painted it,
    // and so do the cover effects -- the one of the outermost covered view
    // above it, which is where Qt stops.
    for (auto& v : m_vgViews) {
        QGIView* qv = v.second.qgiv.data();
        if (!qv || m_vgCovered.count(qv))
            continue;
        QGraphicsItem* nearest = qv->parentItem();
        while (nearest && !dynamic_cast<QGIView*>(nearest))
            nearest = nearest->parentItem();
        if (!nearest || !m_vgCovered.count(nearest))
            continue;
        const QGraphicsItem* outermost = nearest;
        for (QGraphicsItem* p = nearest->parentItem(); p; p = p->parentItem()) {
            if (m_vgCovered.count(p))
                outermost = p;
        }
        m_vgInside[outermost].push_back(qv);
    }

    // The template is not the layer's: Qt paints it, first, in
    // drawItems, and the layer is laid over it there. Rasterized into the
    // layer it was resampled from a zoom band to the zoom, which drew its
    // lines grey and up to 2 px off Qt's (sec 39). PageServe, which has no
    // Qt to paint it, still feeds it (PageFeed::feedTemplate).

    // Map the QGraphicsView transform onto the page view: uniform
    // scale, scene origin in viewport coordinates as the pan.
    const QPointF origin = mapFromScene(QPointF(0.0, 0.0));
    Render::Page2D::View view;
    view.zoom = (float)transform().m11();
    view.panX = (float)origin.x();
    view.panY = (float)origin.y();

    // The real compositor: with a GL viewport whose context shares
    // with the bgfx device, the page renders into a persistent texture
    // and a textured blit puts it under the scene items -- no
    // readback, no QImage. Everything below degrades to the readback
    // path when a piece is missing (non-GL viewport on the first
    // paint, a Vulkan device, no device at all and warmup refused).
    const bool wantComposite =
        TechDraw::Preferences::getPreferenceGroup("General")
            ->GetBool("PageRendererVgComposite", TechDraw::TechDrawParams::defaultPageRendererVgComposite());
    // Whether it CAN engage is settled before the viewport is touched.
    // The backend's device is one per process, so where the session
    // runs on anything but OpenGL (Direct3D 11 is the Windows default)
    // the answer is no for good, and the page keeps its raster
    // viewport and takes the readback path below: a GL viewport would
    // buy nothing there and costs the Qt items their quality. It used
    // to be asked the other way round -- GL viewport first, then a
    // warm-up from inside its first paint -- and on a Direct3D session
    // that warm-up left the painter without a GL context, which Qt
    // dereferenced.
    bool canComposite =
        wantComposite && Render::RendererFactory::deviceSharesQtGL();
    if (wantComposite && !canComposite && !m_vgWarmupTried) {
        // Once per page host -- a refusal will not change.
        m_vgWarmupTried = true;
        // Only a session with no device at all is warmed up, on GL,
        // which is what sharing needs. The main window's own warm-up
        // surface supplies the format, as it does at startup: the
        // backend keeps a view keyed by the widget it is handed, and
        // this viewport does not outlive the page.
        auto warm = Render::RendererFactory::drawDevice()
            ? nullptr
            : Gui::getMainWindow()->findChild<QOpenGLWidget*>(
                  QStringLiteral("GLSurfaceWarmup"));
        if (warm && Render::RendererFactory::warmup("bgfx - OpenGL", warm))
            canComposite = Render::RendererFactory::deviceSharesQtGL();
    }
    auto glvp = qobject_cast<QOpenGLWidget*>(viewport());
    if (canComposite != (glvp != nullptr)) {
        // Switch the viewport for the next paint -- to GL, or back
        // when the composite was switched off; this one is the old
        // viewport's own paint event, so it cannot be destroyed from
        // here.
        QMetaObject::invokeMethod(
            this,
            [this, canComposite]() {
                setVgViewport(canComposite);
                setCacheMode(QGraphicsView::CacheNone);
                viewport()->update();
            },
            Qt::QueuedConnection);
    }
    if (canComposite && glvp
        && painter->paintEngine()->type() == QPaintEngine::OpenGL2) {
        if (Render::RendererFactory::deviceSharesQtGL()) {
            const qreal dpr = glvp->devicePixelRatioF();
            Render::Page2D::View pv = view;
            pv.zoom *= (float)dpr;
            pv.panX *= (float)dpr;
            pv.panY *= (float)dpr;
            pv.devicePixelRatio = (float)dpr;
            m_vgPage->setView(pv);
            const int pw = (int)std::lround(viewport()->width() * dpr);
            const int ph = (int)std::lround(viewport()->height() * dpr);

            painter->beginNativePainting();
            // The device frame runs under the device's own context;
            // hand the widget's back first (its makeCurrent() also
            // re-binds the widget framebuffer afterwards).
            glvp->doneCurrent();
            const uintptr_t tex =
                m_vgPage->renderToTexture((uint16_t)pw, (uint16_t)ph);
            glvp->makeCurrent();
            painter->endNativePainting();
            if (tex) {
                // blitted over the template in drawItems
                m_vgTexture = tex;
                m_vgPendingW = pw;
                m_vgPendingH = ph;
                m_vgPending = VgPending::Texture;
                m_vgDrawn = true;
            }
            if (tex && !m_vgCompositeLogged) {
                m_vgCompositeLogged = true;
                Base::Console().Log(
                    "QGVPage: vg compositor active (shared-GL texture)\n");
            }
            // With a shared GL device the readback fallback is not an
            // option from inside this paint -- renderOffscreen would
            // pump the device's frame into the widget's context. A
            // failed frame skips; the next paint retries.
            return;
        }
    }
    // Still the GL viewport of a composite switched off: the switch back
    // to a raster viewport is queued above, and its update() draws the
    // page there. Not read back into this paint -- renderOffscreen()
    // leaves no context current, and this painter draws through the
    // widget's GL engine, which then has none (register 417).
    if (glvp && painter->paintEngine()->type() == QPaintEngine::OpenGL2)
        return;

    // The readback path: what a session whose device is not OpenGL
    // gets on every paint. The same layer the compositor blits -- device
    // pixels, transparent where the page draws nothing, so the sheet
    // and the backdrop painted above stay.
    const qreal dpr = viewport()->devicePixelRatioF();
    view.zoom *= (float)dpr;
    view.panX *= (float)dpr;
    view.panY *= (float)dpr;
    view.devicePixelRatio = (float)dpr;
    m_vgPage->setView(view);
    const int width = (int)std::lround(viewport()->width() * dpr);
    const int height = (int)std::lround(viewport()->height() * dpr);
    if (!m_vgPage->renderOffscreen((uint16_t)width, (uint16_t)height,
                                   m_vgPixels, true)) {
        return;
    }
    // drawn over the template in drawItems
    m_vgPendingW = width;
    m_vgPendingH = height;
    m_vgPendingDpr = dpr;
    m_vgPending = VgPending::Pixels;
    m_vgDrawn = true;
}

void QGVPage::hideEvent(QHideEvent* event)
{
    // A page not shown -- another tab in front, the window minimised --
    // keeps no full-viewport GPU targets and no pixels for them: some
    // 60 MB at full screen. The next paint makes them again.
    if (m_vgPage)
        m_vgPage->releaseTargets();
    std::vector<uint8_t>().swap(m_vgPixels);
    // the point mode is the page's in front: another tab, another page,
    // ends it
    if (m_pointMode) {
        endPointMode();
    }
    // A page put away -- another tab in front, its window closed or taken
    // out -- ends its tool (register 577); a minimised main window, whose
    // hide is the system's, does not.
    if (!event->spontaneous())
        deactivateHandler();
    QGraphicsView::hideEvent(event);
}

Gui::MDIView* QGVPage::ownView() const
{
    for (QWidget* w = parentWidget(); w; w = w->parentWidget()) {
        if (auto view = qobject_cast<Gui::MDIView*>(w))
            return view;
    }
    return nullptr;
}

void QGVPage::setRenderer(RendererType type)
{
    m_renderer = type;

    if (m_renderer == OpenGL) {
#ifndef QT_NO_OPENGL
        // A stencil buffer, which Qt's GL engine fills a path that is not
        // convex through. Without one it cuts the path into triangles
        // instead, and one whose device coordinates pass +/-32767 pixels it
        // skips whole, with "Painter path exceeds +/-32767 pixels." -- 233
        // times in one redraw of a zoomed-in page (register 666); the A4
        // sheet itself (2970 scene units) is past it from a zoom of about
        // 11. And samples, for antialiased edges: 4x is not the raster
        // viewport's look, a dark core and a light fringe on a thin line
        // where raster gives two half-grey pixels, but within the picture
        // gate 666 set against the copy route.
        auto glvp = new QOpenGLWidget;
        QSurfaceFormat fmt = QSurfaceFormat::defaultFormat();
        if (fmt.stencilBufferSize() < 8)
            fmt.setStencilBufferSize(8);
        if (fmt.samples() < 4)
            fmt.setSamples(4);
        glvp->setFormat(fmt);
        setViewport(glvp);
        setViewportUpdateMode(QGraphicsView::SmartViewportUpdate);
#endif
    }
    else {
        setViewport(new QWidget);
        setViewportUpdateMode(QGraphicsView::FullViewportUpdate);
    }
}

void QGVPage::setHighQualityAntialiasing(bool highQualityAntialiasing)
{
#ifndef QT_NO_OPENGL
    setRenderHint(QPainter::Antialiasing, highQualityAntialiasing);
#else
    Q_UNUSED(highQualityAntialiasing);
#endif
}

void QGVPage::syncPickScale()
{
    m_pickTimer->stop();
    const double pixels = transform().m11();
    if (m_scene && pixels > 0.0) {
        m_scene->setPickScale(1.0 / pixels);
    }
}

void QGVPage::paintEvent(QPaintEvent* event)
{
    // each paint at a new zoom starts the timer again: the bands are made
    // once the zoom has settled
    const double pixels = transform().m11();
    if (m_scene && pixels > 0.0 && 1.0 / pixels != m_scene->pickScale()) {
        m_pickTimer->start();
    }
    // the cover effects act in this page's paint only (sec 40)
    QGVPage* const outer = s_vgPainting;
    s_vgPainting = this;
    m_vgPainter = nullptr;
    if (m_renderer == Image) {
        if (m_image.size() != viewport()->size()) {
            m_image = QImage(viewport()->size(), QImage::Format_ARGB32_Premultiplied);
        }

        QPainter imagePainter(&m_image);
        QGraphicsView::render(&imagePainter);
        imagePainter.end();

        QPainter p(viewport());
        p.drawImage(0, 0, m_image);
    }
    else {
        QGraphicsView::paintEvent(event);
    }
    m_vgListedByWalk = m_vgDrawn && m_scene
        && !(optimizationFlags() & QGraphicsView::IndirectPainting);
    m_vgPainter = nullptr;
    s_vgPainting = outer;
}

void QGVPage::activateHandler(TechDrawHandler* handler)
{
    std::unique_ptr<TechDrawHandler> taken(handler);
    deactivateHandler();
    if (!taken) {
        return;
    }
    m_toolHandler = std::move(taken);
    // a gesture of a tool before starts none of this one's
    m_toolGestureButtons = Qt::NoButton;
    m_toolGestureNavigates = false;
    m_toolDeferredPress.reset();
    if (!m_toolHandler->activate(this)) {
        deactivateHandler();
        return;
    }
    // A page tool works on the page the user works in: going into another
    // view -- the keyboard or a press into another page, a 3D view, another
    // split cell -- ends it (register 577). Left running, its selection
    // observer took the other page's picks out of the selection. Not the
    // active window's change: a page in a window of its own is no longer
    // the active one when the main window comes forward for a click in its
    // tree, which is still work on the page. Nor the keyboard Qt puts back
    // as a window becomes the active one: that window's last focus,
    // restored with Qt::ActiveWindowFocusReason, may be another view's --
    // the main window's 3D view, when a click in the tree brings it forward
    // (722). Nor the keyboard it puts back as a menu closes
    // (Qt::PopupFocusReason): the tool's own menu, opened on a page in a window
    // of its own while the main window is the active one (924). So the focus is
    // judged by the FocusIn event, which says why it came (eventFilter), not by
    // focusChanged, which does not.
    qApp->installEventFilter(this);
}

bool QGVPage::inOtherView(QWidget* widget) const
{
    Gui::MDIView* own = ownView();
    for (QWidget* w = widget; w; w = w->parentWidget()) {
        if (auto view = qobject_cast<Gui::MDIView*>(w)) {
            // a container's own parts (a split view's frame round the
            // page's cell) are the page's too
            if (view == own || (own && view->isAncestorOf(own))) {
                return false;
            }
            return true;
        }
    }
    return false;
}

bool QGVPage::eventFilter(QObject* watched, QEvent* event)
{
    if (m_toolMenuPressReplayed
        && (event->type() == QEvent::MouseButtonRelease || event->type() == QEvent::MouseMove)
        && !(static_cast<QMouseEvent*>(event)->buttons() & m_toolMenuClosedBy)) {
        // the press that closed the tool's menu is over, wherever it was let
        // go: the next one is a new one
        m_toolMenuPressReplayed = false;
    }
    if (m_toolHandler && watched->isWidgetType()) {
        const QEvent::Type type = event->type();
        const bool pressed = type == QEvent::MouseButtonPress;
        const auto reason = type == QEvent::FocusIn ? static_cast<QFocusEvent*>(event)->reason()
                                                    : Qt::NoFocusReason;
        const bool focused = type == QEvent::FocusIn && reason != Qt::ActiveWindowFocusReason
            && reason != Qt::PopupFocusReason;
        if ((pressed || focused) && inOtherView(static_cast<QWidget*>(watched))) {
            deactivateHandler();
        }
    }
    return QGraphicsView::eventFilter(watched, event);
}

void QGVPage::deactivateHandler()
{
    if (!m_toolHandler) {
        return;
    }
    // Out of m_toolHandler first: deactivate() may run code that asks
    // whether a tool is active. Deleted later: this is often the tool's own
    // quit(), called from its own event handler.
    std::unique_ptr<TechDrawHandler> ended = std::move(m_toolHandler);
    qApp->removeEventFilter(this);
    if (m_toolMenu) {
        // its entries are the ended tool's
        m_toolMenu->close();
    }
    ended->deactivate();
    m_retiredHandler = std::move(ended);
    QTimer::singleShot(0, this, [this]() { m_retiredHandler.reset(); });
    setDimensionsPickable(true);
    resetCursor();
}

void QGVPage::showToolMenu(const QPoint& viewportPos)
{
    if (m_toolHandler && m_parentMDI) {
        m_parentMDI->showMenuAt(mapToScene(viewportPos), viewport()->mapToGlobal(viewportPos));
    }
}

bool QGVPage::fillToolMenu(QMenu* menu, const QPointF& scenePos)
{
    if (!m_toolHandler) {
        return false;
    }
    m_toolMenu = menu;
    // A press beside the menu closes it and does nothing else: Qt would give
    // the press to the page as well, and there the tool takes it as a pick or
    // as the click that places the dimension -- as it would the release alone.
    // Qt's own way to ask for that is not enough: with Qt 6.11 on Windows the
    // menu has lost the attribute by the time it closes, and the press comes,
    // the event loop having run in between. mousePressEvent() drops it: it is
    // that press for as long as its button is held (eventFilter()).
    menu->setAttribute(Qt::WA_NoMouseReplay);
    m_toolMenuClosedBy = Qt::NoButton;
    m_toolMenuPressReplayed = false;
    connect(menu, &QMenu::aboutToHide, this, [this]() {
        m_toolMenuClosedBy = QGuiApplication::mouseButtons();
        m_toolMenuPressReplayed = m_toolMenuClosedBy != Qt::NoButton;
    });
    m_toolHandler->fillMenu(menu, mapFromScene(scenePos));
    return true;
}

void QGVPage::setDimensionsPickable(bool pickable)
{
    if (!scene()) {
        return;
    }
    for (QGraphicsItem* item : scene()->items()) {
        if (auto dim = dynamic_cast<QGIViewDimension*>(item)) {
            dim->setPickable(pickable);
        }
    }
}

bool QGVPage::event(QEvent* event)
{
    // While a tool runs, its keys are its own (Esc, and M for the Dimension
    // tool): no shortcut takes them first, nor waits on them for a second key
    if (event->type() == QEvent::ShortcutOverride && m_toolHandler) {
        if (m_toolHandler->takesKey(static_cast<QKeyEvent*>(event))) {
            event->accept();
            return true;
        }
    }
    return QGraphicsView::event(event);
}

void QGVPage::contextMenuEvent(QContextMenuEvent* event)
{
    if (m_toolHandler && event->reason() == QContextMenuEvent::Keyboard) {
        // the menu key: the tool's menu, at the pointer
        const QPoint at = viewport()->mapFromGlobal(QCursor::pos());
        showToolMenu(viewport()->rect().contains(at) ? at : viewport()->rect().center());
        event->accept();
        return;
    }
    if (m_toolHandler || m_swallowContextMenu) {
        // the right button is the tool's: its release opens the tool's menu,
        // unless it was dragged
        m_swallowContextMenu = false;
        event->accept();
        return;
    }
    if (m_pointModeEndedByRightClick || m_pointMode) {
        // the right click that ended the point mode, or a right press or
        // drag in it: no menu for it
        m_pointModeEndedByRightClick = false;
        event->accept();
        return;
    }
    if (m_navStyle->allowContextMenu(event)) {
        QGraphicsView::contextMenuEvent(
            event);//this eats the event. mouseReleaseEvent will not be called.
        return;
    }

    //delete the old saved event before creating a new one to avoid memory leak
    //NOTE: saving the actual event doesn't work as the event gets deleted somewhere in Qt
    if (m_saveContextEvent) {
        delete m_saveContextEvent;
    }
    m_saveContextEvent =
        new QContextMenuEvent(QContextMenuEvent::Mouse, event->pos(), event->globalPos());
}

void QGVPage::pseudoContextEvent()
{
    if (m_saveContextEvent) {
        m_parentMDI->contextMenuEvent(m_saveContextEvent);
    }
}

void QGVPage::wheelEvent(QWheelEvent* event)
{
    m_navStyle->handleWheelEvent(event);
    event->accept();
    // The zoom moved the page under a still pointer, and Qt hovered again
    // by its own replay of the last move, past the pick order: pick again
    // where the pointer is.
    if (PagePick::enabled() && viewport()->rect().contains(event->position().toPoint())) {
        const QPointF pos = event->position();
        QMouseEvent move(QEvent::MouseMove, pos, viewport()->mapToGlobal(pos), Qt::NoButton,
                         event->buttons(), event->modifiers());
        steeredMove(&move);
    }
}

void QGVPage::keyPressEvent(QKeyEvent* event)
{
    if (m_toolHandler) {
        event->ignore();
        m_toolHandler->keyPressEvent(event);
        if (event->isAccepted()) {
            return;
        }
        event->accept();
    }
    // Escape cancels what is under way on the page, the innermost first:
    // the point mode, a balloon being placed; then this page's edit or a
    // panel working as one, which it ends only where the user asked for
    // that (register 465), and otherwise as ever
    if (event->key() == Qt::Key_Escape && event->modifiers() == Qt::NoModifier) {
        if (m_pointMode) {
            endPointMode();
            event->accept();
            return;
        }
        if (balloonPlacing) {
            cancelBalloonPlacing();
            event->accept();
            return;
        }
        // a panel's pick button waiting for an element of the page: Esc
        // ends its waiting (register 369), before the edit's notice
        if (Gui::WidgetBlinker::escapeArmed()) {
            event->accept();
            return;
        }
        if (escapeInEdit()) {
            event->accept();
            return;
        }
    }
    m_navStyle->handleKeyPressEvent(event);
    if (!event->isAccepted()) {
        QGraphicsView::keyPressEvent(event);
    }
}

bool QGVPage::escapeInEdit()
{
    // This page's edit, or a panel working as an edit here (a command's that
    // makes or changes something, Gui::TaskView::TaskDialog::setEditLike)
    Gui::MDIView* view = m_parentMDI;
    Gui::Document* gdoc = view ? view->getGuiDocument() : nullptr;
    const bool edit = gdoc && gdoc->editViewProviderIn(view);
    Gui::TaskView::TaskDialog* dlg = view ? Gui::Control().activeDialog(Gui::TaskOwner(view))
                                          : nullptr;
    const bool editLike = dlg && dlg->isEditLike();
    if (!edit && !editLike) {
        return false;
    }
    if (!Gui::ViewParams::getEscapeEndsEdit()) {
        // As in PartDesign: Escape ends nothing, and says what does
        Gui::EscapeEndsEditNotice::offerIn(view, !edit);
        return true;
    }
    // "Escape ends the edit" ticked: here, on the page, it ends keeping the
    // changes, as End edit does -- the panel's OK; in the panel it cancels
    Gui::Application::Instance->commandManager().runCommandByName("Std_ResetEdit");
    return true;
}

void QGVPage::keyReleaseEvent(QKeyEvent* event)
{
    if (m_toolHandler) {
        event->ignore();
        m_toolHandler->keyReleaseEvent(event);
        if (event->isAccepted()) {
            return;
        }
        event->accept();
    }
    m_navStyle->handleKeyReleaseEvent(event);
    if (!event->isAccepted()) {
        QGraphicsView::keyReleaseEvent(event);
    }
}

void QGVPage::focusOutEvent(QFocusEvent* event)
{
    Q_UNUSED(event);
    m_navStyle->handleFocusOutEvent(event);
}

void QGVPage::updateScrollBars()
{
    // Qt's own bars at the view's edges look like overlay panels or their
    // handles (docs/HandsOnQueue.md entry 221): the spreadsheet's thin bars
    // laid over the page, clear of the docks (entries 222, 224), or none.
    // Either way their ranges stay, and panning -- the navigation styles',
    // the keys' below -- moves their values as before.
    const bool hide = Preferences::getPreferenceGroup("General")->GetBool(
        "HidePageScrollBars", TechDraw::TechDrawParams::defaultHidePageScrollBars());
    auto bars = Gui::OverlayScrollBars::of(this);
    if (hide) {
        if (bars) {
            bars->remove();
        }
        setHorizontalScrollBarPolicy(Qt::ScrollBarAlwaysOff);
        setVerticalScrollBarPolicy(Qt::ScrollBarAlwaysOff);
    }
    else if (!bars) {
        setHorizontalScrollBarPolicy(Qt::ScrollBarAsNeeded);
        setVerticalScrollBarPolicy(Qt::ScrollBarAsNeeded);
        new Gui::OverlayScrollBars(this);
    }
}

void QGVPage::kbPanScroll(int xMove, int yMove)
{
    if (xMove != 0) {
        QScrollBar* hsb = horizontalScrollBar();
        //        int hRange = hsb->maximum() - hsb->minimum();     //default here is 100?
        //        int hDelta = xMove/hRange
        int hStep = hsb->singleStep() * xMove * m_reversePan;
        int hNow = hsb->value();
        hsb->setValue(hNow + hStep);
    }
    if (yMove != 0) {
        QScrollBar* vsb = verticalScrollBar();
        int vStep = vsb->singleStep() * yMove * m_reverseScroll;
        int vNow = vsb->value();
        vsb->setValue(vNow + vStep);
    }
}

#if QT_VERSION < QT_VERSION_CHECK(6,0,0)
void QGVPage::enterEvent(QEvent* event)
#else
void QGVPage::enterEvent(QEnterEvent* event)
#endif
{
    if (m_toolHandler) {
        // the cursor may have been unset over another widget
        m_toolHandler->updateCursor();
    }
    QGraphicsView::enterEvent(event);
    m_navStyle->handleEnterEvent(event);
    QGraphicsView::enterEvent(event);
}

void QGVPage::leaveEvent(QEvent* event)
{
    // the pointer out of the page: no view is aimed at -- but a drag keeps
    // the view it began in, the mouse grabbed past the page's edge
    if (!(scene() && scene()->mouseGrabberItem())) {
        aim(nullptr);
    }
    m_navStyle->handleLeaveEvent(event);
    QGraphicsView::leaveEvent(event);
}

void QGVPage::mousePressEvent(QMouseEvent* event)
{
    // the pick band at this zoom before anything looks under the pointer
    // (602): a tool's gesture, the point mode, the page
    syncPickScale();
    m_swallowContextMenu = false;
    if (m_toolHandler && m_toolMenuPressReplayed && (m_toolMenuClosedBy & event->button())) {
        // the press that closed the tool's menu, given to the page as well: it
        // is done, and so is its release (mouseReleaseEvent())
        m_toolMenuPressReplayed = false;
        event->accept();
        return;
    }
    m_toolMenuClosedBy = Qt::NoButton;
    if (m_toolHandler && event->button() != Qt::MiddleButton) {
        // A gesture under a tool (register 603): its presses go to the
        // navigation too, so a drag with buttons held pans or zooms as it
        // would without the tool. Another button pressed makes it the
        // navigation's at once; a move past the drag distance does too
        // (mouseMoveEvent). A left press picks only at its release, as a
        // click: a drag that began with it picks nothing.
        if (m_toolGestureButtons == Qt::NoButton) {
            m_toolGesturePress = event->pos();
            m_toolGestureNavigates = false;
        }
        else {
            m_toolGestureNavigates = true;
            m_toolDeferredPress.reset();
        }
        m_toolGestureButtons |= event->button();
        m_navStyle->handleMousePressEvent(event);
        m_toolHandler->mousePressEvent(event);
        if (event->button() == Qt::LeftButton && !m_toolGestureNavigates) {
            m_toolDeferredPress.reset(static_cast<QMouseEvent*>(event->clone()));
            // a finger held: the tool's menu
            armHold(event);
        }
        event->accept();
        return;
    }
    if (m_pointMode) {
        // the left button adds. The right and the middle one end it, as a
        // click: a drag with either pans, as it would without the mode,
        // and the mode stays (register 464). Which it was is known at the
        // release.
        if (event->button() == Qt::LeftButton) {
            pointModeAdd(event);
            event->accept();
            return;
        }
        if (event->button() == Qt::RightButton || event->button() == Qt::MiddleButton) {
            m_pointModeEndButton = event->button();
            m_pointModeEndPress = event->pos();
            m_pointModeEndDragged = false;
        }
        if (event->button() == Qt::RightButton) {
            // to the navigation only: no item takes a right press here
            m_navStyle->handleMousePressEvent(event);
            event->accept();
            return;
        }
    }
    else {
        m_pointModeEndedByRightClick = false;
    }
    m_navStyle->handleMousePressEvent(event);
    if (event->button() == Qt::RightButton && !m_pointMode
        && PageItemMenu::hasItemAt(this, mapToScene(event->pos()))) {
        // The press before an item's menu: no item takes a right press, and
        // the scene, given one that none takes, clears the selection, which
        // is what the menu is to work on
        dropHold();
        event->accept();
        return;
    }
    armHold(event);
    if (m_holdTimer && m_holdTimer->isActive()) {
        m_heldPress.reset(static_cast<QMouseEvent*>(event->clone()));
        event->accept();
        return;
    }
    steeredPress(event, false);
}

void QGVPage::giveHeldPress()
{
    if (m_heldPress) {
        std::unique_ptr<QMouseEvent> press = std::move(m_heldPress);
        steeredPress(press.get(), false);
    }
}

void QGVPage::armHold(QMouseEvent* press)
{
    dropHold();
    m_heldPress.reset();
    m_holdTaken = false;
    // the mouse has its right button; a panel that takes the page's clicks
    // says it wants no menu (TaskLeaderLine)
    if (press->button() != Qt::LeftButton
        || press->pointerType() != QPointingDevice::PointerType::Finger || balloonPlacing
        || !m_parentMDI || m_parentMDI->contextMenuPolicy() != Qt::DefaultContextMenu) {
        return;
    }
    if (!m_holdTimer) {
        m_holdTimer = new QTimer(this);
        m_holdTimer->setSingleShot(true);
        connect(m_holdTimer, &QTimer::timeout, this, &QGVPage::holdDone);
    }
    m_holdAt = press->pos();
    m_holdTimer->start(QGuiApplication::styleHints()->mousePressAndHoldInterval());
}

void QGVPage::dropHold()
{
    if (m_holdTimer) {
        m_holdTimer->stop();
    }
}

void QGVPage::holdDone()
{
    QMouseEvent release(QEvent::MouseButtonRelease, QPointF(m_holdAt),
                        QPointF(viewport()->mapToGlobal(m_holdAt)), Qt::LeftButton, Qt::NoButton,
                        Qt::NoModifier);
    if (m_toolHandler) {
        // under a tool it was to be a pick, or the click that places: neither
        m_toolDeferredPress.reset();
        m_toolGestureButtons = Qt::NoButton;
        m_toolGestureNavigates = false;
        m_navStyle->handleMouseReleaseEvent(&release);
    }
    else if (PageItemMenu::hasItemAt(this, mapToScene(m_holdAt))) {
        // no item has had the press, as none takes a right one: the menu
        // works on what is selected, or selects what it is of
        m_heldPress.reset();
        m_navStyle->handleMouseReleaseEvent(&release);
    }
    else {
        // the empty paper: a click on it, which clears the selection
        mouseReleaseEvent(&release);
    }
    m_holdTaken = true;
    // a system that brings a menu for a finger held does not bring a second
    m_swallowContextMenu = true;
    if (m_parentMDI) {
        m_parentMDI->showMenuAt(mapToScene(m_holdAt), viewport()->mapToGlobal(m_holdAt));
    }
}

void QGVPage::mouseDoubleClickEvent(QMouseEvent* event)
{
    if (m_toolHandler) {
        // a tool's second click is a click: no item's double click (a view's
        // dialog) while it picks
        mousePressEvent(event);
        return;
    }
    if (m_pointMode) {
        QGraphicsView::mouseDoubleClickEvent(event);
        return;
    }
    steeredPress(event, true);
}

void QGVPage::steeredPress(QMouseEvent* event, bool doubleClick)
{
    // The press goes to what the hover highlighted: the item the order
    // picks. Not while something holds the mouse (a drag of a label, a
    // section line), and not for the middle button, which navigates.
    QGraphicsItem* picked = nullptr;
    QList<QGraphicsItem*> under;
    if (scene() && event->button() != Qt::MiddleButton && !scene()->mouseGrabberItem()
        && PagePick::enabled()) {
        under = items(event->pos());
        picked = PagePick::pick(under, mapToScene(event->pos()));
    }
    PagePick::Steer steer(scene(), under, picked, PagePick::Steer::What::Press, event->button());
    if (doubleClick) {
        QGraphicsView::mouseDoubleClickEvent(event);
    }
    else {
        QGraphicsView::mousePressEvent(event);
    }
}

void QGVPage::steeredMove(QMouseEvent* event)
{
    // Qt hovers nothing while an item holds the mouse: the drag keeps its
    // item, and what was hovered stays as it was
    if (!scene() || scene()->mouseGrabberItem()) {
        QGraphicsView::mouseMoveEvent(event);
        return;
    }
    // the items under the pointer as Qt's hover takes them: those that
    // overlap the pixel's square, topmost first
    const QList<QGraphicsItem*> under = items(event->pos());
    QGraphicsItem* picked = nullptr;
    if (rubberBandRect().isNull()) {
        picked = PagePick::pick(under, mapToScene(event->pos()));
    }
    PagePick::Steer steer(scene(), under, picked, PagePick::Steer::What::Hover);
    // Qt drops from its hover an item that does not take hover any more
    // without telling it: one hovered and switched off for this move would
    // stay lit. It is told here -- what the last move hovered, leaf first,
    // and any other switched off that holds hover: one Qt hovered by
    // replaying the last mouse event after a redraw or a scroll, which this
    // record never saw (stage 12f: "with no preselection, there are a few
    // items shown with preselection highlight")
    std::vector<QGraphicsItem*> told = m_hoverChain;
    for (QGraphicsItem* off : steer.switchedOff()) {
        auto holder = dynamic_cast<HoverHolder*>(off);
        if (holder && holder->holdsHover()
            && std::find(told.begin(), told.end(), off) == told.end()) {
            told.push_back(off);
        }
    }
    for (QGraphicsItem* hovered : told) {
        if (std::find(steer.switchedOff().begin(), steer.switchedOff().end(), hovered)
            == steer.switchedOff().end()) {
            continue;
        }
        QGraphicsSceneHoverEvent leave(QEvent::GraphicsSceneHoverLeave);
        leave.setWidget(viewport());
        leave.setScenePos(mapToScene(event->pos()));
        leave.setScreenPos(event->globalPosition().toPoint());
        leave.setPos(hovered->mapFromScene(leave.scenePos()));
        leave.setModifiers(event->modifiers());
        scene()->sendEvent(hovered, &leave);
    }
    QGraphicsView::mouseMoveEvent(event);
    // what Qt hovers now: the topmost item under the pointer that takes
    // hover, with the steering still in place, and its ancestors
    m_hoverChain.clear();
    for (QGraphicsItem* item = PagePick::hoverLeaf(under); item; item = item->parentItem()) {
        if (item->acceptHoverEvents()) {
            m_hoverChain.push_back(item);
        }
    }
}

void QGVPage::mouseMoveEvent(QMouseEvent* event)
{
    if (m_holdTimer && m_holdTimer->isActive()
        && (event->pos() - m_holdAt).manhattanLength() >= QApplication::startDragDistance()) {
        dropHold();
        giveHeldPress();
    }
    // the pick band at this zoom first (602)
    syncPickScale();
    aimAt(event->pos());
    if (m_pointMode) {
        if (m_pointModeEndButton != Qt::NoButton
            && (event->pos() - m_pointModeEndPress).manhattanLength()
                >= QApplication::startDragDistance()) {
            m_pointModeEndDragged = true;
        }
    }
    if (m_toolHandler && m_toolGestureButtons != Qt::NoButton && !m_toolGestureNavigates
        && (event->pos() - m_toolGesturePress).manhattanLength()
            >= QApplication::startDragDistance()) {
        // a button held and moved: the gesture is the navigation's
        m_toolGestureNavigates = true;
        m_toolDeferredPress.reset();
    }
    if (m_toolHandler) {
        m_toolHandler->mouseMoveEvent(event);
    }
    m_navStyle->handleMouseMoveEvent(event);
    steeredMove(event);
}

void QGVPage::mouseReleaseEvent(QMouseEvent* event)
{
    dropHold();
    if (m_holdTaken && event->button() == Qt::LeftButton) {
        m_holdTaken = false;
        event->accept();
        return;
    }
    if (event->button() == Qt::LeftButton) {
        // a tap: the press first
        giveHeldPress();
    }
    // the pick band at this zoom first (602)
    syncPickScale();
    if (m_toolHandler && (m_toolMenuClosedBy & event->button())) {
        // of the press that closed the tool's menu
        m_toolMenuClosedBy &= ~Qt::MouseButtons(event->button());
        event->accept();
        return;
    }
    if (m_toolHandler && event->button() != Qt::MiddleButton) {
        if (event->button() == Qt::RightButton) {
            // the system's menu event is not taken under a tool, whether the
            // right button clicked -- the tool opens its own below -- or
            // navigated
            m_swallowContextMenu = true;
        }
        m_navStyle->handleMouseReleaseEvent(event);
        m_toolGestureButtons &= ~Qt::MouseButtons(event->button());
        const bool navigated = m_toolGestureNavigates;
        if (m_toolGestureButtons == Qt::NoButton) {
            m_toolGestureNavigates = false;
        }
        if (navigated) {
            // the navigation's gesture: until every button is up, its
            // releases are not the tool's clicks (register 603)
            m_toolDeferredPress.reset();
            m_toolHandler->updateCursor();
            event->accept();
            return;
        }
        if (event->button() == Qt::LeftButton) {
            if (m_toolDeferredPress) {
                // the click's pick, at the press's place
                std::unique_ptr<QMouseEvent> pressed = std::move(m_toolDeferredPress);
                // picked as the page picks (442): the item the hover lit
                steeredPress(pressed.get(), false);
            }
            QGraphicsView::mouseReleaseEvent(event);
        }
        // may end the tool: nothing of it is touched after
        m_toolHandler->mouseReleaseEvent(event);
        return;
    }
    if (m_pointMode && event->button() == Qt::LeftButton) {
        // the release of a click the point mode took
        event->accept();
        return;
    }
    if (m_pointMode && event->button() == m_pointModeEndButton) {
        // A right or middle press let go: a click ends the mode, a drag
        // was a pan, which the navigation ends here
        const Qt::MouseButton button = m_pointModeEndButton;
        const bool click = !m_pointModeEndDragged
            && (event->pos() - m_pointModeEndPress).manhattanLength()
                < QApplication::startDragDistance();
        m_pointModeEndButton = Qt::NoButton;
        m_navStyle->handleMouseReleaseEvent(event);
        if (button == Qt::MiddleButton) {
            QGraphicsView::mouseReleaseEvent(event);
        }
        if (click) {
            m_pointModeEndedByRightClick = button == Qt::RightButton;
            endPointMode();
        }
        resetCursor();
        event->accept();
        return;
    }
    m_navStyle->handleMouseReleaseEvent(event);
    QGraphicsView::mouseReleaseEvent(event);
    // a drag let go, the mouse no longer held: the view the pointer is in
    // now (let go past the page's edge, the leave Qt sends next clears it)
    aimAt(event->pos());
    if (m_toolHandler) {
        m_toolHandler->updateCursor();
    }
    else {
        resetCursor();
    }
}

TechDraw::DrawPage* QGVPage::getDrawPage() { return m_vpPage->getDrawPage(); }

QColor QGVPage::getBackgroundColor()
{
    App::Color fcColor;
    fcColor.setPackedValue(Preferences::getPreferenceGroup("Colors")->GetUnsigned("Background", TechDraw::TechDrawParams::defaultBackground()));
    return fcColor.asValue<QColor>();
}

double QGVPage::getDevicePixelRatio() const
{
    for (Gui::MDIView* view : m_vpPage->getDocument()->getMDIViews()) {
        if (view->isDerivedFrom(Gui::View3DInventor::getClassTypeId())) {
            return static_cast<Gui::View3DInventor*>(view)->getViewer()->devicePixelRatio();
        }
    }

    return 1.0;
}

QPixmap QGVPage::prepareCursorPixmap(const char* iconName, QPoint& hotspot)
{

    QPointF floatHotspot(hotspot);
    double pixelRatio = getDevicePixelRatio();

    // Due to impossibility to query cursor size via Qt API, we stick to (32x32)*device_pixel_ratio
    // as FreeCAD Wiki suggests - see https://wiki.freecad.org/HiDPI_support#Custom_cursor_size
    double cursorSize = 32.0 * pixelRatio;

    QPixmap pixmap = Gui::BitmapFactory().pixmapFromSvg(iconName, QSizeF(cursorSize, cursorSize));
    pixmap.setDevicePixelRatio(pixelRatio);

    // The default (and here expected) SVG cursor graphics size is 64x64 pixels, thus we must adjust
    // the 64x64 based hotspot position for our 32x32 based cursor pixmaps accordingly
    floatHotspot *= 0.5;

#if !defined(Q_OS_WIN32) && !defined(Q_OS_MAC)
    // On XCB platform, the pixmap device pixel ratio is not taken into account for cursor hot spot,
    // therefore we must take care of the transformation ourselves...
    // Refer to QTBUG-68571 - https://bugreports.qt.io/browse/QTBUG-68571
    if (qGuiApp->platformName() == QStringLiteral("xcb")) {
        floatHotspot *= pixelRatio;
    }
#endif

    hotspot = floatHotspot.toPoint();
    return pixmap;
}

void QGVPage::activateCursor(QCursor cursor)
{
    this->setCursor(cursor);
    viewport()->setCursor(cursor);
}

void QGVPage::vgFrameStatesChanged()
{
    m_vgFramesChanged = true;
    viewport()->update();
}

void QGVPage::resetCursor()
{
    // a tool running keeps its own: a focus out of the page (a click in the
    // tree, a window brought forward) cancels a balloon's placing and lands
    // here, and must not leave the tool with the page's arrow (register 656)
    if (m_toolHandler) {
        m_toolHandler->updateCursor();
        return;
    }
    const Qt::CursorShape shape = (m_pointMode || m_pickCursor) ? Qt::CrossCursor : Qt::ArrowCursor;
    this->setCursor(shape);
    viewport()->setCursor(shape);
}

void QGVPage::setPickCursor(bool on)
{
    m_pickCursor = on;
    if (!balloonPlacing) {
        resetCursor();
    }
}

void QGVPage::setPanCursor() { activateCursor(panCursor); }

void QGVPage::setZoomCursor() { activateCursor(zoomCursor); }

void QGVPage::zoomIn()
{
    m_navStyle->zoomIn();
}

void QGVPage::zoomOut()
{
    m_navStyle->zoomOut();
}

void QGVPage::drawForeground(QPainter* painter, const QRectF& rect)
{
    Q_UNUSED(rect);
    // No item was painted (drawItems not asked): the layer's picture is
    // laid here, over the sheet.
    compositeVg(painter);
    if (m_showGrid) {
        QPen gridPen(PreferencesGui::gridQColor());
        QPen savePen = painter->pen();
        painter->setPen(gridPen);
        painter->drawPath(m_gridPath);
        painter->setPen(savePen);
    }
}

void QGVPage::makeGrid(int gridWidth, int gridHeight, double gridStep)
{
    QPainterPath grid;
    double width = Rez::guiX(gridWidth);
    double height = Rez::guiX(gridHeight);
    double step = Rez::guiX(gridStep);
    double horizStart = 0.0;
    double vPos = 0;
    int rows = (height / step) + 1;
    //draw horizontal lines
    for (int i = 0; i < rows; i++) {
        vPos = i * step;
        QPointF start(horizStart, -vPos);
        QPointF end(width, -vPos);
        grid.moveTo(start);
        grid.lineTo(end);
    }
    //draw vertical lines
    double vertStart = 0.0;
    double hPos = 0.0;
    int cols = (width / step) + 1;
    for (int i = 0; i < cols; i++) {
        hPos = i * step;
        QPointF start(hPos, -vertStart);
        QPointF end(hPos, -height);
        grid.moveTo(start);
        grid.lineTo(end);
    }
    m_gridPath = grid;
}


std::string QGVPage::getNavStyleParameter()
{
    ParameterGrp::handle hGrp =
        App::GetApplication().GetParameterGroupByPath("User parameter:BaseApp/Preferences/View");
    std::string model =
        hGrp->GetASCII("NavigationStyle", Gui::ViewParams::defaultNavigationStyle().c_str());
    return model;
}

Base::Type QGVPage::getStyleType(std::string model)
{
    Base::Type type = Base::Type::fromName(model.c_str());
    return type;
}

void QGVPage::createStandardCursors(double dpr)
{
    (void)dpr;//avoid clang warning re unused parameter
    QBitmap cursor = QBitmap::fromData(QSize(PAN_WIDTH, PAN_HEIGHT), pan_bitmap);
    QBitmap mask = QBitmap::fromData(QSize(PAN_WIDTH, PAN_HEIGHT), pan_mask_bitmap);
#if defined(Q_OS_WIN32)
    cursor.setDevicePixelRatio(dpr);
    mask.setDevicePixelRatio(dpr);
#endif
    panCursor = QCursor(cursor, mask, PAN_HOT_X, PAN_HOT_Y);

    cursor = QBitmap::fromData(QSize(ZOOM_WIDTH, ZOOM_HEIGHT), zoom_bitmap);
    mask = QBitmap::fromData(QSize(ZOOM_WIDTH, ZOOM_HEIGHT), zoom_mask_bitmap);
#if defined(Q_OS_WIN32)
    cursor.setDevicePixelRatio(dpr);
    mask.setDevicePixelRatio(dpr);
#endif
    zoomCursor = QCursor(cursor, mask, ZOOM_HOT_X, ZOOM_HOT_Y);
}

#include <Mod/TechDraw/Gui/moc_QGVPage.cpp>

namespace
{
// the page whose point mode is on: one at a time, for the aimed view is one
QPointer<QGVPage> pointModePage;
}  // namespace

void QGVPage::startPointMode()
{
    if (m_pointMode) {
        return;
    }
    if (pointModePage && pointModePage != this) {
        pointModePage->endPointMode();
    }
    pointModePage = this;
    if (isBalloonPlacing()) {
        cancelBalloonPlacing();
    }
    m_pointMode = true;
    m_pointModeEndedByRightClick = false;
    m_pointModeEndButton = Qt::NoButton;
    m_pointModeEndDragged = false;
    resetCursor();
    pointModeHints();
    // Another command that changes the document, or edits, ends the mode:
    // a dimension made from a selection, say, works as it would without it.
    // Undo and redo leave it on (a point taken back), as do the view's own
    // commands (fit, zoom).
    QPointer<QGVPage> self(this);
    m_pointModeCallback = Gui::Application::Instance->commandManager().registerCallback(
        [self](const char* name, int) {
            if (!self || !self->m_pointMode || !name) {
                return true;
            }
            const std::string cmd(name);
            if (cmd == "TechDraw_CosmeticVertex" || cmd == "TechDraw_CosmeticVertexGroup"
                || cmd == "Std_Undo" || cmd == "Std_Redo") {
                return true;
            }
            Gui::Command* command =
                Gui::Application::Instance->commandManager().getCommandByName(name);
            if (command && (command->getType() & (Gui::Command::AlterDoc | Gui::Command::ForEdit))) {
                self->finishPointMode(true);
            }
            return true;
        });
}

void QGVPage::endPointMode()
{
    finishPointMode(false);
}

void QGVPage::finishPointMode(bool fromCallback)
{
    if (!m_pointMode) {
        return;
    }
    m_pointMode = false;
    if (pointModePage == this) {
        pointModePage = nullptr;
    }
    const int callback = m_pointModeCallback;
    m_pointModeCallback = -1;
    if (callback >= 0) {
        if (fromCallback) {
            QTimer::singleShot(0, [callback]() {
                Gui::Application::Instance->commandManager().unregisterCallback(callback);
            });
        }
        else {
            Gui::Application::Instance->commandManager().unregisterCallback(callback);
        }
    }
    Gui::getMainWindow()->hideHints();
    resetCursor();
}

void QGVPage::pointModeHints()
{
    using UI = Gui::InputHint::UserInput;
    Gui::getMainWindow()->showHints({
        {tr("%1 add a point, snapped to the highlighted point or edge"), {UI::MouseLeft}},
        {tr("%1 add it exactly at the pointer"), {{PageSnap::freeKey(), UI::MouseLeft}}},
        {tr("%1, %2 or %3 finish"), {UI::KeyEscape, UI::MouseRight, UI::MouseMiddle}},
    });
}

void QGVPage::aimAt(const QPoint& viewportPos)
{
    TechDraw::DrawView* view = nullptr;
    if (m_vpPage && !m_vpPage->getFrameState()) {
        // a drag has the mouse -- a section line, a view: the view it began
        // in keeps its dots, wherever the pointer goes meanwhile
        if (scene() && scene()->mouseGrabberItem()) {
            return;
        }
        const QPointF at = mapToScene(viewportPos);
        QGIViewPart* found = nullptr;
        double foundArea = 0.0;
        for (QGIViewPart* part : QGIViewPart::all()) {
            if (part->scene() != scene() || !part->isVisible()) {
                continue;
            }
            const QRectF area = part->mapRectToScene(part->region());
            if (!area.contains(at)) {
                continue;
            }
            const double size = area.width() * area.height();
            if (!found || size < foundArea) {
                found = part;
                foundArea = size;
            }
        }
        view = found ? found->getViewObject() : nullptr;
    }
    aim(view);
}

void QGVPage::aim(TechDraw::DrawView* view)
{
    // the view aimed at so far, on this page
    std::vector<QGIViewPart*> flip;
    for (QGIViewPart* part : QGIViewPart::all()) {
        if (part->scene() == scene() && QGIView::isAimed(part->getViewObject())) {
            flip.push_back(part);
        }
    }
    if (!QGIView::setAimed(view)) {
        return;
    }
    // A dot of the view left behind keeps its preselection when it hides
    // (no hover-leave comes for a hidden item): let go of it -- of a dot of
    // that view only, not of a dimension or a label the pointer is on
    const Gui::SelectionChanges& pre = Gui::Selection().getPreselection();
    if (pre.pObjectName && pre.pSubName && std::strncmp(pre.pSubName, "Vertex", 6) == 0) {
        for (QGIViewPart* part : flip) {
            TechDraw::DrawView* left = part->getViewObject();
            if (left && left->isAttachedToDocument()
                && std::strcmp(pre.pObjectName, left->getNameInDocument()) == 0) {
                Gui::Selection().rmvPreselect();
                break;
            }
        }
    }
    // The two views' dots shown and hidden now, before this move's hover:
    // a dot under the pointer as it comes into a view is hovered at once,
    // not at the next move. Only these two; the page renderer feeds again
    // the views whose dots changed.
    for (QGIViewPart* part : QGIViewPart::all()) {
        if (part->scene() == scene() && view && part->getViewObject() == view) {
            flip.push_back(part);
        }
    }
    for (QGIViewPart* part : flip) {
        part->drawBorder();
    }
    vgFrameStatesChanged();
}

void QGVPage::pointModeAdd(QMouseEvent* event)
{
    const QPointF scenePos = mapToScene(event->pos());
    // the pixel under the pointer, as QGraphicsView::items() takes it for
    // the hover that highlighted what this click snaps to
    const QRectF reach = viewportTransform().inverted().mapRect(
        QRectF(event->pos().x(), event->pos().y(), 1.0, 1.0));
    const PageSnap::Target target = PageSnap::resolve(
        scene(), scenePos, PageSnap::isFree(event->modifiers()), nullptr, reach);
    if (!target.view) {
        Gui::getMainWindow()->showMessage(tr("No view under the pointer: no point added"), 3000);
        return;
    }
    const Base::Vector3d pos = PageSnap::canonical(target.view, target.geom);
    // one undo step for each point
    Gui::Command::openCommand(QT_TRANSLATE_NOOP("Command", "Add Cosmetic Vertex"));
    // a click is a deliberate act: its step is not folded with the next
    // point's (the log folds a run of one property's commits otherwise)
    App::GetApplication().markStepDiscrete();
    target.view->addCosmeticVertex(pos);
    target.view->requestPaint();
    Gui::Command::updateActive();
    Gui::Command::commitCommand();
}
