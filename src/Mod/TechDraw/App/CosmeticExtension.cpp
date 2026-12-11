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

#include "PreCompiled.h"

#include <algorithm>
#include <cctype>
#include <set>

#include <QCoreApplication>
#include <QStringList>

#include <Base/Console.h>
#include <App/Document.h>

#include "CenterLine.h"
#include "CosmeticExtension.h"
#include "CosmeticExtensionPy.h"
#include "Cosmetic.h"
#include "DrawUtil.h"
#include "DrawViewPart.h"
#include "GeometryObject.h"

using namespace TechDraw;
using namespace std;
using DU = DrawUtil;

EXTENSION_PROPERTY_SOURCE(TechDraw::CosmeticExtension, App::DocumentObjectExtension)

CosmeticExtension::CosmeticExtension()
{
    static const char *cgroup = "Cosmetics";

    EXTENSION_ADD_PROPERTY_TYPE(CosmeticVertexes, (nullptr), cgroup, App::Prop_None, "CosmeticVertex Save/Restore");
    EXTENSION_ADD_PROPERTY_TYPE(CosmeticEdges, (nullptr), cgroup, App::Prop_None, "CosmeticEdge Save/Restore");
    EXTENSION_ADD_PROPERTY_TYPE(CenterLines ,(nullptr), cgroup, App::Prop_None, "Geometry format Save/Restore");
    EXTENSION_ADD_PROPERTY_TYPE(GeomFormats ,(nullptr), cgroup, App::Prop_None, "Geometry format Save/Restore");

    initExtensionType(CosmeticExtension::getExtensionClassTypeId());
}

CosmeticExtension::~CosmeticExtension()
{
    // do not free memory here as the destruction of the properties will
    // delete any entries.
}

/// get a pointer to the parent view
TechDraw::DrawViewPart*  CosmeticExtension::getOwner()
{
    return static_cast<TechDraw::DrawViewPart*>(getExtendedObject());
}

//==============================================================================
//CosmeticVertex x, y are stored as unscaled, but mirrored (inverted Y) values.
//if you are creating a CV based on calculations of scaled geometry, you need to
//unscale x, y before creation.
//if you are creating a CV based on calculations of mirrored geometry, you need to
//mirror again before creation.

// this is never called!
/// remove all the cosmetic vertices in the property list
void CosmeticExtension::clearCosmeticVertexes()
{
    std::vector<TechDraw::CosmeticVertex*> cVerts = CosmeticVertexes.getValues();
    std::vector<CosmeticVertex*> noVerts;
    // set first, deleted after: the transaction copies the list as it is
    // set, and a record deleted before would be copied deleted (389)
    CosmeticVertexes.setValues(noVerts);
    for (auto& vert : cVerts) {
        delete vert;
    }
}

/// add the cosmetic verts in the property list to view's vertex geometry list
void CosmeticExtension::addCosmeticVertexesToGeom()
{
//    Base::Console().Message("CE::addCosmeticVertexesToGeom()\n");
    const std::vector<TechDraw::CosmeticVertex*> cVerts = CosmeticVertexes.getValues();
    for (auto& cv : cVerts) {
        double scale = getOwner()->getScale();
        double rotDegrees = getOwner()->Rotation.getValue();
        Base::Vector3d cvPosition = cv->rotatedAndScaled(scale, rotDegrees);
        int iGV = getOwner()->getGeometryObject()->addCosmeticVertex(cvPosition, cv->getTagAsString());
        cv->linkGeom = iGV;
    }
}

/// add a single cosmetic vertex in the property list to the view's vertex geometry list
int CosmeticExtension::add1CVToGV(const std::string& tag)
{
//    Base::Console().Message("CE::add1CVToGV(%s)\n", tag.c_str());
    TechDraw::CosmeticVertex* cv = getCosmeticVertex(tag);
    if (!cv) {
        Base::Console().Message("CE::add1CVToGV - cv %s not found\n", tag.c_str());
        return 0;
    }
    double scale = getOwner()->getScale();
    double rotDegrees = getOwner()->Rotation.getValue();
    Base::Vector3d cvPosition = cv->rotatedAndScaled(scale, rotDegrees);
    int iGV = getOwner()->getGeometryObject()->addCosmeticVertex(cvPosition, cv->getTagAsString());
    cv->linkGeom = iGV;
    return iGV;
}

/// update the parent view's vertex geometry with all the cosmetic vertices in the list property
void CosmeticExtension::refreshCVGeoms()
{
    //    Base::Console().Message("CE::refreshCVGeoms()\n");

    std::vector<TechDraw::VertexPtr> gVerts = getOwner()->getVertexGeometry();
    std::vector<TechDraw::VertexPtr> newGVerts;
    for (auto& gv : gVerts) {
        if (gv->getCosmeticTag().empty()) {//keep only non-cv vertices
            newGVerts.push_back(gv);
        }
    }
    getOwner()->getGeometryObject()->setVertexGeometry(newGVerts);
    addCosmeticVertexesToGeom();
}

//what is the CV's position in the big geometry q
/// find the position of a cosmetic vertex with the given tag in the parent view's geometry list
int CosmeticExtension::getCVIndex(const std::string& tag)
{
    //    Base::Console().Message("CE::getCVIndex(%s)\n", tag.c_str());
    std::vector<TechDraw::VertexPtr> gVerts = getOwner()->getVertexGeometry();
    std::vector<TechDraw::CosmeticVertex*> cVerts = CosmeticVertexes.getValues();

    int i = 0;
    for (auto& gv : gVerts) {
        if (gv->getCosmeticTag() == tag) {
            return i;
        }
        i++;
    }

    // Nothing found
    int base = gVerts.size();
    i = 0;
    for (auto& cv : cVerts) {
        //        Base::Console().Message("CE::getCVIndex - cv tag: %s\n",
        //                                cv->getTagAsString().c_str());
        if (cv->getTagAsString() == tag) {
            return base + i;
        }
        i++;
    }

    //    Base::Console().Message("CE::getCVIndex - returns: %d\n", result);
    return -1;
}

/// adds a cosmetic vertex to the property list.  does not add to display geometry until dvp executes.
/// returns unique CV id
std::string CosmeticExtension::addCosmeticVertex(const Base::Vector3d& pos)
{
//    Base::Console().Message("CEx::addCosmeticVertex(%s)\n",
//                             DrawUtil::formatVector(pos).c_str());
    std::vector<CosmeticVertex*> verts = CosmeticVertexes.getValues();
    Base::Vector3d tempPos = DrawUtil::invertY(pos);
    TechDraw::CosmeticVertex* cv = new TechDraw::CosmeticVertex(tempPos);
    verts.push_back(cv);
    CosmeticVertexes.setValues(verts);
    std::string result = cv->getTagAsString();
    return result;
}

/// retrieve a cosmetic vertex by unique id
TechDraw::CosmeticVertex* CosmeticExtension::getCosmeticVertex(const std::string& tagString) const
{
//    Base::Console().Message("CEx::getCosmeticVertex(%s)\n", tagString.c_str());
    const std::vector<TechDraw::CosmeticVertex*> verts = CosmeticVertexes.getValues();
    for (auto& cv: verts) {
        std::string cvTag = cv->getTagAsString();
        if (cvTag == tagString) {
            return cv;
        }
    }
    return nullptr;
}

/// retrieve a cosmetic vertex by selection name (Vertex5)
/// used when selecting
TechDraw::CosmeticVertex* CosmeticExtension::getCosmeticVertexBySelection(const std::string& name) const
{
//    Base::Console().Message("CEx::getCVBySelection(%s)\n", name.c_str());
    App::DocumentObject* extObj = const_cast<App::DocumentObject*> (getExtendedObject());
    TechDraw::DrawViewPart* dvp = dynamic_cast<TechDraw::DrawViewPart*>(extObj);
    if (!dvp) {
        return nullptr;
    }
    int idx = DrawUtil::getIndexFromName(name);
    TechDraw::VertexPtr v = dvp->getProjVertexByIndex(idx);
    if (!v || v->getCosmeticTag().empty()) {
        return nullptr;
    }
    return getCosmeticVertex(v->getCosmeticTag());
}

/// retrieve a cosmetic vertex by index (the 5 in Vertex5)
TechDraw::CosmeticVertex* CosmeticExtension::getCosmeticVertexBySelection(const int i) const
{
//    Base::Console().Message("CEx::getCVBySelection(%d)\n", i);
    std::stringstream ss;
    ss << "Vertex" << i;
    std::string vName = ss.str();
    return getCosmeticVertexBySelection(vName);
}

/// remove the cosmetic vertex with the given tag from the list property
void CosmeticExtension::removeCosmeticVertex(const std::string& delTag)
{
//    Base::Console().Message("DVP::removeCV(%s)\n", delTag.c_str());
    std::vector<CosmeticVertex*> cVerts = CosmeticVertexes.getValues();
    std::vector<CosmeticVertex*> gone;
    std::vector<CosmeticVertex*> newVerts;
    for (auto& cv: cVerts) {
        if (cv->getTagAsString() == delTag)  {
            gone.push_back(cv);
        } else {
            newVerts.push_back(cv);
        }
    }
    // set first, deleted after: the transaction copies the list as it is
    // set, and a record deleted before would be copied deleted (389)
    CosmeticVertexes.setValues(newVerts);
    for (auto& cv : gone) {
        delete cv;
    }
}

/// remove the cosmetic vertices with the given tags from the list property
void CosmeticExtension::removeCosmeticVertex(const std::vector<std::string>& delTags)
{
    for (auto& t: delTags) {
        removeCosmeticVertex(t);
    }
}

//********** Cosmetic Edge *****************************************************

// this is never called!
/// remove all the cosmetic edges for this view
void CosmeticExtension::clearCosmeticEdges()
{
    std::vector<TechDraw::CosmeticEdge*> cEdges = CosmeticEdges.getValues();
    std::vector<CosmeticEdge*> noEdges;
    // set first, deleted after: the transaction copies the list as it is
    // set, and a record deleted before would be copied deleted (389)
    CosmeticEdges.setValues(noEdges);
    for (auto& edge : cEdges) {
        delete edge;
    }
}

/// add the cosmetic edges to geometry edge list
void CosmeticExtension::addCosmeticEdgesToGeom()
{
//    Base::Console().Message("CEx::addCosmeticEdgesToGeom()\n");
    const std::vector<TechDraw::CosmeticEdge*> cEdges = CosmeticEdges.getValues();
    for (auto& ce : cEdges) {
        double scale = getOwner()->getScale();
        double rotDegrees = getOwner()->Rotation.getValue();
        TechDraw::BaseGeomPtr scaledGeom = ce->scaledAndRotatedGeometry(scale, rotDegrees);
        if (!scaledGeom)
            continue;
        //        int iGE =
        getOwner()->getGeometryObject()->addCosmeticEdge(scaledGeom, ce->getTagAsString());
    }
}

/// add a single cosmetic edge to the geometry edge list
int CosmeticExtension::add1CEToGE(const std::string& tag)
{
    //    Base::Console().Message("CEx::add1CEToGE(%s) 2\n", tag.c_str());
    TechDraw::CosmeticEdge* ce = getCosmeticEdge(tag);
    if (!ce) {
        Base::Console().Message("CEx::add1CEToGE 2 - ce %s not found\n", tag.c_str());
        return -1;
    }
    double scale = getOwner()->getScale();
    double rotDegrees = getOwner()->Rotation.getValue();
    TechDraw::BaseGeomPtr scaledGeom = ce->scaledAndRotatedGeometry(scale, rotDegrees);
    int iGE = getOwner()->getGeometryObject()->addCosmeticEdge(scaledGeom, tag);

    return iGE;
}

/// update Edge geometry with current CE's
void CosmeticExtension::refreshCEGeoms()
{
    //    Base::Console().Message("CEx::refreshCEGeoms()\n");
    std::vector<TechDraw::BaseGeomPtr> gEdges = getOwner()->getEdgeGeometry();
    std::vector<TechDraw::BaseGeomPtr> oldGEdges;
    for (auto& ge : gEdges) {
        if (ge->source() != SourceType::COSEDGE) {
            oldGEdges.push_back(ge);
        }
    }
    getOwner()->getGeometryObject()->setEdgeGeometry(oldGEdges);
    addCosmeticEdgesToGeom();
}

/// adds a new cosmetic edge to the list property.  does not add to display geometry until dvp executes.
/// returns unique CE id
std::string CosmeticExtension::addCosmeticEdge(Base::Vector3d start,
                                               Base::Vector3d end)
{
//    Base::Console().Message("CEx::addCosmeticEdge(s, e)\n");
    std::vector<CosmeticEdge*> edges = CosmeticEdges.getValues();
    TechDraw::CosmeticEdge* ce = new TechDraw::CosmeticEdge(start, end);
    edges.push_back(ce);
    CosmeticEdges.setValues(edges);
    return ce->getTagAsString();
}

/// adds a new cosmetic edge to the list property.  does not add to display geometry until dvp executes.
/// returns unique CE id
std::string CosmeticExtension::addCosmeticEdge(TechDraw::BaseGeomPtr bg)
{
//    Base::Console().Message("CEx::addCosmeticEdge(bg: %X)\n", bg);
    std::vector<CosmeticEdge*> edges = CosmeticEdges.getValues();
    TechDraw::CosmeticEdge* ce = new TechDraw::CosmeticEdge(bg);
    edges.push_back(ce);
    CosmeticEdges.setValues(edges);
    return ce->getTagAsString();
}

/// retrieve a CE by unique id
TechDraw::CosmeticEdge* CosmeticExtension::getCosmeticEdge(const std::string& tagString) const
{
//    Base::Console().Message("CEx::getCosmeticEdge(%s)\n", tagString.c_str());
    const std::vector<TechDraw::CosmeticEdge*> edges = CosmeticEdges.getValues();
    for (auto& ce: edges) {
        std::string ceTag = ce->getTagAsString();
        if (ceTag == tagString) {
            return ce;
        }
    }

    // None found
//    Base::Console().Message("CEx::getCosmeticEdge - CE for tag: %s not found.\n", tagString.c_str());
    return nullptr;
}

/// find the cosmetic edge corresponding to selection name (Edge5)
/// used when selecting
TechDraw::CosmeticEdge* CosmeticExtension::getCosmeticEdgeBySelection(const std::string& name) const
{
//    Base::Console().Message("CEx::getCEBySelection(%s)\n", name.c_str());
    App::DocumentObject* extObj = const_cast<App::DocumentObject*> (getExtendedObject());
    TechDraw::DrawViewPart* dvp = dynamic_cast<TechDraw::DrawViewPart*>(extObj);
    if (!dvp) {
        return nullptr;
    }
    int idx = DrawUtil::getIndexFromName(name);
    TechDraw::BaseGeomPtr base = dvp->getGeomByIndex(idx);
    // a cosmetic edge's own geometry: a centre line's is not one (371)
    if (!base || base->source() != SourceType::COSEDGE || base->getCosmeticTag().empty()) {
        return nullptr;
    }

    return getCosmeticEdge(base->getCosmeticTag());
}

/// find the cosmetic edge corresponding to the input parameter (the 5 in Edge5)
TechDraw::CosmeticEdge* CosmeticExtension::getCosmeticEdgeBySelection(int i) const
{
//    Base::Console().Message("CEx::getCEBySelection(%d)\n", i);
    std::stringstream edgeName;
    edgeName << "Edge" << i;
    return getCosmeticEdgeBySelection(edgeName.str());
}

/// remove the cosmetic edge with the given tag from the list property
void CosmeticExtension::removeCosmeticEdge(const std::string& delTag)
{
//    Base::Console().Message("DVP::removeCE(%s)\n", delTag.c_str());
    std::vector<CosmeticEdge*> cEdges = CosmeticEdges.getValues();
    std::vector<CosmeticEdge*> gone;
    std::vector<CosmeticEdge*> newEdges;
    for (auto& ce: cEdges) {
        if (ce->getTagAsString() == delTag)  {
            gone.push_back(ce);
        } else {
            newEdges.push_back(ce);
        }
    }
    // set first, deleted after: the transaction copies the list as it is
    // set, and a record deleted before would be copied deleted (389)
    CosmeticEdges.setValues(newEdges);
    for (auto& ce : gone) {
        delete ce;
    }
}


/// remove the cosmetic edges with the given tags from the list property
void CosmeticExtension::removeCosmeticEdge(const std::vector<std::string>& delTags)
{
    for (auto& t: delTags) {
        removeCosmeticEdge(t);
    }
}

//********** Center Line *******************************************************

// this is never called!
void CosmeticExtension::clearCenterLines()
{
    std::vector<TechDraw::CenterLine*> cLines = CenterLines.getValues();
    std::vector<CenterLine*> noLines;
    // set first, deleted after: the transaction copies the list as it is
    // set, and a record deleted before would be copied deleted (389)
    CenterLines.setValues(noLines);
    for (auto& line : cLines) {
        delete line;
    }
}

int CosmeticExtension::add1CLToGE(const std::string& tag)
{
    //    Base::Console().Message("CEx::add1CLToGE(%s) 2\n", tag.c_str());
    TechDraw::CenterLine* cl = getCenterLine(tag);
    if (!cl) {
//        Base::Console().Message("CEx::add1CLToGE 2 - cl %s not found\n", tag.c_str());
        return -1;
    }
    TechDraw::BaseGeomPtr scaledGeom = cl->scaledAndRotatedGeometry(getOwner());
//    TechDraw::BaseGeomPtr scaledGeom = cl->scaledGeometry(getOwner());
    int iGE = getOwner()->getGeometryObject()->addCenterLine(scaledGeom, tag);

    return iGE;
}

//update Edge geometry with current CL's
void CosmeticExtension::refreshCLGeoms()
{
    //    Base::Console().Message("CE::refreshCLGeoms()\n");
    std::vector<TechDraw::BaseGeomPtr> gEdges = getOwner()->getEdgeGeometry();
    std::vector<TechDraw::BaseGeomPtr> newGEdges;
    for (auto& ge : gEdges) {
        if (ge->source() != SourceType::CENTERLINE) {
            newGEdges.push_back(ge);
        }
    }
    getOwner()->getGeometryObject()->setEdgeGeometry(newGEdges);
    addCenterLinesToGeom();
}

//! Keep each format override on the edge it was applied to -- found again
//! by the edge's GEOMETRY (docs/TechDrawErrors.md 4; the reporter's ruling of
//! 2026-11-26 for dimensions, here for formats). Per format:
//!  1. the edge that carries its name, if it has its geometry: taken;
//!  2. else the edge at its number, if it has its geometry: kept;
//!  3. else the one projected edge that has its geometry: taken;
//!  4. else, if its name still names the edge at its number and is a name
//!     that follows its element (DrawViewPart::nameFollowsItsElement): the
//!     model changed that edge; kept;
//!  5. else it is INACTIVE: on no edge, its name and geometry kept as they
//!     were, and said. It is searched again at each making.
//! The name and the geometry are recorded only from an edge a rung took the
//! format to -- never from whatever edge has its number now, which is how a
//! format came to hide an edge it was not made on, and to carry that edge's
//! name from then on.
//! A format with no geometry kept (a document written before, or one put on
//! an edge by hand) records it from the edge at its number, once: at the
//! first making after a restore the drawing is the saved one, in the saved
//! order. Where the name it kept is not that edge's, the order is not the
//! saved one, and it is inactive rather than recorded from a stranger.
void CosmeticExtension::syncGeomFormatNames()
{
    auto dvp = dynamic_cast<TechDraw::DrawViewPart*>(getExtendedObject());
    if (!dvp) {
        return;
    }
    const BaseGeomPtrVector edges = dvp->getEdgeGeometry();
    if (edges.empty()) {
        // nothing drawn: nothing to find anything on, and nothing lost
        dvp->noteDrawing(false);
        return;
    }
    // a view that had nothing drawn when its file was opened: its first
    // drawing is not the one the formats were saved with, and a format kept
    // by its number alone has nothing to tell its edge by. Placed at its
    // number all the same -- where the view is put back as it was, they are
    // right -- and said (docs/TechDrawErrors.md 4, "Placed by number")
    const bool byNumberOnly = dvp->drewNothingSinceOpen();
    int placed = 0;
    // an edge of the projection, not a cosmetic edge or a centre line (they
    // keep their format in themselves)
    auto projected = [&edges](int index) {
        return index >= 0 && index < int(edges.size()) && edges.at(index)
            && edges.at(index)->source() == SourceType::GEOM;
    };
    auto subNameOf = [](int index) { return DrawUtil::makeGeomName("Edge", index); };
    auto has = [dvp, &projected, &subNameOf](int index, const std::string& signature) {
        return projected(index) && !signature.empty()
            && dvp->signatureMatches(dvp->geometrySignature(subNameOf(index)), signature);
    };

    // where an inactive format's number is now, for what is said of it. The
    // view's edges are its projected ones, then its cosmetic edges, then its
    // centre lines; at a making the last two are added after this, so where
    // the list stops short they are counted from the view.
    int projectedCount = 0;
    for (auto& edge : edges) {
        if (edge && edge->source() == SourceType::GEOM) {
            projectedCount++;
        }
    }
    const int cosmeticEnd = projectedCount + int(CosmeticEdges.getValues().size());
    const int allEdges = cosmeticEnd + int(CenterLines.getValues().size());
    auto whereIs = [&edges, &subNameOf, cosmeticEnd, allEdges](int index) {
        const QString name = QString::fromStdString(subNameOf(index));
        if (index < 0) {
            return QCoreApplication::translate("TechDraw", "an edge");
        }
        int source = -1;
        if (index < int(edges.size()) && edges.at(index)) {
            source = edges.at(index)->source();
        }
        else if (index < cosmeticEnd) {
            source = SourceType::COSEDGE;
        }
        else if (index < allEdges) {
            source = SourceType::CENTERLINE;
        }
        if (source == SourceType::COSEDGE) {
            return QCoreApplication::translate("TechDraw", "%1 is a cosmetic edge").arg(name);
        }
        if (source == SourceType::CENTERLINE) {
            return QCoreApplication::translate("TechDraw", "%1 is a centre line").arg(name);
        }
        if (source < 0) {
            return QCoreApplication::translate("TechDraw", "%1 is past the view's %2 edges")
                .arg(name)
                .arg(std::max(allEdges, int(edges.size())));
        }
        return QCoreApplication::translate("TechDraw", "%1 is another edge now").arg(name);
    };

    QStringList lost;
    QStringList stale;
    for (auto& gf : GeomFormats.getValues()) {
        if (!gf) {
            continue;
        }
        const int current = gf->m_geomIndex;
        int byName = -1;
        if (!gf->m_geomName.empty()) {
            std::string found = dvp->getGeometryReference(gf->m_geomName);
            if (!found.empty()) {
                byName = DrawUtil::getIndexFromName(found);
            }
        }

        int taken = -1;
        if (gf->m_geomSignature.empty()) {
            // nothing kept to find it by: the edge at its number, where
            // nothing says the drawing is not the one it was saved with
            if (projected(current) && (gf->m_geomName.empty() || byName == current)) {
                taken = current;
                if (byNumberOnly) {
                    gf->m_placedByNumber = true;
                    placed++;
                }
            }
        }
        else if (has(byName, gf->m_geomSignature)) {
            taken = byName;
        }
        else if (has(current, gf->m_geomSignature)) {
            taken = current;
        }
        else {
            int only = -1;
            int count = 0;
            for (int i = 0; i < int(edges.size()); i++) {
                if (has(i, gf->m_geomSignature)) {
                    only = i;
                    count++;
                }
            }
            if (count == 1) {
                taken = only;
            }
            else if (projected(current) && byName == current
                     && TechDraw::DrawViewPart::nameFollowsItsElement(gf->m_geomName)) {
                taken = current;
            }
        }

        if (taken < 0) {
            if (current >= 0) {
                gf->m_lostIndex = current;
                gf->m_geomIndex = -1;
            }
            const QString why = whereIs(gf->m_lostIndex);
            gf->m_whyInactive = why.toStdString();
            // never on an edge of this drawing: nothing kept of an edge, and
            // no projected edge where its number points (an older file's
            // format past the view's edges, or on a cosmetic edge or centre
            // line, which a format never styled). Nothing was drawn with it,
            // so the view is not wrong: said once in the log, not on the view.
            // Kept inactive all the same, so that it lands on no edge that
            // comes to have its number.
            gf->m_stale = gf->m_geomSignature.empty()
                && (gf->m_geomName.empty() || !projected(gf->m_lostIndex));
            if (!gf->m_stale) {
                lost << why;
            }
            else if (!gf->m_staleSaid) {
                gf->m_staleSaid = true;
                stale << why;
            }
            continue;
        }
        gf->m_geomIndex = taken;
        gf->m_lostIndex = -1;
        gf->m_stale = false;
        gf->m_whyInactive.clear();
        std::string name = dvp->getGeometryName(subNameOf(taken));
        if (!name.empty()) {
            gf->m_geomName = name;
        }
        std::string signature = dvp->geometrySignature(subNameOf(taken));
        if (!signature.empty()) {
            gf->m_geomSignature = signature;
        }
    }

    if (!lost.isEmpty()) {
        dvp->reportLateWarning(QCoreApplication::translate(
            "TechDraw", "%n line format(s) are not applied: the edge each was made on is "
                        "not in the drawing now (%1). They are kept, and come back "
                        "with their edges", nullptr, int(lost.size()))
            .arg(lost.join(QStringLiteral("; "))).toStdString());
    }
    dvp->noteDrawing(true);
    if (placed > 0) {
        dvp->reportLateWarning(QCoreApplication::translate(
            "TechDraw", "%n line format(s) of this view were placed by their numbers alone: "
                        "the view had nothing drawn when the file was opened, so nothing "
                        "could tell which edges they were made on. Check them",
            nullptr, placed).toStdString());
    }
    if (!stale.isEmpty()) {
        Base::Console().Log("%s: %d line format(s) never had an edge in this drawing, and "
                            "are applied to none: %s\n",
                            dvp->getNameInDocument(), int(stale.size()),
                            stale.join(QStringLiteral("; ")).toStdString().c_str());
    }
}

//add the center lines to geometry Edges list
void CosmeticExtension::addCenterLinesToGeom()
{
    //   Base::Console().Message("CE::addCenterLinesToGeom()\n");
    const std::vector<TechDraw::CenterLine*> lines = CenterLines.getValues();
    for (auto& cl : lines) {
        //a centre line is built from faces, edges and vertices of the
        //projection, all of them numbered; put the references back on the
        //elements that carry their names before the line is rebuilt
        cl->fixByName(getOwner());
        cl->updateSavedNames(getOwner());
        // one its name has left, its geometry no help: left, and said, for
        // the user's edit of the centre line to settle
        std::string why = cl->whyNameMoved();
        if (!why.empty()) {
            // and in the view's tip: a centre line left so is not to be
            // found in the report view alone (docs/TechDrawErrors.md 5)
            getOwner()->reportLateWarning(
                QCoreApplication::translate("TechDraw", "Centre line %1: %2")
                    .arg(QString::fromStdString(cl->getTagAsString()),
                         QString::fromStdString(why))
                    .toStdString());
        }
//        TechDraw::BaseGeomPtr scaledGeom = cl->scaledGeometry(getOwner());
        TechDraw::BaseGeomPtr scaledGeom = cl->scaledAndRotatedGeometry(getOwner());
        if (!scaledGeom) {
            Base::Console().Error("CE::addCenterLinesToGeom - scaledGeometry is null\n");
            continue;
        }
        //        int idx =
        getOwner()->getGeometryObject()->addCenterLine(scaledGeom, cl->getTagAsString());
    }
}

//returns unique CL id
//only adds cl to cllist property.  does not add to display geometry until dvp executes.
std::string CosmeticExtension::addCenterLine(Base::Vector3d start,
                                               Base::Vector3d end)
{
//    Base::Console().Message("CEx::addCenterLine(%s)\n",
//                            DrawUtil::formatVector(start).c_str(),
//                            DrawUtil::formatVector(end).c_str());
    std::vector<CenterLine*> cLines = CenterLines.getValues();
    TechDraw::CenterLine* cl = new TechDraw::CenterLine(start, end);
    cLines.push_back(cl);
    CenterLines.setValues(cLines);
    return cl->getTagAsString();
}

std::string CosmeticExtension::addCenterLine(TechDraw::CenterLine* cl)
{
//    Base::Console().Message("CEx::addCenterLine(cl: %X)\n", cl);
    std::vector<CenterLine*> cLines = CenterLines.getValues();
    cLines.push_back(cl);
    CenterLines.setValues(cLines);
    return cl->getTagAsString();
}


std::string CosmeticExtension::addCenterLine(TechDraw::BaseGeomPtr bg)
{
//    Base::Console().Message("CEx::addCenterLine(bg: %X)\n", bg);
    std::vector<CenterLine*> cLines = CenterLines.getValues();
    TechDraw::CenterLine* cl = new TechDraw::CenterLine(bg);
    cLines.push_back(cl);
    CenterLines.setValues(cLines);
    return cl->getTagAsString();
}

//get CL by unique id
TechDraw::CenterLine* CosmeticExtension::getCenterLine(const std::string& tagString) const
{
//    Base::Console().Message("CEx::getCenterLine(%s)\n", tagString.c_str());
    const std::vector<TechDraw::CenterLine*> cLines = CenterLines.getValues();
    for (auto& cl: cLines) {
        std::string clTag = cl->getTagAsString();
        if (clTag == tagString) {
            return cl;
        }
    }
    return nullptr;
}

// find the center line corresponding to selection name (Edge5)
// used when selecting
TechDraw::CenterLine* CosmeticExtension::getCenterLineBySelection(const std::string& name) const
{
//    Base::Console().Message("CEx::getCLBySelection(%s)\n", name.c_str());
    App::DocumentObject* extObj = const_cast<App::DocumentObject*> (getExtendedObject());
    TechDraw::DrawViewPart* dvp = dynamic_cast<TechDraw::DrawViewPart*>(extObj);
    if (!dvp) {
        return nullptr;
    }
    int idx = DrawUtil::getIndexFromName(name);
    TechDraw::BaseGeomPtr base = dvp->getGeomByIndex(idx);
    // a centre line's own geometry: a cosmetic edge's is not one (371)
    if (!base || base->source() != SourceType::CENTERLINE || base->getCosmeticTag().empty()) {
        return nullptr;
    }
    return getCenterLine(base->getCosmeticTag());
}

//overload for index only
TechDraw::CenterLine* CosmeticExtension::getCenterLineBySelection(int i) const
{
//    Base::Console().Message("CEx::getCLBySelection(%d)\n", i);
    std::stringstream edgeName;
    edgeName << "Edge" << i;
    return getCenterLineBySelection(edgeName.str());
}

void CosmeticExtension::removeCenterLine(const std::string& delTag)
{
//    Base::Console().Message("DVP::removeCL(%s)\n", delTag.c_str());
    std::vector<CenterLine*> cLines = CenterLines.getValues();
    std::vector<CenterLine*> gone;
    std::vector<CenterLine*> newLines;
    for (auto& cl: cLines) {
        if (cl->getTagAsString() == delTag)  {
            gone.push_back(cl);
        } else {
            newLines.push_back(cl);
        }
    }
    // set first, deleted after: the transaction copies the list as it is
    // set, and a record deleted before would be copied deleted (389)
    CenterLines.setValues(newLines);
    for (auto& cl : gone) {
        delete cl;
    }
}

void CosmeticExtension::removeCenterLine(const std::vector<std::string>& delTags)
{
    for (auto& t: delTags) {
        removeCenterLine(t);
    }
}


//********** Geometry Formats **************************************************

void CosmeticExtension::clearGeomFormats()
{
    // The list owns its formats: setValues() deletes those it held. They were
    // deleted here once more after it -- a double free
    std::vector<GeomFormat*> noFormats;
    GeomFormats.setValues(noFormats);
}

//returns unique GF id
//only adds gf to gflist property.  does not add to display geometry until dvp repaints.
std::string CosmeticExtension::addGeomFormat(TechDraw::GeomFormat* gf)
{
//    Base::Console().Message("CEx::addGeomFormat(gf: %X)\n", gf);
    std::vector<GeomFormat*> formats = GeomFormats.getValues();
    // A copy with a tag of its own; the list keeps a clone of it (clone()
    // keeps the tag), so the copy is not kept -- it leaked one per format
    TechDraw::GeomFormat newGF(gf);
    // made on an edge of the drawing as it is now: what that edge is, kept
    // from the start
    auto dvp = dynamic_cast<TechDraw::DrawViewPart*>(getExtendedObject());
    if (dvp && newGF.m_geomIndex >= 0 && newGF.m_geomSignature.empty()) {
        const std::string subName = DrawUtil::makeGeomName("Edge", newGF.m_geomIndex);
        newGF.m_geomName = dvp->getGeometryName(subName);
        newGF.m_geomSignature = dvp->geometrySignature(subName);
    }
    formats.push_back(&newGF);
    GeomFormats.setValues(formats);
    return newGF.getTagAsString();
}


//get GF by unique id
TechDraw::GeomFormat* CosmeticExtension::getGeomFormat(const std::string& tagString) const
{
//    Base::Console().Message("CEx::getGeomFormat(%s)\n", tagString.c_str());
    const std::vector<TechDraw::GeomFormat*> formats = GeomFormats.getValues();
    for (auto& gf: formats) {
        std::string gfTag = gf->getTagAsString();
        if (gfTag == tagString) {
            return gf;
        }
    }

    // Nothing found
    return nullptr;
}

// find the cosmetic edge corresponding to selection name (Edge5)
// used when selecting
TechDraw::GeomFormat* CosmeticExtension::getGeomFormatBySelection(const std::string& name) const
{
//    Base::Console().Message("CEx::getCEBySelection(%s)\n", name.c_str());
    App::DocumentObject* extObj = const_cast<App::DocumentObject*> (getExtendedObject());
    TechDraw::DrawViewPart* dvp = dynamic_cast<TechDraw::DrawViewPart*>(extObj);
    if (!dvp) {
        return nullptr;
    }
    int idx = DrawUtil::getIndexFromName(name);
    const std::vector<TechDraw::GeomFormat*> formats = GeomFormats.getValues();
    for (auto& gf: formats) {
        if (gf->m_geomIndex == idx) {
            return gf;
        }
    }

    // Nothing found
    return nullptr;
}

//overload for index only
TechDraw::GeomFormat* CosmeticExtension::getGeomFormatBySelection(int i) const
{
//    Base::Console().Message("CEx::getCEBySelection(%d)\n", i);
    std::stringstream edgeName;
    edgeName << "Edge" << i;
    return getGeomFormatBySelection(edgeName.str());
}

void CosmeticExtension::removeGeomFormat(const std::string& delTag)
{
//    Base::Console().Message("DVP::removeCE(%s)\n", delTag.c_str());
    std::vector<GeomFormat*> cFormats = GeomFormats.getValues();
    std::vector<GeomFormat*> newFormats;
    for (auto& gf: cFormats) {
        if (gf->getTagAsString() != delTag)  {
            newFormats.push_back(gf);
        }
    }
    GeomFormats.setValues(newFormats);
}

//================================================================================
PyObject* CosmeticExtension::getExtensionPyObject(void) {
    if (ExtensionPythonObject.is(Py::_None())){
        // ref counter is set to 1
        ExtensionPythonObject = Py::Object(new CosmeticExtensionPy(this), true);
    }
    return Py::new_reference_to(ExtensionPythonObject);
}

namespace App {
/// @cond DOXERR
  EXTENSION_PROPERTY_SOURCE_TEMPLATE(TechDraw::CosmeticExtensionPython, TechDraw::CosmeticExtension)
/// @endcond

// explicit template instantiation
  template class TechDrawExport ExtensionPythonT<TechDraw::CosmeticExtension>;
}

namespace
{
//! a number its view gave it
bool isCount(const std::string& id, long& n)
{
    if (id.empty() || id.size() > 18 || id[0] == '0'
        || id.find_first_not_of("0123456789") != std::string::npos) {
        return false;
    }
    n = std::stol(id);
    return true;
}

//! a tag an older file saved: 8-4-4-4-12 hexadecimal digits
bool isOlderTag(const std::string& id)
{
    if (id.size() != 36) {
        return false;
    }
    for (std::size_t i = 0; i < id.size(); ++i) {
        const bool dash = i == 8 || i == 13 || i == 18 || i == 23;
        if (dash ? id[i] != '-' : !std::isxdigit(static_cast<unsigned char>(id[i]))) {
            return false;
        }
    }
    return true;
}
}  // namespace

void CosmeticExtension::assignIds()
{
    auto owner = getExtendedObject();
    auto doc = owner ? owner->getDocument() : nullptr;
    // the largest number held: the count goes on above it
    long floor = 0;
    auto held = [&floor](const std::string& id) {
        long n = 0;
        if (isCount(id, n) && n > floor) {
            floor = n;
        }
    };
    for (auto cv : CosmeticVertexes.getValues()) {
        held(cv->getTagAsString());
    }
    for (auto ce : CosmeticEdges.getValues()) {
        held(ce->getTagAsString());
    }
    for (auto cl : CenterLines.getValues()) {
        held(cl->getTagAsString());
    }
    std::set<std::string> seen;
    // records that had an id another of the view had, or none well formed:
    // said once for the view, in a line short enough for the report view
    int regiven = 0;
    auto settle = [&](const char* kind, const std::string& id, auto give) {
        (void)kind;
        long n = 0;
        if ((isCount(id, n) || isOlderTag(id)) && seen.insert(id).second) {
            return;
        }
        const long next = doc ? doc->nextObjectCount(*owner, CosmeticIdKind, floor) : floor + 1;
        floor = std::max(floor, next);
        const std::string fresh = std::to_string(next);
        if (!id.empty()) {
            ++regiven;
        }
        give(fresh);
        seen.insert(fresh);
    };
    for (auto cv : CosmeticVertexes.getValues()) {
        settle("cosmetic vertex", cv->getTagAsString(), [cv](const std::string& v) { cv->setTag(v); });
    }
    for (auto ce : CosmeticEdges.getValues()) {
        settle("cosmetic edge", ce->getTagAsString(), [ce](const std::string& v) { ce->setTag(v); });
    }
    for (auto cl : CenterLines.getValues()) {
        settle("centre line", cl->getTagAsString(), [cl](const std::string& v) { cl->setTag(v); });
    }
    if (regiven) {
        Base::Console().Warning("%s: %d cosmetic record(s) given a new id (theirs was shared or unreadable)\n",
                                owner ? owner->Label.getValue() : "?", regiven);
    }
}

void CosmeticExtension::extensionOnChanged(const App::Property* prop)
{
    // a record added -- by a command, a script -- has no id yet; one read
    // from a file is given its id once the view is restored
    // (DrawViewPart::onDocumentRestored)
    auto owner = getExtendedObject();
    if ((prop == &CosmeticVertexes || prop == &CosmeticEdges || prop == &CenterLines) && owner
        && !owner->isRestoring()) {
        assignIds();
    }
    App::DocumentObjectExtension::extensionOnChanged(prop);
}
