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

}  // namespace PMI

#endif  // PMI_ELEMENTREFERENCE_H
