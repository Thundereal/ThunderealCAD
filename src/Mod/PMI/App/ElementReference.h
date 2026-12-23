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

#ifndef PMI_ELEMENTREFERENCE_H
#define PMI_ELEMENTREFERENCE_H

#include <string>
#include <vector>

#include <App/PropertyLinks.h>
#include <App/PropertyStandard.h>
#include <Mod/Part/App/PropertyTopoShape.h>

#include "Annotation.h"
#include "Geometry.h"

namespace PMI
{

/** What an annotation is on: elements of the part, and what is taken of them --
 * the faces, their axis, a centre plane (docs/GDandT.md sec 4.2; STEP's
 * shape_aspect).
 *
 * Not an object of the document: it works on properties of the object that
 * holds it, and keeps what it made of them. References point at the part's
 * result shape -- the Body's solid, not a feature inside it -- so a face a
 * later feature changes is still found. resolve() finds them (sec 7): by
 * name; failing that by the element history; failing that by the geometry
 * they had; failing that they are Broken, and kept where they were.
 */
class PMIExport ElementReference
{
public:
    enum KindValue
    {
        Integral,
        Axis,
        CentrePlane,
        CentrePoint,
        Apex,
        Group,
        AllAround,
        Between,
        /// The part, all of it: what a tolerance 'all over' is on. Refers
        /// to the part with no element named
        WholePart,
    };
    static const char* KindEnums[];

    /// The holder's properties it works on
    struct Properties
    {
        App::PropertyLinkSubList& references;
        App::PropertyEnumeration& kind;
        /// The faces resolved, or the derived axis / plane / point
        Part::PropertyPartShape& shape;
        /// The faces as last resolved: what a broken reference is drawn
        /// with, and what the geometry search compares with
        Part::PropertyPartShape& savedGeometry;
        /// The mapped names of the faces as last resolved
        App::PropertyStringList& savedNames;
        App::PropertyEnumeration& state;
        App::PropertyString& message;
    };

    ElementReference(const App::DocumentObject* holder, const Properties& properties);
    ElementReference(const ElementReference&) = delete;
    ElementReference& operator=(const ElementReference&) = delete;

    /// Find the references again and make everything below anew, on a
    /// recompute; false, and nothing touched, while the part is rolled back
    bool resolve();
    /// Everything below made again of the geometry it has saved, after what
    /// put that back without a recompute; the shape too unless \a kept, as an
    /// undo brings it back itself
    void deriveFromSaved(bool kept);

    KindValue getKind() const
    {
        return static_cast<KindValue>(_p.kind.getValue());
    }
    const char* kindName() const
    {
        return _p.kind.getValueAsString();
    }
    const App::PropertyLinkSubList& references() const
    {
        return _p.references;
    }
    /// The part referred to: the first object; null if none
    App::DocumentObject* part() const;
    TopoDS_Shape shape() const
    {
        return _p.shape.getShape().getShape();
    }
    TopoDS_Shape savedGeometry() const
    {
        return _p.savedGeometry.getShape().getShape();
    }
    Annotation::StateValue getState() const
    {
        return static_cast<Annotation::StateValue>(_p.state.getValue());
    }
    std::string message() const
    {
        return _p.message.getStrValue();
    }

    /// Whether it is a feature of size: a cylinder, a sphere, two opposed
    /// planes, or a pattern of them
    bool isSize() const
    {
        return _size;
    }
    /// The resolved faces' primitives, in order
    const std::vector<Primitive>& facePrimitives() const
    {
        return _faces;
    }
    /// The bores its planar faces close (Geom::bores): a depth on a
    /// counterbore's floor is of them
    /// Found when first asked for since the faces were resolved, from the
    /// part as it is: few are asked, and a document restored has its faces
    /// but was not executed
    const std::vector<Primitive>& borePrimitives() const;
    /// What a dimension measures to and a datum is simulated from: the
    /// derived element for a derived kind, else the surface of the faces
    /// (their common surface, or the first face's)
    const Primitive& primitive() const
    {
        return _primitive;
    }

    /// Whether it is on exactly these elements of \a part
    bool refersTo(const App::DocumentObject* part, const std::vector<std::string>& subs) const;
    /// Whether two are on the same place: the same elements, the same taken
    /// of them. What annotations on one feature are told by (a tolerance
    /// stacked under its hole's diameter, the segments of a composite frame);
    /// two that are none are the same
    static bool samePlace(const ElementReference* a, const ElementReference* b);
    /// What \a obj is on, its side \a side: an annotation's, or a Feature
    /// object's of a file from before they were the annotation's own; null
    /// if it is on nothing
    static const ElementReference* of(const App::DocumentObject* obj, std::size_t side = 0);

private:
    /// The faces of the part a WholePart reference is, as the part is now
    std::vector<TopoDS_Shape> wholePart() const;
    /// Make _faces, _primitive, _size and the shape from \a faces; false
    /// with \a why if the kind cannot be made from them
    /// With \a kept the shape is left as it is
    bool derive(const std::vector<TopoDS_Shape>& faces, std::string& why, bool kept = false);
    void setState(Annotation::StateValue state, const std::string& message = std::string());

    const App::DocumentObject* _holder;
    Properties _p;
    std::vector<Primitive> _faces;
    mutable std::vector<Primitive> _bores;
    mutable bool _boresFound = false;
    Primitive _primitive;
    bool _size = false;
};

/** One side of an annotation: the properties it refers with, and the
 * reference that works on them. A member of its annotation, which adds the
 * properties under its own names (PMI_ADD_REFERENCE_SIDE): one of most, two
 * of a distance or an angle.
 */
struct PMIExport ReferenceSide
{
    explicit ReferenceSide(const App::DocumentObject* holder);
    ReferenceSide(const ReferenceSide&) = delete;
    ReferenceSide& operator=(const ReferenceSide&) = delete;

    App::PropertyLinkSubList References;
    App::PropertyEnumeration Kind;
    /// The elements found, or the derived axis / plane / point
    Part::PropertyPartShape Shape;
    Part::PropertyPartShape SavedGeometry;
    App::PropertyStringList SavedNames;
    /// Whether they were found: an Annotation::StateValue
    App::PropertyEnumeration Condition;
    App::PropertyString Message;

    ElementReference reference;

    /// Whether it refers to anything
    bool active() const
    {
        return !References.getValues().empty();
    }
    /// Its reference, null if it refers to nothing
    const ElementReference* get() const
    {
        return active() ? &reference : nullptr;
    }
    /// What \a other holds taken over: the references, the kind, what was
    /// saved of them and their state; everything derived made again of it
    void take(const App::PropertyLinkSubList& references, const App::PropertyEnumeration& kind,
              const Part::PropertyPartShape& savedGeometry,
              const App::PropertyStringList& savedNames,
              const App::PropertyEnumeration& condition, const App::PropertyString& message);
    /// On nothing
    void clear();
    /// Found again, or with nothing referred to nothing left of it
    void resolve();

    static const char* kindDocumentation();
};

/** Adds the properties of the ReferenceSide \a _side_ of an annotation
 * under the names given, in its constructor, and makes it one of its sides.
 */
// NOLINTBEGIN(cppcoreguidelines-macro-usage)
#define PMI_ADD_REFERENCE_SIDE(_side_, _references_, _kind_, _shape_, _geometry_, _names_,        \
                               _condition_, _message_, _doc_)                                     \
    do {                                                                                          \
        _ADD_PROPERTY_TYPE(_references_, _side_.References, (nullptr), "PMI", App::Prop_None,     \
                           _doc_);                                                                \
        /* Refers, as the set's Part does: claims nothing */                                      \
        this->_side_.References.setReferOnly(true);                                               \
        _ADD_PROPERTY_TYPE(_kind_, _side_.Kind, (0L), "PMI", App::Prop_None,                      \
                           PMI::ReferenceSide::kindDocumentation());                              \
        this->_side_.Kind.setEnums(PMI::ElementReference::KindEnums);                             \
        /* The shape and the condition are not outputs: what depends on the annotation is */      \
        /* recomputed when one of them changes (docs/InputProperties.md sec 2) */                 \
        _ADD_PROPERTY_TYPE(_shape_, _side_.Shape, (TopoDS_Shape()), "PMI",                        \
                           App::PropertyType(App::Prop_ReadOnly | App::Prop_Transient),           \
                           "What the references are on the part now: the faces, edges or "        \
                           "points found, or the axis, plane or point taken of them. Read only.");\
        _ADD_PROPERTY_TYPE(_geometry_, _side_.SavedGeometry, (TopoDS_Shape()), "PMI",             \
                           App::PropertyType(App::Prop_Output | App::Prop_ReadOnly                \
                                             | App::Prop_Hidden),                                 \
                           "The references as last found: what a missing one is drawn with "      \
                           "and found again by.");                                                \
        _ADD_PROPERTY_TYPE(_names_, _side_.SavedNames, (), "PMI",                                 \
                           App::PropertyType(App::Prop_Output | App::Prop_ReadOnly                \
                                             | App::Prop_Hidden),                                 \
                           "The history names of the references as last found.");                 \
        _ADD_PROPERTY_TYPE(_condition_, _side_.Condition, (0L), "PMI",                            \
                           App::PropertyType(App::Prop_ReadOnly | App::Prop_Hidden),              \
                           "Whether the references were found: Ok, Remapped (found again by "     \
                           "history or exact shape), Broken (missing) or Invalid.");              \
        this->_side_.Condition.setEnums(PMI::Annotation::StateEnums);                             \
        _ADD_PROPERTY_TYPE(_message_, _side_.Message, (""), "PMI",                                \
                           App::PropertyType(App::Prop_Output | App::Prop_ReadOnly                \
                                             | App::Prop_Hidden),                                 \
                           "What is missing or was found again of the references.");              \
        this->addReferenceSide(&this->_side_);                                                    \
    } while (0)
// NOLINTEND(cppcoreguidelines-macro-usage)

}  // namespace PMI

#endif  // PMI_ELEMENTREFERENCE_H
