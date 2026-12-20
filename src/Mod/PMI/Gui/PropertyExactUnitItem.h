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

#ifndef PMIGUI_PROPERTYEXACTUNITITEM_H
#define PMIGUI_PROPERTYEXACTUNITITEM_H

#include <QDoubleSpinBox>
#include <QString>

#include <Base/Quantity.h>
#include <Gui/propertyeditor/PropertyItem.h>
#include <Mod/PMI/PMIGlobal.h>

namespace PMIGui
{

/** A drawing value shown as the drawing gives it (register 724): a tolerance
 * of 0.254 mm read "0.25 mm" at the user's 2 decimals. The decimals that
 * show \a value whole -- at least \a least, more where it has them, at most
 * 6, with no trailing zeros past \a least.
 */
PMIGuiExport int exactDecimals(double value, int least);

/// \a quantity as the user's units write it, with exactDecimals() of the
/// number shown; a format other than fixed decimals is left at \a least
PMIGuiExport QString exactUserString(Base::Quantity quantity, int least);

/// The Property View item of a PMI drawing value (App::PropertyQuantity,
/// App::PropertyDistance): shown with exactDecimals(), edited as before
class PMIGuiExport PropertyExactUnitItem: public Gui::PropertyEditor::PropertyUnitItem
{
    Q_OBJECT
    PROPERTYITEM_HEADER

protected:
    QVariant toString(const QVariant& prop) const override;
    PropertyExactUnitItem();
};

/// The same for a constrained one (App::PropertyLength)
class PMIGuiExport PropertyExactUnitConstraintItem
    : public Gui::PropertyEditor::PropertyUnitConstraintItem
{
    Q_OBJECT
    PROPERTYITEM_HEADER

protected:
    QVariant toString(const QVariant& prop) const override;
    PropertyExactUnitConstraintItem();
};

/// A panel's field for a drawing value in mm: reads it with exactDecimals()
/// and the user's decimals, keeps 6
class PMIGuiExport ExactSpinBox: public QDoubleSpinBox
{
public:
    explicit ExactSpinBox(QWidget* parent = nullptr);

protected:
    QString textFromValue(double value) const override;
};

}  // namespace PMIGui

#endif  // PMIGUI_PROPERTYEXACTUNITITEM_H
