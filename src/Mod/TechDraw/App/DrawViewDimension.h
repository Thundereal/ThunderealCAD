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

#ifndef TechDraw_DrawViewDimension_h_
#define TechDraw_DrawViewDimension_h_

#include <map>
#include <tuple>

#include <App/DocumentObject.h>
#include <Base/UnitsApi.h>
#include <Mod/Part/App/PropertyTopoShapeList.h>

#include <Mod/TechDraw/TechDrawGlobal.h>

#include "DimensionGeometry.h"
#include "DimensionReferences.h"
#include "DrawUtil.h"
#include "DrawView.h"
#include "DrawViewPart.h"

class TopoDS_Shape;

namespace Measure {
class Measurement;
}
namespace TechDraw
{
class DrawViewPart;
class DimensionFormatter;
class GeometryMatcher;

class TechDrawExport DrawViewDimension : public TechDraw::DrawView
{
    PROPERTY_HEADER_WITH_OVERRIDE(TechDraw::DrawViewDimension);

public:

// keep this enum synchronized with TypeEnums
enum DimensionType {
    Distance,
    DistanceX,
    DistanceY,
    DistanceZ,
    Radius,
    Diameter,
    Angle,
    Angle3Pt,
    Area
};

    /// Constructor
    DrawViewDimension();
    ~DrawViewDimension() override;

    App::PropertyEnumeration        MeasureType;           //True/Projected
    //! a Distance on one edge measured along it, not between its ends (502)
    App::PropertyBool               MeasureAlongEdge;
    App::PropertyLinkSubList        References2D;          //Points to Projection SubFeatures
    App::PropertyLinkSubList        References3D;          //Points to 3D Geometry SubFeatures
    App::PropertyEnumeration        Type;                  //DistanceX, DistanceY, Diameter, etc.

    App::PropertyBool               TheoreticalExact;
    App::PropertyBool               Inverted;
    App::PropertyBool               Supplement;
    App::PropertyString             FormatSpec;
    App::PropertyString             FormatSpecOverTolerance;
    App::PropertyString             FormatSpecUnderTolerance;
    App::PropertyBool               Arbitrary;
    App::PropertyBool               ArbitraryTolerances;
    App::PropertyBool               EqualTolerance;
    App::PropertyQuantityConstraint OverTolerance;
    App::PropertyQuantityConstraint UnderTolerance;

    App::PropertyBool               AngleOverride;
    App::PropertyAngle              LineAngle;
    App::PropertyAngle              ExtensionAngle;

    //! an area dimension: the face's net area, its holes left out (true), or
    //! the area inside its outer boundary (false)
    App::PropertyBool               UseActualArea;
    //! an area dimension's leader ends at AreaLeaderPoint, not at the face's centre
    App::PropertyBool               UseAreaLeaderPoint;
    App::PropertyVector             AreaLeaderPoint;

    Part::PropertyTopoShapeList     SavedGeometry;
    //! the name each reference's projected element carried when the reference
    //! was last known good, one entry per entry of SavedGeometry.  Empty for a
    //! 3D reference, and empty in a document written before names existed.
    App::PropertyStringList         SavedNames;
    //! the centre of the view's sources each SavedGeometry entry of a 2D
    //! reference was taken under, "x y z | fingerprint" -- the fingerprint
    //! the entry's own shape, so that an entry SavedGeometry no longer holds
    //! (rewritten by a build that keeps no centres) is not read with it.
    //! Missing or not matching: the entry is compared as it stands, in the
    //! frame of now. Bookkeeping: changing it alone touches nothing.
    App::PropertyStringList         SavedGeometryCentres;
    //! the 2D references neither their saved names nor their saved geometry
    //! find any more (whyNotVouched()): left on the elements they name, for
    //! the user's edit to guess from, and never guessed in a recompute
    //! (register 449). The dimension is in error and measures nothing while
    //! one is, and its saved geometry is kept as it was made: marked here so
    //! that neither the view's next drawing nor a save and an open reads the
    //! element at that number as found. Gone when the references are set
    //! again or one finds its geometry again. Read only; changing it touches
    //! nothing. KeptByNumber in files written before (handleChangedPropertyName).
    App::PropertyStringList         MissingReferences;

    //! The PMI::Dimension of the 3D model it shows (docs/GDandT.md sec 9 item
    //! 4): linked, its tolerance, basic flag and decimals are the 3D one's,
    //! and a tolerance edited here is written there -- one value
    App::PropertyLink               Source;

    enum RefType{
            invalidRef,
            oneEdge,
            twoEdge,
            twoVertex,
            vertexEdge,
            threeVertex,
            extent,
            oneFace
        };


    short mustExecute() const override;
    /// Where its references' elements were, and which are missing
    bool remembersIn(const App::Property& prop) const override
    {
        return &prop == &MissingReferences || &prop == &SavedGeometry || &prop == &SavedNames
            || &prop == &SavedGeometryCentres;
    }
    /// A view it measures is still projecting: made at its end
    /// (DrawViewPart::postHlrTasks, postFaceExtractionTasks; register 297)
    bool waitsForInputs() const override;
    //! An older file's, not yet matched against any drawing since names and
    //! centres are kept: its saved geometry has neither, and only a drawing
    //! of its view as the file has it tells which elements it means
    bool needsDrawingOfFile() const;
    virtual bool has2DReferences() const;
    virtual bool has3DReferences() const;
    bool hasOverUnderTolerance() const;

    /** @name methods override Feature */
    //@{
    /// recalculate the Feature
    App::DocumentObjectExecReturn *execute() override;
    //@}

    /// returns the type name of the ViewProvider
    const char* getViewProviderName() const override {
        return "TechDrawGui::ViewProviderDimension";
    }
    //return PyObject as DrawViewDimensionPy
    PyObject *getPyObject() override;

    virtual std::string getFormattedToleranceValue(int partial);
    virtual std::pair<std::string, std::string> getFormattedToleranceValues(int partial = 0);
    virtual std::string getFormattedDimensionValue(int partial = 0);
    virtual std::string formatValue(qreal value, QString qFormatSpec, int partial = 0, bool isDim = true);

    virtual bool haveTolerance();

    virtual double getDimValue();
    //! `value` formatted as the value of this dimension is: the number its
    //! last good drawing shows in error (lastGoodDrawing())
    std::string formattedValueOf(double value, int partial);
    //! the dimension's text as the page draws it -- prefix, the number as
    //! the spec says, suffix; a multi-value unit system's own form -- with
    //! `formatSpec` in place of FormatSpec when it is not empty (registers
    //! 620, 626: Customize Format's preview, Python's getDrawnText)
    std::string getDrawnText(const std::string& formatSpec = std::string());
    //! the same, of `value`: the last good value a dimension in error draws
    std::string drawnTextOf(double value, const std::string& formatSpec = std::string());
    QStringList getPrefixSuffixSpec(QString fSpec);

    virtual DrawViewPart* getViewPart() const;
    QRectF getRect() const override { return {0, 0, 1, 1}; }          //pretend dimensions always fit!
    virtual int getRefType() const;             //Vertex-Vertex, Edge, Edge-Edge
    static int getRefTypeSubElements(const std::vector<std::string> &);             //Vertex-Vertex, Edge, Edge-Edge
    //! a view's Label as a dimension's error quotes it: without the spaces
    //! round it and a trailing " -" (a section with no identifier is
    //! labelled "Section003  - "); its name where that leaves nothing
    static std::string viewLabelSaid(const App::DocumentObject* view);

    void setReferences2d(ReferenceVector refs);
    void setReferences3d(ReferenceVector refs);
    ReferenceVector getReferences2d() const;
    ReferenceVector getReferences3d() const;

    void setAll3DMeasurement();
    void clear3DMeasurements();
    virtual bool checkReferences2D() const;
    virtual pointPair getLinearPoints() const { measured(); return m_linearPoints; }
    virtual void setLinearPoints(Base::Vector3d point0, Base::Vector3d point1) { m_linearPoints.first(point0);
                                                                                 m_linearPoints.second(point1); };
    virtual void setLinearPoints(pointPair newPair) { m_linearPoints = newPair; }
    arcPoints getArcPoints() { measured(); return m_arcPoints; }
    anglePoints getAnglePoints() { measured(); return m_anglePoints; }
    areaPoint getAreaPoint() { measured(); return m_areaPoint; }
    bool leaderIntersectsArc(Base::Vector3d s, Base::Vector3d pointOnCircle);

    bool isMultiValueSchema() const;

    pointPair getArrowPositions();
    void saveArrowPositions(const Base::Vector2d positions[]);

    bool showUnits() const;
    bool useDecimals() const;
    bool isExtentDim() const;
    virtual ReferenceVector getEffectiveReferences() const;
    bool goodReferenceGeometry() const { return m_referencesCorrect; }

    //! What a dimension was last drawn as, while it is in error: its points
    //! and its value measured from SavedGeometry -- the elements its
    //! references were last set or vouched for on, in the view's frame of now
    //! -- not from what the references are on now. For the page alone: the
    //! user's handle on a dimension to repair, drawn as an error (the
    //! reporter: "the old wrong dimension label and arrow should be kept and
    //! selectable"). Nothing that reads a measurement gets it: getDimValue()
    //! and the points stay what the references give (docs/TechDrawErrors.md 4).
    struct LastDrawing
    {
        pointPair linear;
        arcPoints arc;
        anglePoints angle;
        areaPoint area;
        double value {0.0};
    };
    //! false where there is nothing to draw it from: 3D references, a
    //! reference with no saved entry, a view that has nothing drawn
    bool lastGoodDrawing(LastDrawing& drawing);

    //! What the edit of a dimension in error guesses for a 2D reference: the
    //! element carrying its saved name now (byName), or, for one marked
    //! missing, the element at its number. A recompute never guesses
    //! (register 449: "guess/fallback only happen on edit").
    struct EditGuess
    {
        std::string element;
        bool byName {false};
    };
    //! The guesses for this dimension's 2D references, by reference index
    std::map<int, EditGuess> guessesForEdit() const;
    //! The edit's guesses while it is open (TaskDimension), none once it
    //! closes: index -> element. Kept here only, in this process -- not a
    //! property, so not saved, not undone and never in a recompute's result;
    //! the page draws a dimension in error measured from them
    //! (guessedDrawing()) until OK writes them into the references
    void setEditGuess(const std::map<int, std::string>& guess);
    const std::map<int, std::string>& editGuess() const
    {
        return m_editGuess;
    }
    //! measured from the references with the edit's guesses in their
    //! places; false where there is none, or nothing to measure it from
    bool guessedDrawing(LastDrawing& drawing);

    //! A 2D reference whose saved name another element carries now
    using NameMatch = ReferenceNameMatch;
    //! Every 2D reference whose saved name is carried by another element now
    std::vector<NameMatch> findByName() const;
    //! Repoint each reference findByName() lists, whatever its geometry: what
    //! the user's edit of the dimension does, and tells them. A recompute
    //! repoints only those whose geometry agrees (fixByName()). Returns the
    //! references moved.
    std::vector<NameMatch> repointByName();

    //! What this dimension's 2D references on `view` say of its numbering:
    //! each saved geometry found again at another number is evidence of a
    //! renumbering (DrawViewPart::noteReference()). Of the faces, or of the
    //! rest.
    void noteReferences(DrawViewPart* view, bool faces) const;

public:
    //! the symbol before the value its type has (R, a diameter, an arc's)
    std::string getPrefixForDimType() const;
    //! the preference's format, that symbol before it
    std::string getDefaultFormatSpec(bool isToleranceFormat = false) const;

protected:
    void handleChangedPropertyType(Base::XMLReader &, const char * , App::Property * ) override;
    void Restore(Base::XMLReader& reader) override;
    void onChanged(const App::Property* prop) override;
    void onDocumentRestored() override;
    //! KeptByNumber, as files written before register 449 have it, read as
    //! MissingReferences: the same references, marked the same way
    void handleChangedPropertyName(Base::XMLReader& reader, const char* TypeName,
                                   const char* PropName) override;
    //! Take the tolerance, basic flag and decimals from Source
    void syncFromSource();
    //! A tolerance or the basic flag edited here: written to Source
    void writeToSource(const App::Property* prop);
    virtual pointPair getPointsOneEdge(ReferenceVector references);
    virtual pointPair getPointsTwoEdges(ReferenceVector references);
    virtual pointPair getPointsTwoVerts(ReferenceVector references);
    virtual pointPair getPointsEdgeVert(ReferenceVector references);

    virtual arcPoints getArcParameters(ReferenceVector references);
    virtual arcPoints arcPointsFromBaseGeom(BaseGeomPtr base);
    virtual arcPoints arcPointsFromEdge(TopoDS_Edge occEdge);

    virtual anglePoints getAnglePointsTwoEdges(ReferenceVector references);
    //! Which of the two angles of its lines Source's value is, set as Supplement
    void takeSideOfSource(const ReferenceVector& references);
    virtual anglePoints getAnglePointsThreeVerts(ReferenceVector references);

    //! Work out the points from the references and the view's geometry as they
    //! are now.  Reads and nothing else -- repairing the references is
    //! execute()'s -- so it can run whenever the points are read.  Throws when
    //! the references cannot be measured.
    virtual void measure(const ReferenceVector& references);
    //! what measure() reads beside the dimension's own properties: changes
    //! whenever the view's geometry does, 0 while it has none
    virtual unsigned long measuredAgainst() const;
    //! the points just set are what measure() would make now
    void keepMeasurement();

    Measure::Measurement *measurement;
    double dist2Segs(Base::Vector3d s1,
                     Base::Vector3d e1,
                     Base::Vector3d s2,
                     Base::Vector3d e2) const;
    pointPair closestPoints(TopoDS_Shape s1,
                            TopoDS_Shape s2) const;

    void resetLinear();
    void resetAngular();
    void resetArc();
    void resetArea();
    //! an area dimension's face, as the view or, while lastGoodDrawing()
    //! measures, the saved geometry has it
    virtual areaPoint getAreaParameters(ReferenceVector references);

    bool okToProceed();
    void updateSavedGeometry();
    //! record the name each 2D reference's element carries now, so the
    //! reference can be found again by name after the numbering moves
    void updateSavedNames();
    //! the first rung of the ladder: repoint any 2D reference whose stored
    //! name is carried by a different element now that has the reference's
    //! saved geometry.  A name alone is not enough in a recompute: the
    //! element carrying it may be another kind of curve altogether.  Returns
    //! true if it repointed anything.  Stateless -- it does nothing while the
    //! view has not projected, and is simply asked again next time (sec 3.7).
    bool fixByName();
    //! after the ladder: why a reference is left on an element that is not
    //! what it was made on while its name is another element's -- the
    //! repoint that is the user's to make -- or empty
    std::string whyNameMoved() const;
    //! after the ladder: why a reference is left on an element that does not
    //! have its saved geometry, where nothing vouches for it being its own
    //! (DrawViewPart::nameVouches()), or where only its number does
    //! (MissingReferences) -- or empty. Where every such reference is vouched for,
    //! what is saved of them is their elements' now.
    //! throws where a DistanceX or DistanceY of one edge is on an edge with
    //! no extent along its axis (measure())
    void noExtentOnAxis(const ReferenceVector& references) const;
    std::string whyNotVouched();
    //! whether the element `subName` of `dvp` has the geometry saved for
    //! 2D reference `iRef`; false when that can not be told
    bool hasSavedGeometry(int iRef, DrawViewPart* dvp, const std::string& subName) const;
    bool migrateSavedGeometryFrame();
    bool compareSavedGeometry();
    bool fixExactMatch();
    void handleNoExactMatch();
    /// Saved entries left null, filled from what their references name now
    /// (docs/WorkerProcess.md sec 54); true if one was
    bool fillNullSavedGeometry();
    //! SavedGeometry with each entry whose centre is known moved into the
    //! view's frame of now: what a comparison reads
    std::vector<Part::TopoShape> savedGeometryHere() const;
    //! the centre entry for `shape`, taken in the frame of now; empty when
    //! there is no view or the references are 3D
    std::string centreEntryFor(const Part::TopoShape& shape) const;
    //! SavedGeometryCentres as `entries`, not touching the object
    void setSavedCentres(const std::vector<std::string>& entries);
    //! the centres stored, one per SavedGeometry entry ("" where none)
    std::vector<std::string> savedCentres() const;
    //! an entry of SavedGeometry with no centre it was written under: an
    //! older file's, given one when it is matched against a drawing
    bool hasUncentredEntry() const;
    //! the untagged entries, which have just matched in the frame of now,
    //! given the centre of now
    void tagMatchedCentres();
    std::string recoverChangedEdge2d(int iReference);
    std::string recoverChangedEdge3d(int iReference);
    std::string recoverChangedVertex2d(int iReference);
    std::string recoverChangedVertex3d(int iReference);
    void replaceReferenceSubElement2d(int iRef, std::string &newSubelement);
    void repointReferences(const std::vector<std::pair<int, std::string>>& fixes, bool is3d);
    void replaceReferenceSubElement3d(int iRef, std::string &newSubelement);

    std::vector<Part::TopoShape> getEdges(const Part::TopoShape& inShape);
    std::vector<Part::TopoShape> getVertexes(const Part::TopoShape& inShape);

private:
    static const char* TypeEnums[];
    static const char* MeasureTypeEnums[];
    void dumpRefs2D(const char* text) const;
    //Dimension "geometry"
    pointPair   m_linearPoints;
    pointPair   m_arrowPositions;
    arcPoints   m_arcPoints;
    anglePoints m_anglePoints;
    areaPoint   m_areaPoint;
    bool        m_hasGeometry;

    friend class DimensionFormatter;
    DimensionFormatter* m_formatter;
    GeometryMatcher* m_matcher;

    bool m_referencesCorrect;

    //! The points are a function of the properties and the view's geometry,
    //! worked out when read (docs/TechDrawStoredGeometry.md sec 6): an undo
    //! that puts the view's projection back leaves them right with no
    //! recompute.  Measures again when the view's geometry or a property of
    //! this dimension has changed since the last time.
    void measured() const;
    mutable unsigned long m_measuredAgainst {0};
    mutable bool m_measureValid {false};
    mutable bool m_measuring {false};
    //! The elements the measuring reads, by reference, while
    //! lastGoodDrawing() measures; empty otherwise (refEdge(), refVertex())
    std::vector<Part::TopoShape> m_drawFrom;
    //! `references` measured into `drawing`, from `drawFrom` where it is not
    //! empty, the caches put back as they were (lastGoodDrawing(),
    //! guessedDrawing())
    bool measureInto(const ReferenceVector& references, std::vector<Part::TopoShape>&& drawFrom,
                     LastDrawing& drawing);
    std::map<int, std::string> m_editGuess;
    TechDraw::BaseGeomPtr refEdge(size_t iRef, int index) const;
    TechDraw::VertexPtr refVertex(size_t iRef, int index) const;
    //! the value of the points measured last, before its sign (getDimValue())
    double projectedValue();
    //! the referenced edge's length along its curve, in the view's units;
    //! negative when the dimension is not on exactly one edge
    double alongEdgeLength() const;
    //! whether it measures one curved edge along its curve
    bool measuresAlongArc() const;
    double signedValue(double value) const;
    //! Set while Source's values are being taken, so they are not written back
    bool m_syncing {false};
    //! saved geometry is only checked for the pre-rotation-independent
    //! frame once per session, on the first execute after a restore
    bool m_savedGeometryFrameChecked {false};
    //! measured against a drawing of its view since it was opened or made:
    //! bounds waitsForInputs()'s exception for an older file's entries
    bool m_measuredSinceOpen {false};
};

} //namespace TechDraw
#endif
