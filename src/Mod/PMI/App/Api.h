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

#ifndef PMI_API_H
#define PMI_API_H

#include <string>
#include <vector>

#include <Base/Placement.h>
#include <Mod/PMI/PMIGlobal.h>

namespace App
{
class Document;
class DocumentObject;
}

namespace PMI
{

class AnnotationSet;
class Callout;
class Datum;
class DatumTarget;
class ElementReference;
struct ReferenceSide;
class TolerancedFeature;
class View;

/** What the commands do, App side: headless, scriptable, tested
 * (docs/GDandT.md sec 3, 4). The Gui commands are one call each to these.
 */
namespace Api
{
/** A face, an edge or a vertex picked on a part, as an annotation refers
 * to it: the solid body of a PartDesign Body that holds it, and its name in
 * the solid body's shape -- a pick lands on the Body's tip feature, (Body,
 * "Hole.Face6"), and must become (Solid, "Face7"). An element of a shape
 * that is no Body stays as it is. False, with \a why, if it is none of a
 * solid's.
 */
PMIExport bool solidReference(App::DocumentObject* obj, const std::string& subname,
                              App::DocumentObject*& solid, std::string& face, std::string& why);

/** Where the coordinates that the annotations of \a part are in stand in the
 * document: a Body's annotations are in it and move with it, another shape's
 * are beside it, in what it is in, and its own Placement is none of theirs.
 */
PMIExport Base::Placement space(App::DocumentObject* part);

/** Where the coordinates that the annotations of \a solid are in were seen
 * by a pick of it, (\a obj, \a subname): a part is seen where what it is in
 * stands, and at each link to it. Its inverse takes the point picked to them.
 */
PMIExport Base::Placement spaceAt(App::DocumentObject* obj, const std::string& subname,
                                  App::DocumentObject* solid);

/** The set annotating \a part (a Body, one of its solid bodies, or another
 * shape), made if \a create: in the Body, or beside the shape.
 */
PMIExport AnnotationSet* getSet(App::DocumentObject* part, bool create = true);

/** The set's toleranced feature on exactly these faces of \a solid, made if
 * there is none (sec 4.2: one per face set, shared).
 */
PMIExport TolerancedFeature* feature(AnnotationSet* set, App::DocumentObject* solid,
                                     const std::vector<std::string>& faces,
                                     const char* kind = nullptr);

/** Put \a side of an annotation on \a faces of \a solid, as \a kind
 * ("WholePart" names no face). Throws for a kind that is none and for an
 * element the solid has not, as feature() does. False, and nothing done,
 * with no solid or nothing to be on.
 */
PMIExport bool refer(ReferenceSide& side, App::DocumentObject* solid,
                     const std::vector<std::string>& faces, const char* kind = nullptr);

/** What is left of a file from before the references were the annotations'
 * own, when the read of \a doc is over: each annotation takes over what its
 * Feature objects (PMI::TolerancedFeature) hold and lets go of them, and the
 * objects nothing but a set lists go. Nothing is left touched by it, and it is
 * no step to undo. How many objects went.
 */
PMIExport int dropUnusedFeatures(App::Document& doc);

/// The set's datum reference frame with exactly these compartments, made if
/// there is none: one per distinct frame (CAx-IF sec 6.9.8)
PMIExport App::DocumentObject* frame(AnnotationSet* set, const std::vector<std::string>& compartments);

/// The first datum letter the solid has not used (ASME skips I, O, Q)
PMIExport std::string nextDatumLetter(AnnotationSet* set, App::DocumentObject* solid);
/** The text height for the annotations of \a part (register 1393): the
 * diagonal of the box round it, in its own axes, over \a divisor, no more
 * than a quarter of the box's middle size -- a rod's text is not higher than
 * the rod is thick -- as one of the usual sizes of lettering, 1.8, 2.5, 3.5,
 * 5, 7, 10, 14 and so on up and down (ISO 3098), between two rather the
 * smaller. 3.5 for a part with no size.
 */
PMIExport double textHeightFor(const App::DocumentObject* part, double divisor);
/** The text height a new annotation of \a set gets, and the set keeps: its
 * own, where it has one; else the one most of its annotations have, of two
 * the later's -- a file from before the set had one, or a STEP file; else by
 * its part.
 */
PMIExport double textHeight(AnnotationSet* set, double divisor);
/// The callout \a callout is stacked under by default (docs/GDandT.md sec
/// 6.4): the set's last one on the same feature, or null. A linear or an
/// angular dimension, drawn with its own lines, is never in a stack.
PMIExport Callout* stackUnder(const Callout* callout);
/// Whether \a callout is a dimension drawn between lines of its own -- a
/// width, the length of a straight edge, a distance, an angle: it stands by
/// itself, in the plane that holds what it measures, and under no other
PMIExport bool ownLines(const Callout* callout);

/// One thing a dimension on some elements can be
struct DimensionChoice
{
    /// Dimension::TypeValue
    long type;
    /// From the first element to the second: a distance, an angle. Else all
    /// of them are its one side
    bool between = false;
    /// Of such a one, what is taken of each side (ElementReference::KindValue)
    long kind = 0;
    long secondKind = 0;
};
/** What a dimension on the elements \a subs of \a part can be: first what
 * the command makes of them, then what else they have -- a hole its radius,
 * two equal holes one diameter for both beside their distance. Empty, with
 * \a why, where they have no dimension.
 */
PMIExport std::vector<DimensionChoice> dimensionsOn(App::DocumentObject* part,
                                                    const std::vector<std::string>& subs,
                                                    std::string& why);

/// The features a callout is about: a dimension's, or the one feature of a
/// tolerance, a datum or a note
PMIExport std::vector<const ElementReference*> referencesOf(const Callout* callout);

/// Whether \a view looks at its part from a slant: along none of the part's
/// three axes
PMIExport bool slanted(const View* view);
/** The annotations of \a view's part that face its camera, what a new view
 * is filled with: those whose plane lies square to it, read from its side.
 * From a slant none does as a rule, and it is all that are seen from their
 * front.
 */
PMIExport std::vector<Callout*> facing(const View* view);
/** \a callouts shown in \a view too, beside the views they are in; how many
 * were not in it before. Those of another part are left out.
 *
 * No annotation turns by it. A view whose AnnotationPlane is on gives its
 * plane to what is placed automatically: where one that comes in would turn
 * into it, that is switched off. Where it is on for annotations already in
 * the view, which would turn back without it, the one that comes in stays as
 * it stands instead, its automatic position off.
 *
 * Datum targets go with their datum (register 1387): a datum brings its
 * targets, and a target its datum, with the others, where that is not in the
 * view yet.
 */
PMIExport int show(View* view, const std::vector<Callout*>& callouts);
/** \a callouts taken out of \a view alone, the other views they are in kept;
 * how many were in it. They stay in the set, and none turns by it: one that
 * stands by this view's plane stays as it stands, its automatic position off.
 * A datum takes its targets along; a target alone goes alone.
 */
PMIExport int hide(View* view, const std::vector<Callout*>& callouts);
/** \a targets made targets of \a datum, or, with none, of a new datum of the
 * next free letter (register 1387); that datum, or null with \a why. Each
 * keeps its number where it is free there, else it has the next one; the
 * others keep theirs, which a drawing may name. Of a new datum they are
 * numbered from 1, in their order. In the PMI views they are
 * where the datum is, a new one where the first of them was. The datum they
 * leave stays, with no target left too: tolerances name it by its letter.
 */
PMIExport Datum* moveTargets(const std::vector<DatumTarget*>& targets, Datum* datum,
                             std::string& why);

/** The camera of \a view set to \a camera, in the document's coordinates; how
 * many annotations followed it. Those placed automatically in the view's
 * plane do where it looks straight at the part. From a slant all stay as they
 * stand: the view gives its plane to nothing from then on, and the ones that
 * stood by it lose their automatic position.
 * From a slant to straight it gives its plane again, as a view made there
 * does: all that are placed automatically follow, but for those another of
 * their views gives its plane (register 1272). A view that looked straight
 * before and gives none keeps to that.
 */
PMIExport int lookFrom(View* view, const Base::Placement& camera);

/// A callout that applies to a face, and how: "on" it, or citing a datum on
/// it ("datum A")
struct Applies
{
    Callout* callout;
    std::string how;
};

/** What applies to one face of a solid (docs/GDandT.md sec 6.5; upstream's
 * query of a feature's specifications): the callouts on a feature holding
 * the face ("on" it, or "all over" for one on the whole part), then the
 * tolerances whose datum frame cites a datum on it -- the datum letters are
 * the solid's own. In the set's order, each once.
 */
PMIExport std::vector<Applies> query(const App::DocumentObject* solid, const std::string& face);

/// What tolerances a face (docs/GDandT.md sec 8, coverage)
enum class Coverage
{
    /// Nothing: no callout is on it and the set has no general tolerance
    None,
    /// Only the set's general tolerance
    General,
    /// A callout on it, or one all over its part
    Annotated,
};

struct FaceCoverage
{
    const App::DocumentObject* solid;
    std::string face;
    Coverage coverage;
};

/** Every face of the set's part -- of each solid body of a Body -- and
 * what tolerances it: the "fully toleranced" question DimXpert's colours
 * answer. A face is annotated when a dimension, a tolerance, a datum, a
 * datum target or a note is on a feature holding it; a datum cited is not
 * the face toleranced. Faces in order, solid by solid.
 */
PMIExport std::vector<FaceCoverage> coverage(const AnnotationSet* set);
}  // namespace Api

}  // namespace PMI

#endif  // PMI_API_H
