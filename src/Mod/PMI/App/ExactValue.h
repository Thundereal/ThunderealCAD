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

#ifndef PMI_EXACTVALUE_H
#define PMI_EXACTVALUE_H

#include <App/PropertyUnits.h>

namespace PMI
{

/** A drawing value shown with the decimals it has (register 724): at least
 * the user's, more where the value has them, at most 6. A tolerance of
 * 0.254 mm read "0.25 mm" in the Property View at the user's 2 decimals,
 * a different value than the drawing's. The item is PMIGui's
 * (PropertyExactUnitItem.h); it is named on the property where the property
 * is made, and nothing of it is saved.
 */
inline void showExact(App::PropertyQuantity& prop)
{
    prop.setEditorName(
        prop.getTypeId().isDerivedFrom(App::PropertyQuantityConstraint::getClassTypeId())
            ? "PMIGui::PropertyExactUnitConstraintItem"
            : "PMIGui::PropertyExactUnitItem");
}

}  // namespace PMI

#endif  // PMI_EXACTVALUE_H
