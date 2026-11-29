// SPDX-License-Identifier: LGPL-2.1-or-later
/****************************************************************************
 *                                                                          *
 *   This file is part of FreeCAD.                                          *
 *                                                                          *
 *   FreeCAD is free software: you can redistribute it and/or modify it     *
 *   under the terms of the GNU Lesser General Public License as            *
 *   published by the Free Software Foundation, either version 2.1 of the   *
 *   License, or (at your option) any later version.                        *
 *                                                                          *
 *   FreeCAD is distributed in the hope that it will be useful, but         *
 *   WITHOUT ANY WARRANTY; without even the implied warranty of             *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU       *
 *   Lesser General Public License for more details.                        *
 *                                                                          *
 *   You should have received a copy of the GNU Lesser General Public       *
 *   License along with FreeCAD. If not, see                                *
 *   <https://www.gnu.org/licenses/>.                                       *
 *                                                                          *
 ***************************************************************************/

#ifndef PMI_OCCTPMIFIELDS_H
#define PMI_OCCTPMIFIELDS_H

/** What PMIStep reads and writes of the fork OCCT's GD&T objects beyond
 * upstream's: the kind of graphic presenting a datum, dimension or tolerance,
 * and a tolerance per unit length or area. The one place that knows where the
 * fork keeps them, so that PMIStep builds against either fork kernel:
 *
 *  - since the ABI repair (OCCT LinkVibe-801 abi-repair, 4e8419cfde), in the
 *    fork-only XCAFDimTolObjects_*ObjectEx classes, upstream's own classes
 *    being upstream's layout again;
 *  - before it, as members of upstream's classes themselves.
 *
 * Which, by whether the Ex headers are installed. A stale install -- a repaired
 * kernel's headers left behind under an older kernel -- says yes here and then
 * fails to LINK, naming XCAFDimTolObjects_*ObjectEx: remove the installed
 * kernel's inc/ folder (or the whole prefix) and install the older kernel
 * again. The old branch goes once every box has the repaired kernel (after the
 * release).
 */

#include <TCollection_HAsciiString.hxx>
#include <XCAFDimTolObjects_DatumObject.hxx>
#include <XCAFDimTolObjects_DimensionObject.hxx>
#include <XCAFDimTolObjects_GeomToleranceObject.hxx>
#include <XCAFDimTolObjects_GeomToleranceUnitBasis.hxx>

#if __has_include(<XCAFDimTolObjects_GeomToleranceObjectEx.hxx>)
#define PMI_OCCT_EX_OBJECTS 1
#include <XCAFDimTolObjects_DatumObjectEx.hxx>
#include <XCAFDimTolObjects_DimensionObjectEx.hxx>
#include <XCAFDimTolObjects_GeomToleranceObjectEx.hxx>
#else
#define PMI_OCCT_EX_OBJECTS 0
#endif

namespace PMI::OcctFields
{

/// A new object, of the class that carries the fork's fields
inline Handle(XCAFDimTolObjects_DatumObject) newDatumObject()
{
#if PMI_OCCT_EX_OBJECTS
    return new XCAFDimTolObjects_DatumObjectEx();
#else
    return new XCAFDimTolObjects_DatumObject();
#endif
}

inline Handle(XCAFDimTolObjects_DimensionObject) newDimensionObject()
{
#if PMI_OCCT_EX_OBJECTS
    return new XCAFDimTolObjects_DimensionObjectEx();
#else
    return new XCAFDimTolObjects_DimensionObject();
#endif
}

inline Handle(XCAFDimTolObjects_GeomToleranceObject) newGeomToleranceObject()
{
#if PMI_OCCT_EX_OBJECTS
    return new XCAFDimTolObjects_GeomToleranceObjectEx();
#else
    return new XCAFDimTolObjects_GeomToleranceObject();
#endif
}

/// The kind of graphic presenting a datum, dimension or tolerance ('note',
/// 'label', ...), as a file named it. An object not made by new*Object() on
/// the repaired kernel keeps none
inline void setPresentationType(const Handle(Standard_Transient) & obj,
                                const Handle(TCollection_HAsciiString) & type)
{
#if PMI_OCCT_EX_OBJECTS
    if (auto d = Handle(XCAFDimTolObjects_DimensionObjectEx)::DownCast(obj)) {
        d->SetPresentationType(type);
    }
    else if (auto a = Handle(XCAFDimTolObjects_DatumObjectEx)::DownCast(obj)) {
        a->SetPresentationType(type);
    }
    else if (auto t = Handle(XCAFDimTolObjects_GeomToleranceObjectEx)::DownCast(obj)) {
        t->SetPresentationType(type);
    }
#else
    if (auto d = Handle(XCAFDimTolObjects_DimensionObject)::DownCast(obj)) {
        d->SetPresentationType(type);
    }
    else if (auto a = Handle(XCAFDimTolObjects_DatumObject)::DownCast(obj)) {
        a->SetPresentationType(type);
    }
    else if (auto t = Handle(XCAFDimTolObjects_GeomToleranceObject)::DownCast(obj)) {
        t->SetPresentationType(type);
    }
#endif
}

inline Handle(TCollection_HAsciiString)
    presentationType(const Handle(XCAFDimTolObjects_DimensionObject) & obj)
{
#if PMI_OCCT_EX_OBJECTS
    return XCAFDimTolObjects_DimensionObjectEx::Of(obj)->GetPresentationType();
#else
    return obj->GetPresentationType();
#endif
}

inline Handle(TCollection_HAsciiString)
    presentationType(const Handle(XCAFDimTolObjects_DatumObject) & obj)
{
#if PMI_OCCT_EX_OBJECTS
    return XCAFDimTolObjects_DatumObjectEx::Of(obj)->GetPresentationType();
#else
    return obj->GetPresentationType();
#endif
}

inline Handle(TCollection_HAsciiString)
    presentationType(const Handle(XCAFDimTolObjects_GeomToleranceObject) & obj)
{
#if PMI_OCCT_EX_OBJECTS
    return XCAFDimTolObjects_GeomToleranceObjectEx::Of(obj)->GetPresentationType();
#else
    return obj->GetPresentationType();
#endif
}

/// A tolerance per unit length or area (AP242's
/// geometric_tolerance_with_defined_unit / _area_unit)
struct Units
{
    XCAFDimTolObjects_GeomToleranceUnitBasis basis = XCAFDimTolObjects_GeomToleranceUnitBasis_None;
    double size = 0.;
    double secondSize = 0.;
};

inline Units units(const Handle(XCAFDimTolObjects_GeomToleranceObject) & obj)
{
#if PMI_OCCT_EX_OBJECTS
    const auto ex = XCAFDimTolObjects_GeomToleranceObjectEx::Of(obj);
    return {ex->GetUnitBasis(), ex->GetUnitSize(), ex->GetSecondUnitSize()};
#else
    return {obj->GetUnitBasis(), obj->GetUnitSize(), obj->GetSecondUnitSize()};
#endif
}

inline void setUnits(Handle(XCAFDimTolObjects_GeomToleranceObject) & obj,
                     XCAFDimTolObjects_GeomToleranceUnitBasis basis,
                     double size,
                     double secondSize)
{
#if PMI_OCCT_EX_OBJECTS
    XCAFDimTolObjects_GeomToleranceObjectEx::Ensure(obj)->SetUnitBasis(basis, size, secondSize);
#else
    obj->SetUnitBasis(basis, size, secondSize);
#endif
}

}  // namespace PMI::OcctFields

#endif  // PMI_OCCTPMIFIELDS_H
