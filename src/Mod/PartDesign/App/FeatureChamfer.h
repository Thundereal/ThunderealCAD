/***************************************************************************
 *   Copyright (c) 2010 Juergen Riegel <FreeCAD@juergen-riegel.net>        *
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


#ifndef PARTDESIGN_FEATURECHAMFER_H
#define PARTDESIGN_FEATURECHAMFER_H

#include <App/PropertyStandard.h>
#include <App/PropertyUnits.h>
#include <Mod/Part/App/PropertyDressUp.h>
#include "FeatureDressUp.h"

namespace PartDesign
{

class PartDesignExport Chamfer : public DressUp
{
    PROPERTY_HEADER_WITH_OVERRIDE(PartDesign::Chamfer);

public:
    Chamfer();

    App::PropertyEnumeration ChamferType;
    App::PropertyQuantityConstraint Size;
    App::PropertyQuantityConstraint Size2;
    App::PropertyAngle Angle;
    App::PropertyBool FlipDirection;
    App::PropertyBool UseAllEdges;
    App::PropertyBool RemoveSlivers;
    App::PropertyBool PastFeatures;

    Part::PropertyChamferEdges ChamferInfo;
    /// A colour the user picked for an edge group's handles: the group id
    /// to "#rrggbb"; a group not here takes an automatic one (entry 202)
    App::PropertyMap GroupColors;
    /// The OCCT fork's fillet fix level the object recomputes at
    /// (Part::OCCTFilletFixLevel): the latest for an object made now, 0 for
    /// one a file from before brings
    App::PropertyInteger _FilletFixLevel;
    /// The face each edge's first size is measured on, the edge's name to
    /// the face's: see firstFaces()
    App::PropertyMap _FirstFaces;
    /// Behaviour version, hidden. 0 is a chamfer from before the property.
    /// 1: the face an edge's first size is measured on goes on record
    /// (_FirstFaces) the first time the edge is chamfered and stays; before,
    /// it is the edge's first face each time, but for what a file's own
    /// shapes put on record as the file is opened, see firstFaces().
    App::PropertyInteger _Version;

    /** @name methods override feature */
    //@{
    /// recalculate the feature
    App::DocumentObjectExecReturn *execute() override;
    short mustExecute() const override;
    void setupObject() override;
    double getDressUpSize() const override
    {
        return Size.getValue();
    }
    /// returns the type name of the view provider
    const char* getViewProviderName() const override {
        return "PartDesignGui::ViewProviderChamfer";
    }
    //@}

    void onChanged(const App::Property* /*prop*/) override;

    void updateProperties();

    /// Which of an edge's two faces, named \a first and \a last, the face on
    /// record (_FirstFaces) as \a recorded is. By name first; then, as a
    /// naming version may add or drop the modifiers of a face's name (a face
    /// a fuse makes again as it was keeps its own name from naming 17,
    /// realthunder/FreeCAD#580), by the face's own tag, the tag of the object
    /// it comes from and its type -- taken only when exactly one of the two
    /// faces has them, so that \a byTag is a match and never a guess.
    enum class RecordedFace
    {
        First,
        Last,
        Neither
    };
    static RecordedFace recordedFace(const std::string &recorded,
                                     const std::string &first,
                                     const std::string &last,
                                     bool *byTag = nullptr);

    /** While on, an edge whose face on record is neither of its faces --
     * an error otherwise ("the face on record as the first is no longer
     * found") -- has its first face taken anew, as the faces are now, and
     * the report view says so once. The user's act and never the
     * recompute's own guess: the chamfer's task panel has it on from its
     * opening, so its preview shows the chamfer, which Cancel takes back and
     * OK keeps. Not saved. From Python, clearing the edge's entry of
     * _FirstFaces (or the property) is the same.
     */
    void setRetakeLostFirstFaces(bool on)
    {
        retakeLostFirstFaces = on;
    }
    bool isRetakingLostFirstFaces() const
    {
        return retakeLostFirstFaces;
    }

protected:
    void Restore(Base::XMLReader &reader) override;
    void onDocumentRestored() override;
    void handleChangedPropertyType(Base::XMLReader &reader, const char * TypeName, App::Property * prop) override;
    static const App::PropertyQuantityConstraint::Constraints floatSize;
    static const App::PropertyAngle::Constraints floatAngle;

private:
    void migrateSelectedFaceRule(const Part::TopoShape &baseShape,
                                 const std::vector<Part::TopoShape> &edges);
    void firstFaces(const Part::TopoShape &baseShape,
                    const std::vector<Part::TopoShape> &edges,
                    std::vector<Part::TopoShape::ChamferInfo> *info,
                    bool record,
                    std::vector<std::string> *lost = nullptr,
                    std::vector<std::string> *retaken = nullptr);
    /// The entries of _FirstFaces of edges no longer in Base
    void dropFirstFacesOfEdgesGone();
    bool retakeLostFirstFaces = false;

    std::vector<int> edgeIndices;
    /// ChamferInfo was read from the file being restored
    bool chamferInfoRestored = false;
    /// written by upstream before 1.0, whose rule for selected faces the
    /// next recompute states in ChamferInfo
    bool migrateFaceRule = false;
};

} //namespace Part


#endif // PARTDESIGN_FEATURECHAMFER_H
