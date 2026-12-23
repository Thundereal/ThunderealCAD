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

#ifndef DRAWINGGUI_QGRAPHICSITEMVIEWPART_H
#define DRAWINGGUI_QGRAPHICSITEMVIEWPART_H

#include <map>
#include <set>
#include <unordered_map>
#include <Mod/TechDraw/TechDrawGlobal.h>

#include <Mod/TechDraw/App/Geometry.h>
#include <Mod/TechDraw/App/HatchLine.h>
#include <Mod/TechDraw/App/LineGenerator.h>

#include <QPainter>
#include <QStyleOptionGraphicsItem>

#include "QGIView.h"


namespace TechDraw {
class DrawViewPart;
class DrawViewSection;
class DrawHatch;
class DrawGeomHatch;
class DrawViewDetail;
class DrawView;
class LineFormat;
class LineGenerator;
}

namespace TechDrawGui
{
class QGIFace;
class QGIEdge;
class QGIHighlight;
class PathBuilder;
class QGCustomImage;

class TechDrawGuiExport QGIViewPart : public QGIView
{
public:

    explicit QGIViewPart();
    ~QGIViewPart() override;

    /// Every part view that exists, on any page: what the page looks
    /// through for the view the pointer is in (QGVPage::aimAt), without
    /// walking all the scene's items at each move
    static const std::set<QGIViewPart*>& all();

    enum {Type = QGraphicsItem::UserType + 102};
    int type() const override { return Type;}
    void paint( QPainter * painter,
                        const QStyleOptionGraphicsItem * option,
                        QWidget * widget = nullptr ) override;


    void toggleCache(bool state) override;
    void toggleCosmeticLines(bool state);
    void setViewPartFeature(TechDraw::DrawViewPart *obj);
    void updateView(bool update = false) override;
    void tidy();
    QRectF boundingRect() const override;
    /// A click on the empty inside goes through (entry 149)
    bool passesClicks() const override { return true; }

    virtual void drawAllFaces();
    virtual void drawAllEdges();
    virtual void drawAllVertexes();
    /// The frame, and with the page's frames hidden the dots and centre
    /// marks that come and go with it (a view with something of it
    /// selected shows them, register 373): those items only, made again
    /// only when its frame state is not the one they were made for
    void drawBorder() override;
    virtual void drawShadedUnderlay();
    //! whether the shaded raster underlay is active on this view
    bool hasShadedUnderlay() const { return m_underlay != nullptr; }

    bool showThisEdge(TechDraw::BaseGeomPtr geom);

    virtual void drawAllSectionLines();
    virtual void drawBreakLines();
    virtual void drawSectionLine(TechDraw::DrawViewSection* s, bool b);
    virtual void drawComplexSectionLine(TechDraw::DrawViewSection* viewSection, bool b);
    virtual void drawCenterLines(bool b);
    virtual void drawAllHighlights();
    virtual void drawHighlight(TechDraw::DrawViewDetail* viewDetail, bool b);
    virtual void drawMatting();
    bool showSection;

    void draw() override;
    void rotateView() override;

    const std::vector<QGIFace*> &getHatchedFaces(const App::DocumentObject *obj);

    static QPainterPath geomToPainterPath(TechDraw::BaseGeomPtr baseGeom, double rotation = 0.0);
    /// Helper for pathArc()
    /*!
     * x_axis_rotation is in radian
     */
    static void pathArcSegment(QPainterPath &path, double xc, double yc, double th0,
                        double th1, double rx, double ry, double xAxisRotation);

    /// Draws an arc using QPainterPath path
    /*!
     * x_axis_rotation is in radian
     */
    static void pathArc(QPainterPath &path, double rx, double ry, double x_axis_rotation,
                                     bool large_arc_flag, bool sweep_flag,
                                     double x, double y,
                                     double curx, double cury);

    bool getGroupSelection() override;
    void setGroupSelection(bool isSelected) override;
    void setGroupSelection(bool isSelected, const std::vector<std::string> &subNames) override;

    virtual QGraphicsItem *getQGISubItemByName(const std::string &subName) const;

protected:
    QPainterPath drawPainterPath(TechDraw::BaseGeomPtr baseGeom) const;
    void drawViewPart();
    QGIFace* drawFace(TechDraw::FacePtr f, int idx);

    QVariant itemChange(GraphicsItemChange change, const QVariant &value) override;

    TechDraw::DrawHatch* faceIsHatched(int i, const std::vector<TechDraw::DrawHatch*> &hatchObjs) const;
    TechDraw::DrawGeomHatch* faceIsGeomHatched(int i, const std::vector<TechDraw::DrawGeomHatch*> &geomObjs) const;
    void dumpPath(const char* text, QPainterPath path);
    void removePrimitives();
    void removeDecorations();
    /// After a redraw, selects the new items of what Gui::Selection holds of this view
    void selectWhatSelectionHolds();
    bool prefFaceEdges();
    bool prefPrintCenters();

    bool formatGeomFromCosmetic(std::string cTag, QGIEdge* item, const TechDraw::BaseGeomPtr& geom);
    bool formatGeomFromCenterLine(std::string cTag, QGIEdge* item, const TechDraw::BaseGeomPtr& geom);
    //! the pen of a cosmetic line or a centre line; a centre line's dashes laid out
    //! from its middle (LineGenerator::layCentreLine())
    QPen linePenOf(const TechDraw::LineFormat& format, double width, const TechDraw::BaseGeomPtr& geom);

    bool vertexMade();
    bool vertexShown();
    bool centerMarkMade();
    bool centerMarkShown();

private:
    /// The frame state the dots and centre marks were made for; -1 none
    int m_vertexFrames = -1;
    QList<QGraphicsItem*> deleteItems;
    QGCustomImage* m_underlay = nullptr;
    std::unordered_map<const App::DocumentObject*, std::vector<QGIFace*>> m_hatchedFaces;
    /// Each hatch's region as last drawn while it was in order, by the
    /// hatch's name: what it is drawn as, in the error colour, while its
    /// face reference is in error -- never the face that has its old number
    /// now (register 681). For the session: a file opened already broken has
    /// none, and such a hatch draws nothing on the page.
    struct LastHatchRegion
    {
        TechDraw::FacePtr face;
        std::vector<TechDraw::LineSet> lineSets;
    };
    std::map<std::string, LastHatchRegion> m_lastHatchRegion;
    /// The index of a face drawn for a hatch's last good region: no face of
    /// the view (-1 is a section's cut face)
    static constexpr int ErrorRegionIndex = -2;
    /// A face of a hatch in error: its last good region, or the guess its
    /// edit shows, in the error colour, with the reason as its tool tip
    void markHatchError(QGIFace* face, const App::DocumentObject* hatch) const;
    PathBuilder* m_pathBuilder;
    TechDraw::LineGenerator* m_dashedLineGenerator;
    /// A draw skipped for a restoring document asked to be done once the
    /// restore is over (draw()); asked once until a draw is done
    bool m_paintAskedOnceRestored = false;

};

} // namespace

#endif // DRAWINGGUI_QGRAPHICSITEMVIEWPART_H
