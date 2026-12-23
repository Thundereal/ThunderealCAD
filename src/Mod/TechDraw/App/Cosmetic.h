/***************************************************************************
 *   Copyright (c) 2019 WandererFan <wandererfan@gmail.com>                *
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

#ifndef TECHDRAW_COSMETIC_H
#define TECHDRAW_COSMETIC_H

#include <QColor>

#include <App/FeaturePython.h>
#include <App/Color.h>
#include <Base/Persistence.h>
#include <Base/Vector3D.h>

#include "Geometry.h"


class TopoDS_Edge;

namespace TechDraw {

/// A cosmetic element's own Python object, made invalid as the element `self`
/// goes: a script that kept it gets ReferenceError instead of reading freed
/// memory (the object holds a raw pointer to the element). Only if it is
/// `self`'s: a copy of an element by value (TaskCenterLine's orig_cl) holds
/// the same object, and its end must leave the element's alone. Released
/// here, under the interpreter's lock
TechDrawExport void releasePythonTwin(Py::Object& twin, const void* self);
class DrawViewPart;


//general purpose line format specifier
class TechDrawExport LineFormat
{
public:
    static constexpr size_t InvalidLine{0};

    LineFormat();
    LineFormat(const int style,
               const double weight,
               const App::Color& color,
               const bool visible);
    ~LineFormat() = default;

    int getStyle() const { return m_style; }
    void setStyle(int style) { m_style = style; }
    double getWidth() const { return m_weight; }
    void setWidth(double width) {m_weight = width; }
    App::Color getColor() const { return m_color; }
    void setColor(App::Color color) { m_color = color; }
    QColor getQColor() const { return m_color.asValue<QColor>(); }
    void setQColor(QColor qColor) { m_color.set(qColor.redF(), qColor.greenF(), qColor.blueF(), qColor.alphaF()); }
    bool getVisible() const { return m_visible; }
    void setVisible(bool viz) { m_visible = viz; }
    int getLineNumber() const { return m_lineNumber; }
    void setLineNumber(int number) { m_lineNumber = number; }

    /// A pen style as a script gives it, with the line that draws it: a line is
    /// drawn by its number in the line standard, and the pen style only when it
    /// has none. \a lineNumber: the line itself, which wins over the style;
    /// InvalidLine, the line the style names (LineGenerator::fromQtStyle).
    void setStyleAndLine(int style, int lineNumber = InvalidLine);
    /// The style and the line number of a Python Format dictionary, each null
    /// when it was not given. A dictionary read, its style changed and set
    /// again still holds the number read: there the style, being what changed,
    /// is what is drawn. With neither, a solid style and the line it had.
    void setStyleAndLineFrom(const int* style, const int* lineNumber);

    int m_style;
    double m_weight;
    App::Color m_color;
    bool m_visible;
    int m_lineNumber {1};

    static double getDefEdgeWidth();
    static App::Color getDefEdgeColor();
    static int getDefEdgeStyle();
    /// The attributes the tools that add a line give it: a new line's until the
    /// user has set others in Select Line Attributes (26.3's name for it).
    static LineFormat& getCurrentLineFormat();

    void dump(const char* title);
    std::string toString() const;
};

//********** CosmeticEdge ******************************************************

class TechDrawExport CosmeticEdge : public Base::Persistence, public TechDraw::BaseGeom
{
    TYPESYSTEM_HEADER_WITH_OVERRIDE();
public:
    CosmeticEdge();
    CosmeticEdge(const TechDraw::BaseGeomPtr* geometry);
    CosmeticEdge(const CosmeticEdge* ce);
    CosmeticEdge(const Base::Vector3d& p1, const Base::Vector3d& p2);
    CosmeticEdge(const TopoDS_Edge& e);
    CosmeticEdge(const TechDraw::BaseGeomPtr g);
    ~CosmeticEdge() override;

    void initialize();
    TopoDS_Edge TopoDS_EdgeFromVectors(const Base::Vector3d& pt1, const Base::Vector3d& pt2);
    TechDraw::BaseGeomPtr scaledGeometry(const double scale);
    TechDraw::BaseGeomPtr scaledAndRotatedGeometry(const double scale, const double rotDegrees);

    static TechDraw::BaseGeomPtr makeCanonicalLine(DrawViewPart* dvp, Base::Vector3d start, Base::Vector3d end);
    std::string toString() const override;
    void dump(const char* title) const;

    // Persistence implementer ---------------------
    unsigned int getMemSize() const override;
    void Save(Base::Writer &/*writer*/) const override;
    void Restore(Base::XMLReader &/*reader*/) override;

    PyObject *getPyObject() override;
    CosmeticEdge* copy() const;
    CosmeticEdge* clone() const;

    Base::Vector3d permaStart;         //persistent unscaled start/end points in View coords
    Base::Vector3d permaEnd;
    double permaRadius;
//    void unscaleEnds(double scale);
    TechDraw::BaseGeomPtr m_geometry;
    LineFormat m_format;

    /// Its id in its view: a number its view gave it, or the tag an older
    /// file saved (CosmeticExtension::assignIds)
    std::string getTag() const;
    std::string getTagAsString() const override;
    /// The id, and the cosmetic tag of its geometry with it
    void setTag(const std::string& id);

protected:
    //Uniqueness
    void createNewTag();
    void assignTag(const TechDraw::CosmeticEdge* ce);
    std::string tag;

    Py::Object PythonObject;

};

//********** GeomFormat ********************************************************

// format specifier for geometric edges (Edge5)
class TechDrawExport GeomFormat: public Base::Persistence
{
    TYPESYSTEM_HEADER_WITH_OVERRIDE();

public:
    GeomFormat();
    explicit GeomFormat(const TechDraw::GeomFormat* gf);
    GeomFormat(const int idx,
               const LineFormat& fmt);
    ~GeomFormat() override;

    // Persistence implementer ---------------------
    unsigned int getMemSize() const override;
    void Save(Base::Writer &/*writer*/) const override;
    void Restore(Base::XMLReader &/*reader*/) override;

    PyObject *getPyObject() override;
    GeomFormat* copy() const;
    GeomFormat* clone() const;

    std::string toString() const;
    void dump(const char* title) const;

    //std::string linkTag;
    int m_geomIndex;            //connection to edgeGeom
    //! the name the edge m_geomIndex points at carried when the format was
    //! applied.  The index moves whenever the projection gains or loses an
    //! edge; the name does not.  Empty in a document written before names
    //! existed, and kept up to date by
    //! CosmeticExtension::syncGeomFormatNames.
    std::string m_geomName;
    //! what that edge is apart from its number and its name
    //! (DrawViewPart::geometrySignature()): what the format is found again
    //! by. A name alone moves nothing, and the number alone keeps nothing
    //! (CosmeticExtension::syncGeomFormatNames; docs/TechDrawErrors.md 4).
    //! Empty in a document written before it was kept, until the view's
    //! first making records it.
    std::string m_geomSignature;
    //! the number it had when its edge was last in the drawing, while it is
    //! inactive (m_geomIndex < 0): for what is said of it. -1 otherwise.
    int m_lostIndex {-1};
    //! of an inactive format, which: stale -- one that has never been on an
    //! edge of this drawing (no geometry kept, and no projected edge at its
    //! number: past the view's edges, a cosmetic edge or a centre line
    //! there), so nothing was ever drawn with it and the view is not wrong;
    //! or lost -- one whose edge went. Not saved: each making says it again.
    bool m_stale {false};
    //! of an inactive format, why: "Edge59 is past the view's 38 edges".
    //! Empty of an active one. Not saved.
    std::string m_whyInactive;
    //! that a stale format was said in the log (once a session)
    bool m_staleSaid {false};
    //! put on the edge at its number with nothing to check it by: an
    //! older file's format, on a view that had nothing drawn when the file
    //! was opened, at its first making that drew (CosmeticExtension::
    //! syncGeomFormatNames). Saved; cleared when the format is edited or
    //! put on another edge
    bool m_placedByNumber {false};
    //! whether it is on an edge of the drawing. An inactive one is applied
    //! to no edge; it keeps its name and signature, is searched for at each
    //! making and comes back when its edge does.
    bool isActive() const { return m_geomIndex >= 0; }
    LineFormat m_format;

    //Uniqueness
    boost::uuids::uuid getTag() const;
    virtual std::string getTagAsString() const;

    /// How many GeomFormat objects are alive in the process: a test and
    /// diagnostics aid (who owns a restored format, and does it go), not
    /// anything a document or a user setting reads.
    static long liveCount();

protected:
    void createNewTag();
    void assignTag(const TechDraw::GeomFormat* gf);

    boost::uuids::uuid tag;
    Py::Object PythonObject;

private:
    // counts the object in and out whatever constructor made it, the
    // implicit copy included
    struct TechDrawExport LiveCounter
    {
        LiveCounter();
        LiveCounter(const LiveCounter&);
        LiveCounter& operator=(const LiveCounter&) { return *this; }
        ~LiveCounter();
    };
    LiveCounter liveCounter;
};

} //end namespace TechDraw

#endif //TECHDRAW_COSMETIC_H
