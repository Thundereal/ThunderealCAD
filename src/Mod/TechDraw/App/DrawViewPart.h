/***************************************************************************
 *   Copyright (c) 2007 Jürgen Riegel <juergen.riegel@web.de>              *
 *   Copyright (c) 2013 Luke Parry <l.parry@warwick.ac.uk>                 *
 *   Copyright (c) 2016 WandererFan <wandererfan@gmail.com>                *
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

#ifndef DrawViewPart_h_
#define DrawViewPart_h_

#include <QFuture>
#include <chrono>
#include <map>
#include <set>
#include <unordered_map>

#include <QFutureWatcher>
#include <QStringList>

#include <TopoDS_Edge.hxx>
#include <TopoDS_Face.hxx>
#include <TopoDS_Wire.hxx>
#include <gp_Trsf.hxx>

#include <App/DocumentObject.h>
#include <App/FeaturePython.h>
#include <App/PropertyFile.h>
#include <App/PropertyLinks.h>
#include <Base/BoundBox.h>
#include <Mod/Part/App/TopoShape.h>
#include <Mod/TechDraw/TechDrawGlobal.h>

#include "CosmeticExtension.h"
#include "DrawView.h"
#include "PropertyProjectedGeometry.h"
#include "ReferenceNameMatch.h"

class Message_ProgressIndicator;

class gp_Pnt;
class gp_Pln;
class gp_Ax2;
class TopoDS_Shape;

namespace Base
{
class SequencerLauncher;
}

namespace App
{
class Part;
}

namespace Part
{
class ProgressIndicator;
}

namespace TechDraw
{
class GeometryObject;
using GeometryObjectPtr = std::shared_ptr<GeometryObject>;
class Vertex;
class BaseGeom;
class Face;
}// namespace TechDraw

namespace TechDraw
{
class DrawHatch;
class DrawGeomHatch;
class DrawViewDimension;
class DrawProjectSplit;
class DrawViewSection;
class DrawViewDetail;
class DrawViewBalloon;
class CosmeticVertex;
class CosmeticEdge;
class CenterLine;
class GeomFormat;
}// namespace TechDraw

namespace TechDraw
{

class DrawViewSection;

class TechDrawExport DrawViewPart: public DrawView, public CosmeticExtension
{
    PROPERTY_HEADER_WITH_EXTENSIONS(TechDraw::DrawViewPart);

public:
    DrawViewPart();
    ~DrawViewPart() override;

    App::PropertyLinkList Source;
    App::PropertyXLinkList XSource;
    App::PropertyVector
        Direction;//TODO: Rename to YAxisDirection or whatever this actually is  (ProjectionDirection)
    App::PropertyVector XDirection;
    App::PropertyBool Perspective;
    App::PropertyDistance Focus;

    App::PropertyBool CoarseView;
    /** The faces found by Part's WireJoiner, holes and all; false for the
     * face finder of before, which a view from a file without the property
     * keeps (docs/HandsOnQueue.md entry 148)
     */
    App::PropertyBool UseWireJoiner;
    App::PropertyBool SeamVisible;
    App::PropertyBool SmoothVisible;
    //App::PropertyBool   OutlinesVisible;
    App::PropertyBool IsoVisible;

    App::PropertyBool HardHidden;
    App::PropertyBool SmoothHidden;
    App::PropertyBool SeamHidden;
    //App::PropertyBool   OutlinesHidden;
    App::PropertyBool IsoHidden;
    App::PropertyInteger IsoCount;

    App::PropertyInteger ScrubCount;

    // The shaded-view hybrid (docs/TechDrawPortAndSection.md sec 26): a
    // raster shaded underlay drawn beneath the exact-HLR edges. The
    // image and its registration rect are derived state written back by
    // the Gui capture (Prop_Output -- writing them must not re-touch
    // the view).
    App::PropertyBool Shaded;
    App::PropertyFileIncluded UnderlayImage;
    App::PropertyFloat UnderlayResolution;
    App::PropertyFloatList UnderlayRect;

    // What the last projection produced, kept in the document so that
    // reopening it draws the view without running HLR, face finding and (for
    // a section) the boolean cut again.  Prop_Output for the same reason the
    // underlay capture is: it is derived state, and writing it must not touch
    // the view that produced it.  See docs/TechDrawStoredGeometry.md.
    TechDraw::PropertyProjectedGeometry ProjectedGeometry;

    // Counts the projections installed or made here: a put-in's, an undo's or
    // a restore's, a making's end. What draws the view, its dimensions and
    // its balloons reacts to it (ViewProviderViewPart::updateData), so the
    // drawing follows the data whoever made it (312). Never saved (NoPersist),
    // written as bookkeeping: no undo step, nothing modified, no change of
    // the design to a worker's job.
    App::PropertyInteger GeometryRevision;

    short mustExecute() const override;
    /// The projection is in ProjectedGeometry, unless the preference keeps it out
    bool resultInProperties() const override;
    App::DocumentObjectExecReturn* execute() override;
    /// A worker's result put in for its execute(): its stored projection
    /// installed, as after an undo (docs/WorkerProcess.md sec 39), once the
    /// entry is in (PropertyProjectedGeometry::afterRestore)
    void installPutIn();
    /// A worker's result put in for its execute(): its stored projection
    /// installed, as after an undo (docs/WorkerProcess.md sec 39)
    App::DocumentObjectExecReturn* recompute() override;
    const char* getViewProviderName() const override { return "TechDrawGui::ViewProviderViewPart"; }
    PyObject* getPyObject() override;

    static Part::TopoShape centerScaleRotate(DrawViewPart* dvp, Part::TopoShape& inOutShape,
                                          Base::Vector3d centroid);

    std::vector<TechDraw::DrawHatch*> getHatches() const;
    std::vector<TechDraw::DrawGeomHatch*> getGeomHatches() const;
    std::vector<TechDraw::DrawViewDimension*> getDimensions() const;
    std::vector<TechDraw::DrawViewBalloon*> getBalloons() const;
    virtual std::vector<DrawViewSection*> getSectionRefs() const;
    virtual std::vector<DrawViewDetail*> getDetailRefs() const;

    const std::vector<TechDraw::VertexPtr> getVertexGeometry() const;
    const BaseGeomPtrVector getEdgeGeometry() const;
    const BaseGeomPtrVector getVisibleFaceEdges() const;
    const std::vector<TechDraw::FacePtr> getFaceGeometry() const;

    bool hasGeometry() const;
    //! true when the document brought a projection back for this view and it
    //! is the projection the view would make now -- nothing has touched the
    //! view since it was saved, or the log is supplying it (Document::
    //! isReplaying()).  The page asks before recomputing on restore.
    bool canReuseStoredGeometry() const;
    TechDraw::GeometryObjectPtr getGeometryObject(bool noException=false) const;

    TechDraw::VertexPtr getVertex(std::string vertexName) const;
    TechDraw::BaseGeomPtr getEdge(std::string edgeName) const;
    TechDraw::FacePtr getFace(std::string faceName) const;
    //! the face named with its holes cut out (GeometryUtils::faceWithHoles)
    TopoDS_Face getFaceWithHoles(const std::string& faceName) const;

    //! The two directions of the bridge between a reference into this view --
    //! "Edge3", "Vertex2", "Face1" -- and the name the projected element
    //! carries, which the numbering does not survive but the name does.
    //! Both return an empty string when there is nothing to report: no such
    //! element, or one the projection could not name.  Storing the name a
    //! reference resolved to and asking for it back later is the first rung of
    //! the recovery ladder (docs/TopoNamingEnhance.md sec 3.6).
    std::string getGeometryName(const std::string& subName) const;
    std::string getGeometryReference(const std::string& geometryName) const;

    //! the same over a whole link's worth of references into one view: one
    //! name per subName, empty where there is none
    static std::vector<std::string> geometryNamesOf(const App::DocumentObject* obj,
                                                    const std::vector<std::string>& subNames);

    //! What an element is apart from its number and its name, as text to
    //! keep beside the name: a vertex's point, an edge's ends and middle, a
    //! face's area and centre of area, in the view's unscaled, unrotated
    //! frame. Empty where there is no such element.
    //!
    //! That frame is centred on the view's sources (getOriginalCentroid()),
    //! and the centre moves with anything in the view: so each signature
    //! ends with the centre it was taken under, " @ x y z" -- read by
    //! signatureMatches() to compare in a frame the centring does not move,
    //! and unseen by an older build's sameSignature(), whose reading stops
    //! at the '@' with the numbers it always read. An untagged signature
    //! (written before) is compared as it always was.
    std::string geometrySignature(const std::string& subName) const;
    static std::vector<std::string> geometrySignaturesOf(const App::DocumentObject* obj,
                                                         const std::vector<std::string>& subNames);
    //! whether two signatures describe the same element in the frame they
    //! were written in (a tag is not read); false if either is empty
    static bool sameSignature(const std::string& a, const std::string& b);
    //! whether `saved` describes the element whose signature taken now is
    //! `now`: a tagged `saved` moved by how far this view's centring origin
    //! has moved since it was written; an untagged one as sameSignature()
    bool signatureMatches(const std::string& now, const std::string& saved) const;
    //! `signature` without its tag; `centre` set to the tag's centre, if any
    static std::string untagSignature(const std::string& signature,
                                      Base::Vector3d* centre = nullptr,
                                      bool* tagged = nullptr);
    //! whether `fresh` says what `stored` says of the same elements, entry by
    //! entry: equal, equal but for a tag, or the same geometry under another
    //! centre. Rewriting one with the other records a tag or a centre, not a
    //! change: the caller writes it without touching its object
    bool sameSaved(const std::vector<std::string>& fresh,
                   const std::vector<std::string>& stored) const;
    //! how far a value taken under the centring origin `writtenUnder` lies
    //! from where the same geometry is taken now, in the signatures' frame
    Base::Vector3d centringShift(const Base::Vector3d& writtenUnder) const;
    //! What to save of a set of references: `fresh`, read from the elements
    //! they name now, over `saved`. A saved entry stays where the fresh one is
    //! empty -- the view has not projected, or the element has no name -- and
    //! where its reference is one of `keep`, found by its name alone and left
    //! for the user. Out of step with the references, `saved` is given up.
    static std::vector<std::string> mergeSaved(const std::vector<std::string>& fresh,
                                               const std::vector<std::string>& saved,
                                               const std::vector<ReferenceNameMatch>& keep);
    //! What was saved of the references `before` (one entry each), for the
    //! references `now` the user put in their place: an entry goes with the
    //! same reference named again, wherever it is in the list, and with no
    //! other -- a reference new to the list has nothing saved, so a face it
    //! names that the view does not have is not found again by the names of
    //! the face it replaced (register 637). Out of step with `before`,
    //! `saved` is returned as it is.
    static std::vector<std::string> savedForReferences(const std::vector<std::string>& saved,
                                                       const std::vector<std::string>& before,
                                                       const std::vector<std::string>& now);

    //! Whether an element's name stays with the element when the model
    //! changes, so that "this name still names it" can be read as "it is the
    //! same element, changed". Two classes of name do not: they are dealt by
    //! position, and a change of the solid's faces deals them again --
    //!  - "SectionPlane;:G<n>;CUT;..." of a section's cut edge, <n> the
    //!    ordinal of what the plane generated. Measured (2026-12-08, a fuse's
    //!    Refine toggled, the drawn edges unchanged): "SectionPlane;:G3;CUT"
    //!    was the 3 long edge (-5,2)-(-5,5) before and is the 3 long edge
    //!    (5,-5)-(5,-2) after -- the other side of the section;
    //!  - "Edge23;:H,E;HLR..." of an edge with no mapped source name: the
    //!    source element's number ("Edge23", then "Edge9", then "Edge10").
    //! A hashed mapped name does: "#34b6b402;:H1b1,E;..." was Edge1 before
    //! and is Edge4 after, the same 10 long edge. For a positional name only
    //! the geometry says which element it is (docs/TechDrawErrors.md 4).
    static bool nameFollowsItsElement(const std::string& geometryName);

    //! Whether the last making gave this view's elements of `kind` ("Edge",
    //! "Vertex", "Face") other numbers than the making before it. Measured,
    //! not guessed (docs/TechDrawErrors.md 5): an element found again by its
    //! geometry at another number says so -- of the table the view had
    //! before against the new one, and of every reference on the view kept
    //! with its geometry (a dimension, a hatch, a centre line, a line
    //! format). Nothing found again at another number: not renumbered.
    //! Holds until the next making; false while the drawing is one put back
    //! (an undo, a restore).
    bool wasRenumbered(const std::string& kind) const;
    //! what wasRenumbered() was measured against: "table" (the projection
    //! drawn before), "references" (only what the references kept), "" (not
    //! measured)
    std::string renumberingMeasured() const { return m_measured; }
    //! Whether a reference on `subName`, saved with the name `savedName`,
    //! whose geometry is not what it was made on, is still taken to be on
    //! its element -- the model changed that element. A name that follows
    //! its element vouches where it names `subName`; a positional one, or
    //! none, only where this making did not renumber the view.
    bool nameVouches(const std::string& savedName, const std::string& subName) const;
    //! Where nameVouches() holds: whether it holds by the number alone on a
    //! drawing nothing could check (drawingUnchecked()) -- the view not seen
    //! to renumber only because there was nothing to see it by, and no name
    //! that follows its element naming `subName`
    bool vouchesByNumberAlone(const std::string& savedName, const std::string& subName) const;
    //! An element's geometry as a key with no centring in it: the same
    //! element, unchanged, has the same key whatever the view was centred
    //! on. `canonical` is in the frame references are kept in (unscaled,
    //! unrotated, centred on `centre`).
    std::string geometryKey(const TopoDS_Shape& canonical, const Base::Vector3d& centre) const;
    //! The key of a saved signature (geometrySignature()), with the centre it
    //! was taken under
    std::string geometryKey(const std::string& signature) const;
    //! The one projected element of `kind` with that key, -1 for none or a
    //! coincident pair
    int findByKey(const std::string& kind, const std::string& key) const;
    //! The key of an element of the drawing as it is, "" for none
    std::string keyAt(const std::string& subName) const;
    //! A reference on `subName` whose saved geometry has `key`: found again at
    //! another number, it is evidence of a renumbering
    void noteReference(const std::string& subName, const std::string& key);

    //! The recovery ladder for references kept by name and signature (hatches,
    //! centre lines). In place, for each of subNames:
    //!  - the element that carries its stored name now, if it has its stored
    //!    geometry -- the name tells it from a coincident copy;
    //!  - else kept, if what it names has the stored geometry;
    //!  - else the one element of its kind that has the stored geometry;
    //!  - else left where it is. If its name is another element's now, that
    //!    is returned: a pure name match, the user's to take (the reporter,
    //!    2026-11-26: "the auto reference fix should only be done if geometry
    //!    search found the match instead of pure naming match"), and taken
    //!    here only with takeNameOnly -- what an edit of the object does.
    //! `moved` says whether anything was repointed.
    static std::vector<ReferenceNameMatch>
    repointByName(const App::DocumentObject* obj,
                  const std::vector<std::string>& geometryNames,
                  const std::vector<std::string>& signatures,
                  std::vector<std::string>& subNames,
                  bool takeNameOnly,
                  bool* moved = nullptr,
                  std::vector<ReferenceNameMatch>* lost = nullptr);

    //get existing geom for edge idx in projection
    TechDraw::BaseGeomPtr getGeomByIndex(int idx) const;
    //get existing geom for vertex idx in projection
    TechDraw::VertexPtr getProjVertexByIndex(int idx) const;
    // get existing geom for vertex by unique tag
    TechDraw::VertexPtr getProjVertexByCosTag(std::string cosTag);
    //get edges for face idx in projection
    std::vector<TechDraw::BaseGeomPtr> getFaceEdgesByIndex(int idx) const;
    // get the wires that define face idx
    virtual std::vector<TopoDS_Wire> getWireForFace(int idx) const;
    //returns a compound of all the visible projected edges
    TopoDS_Shape getEdgeCompound() const;

    // projected geometry measurements
    virtual Base::BoundBox3d getBoundingBox() const;
    double getBoxX() const;
    double getBoxY() const;
    QRectF getRect() const override;
    double getSizeAlongVector(Base::Vector3d alignmentVector);

    // ancillary projection routines
    virtual Base::Vector3d projectPoint(const Base::Vector3d& pt, bool invert = true) const;
    virtual Base::Vector3d inverseProjectPoint(const Base::Vector3d& pt, bool invert=true) const;
    virtual BaseGeomPtr projectEdge(const TopoDS_Edge& e) const;

    virtual gp_Ax2 getViewAxis(const Base::Vector3d& pt, const Base::Vector3d& direction,
                               const bool flip = true) const;
    virtual gp_Ax2 getProjectionCS(Base::Vector3d pt = Base::Vector3d(0.0, 0.0, 0.0)) const;
    virtual gp_Ax2 getRotatedCS(Base::Vector3d basePoint = Base::Vector3d(0.0, 0.0, 0.0)) const;
    virtual Base::Vector3d getXDirection() const;//don't use XDirection.getValue()
    virtual Base::Vector3d getOriginalCentroid() const;
    virtual Base::Vector3d getCurrentCentroid() const;
    virtual Base::Vector3d getLegacyX(const Base::Vector3d& pt, const Base::Vector3d& axis,
                                      const bool flip = true) const;

    gp_Ax2 localVectorToCS(const Base::Vector3d localUnit) const;
    Base::Vector3d localVectorToDirection(const Base::Vector3d localUnit) const;

    static TopoDS_Shape shapeShapeIntersect(const TopoDS_Shape& shape0,
                                            const TopoDS_Shape& shape1,
                                            Handle(Message_ProgressIndicator) pi = nullptr);
    static bool isTrulyEmpty(TopoDS_Shape inShape);

    // switches
    static bool handleFaces();
    static bool newFaceFinder();

    bool isUnsetting() { return nowUnsetting; }

    //! the compound of the source shapes, carrying their element maps
    //! (docs/TopoNamingEnhance.md section 3)
    virtual Part::TopoShape getSourceShape(bool fuse = false) const;
    //! the shape the last projection was run on -- centered, scaled, rotated,
    //! and still carrying the element map.  Null until HLR has run.
    Part::TopoShape getProjectionShape() const;
    virtual TopoDS_Shape getShapeForDetail() const;
    //! The exact transform mapping getShapeForDetail()'s result frame
    //! back to the global (source) frame -- the inverse of whatever
    //! rotation/centering that method applied, composed with the frame
    //! of the shape it started from (doc sec 31).  False when no rigid
    //! map exists (an aligned complex section's unfolded fiction) or
    //! the frame is not known yet.
    virtual bool getShapeForDetailFrame(gp_Trsf& frame) const;
    std::vector<App::DocumentObject*> getAllSources() const;
    /** What takes the model's geometry of \a obj from where it stands in the
     * document to where this view draws it: a source is drawn by its own
     * Placement alone (ShapeExtractor), whatever container it is in, and one
     * drawn by a Link where the Link has it. Identity for what is in no
     * source (docs/GDandT.md sec 10.34, register 1140)
     */
    Base::Placement getDrawnPlacement(const App::DocumentObject& obj) const;

    // debug routines
    void dumpVerts(const std::string text);
    void dumpCosVerts(const std::string text);
    void dumpCosEdges(const std::string text);

    // routines related to landmark dimensions (obs?)
    std::string addReferenceVertex(Base::Vector3d v);
    void addReferencesToGeom();
    void removeReferenceVertex(std::string tag);
    void updateReferenceVert(std::string tag, Base::Vector3d loc2d);
    void removeAllReferencesFromGeom();
    void resetReferenceVerts();

    // routines related to multi-threading
    //! keep what the projection produced.  Called where the geometry is
    //! complete -- after face finding, or after HLR when no faces are found.
    virtual void captureGeometry();
    //! put a stored projection back into a geometry object.  False when there
    //! was nothing stored, or when it did not read back element for element
    virtual bool restoreStoredGeometry();
    //! the state's making came to nothing (PropertyProjectedGeometry::
    //! isNothingDrawn): the drawing is taken away, as before any was made
    void installNothing();
    //! what the view has drawn, and what the views made from it read, gone
    virtual void dropDrawing();

    virtual void postHlrTasks();
    void makingFailed() override;
    //! whether another value of prop is another drawing, with elements that
    //! may be numbered otherwise: what the view looks at and from where. Not
    //! the scale, nor what only shows or hides
    virtual bool changesTheDrawing(const App::Property& prop) const;
    //! the objects whose shapes the drawing is made of: the sources, and for
    //! a view made from another what that one is made of
    virtual std::vector<App::DocumentObject*> drawingInputs() const;
    //! Before a recompute: the view has nothing drawn since its file was
    //! opened and nothing stored, so the shapes it would be drawn of are
    //! kept, as the file has them, until its first drawing
    //! (inputsChangedSinceOpen())
    void keepInputsOfOpen();
    //! whether the first drawing is of other shapes than the file's: its
    //! numbers have nothing to be checked against then, as with a view
    //! value changed first of all. Compared in order, each vertex's point
    //! and each edge's middle: shapes made again as they were are the same
    //! (register 971)
    bool inputsChangedSinceOpen() const;
    void makingCancelled();
    std::vector<App::DocumentObject*> madeAtItsEnd() const override;
    void facesEndedWithout();
    //! the view had nothing drawn when its file was opened, and has drawn
    //! nothing since: what a format kept by number alone is put on at its
    //! first drawing cannot be checked (CosmeticExtension::syncGeomFormatNames)
    bool drewNothingSinceOpen() const { return m_emptyAtOpen && !m_drewSinceOpen; }
    //! The document is a copy a worker opened to recompute, and the view was
    //! touched as it was taken: the job makes it, and tells what that
    //! changed. Made as the copy opens, a dimension it leaves without its
    //! edge was marked before anything was recorded, and only the error went
    //! back, not the mark (register 971). Not a view that only waits for its
    //! source: what it is drawn of is the file's still, and it is drawn as the
    //! file opened by the main process is -- without it an older dimension,
    //! no name nor centre saved, had nothing to be matched against after the
    //! source was made, and ended in error (register 1277). And not a view
    //! with such a dimension, whatever it was touched for: only the drawing
    //! it had tells which elements that one means (register 1334)
    bool leftToTheJob() const;
    //! A recompute begins, the first since the open: a view whose first
    //! drawing is still being made, with a dimension only that drawing tells
    //! the elements of (DrawViewDimension::needsDrawingOfFile()), is drawn
    //! now, on this thread, or the dimension measured to its edges if they
    //! are drawn already and only its faces are not. Made again by the recompute, that making was
    //! dropped before it had drawn anything, and the dimension was measured
    //! first against the new drawing (register 1337)
    void drawBeforeRecompute();
    //! What this process's makings came to, for the tests
    //! (TechDraw._makingCounts(), docs/TechDrawStoredGeometry.md sec 12):
    //! the projections begun; the makings a later one superseded that still
    //! ran to their end; and those superseded while they waited in the
    //! thread pool, dropped there
    struct MakingCounts
    {
        long projections = 0;
        long supersededRan = 0;
        long supersededDropped = 0;
    };
    static MakingCounts makingCounts();
    static void resetMakingCounts();

    //! a making's end, with edges drawn or none
    void noteDrawing(bool drew)
    {
        if (m_drewSinceOpen) {
            if (drew) {
                // a later drawing: measured against the one before it
                m_drawingUnchecked = false;
            }
            return;
        }
        if (drew) {
            m_drewSinceOpen = true;
            m_drawingUnchecked = m_emptyAtOpen || inputsChangedSinceOpen();
            m_inputsOfOpen.clear();
            m_inputsKept = false;
        }
        else {
            m_emptyAtOpen = true;
        }
    }
    //! the drawing the view has is its first since it had nothing drawn when
    //! its file was opened: no table before it, and nothing drawn that its
    //! numbers could be checked against
    bool drawingUnchecked() const { return m_drawingUnchecked; }
    virtual void postFaceExtractionTasks();
    void checkHatchFaces(App::DocumentObject* hatch, const std::vector<std::string>& subNames,
                         const std::vector<std::string>& saved);
    //! the faces of `subNames` this view does not have, once it has faces
    QStringList lostHatchFaces(const std::vector<std::string>& subNames) const;
    //! why a hatch of `subNames` is in error -- none of its faces is in this
    //! view -- or empty: some left is this view's warning, not the hatch's error.
    //! `saved`, what the hatch recorded of each (SavedNames): a face of which
    //! nothing was ever recorded is "not in" the view, never there to be lost;
    //! one that was is "no longer" in it (register 637)
    std::string hatchFacesWhy(const std::vector<std::string>& subNames,
                              const std::vector<std::string>& saved) const;
    bool waitingForFaces() const { return m_waitingForFaces; }
    bool waitingForHlr() const { return m_waitingForHlr; }
    //! how many makings of its geometry have begun (buildGeometryObject):
    //! one begun makes the view's balloons and dimensions when it ends
    uint64_t makingsBegun() const { return m_makingsBegun; }
    bool waitingForResult() const override;
    //! whether what a thread has made for this view is taken (StartMaking.h): one
    //! in no document by then has its making called off, and is left touched
    bool takesMaking();

protected:
    //! the error of a view whose sources give no shape: none linked, or none
    //! with a shape (docs/TechDrawErrors.md 3.2)
    App::DocumentObjectExecReturn* nothingToDraw(bool noSources);
    void onHlrFinished(GeometryObjectPtr result);
    void onFacesFinished(std::shared_ptr<std::vector<FacePtr>> faces);
    void abortMakeGeometry();
    //! stop every thread still making this view's result -- the projection
    //! here, a section's cut, a detail's piece
    virtual void abortMaking();
    void waitingForFaces(bool s) { m_waitingForFaces = s; }
    void waitingForHlr(bool s) { m_waitingForHlr = s; }

    bool checkXDirection() const;

    TechDraw::GeometryObjectPtr m_geometryObject;
    Base::BoundBox3d bbox;

    void onChanged(const App::Property* prop) override;
    void unsetupObject() override;
    void onDocumentRestored() override;
    void onUndoRedoFinished() override;
    void Restore(Base::XMLReader& reader) override;

    void buildGeometryObject(const Part::TopoShape& shape, const gp_Ax2& viewAxis);
    void makeGeometryForShape(const Part::TopoShape& shape);//const??
    void partExec(const Part::TopoShape& shape);

    struct ExtractFaceParams {
        std::string featureName;
        std::shared_ptr<Base::SequencerLauncher> progress;
        std::vector<BaseGeomPtr> goEdges;
        std::shared_ptr<std::vector<FacePtr>> faces;
        /// UseWireJoiner's value: the face finder to use
        bool wireJoiner = false;
        /// newFaceFinder(), read on the main thread: the worker reads no
        /// preference (ParameterWorkerScope)
        bool newFaceFinder = false;
        /// DrawUtil::crazyEdgesAllowed(), for the faces' wires
        bool allowCrazyEdges = false;
    };
    static void extractFaces(const ExtractFaceParams &params);

    virtual void addPoints();

    static void findFacesNew(const ExtractFaceParams &params,
                             const std::vector<TechDraw::BaseGeomPtr>& goEdges);
    static void findFacesOld(const ExtractFaceParams &params,
                             const std::vector<TechDraw::BaseGeomPtr>& goEdges);
    static void findFacesJoined(const ExtractFaceParams &params,
                                const std::vector<TechDraw::BaseGeomPtr>& goEdges);
    /// UseWireJoiner was read from the file being restored
    bool wireJoinerRestored = false;
    /// what an undo or a redo in progress put back, drawn once it is done
    /// (onUndoRedoFinished): the stored projection, or only the records of
    /// cosmetic edges, centre lines or cosmetic vertices (617)
    bool m_undoneProjection = false;
    bool m_undoneEdges = false;
    bool m_undoneLines = false;
    bool m_undoneVertices = false;
    /// What a thread made for it came while it was in no document (takesMaking)
    bool m_makingDropped {false};

    Base::Vector3d shapeCentroid;

    bool m_handleFaces;

    Part::TopoShape m_saveShape;  //TODO: make this a Property.  Part::TopoShapeProperty??
    Base::Vector3d m_saveCentroid;//centroid before centering shape in origin

    std::vector<TechDraw::VertexPtr> m_referenceVerts;

private:
    bool nowUnsetting = false;
    //! whether the view was out of date when the document was written.  Read
    //! in onDocumentRestored, because the restore purges the touched flag
    //! before the page that has to make the decision is reached.
    bool m_restoredOutOfDate = false;
    //! out of date, but only waiting for its source, which was not written
    //! yet: said by a worker's copy
    bool m_restoredWaiting = false;
    //! since the file was opened: whether a making drew edges, and whether
    //! one ended with none before any did. A view made in this session has
    //! drawn (noteDrawing)
    bool m_drewSinceOpen = true;
    bool m_emptyAtOpen = false;
    //! an undo or a redo put back a state with no drawing stored: what is
    //! drawn is of the state it left, until a making ends
    bool m_drawingOfAnother = false;
    //! drawingUnchecked()
    bool m_drawingUnchecked = false;
    bool m_geometryFromStore = false;
    //! keepInputsOfOpen()
    std::vector<TopoDS_Shape> m_inputsOfOpen;
    bool m_inputsKept = false;

    //! the keys (geometryKey()) of one kind of element of a table, by number
    //! ("" for a cosmetic one), and the number of each key that only one
    //! element has
    struct ElementKeys
    {
        std::vector<std::string> byIndex;
        std::unordered_map<std::string, int> unique;
    };
    ElementKeys keysOf(TechDraw::GeometryObject& table, const std::string& kind,
                       const Base::Vector3d& centre) const;
    //! whether an element of `before` is found again in `after` at another number
    static bool renumbered(const ElementKeys& before, const ElementKeys& after);
    //! whether anything on this view refers to its elements by number
    bool hasReferences() const;
    //! a making installed its table in place of `before`: what it renumbered
    void measureRenumbering(const TechDraw::GeometryObjectPtr& before,
                            const Base::Vector3d& centreBefore);
    //! what the references on this view say: of the faces, or of the rest
    void measureReferences(bool faces);
    //! the keys of the table installed, by kind, while it is measured
    std::map<std::string, ElementKeys> m_keysNow;
    //! the faces of the table before, until the new table's faces are found
    ElementKeys m_facesBefore;
    bool m_hasFacesBefore = false;
    //! the kinds the last making renumbered (wasRenumbered())
    std::set<std::string> m_renumbered;
    //! the centre the installed table was made under
    Base::Vector3d m_tableCentre;
    std::string m_measured;
    /// When its last recompute began, and the time from then noted once it
    /// is complete
    std::chrono::steady_clock::time_point m_madeSince;
    void noteMade();
    /// The stored projection drawn: true if there was one to install
    bool installStored();
    //! a stored projection's cosmetics made again from the records where
    //! they do not name them one for one (371)
    void refreshStoredCosmetics();
    //! a projection installed or made: the drawing follows (GeometryRevision)
    void bumpGeometryRevision();
    bool m_waitingForFaces = false;
    bool m_waitingForHlr = false;
    uint64_t m_makingsBegun = 0;

    std::unique_ptr<QFutureWatcher<void>> m_hlrWatcher;
    std::unique_ptr<QFutureWatcher<void>> m_faceWatcher;
    std::shared_ptr<Base::SequencerLauncher> m_progress;
};

using DrawViewPartPython = App::FeaturePythonT<DrawViewPart>;

}//namespace TechDraw

#endif// #ifndef DrawViewPart_h_
