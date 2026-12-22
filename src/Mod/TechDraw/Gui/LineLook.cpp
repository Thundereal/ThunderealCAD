// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"
#ifndef _PreComp_
# include <algorithm>
# include <cmath>
# include <QPainter>
#endif

#include <Mod/TechDraw/App/CenterLine.h>
#include <Mod/TechDraw/App/DrawUtil.h>
#include <Mod/TechDraw/App/DrawViewPart.h>
#include <Mod/TechDraw/App/Geometry.h>
#include <Mod/TechDraw/App/LineGenerator.h>
#include <Mod/TechDraw/App/Preferences.h>

#include "LineLook.h"
#include "QGIView.h"
#include "ViewProviderViewPart.h"

using namespace TechDraw;

namespace TechDrawGui
{

namespace
{

BaseGeomPtr geomOf(DrawViewPart* view, int index)
{
    const BaseGeomPtrVector edges = view->getEdgeGeometry();
    return index >= 0 && index < int(edges.size()) ? edges.at(index) : nullptr;
}

}  // namespace

LineFormat LineLook::of(DrawViewPart* view, int index)
{
    if (BaseGeomPtr geom = geomOf(view, index)) {
        if (geom->getCosmetic()) {
            if (geom->source() == SourceType::COSEDGE) {
                if (auto ce = view->getCosmeticEdge(geom->getCosmeticTag())) {
                    return ce->m_format;
                }
            }
            else if (geom->source() == SourceType::CENTERLINE) {
                if (auto cl = view->getCenterLine(geom->getCosmeticTag())) {
                    return cl->m_format;
                }
            }
        }
        else if (auto gf = view->getGeomFormatBySelection(index)) {
            return gf->m_format;
        }
    }
    auto vp = dynamic_cast<ViewProviderViewPart*>(QGIView::getViewProvider(view));
    LineFormat lf(Qt::SolidLine, vp ? vp->LineWidth.getValue() : LineFormat::getDefEdgeWidth(),
                  LineFormat::getDefEdgeColor(), true);
    lf.setLineNumber(1);
    return lf;
}

bool LineLook::isHiddenEdge(DrawViewPart* view, int index)
{
    BaseGeomPtr geom = geomOf(view, index);
    return geom && !geom->getCosmetic() && !geom->getHlrVisible();
}

int LineLook::drawnStyle(DrawViewPart* view, int index)
{
    // a hidden edge takes the hidden line style whatever its format says
    // (QGIViewPart::drawViewPart)
    return isHiddenEdge(view, index) ? Preferences::HiddenLineStyle()
                                     : of(view, index).getLineNumber();
}

std::string LineLook::cosmeticTag(DrawViewPart* view, int index)
{
    BaseGeomPtr geom = geomOf(view, index);
    return geom && geom->getCosmetic() ? geom->getCosmeticTag() : std::string();
}

std::vector<int> LineLook::switchedOff(DrawViewPart* view)
{
    std::vector<int> off;
    const int count = int(view->getEdgeGeometry().size());
    for (int i = 0; i < count; ++i) {
        if (!of(view, i).m_visible) {
            off.push_back(i);
        }
    }
    return off;
}

void LineLook::Looks::set(DrawViewPart* view, int index, const LineFormat& look)
{
    BaseGeomPtr geom = geomOf(view, index);
    if (!geom) {
        return;
    }
    if (!geom->getCosmetic()) {
        edges[index] = look;
    }
    else if (geom->source() == SourceType::COSEDGE) {
        cosmetics[geom->getCosmeticTag()] = look;
    }
    else if (geom->source() == SourceType::CENTERLINE) {
        centres[geom->getCosmeticTag()] = look;
    }
}

void LineLook::write(DrawViewPart* view, const Looks& looks)
{
    if (!looks.edges.empty()) {
        std::vector<GeomFormat*> formats;
        for (auto gf : view->GeomFormats.getValues()) {
            formats.push_back(gf->clone());
        }
        for (auto& [index, lf] : looks.edges) {
            GeomFormat* found = nullptr;
            for (auto gf : formats) {
                if (gf->m_geomIndex == index) {
                    found = gf;
                    break;
                }
            }
            if (!found) {
                const std::string subName = DrawUtil::makeGeomName("Edge", index);
                found = new GeomFormat(index, lf);
                found->m_geomName = view->getGeometryName(subName);
                found->m_geomSignature = view->geometrySignature(subName);
                formats.push_back(found);
            }
            found->m_format = lf;
            // edited on this edge: the user has seen which edge it is on
            found->m_placedByNumber = false;
        }
        view->GeomFormats.setValues(formats);
        for (auto gf : formats) {
            delete gf;
        }
    }
    if (!looks.cosmetics.empty()) {
        // records of their own, so the step keeps the ones before
        std::vector<CosmeticEdge*> edges;
        for (auto ce : view->CosmeticEdges.getValues()) {
            auto copy = ce->clone();
            auto it = looks.cosmetics.find(ce->getTagAsString());
            if (it != looks.cosmetics.end()) {
                copy->m_format = it->second;
            }
            edges.push_back(copy);
        }
        view->CosmeticEdges.setValues(edges);
    }
    if (!looks.centres.empty()) {
        std::vector<CenterLine*> centres;
        for (auto cl : view->CenterLines.getValues()) {
            auto copy = cl->clone();
            auto it = looks.centres.find(cl->getTagAsString());
            if (it != looks.centres.end()) {
                copy->m_format = it->second;
            }
            centres.push_back(copy);
        }
        view->CenterLines.setValues(centres);
    }
    view->requestPaint();
}

void LineLook::drawSample(QPainter* painter, const QRect& rect, LineGenerator* generator,
                          int lineNumber, const QColor& ink)
{
    QPen pen = generator->getLinePen(lineNumber, 1.0);
    pen.setDashOffset(0.0);
    pen.setCapStyle(Qt::FlatCap);
    pen.setWidthF(1.0);
    pen.setColor(ink);
    painter->setRenderHint(QPainter::Antialiasing, false);
    painter->setPen(pen);
    // two strokes one above the other: a sample that reads at the size of a
    // row, the dashes not stretched
    const int y = rect.center().y();
    painter->drawLine(rect.left(), y, rect.right(), y);
    painter->drawLine(rect.left(), y + 1, rect.right(), y + 1);
}

QColor LineLook::readable(const QColor& first, const QColor& second, const QColor& ground)
{
    auto light = [](const QColor& c) {
        auto part = [](double v) {
            return v <= 0.03928 ? v / 12.92 : std::pow((v + 0.055) / 1.055, 2.4);
        };
        return 0.2126 * part(c.redF()) + 0.7152 * part(c.greenF()) + 0.0722 * part(c.blueF());
    };
    auto contrast = [&](const QColor& c) {
        const double a = light(c);
        const double b = light(ground);
        return (std::max(a, b) + 0.05) / (std::min(a, b) + 0.05);
    };
    constexpr double seen = 3.0;
    return contrast(first) >= seen || contrast(first) >= contrast(second) ? first : second;
}

}  // namespace TechDrawGui
