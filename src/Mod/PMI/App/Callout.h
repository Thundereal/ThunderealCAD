// SPDX-License-Identifier: LGPL-2.1-or-later

/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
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

#ifndef PMI_CALLOUT_H
#define PMI_CALLOUT_H

#include <array>
#include <functional>
#include <string>
#include <vector>

#include <Bnd_Box.hxx>
#include <gp_Ax3.hxx>
#include <gp_Pnt.hxx>
#include <TopoDS_Shape.hxx>

#include <App/PropertyGeo.h>
#include <App/PropertyLinks.h>
#include <App/PropertyStandard.h>
#include <App/PropertyUnits.h>
#include <Mod/Part/App/PropertyTopoShape.h>

#include "Annotation.h"

namespace PMI
{

class Drawing;
class ElementReference;
class View;

/** What an annotation looks like (docs/GDandT.md sec 6): drawn from its
 * semantics on every recompute, never the other way round.
 *
 * The drawing lies in Plane -- x the reading direction, y up, z toward the
 * reader -- with a leader to the feature. Plane is placed from the feature
 * (AutoPlace) until the user moves it. Presentation is the result: strokes as
 * edges and fills as faces, in the part's coordinates, which the view draws,
 * STEP writes tessellated and a drawing reads. EquivalentText is the CAx-IF
 * "equivalent unicode string" of the annotation, for checking.
 */
class PMIExport Callout: public Annotation
{
    PROPERTY_HEADER_WITH_OVERRIDE(PMI::Callout);

public:
    Callout();

    const char* getViewProviderName() const override
    {
        return "PMIGui::ViewProviderCallout";
    }

    App::PropertyPlacement Plane;
    App::PropertyLength TextHeight;
    App::PropertyBool AutoPlace;
    App::PropertyBool ShowLeader;
    /// Another callout this one is stacked under (docs/GDandT.md sec 6.4):
    /// its plane, below its drawing, on its leader
    App::PropertyLink AttachedTo;
    /// The PMI views showing it (sec 6.3); the first whose AnnotationPlane is
    /// set gives it its plane
    App::PropertyLinkList Views;
    /// The turn the camera of its plane's PMI view (planeView()) had when it
    /// was last placed, as a quaternion, also where that view's plane cannot
    /// hold it and it took a standard one; a single 0 without such a view, or
    /// to take its turn at the next placing (viewFrame()). While that view
    /// looks the same way its own turn stays, whatever became of the part
    /// since: a recompute turns no annotation. Empty in a new one, and in one
    /// of a file older than this
    /// Without such a view, where it was placed for a reader: Reader as it
    /// was then, and after it, where its text was moved clear of the part,
    /// by how much along its plane's right and up (register 1295)
    App::PropertyFloatList PlacedBy;
    /// The way to who made it, or last put it on something, in the part's
    /// coordinates (register 1273): of the planes that suit it as well its
    /// automatic place takes one that is read from there. It is chosen once
    /// (PlacedBy): looked at from elsewhere, or recomputed, it stays. Zero
    /// where nobody looked -- a script, an older file: the first of them
    App::PropertyVector Reader;
    Part::PropertyPartShape Presentation;
    /// Where each part of Presentation the view turns to read upright turns
    /// about, in Plane's coordinates: Presentation's sub-shapes after the
    /// first, which is what stays -- leaders, extension lines, marks on the
    /// part (docs/GDandT.md sec 6.5). Empty: nothing turns (a file's graphic)
    App::PropertyVectorList UprightAt;
    App::PropertyString EquivalentText;
    /// The graphic a file drew for it (docs/GDandT.md sec 5.1 step 3), in
    /// the set's coordinates: what is drawn while UseImported is set. None
    /// for a placeholder, where the file leaves the drawing to its reader
    Part::PropertyPartShape ImportedGraphic;
    /// The kind of graphic the file named it ('label', 'linear dimension':
    /// AP242's recommended practice, 8.4), written again with it
    App::PropertyString ImportedGraphicType;
    /// The name the file gave its graphic or placeholder ('Linear Size.13'),
    /// written again with it: many PMI may share one (STC-07's 31 radii)
    App::PropertyString ImportedGraphicName;
    /// The annotation placeholder the file gave it (AP242 ed2), empty for
    /// none: its kind ('linear dimension', 'general tolerance', 'note': the
    /// name of its geometric set) and its name, which need not be the
    /// graphic's; a third 'shared' when it is another PMI's placeholder too,
    /// one the file links both to (STC-06's hole callout, its diameter's and
    /// its depth's); 'hidden' after them when the file hid it (STC-06's 19).
    /// Written again with one, where its text is
    App::PropertyStringList ImportedPlaceholder;
    /// The file's graphic was curves (STEP: an annotation curve occurrence of
    /// polylines and circles, NIST CTC-05's), not tessellated: written so again
    /// while drawn as the file draws it
    App::PropertyBool ImportedAsCurves;
    /// The file hid it by its callout (an INVISIBILITY of the draughting
    /// callout, NIST FTC-09's 44), not its graphic: written so again, hidden
    App::PropertyBool ImportedHiddenCallout;
    /// The callout whose graphic from the file draws this one too, while
    /// both are as the file has them: a composite frame's upper segment, the
    /// PMI a graphic presents with it, a hole's size for its depth
    App::PropertyLink ImportedWith;
    /// Draw the file's graphic, or ours where its placeholder is, written
    /// named as the file named it; off once the callout is edited, and laid
    /// out from its semantics from then on
    App::PropertyBool UseImported;

    enum LeaderStyle
    {
        NoLeader,
        /// Ending in an arrowhead: frames, dimensions, notes
        ArrowLeader,
        /// Ending in a filled triangle on the feature: a datum (ISO 5459)
        TriangleLeader,
        /// Ending at the target, no terminator: a datum target
        PlainLeader,
    };

    /// The toleranced feature the callout is drawn to, or null
    virtual const ElementReference* calloutReference() const = 0;
    /// Draw the callout in its plane's coordinates at text height \a h
    virtual void layout(Drawing& d, double h) const = 0;
    /// The CAx-IF equivalent string
    virtual std::u32string equivalentText() const = 0;
    virtual LeaderStyle leaderStyle() const
    {
        return ArrowLeader;
    }
    /// The point a leader goes to; by default targetPoint() on the feature
    virtual bool calloutTarget(gp_Pnt& target) const;
    /// What is drawn on the part rather than in the plane, in the set's
    /// coordinates (a datum target's X): by default nothing
    virtual TopoDS_Shape mark(double h) const;

    /// Lay the callout out again: Plane (if AutoPlace), Presentation,
    /// EquivalentText
    void updatePresentation();
    /// Whether a change of \a prop is the user editing the callout: what
    /// it says, where it is, its size
    bool isEdit(const App::Property* prop) const;

    /// The frame the PMI view that gives it its plane has it in, in the
    /// part's coordinates: the view's, or its own Plane's where this very
    /// camera placed it already (PlacedBy). False without such a view
    bool viewFrame(gp_Ax3& frame) const;
    /// The plane the callout takes while AutoPlace is on, before stacking;
    /// by default defaultPlane() on its feature. \a target is where a
    /// leader goes.
    virtual bool autoPlane(double h, gp_Ax3& plane, gp_Pnt& target) const;

    /// A plane it can be put in, by the name of a kind of plane: "Face",
    /// "Top", "Front", "Right"
    struct PlaneChoice
    {
        const char* name;
        Base::Placement plane;
    };
    /// The planes its panel offers beside the automatic one: along the face
    /// it is on, where that is flat, and the part's three main planes, each
    /// where it can lie in it. None for one whose kind leaves no choice (an
    /// angle, a diameter), or that is stacked under another, whose plane it
    /// has
    std::vector<PlaneChoice> planeChoices() const;
    /// Where it lands in a plane of the user's choice, given as a view of it
    /// (right, up and toward the reader): beside what it is on, clear of the
    /// callouts before it in its set. False where it cannot lie in that plane
    bool placeIn(const gp_Ax3& view, Base::Placement& plane) const;

    /// The callout this one is stacked under, or null (also for a loop)
    Callout* attachedParent() const;
    /// The callout this one is drawn as one with, under it, when it is
    /// stacked under none, and how far below that one's bottom its own top
    /// is (\a below, at text height \a h): a composite frame's lower segment,
    /// flush under its upper (docs/GDandT.md sec 4.5). None by default
    virtual Callout* composedUnder(double h, double& below) const
    {
        (void)h;
        (void)below;
        return nullptr;
    }
    /// The rows of the frame it is one of, drawn as one (a composite frame's
    /// lower segments, counted from its upper or from one of them); 0 for none
    virtual int composedRows() const
    {
        return 0;
    }
    /// Whether the file's graphic of another callout (ImportedWith) draws
    /// this one too: nothing of its own is drawn then
    bool drawnByAnother() const;
    /// Whether, edited, the callout whose graphic drew it too (ImportedWith)
    /// is drawn from what it says as well: the two are one drawing (a
    /// composite frame). Else that graphic stays -- one of the 32 radii of a
    /// "32X R" edited does not make 32 callouts of it
    virtual bool editTakesHost() const
    {
        return false;
    }

    /// Whether \a view shows it
    bool inView(const View* view) const;
    /// The view whose plane it lies in, or null
    View* planeView() const;

    /// The plane a callout on \a feature takes: the face's own if planar,
    /// else the standard view looking most squarely at it; \a target is the
    /// point on the feature the leader goes to
    /// With \a reads the callout it is for, whose Reader then has a say
    static bool defaultPlane(const ElementReference* feature, double h, gp_Ax3& plane,
                             gp_Pnt& target, const Callout* reads = nullptr);
    /// The point on the feature a leader goes to
    static bool targetPoint(const ElementReference* feature, gp_Pnt& target);

    /// A number as a drawing writes it: \a decimals places, or (-1) as few
    /// as it needs
    static std::u32string number(double value, int decimals = -1);

    /// Whether an undo, a redo or a cancel is putting \a doc back into a
    /// state its history has, and with it the place of each callout: nothing
    /// is to be placed again for what it writes (register 1489). Without the
    /// history a recompute made after the step is not taken back
    static bool placesPutBack(const App::Document* doc);

protected:
    /// Placed anew by what a user did, no recompute: Automatic chosen, put on
    /// another element
    virtual void placedAgain()
    {}
    bool way(gp_Dir& dir) const override;
    /// Whether way() is where a flat face looks, away from the part: the
    /// opposite is another way then, as it is not for a length or an axis
    virtual bool looks() const;
    bool placedAnew(const gp_Dir* before) override;
    /// Whether what it is on can be drawn in the plane it has
    virtual bool fitsPlane() const
    {
        return true;
    }

    /// placeIn() without the other callouts: by default up and to the right
    /// of the point the leader goes to, away from the part
    virtual bool planeIn(const gp_Ax3& view, double h, gp_Ax3& plane) const;
    /// Whether it stands below that point in \a plane: those landing together
    /// there are stacked down, not up into the part. Never where it stands
    /// beside the part or on its face
    virtual bool standsBelow(const gp_Ax3& plane) const;
    /// Whether a plane square to \a z holds what it shows: any does for a
    /// frame or a text on a leader
    virtual bool holds(const gp_Dir& z) const
    {
        (void)z;
        return true;
    }

    void onChanged(const App::Property* prop) override;
    void onDocumentRestored() override;
    /// How many callouts before this one in the set land near \a mine on
    /// a parallel plane
    int autoSlot(const gp_Ax3& mine, double h) const;
    /// Touches the auto-placed callouts after this one in its set: their
    /// slots are taken by where this lands, which they do not depend on
    void touchLaterSlots() const;
    /// PlacedBy, set to the view that gives it its plane now
    void keepPlacedBy();

    /// The part's six main views, each its right, up and toward the reader,
    /// in the order they are taken in where nothing else decides
    static const std::array<gp_Ax3, 6>& mainViews();
    /// The one of them that looks most along \a toward
    static const gp_Ax3& mainView(const gp_Dir& toward);
    /** Which of \a from, directions toward the reader that suit it equally,
     * its plane takes (register 1273). Without a Reader the first. Else the
     * one it has, if it was chosen for this Reader; else, of those facing him
     * and not too flat, one where what is drawn lies beside the part as he
     * sees it before one where it lies on it, and of these the one facing him
     * most, the first of those that do so about as well.
     * \a drawn gives the corners of what is drawn there, in the part's
     * coordinates; \a shut whether there it would point into the part
     */
    gp_Dir chosen(const std::vector<gp_Dir>& from,
                  const std::function<std::vector<gp_Pnt>(const gp_Dir&)>& drawn = {},
                  const std::function<bool(const gp_Dir&)>& shut = {}) const;
    /// The box of \a part's shape, kept while that is the same
    const Bnd_Box& boxOf(const App::DocumentObject* part) const;
    /// The corners of the box round the parts it refers to; none without one
    std::vector<gp_Pnt> partCorners() const;
    /// Whether it was placed for its Reader already (PlacedBy), and stays
    bool placedForReader() const;
    /** How far along \a plane's right and up its text on a leader is to go
     * from there to stand clear of the part as its Reader sees both
     * (register 1295): up and to the right, or straight to the right where
     * that is shorter. None without a Reader, where it is clear, or where it
     * lies wholly on the part and the way out is long. Chosen once, as the
     * plane is (PlacedBy)
     */
    std::pair<double, double> clearOfPart(const gp_Ax3& plane, double h) const;

    /// Set while the callout changes its own properties (its plane as it is
    /// placed, a limits dimension's deviations about a nominal measured
    /// again): no edit by the user
    bool _placing = false;
private:
    /// Where it lands placed on its own (calloutTarget, then autoPlane),
    /// as another's autoSlot asks: kept through one recompute while none of
    /// its own properties changes and what it is placed from is the same
    /// shapes; else each placement asked of every one before it in the set
    /// (a set's recompute quadratic in callouts: 400 took 1.7 s)
    bool landing(double h, gp_Ax3& plane, gp_Pnt& target) const;
    /// The shapes a placement is made from: of the objects it links to, and
    /// of the parts their features refer to
    std::vector<TopoDS_Shape> landingInputs() const;
    struct Landing
    {
        bool valid = false;
        bool ok = false;
        double h = 0;
        unsigned long recompute = 0;
        std::vector<TopoDS_Shape> inputs;
        gp_Ax3 plane;
        gp_Pnt target;
    };
    mutable Landing _landing;
    mutable std::vector<std::pair<TopoDS_Shape, Bnd_Box>> _boxes;
    /// clearOfPart() of the last autoPlane(), for keepPlacedBy()
    mutable std::pair<double, double> _clear {0, 0};
};

}  // namespace PMI

/// A PMI callout's frame laid out at lettering height `fontSize`, for a client that does
/// not link this module and looks this up by name in it once loaded (GetProcAddress, dlsym):
/// TechDraw's balloon of a callout (QGIPMICallout). `drawing` is its strokes and fills, as
/// edges and faces in the callout's plane; `bounds` its extent there: xmin, ymin, xmax, ymax.
/// False, and nothing given, when `callout` is no PMI::Callout or draws nothing. Without this
/// module (it needs the OCCT fork) there is nothing to find, and a client draws a plain
/// balloon.
extern "C" PMIExport bool PMI_CalloutLayout(App::DocumentObject* callout,
                                            double fontSize,
                                            TopoDS_Shape& drawing,
                                            double bounds[4]);

#endif  // PMI_CALLOUT_H
