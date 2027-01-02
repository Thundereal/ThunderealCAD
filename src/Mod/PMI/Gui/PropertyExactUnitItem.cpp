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

#include "PreCompiled.h"

#include <algorithm>
#include <cmath>

#include <QLocale>

#include <Base/UnitsApi.h>
#include <Gui/FieldGuard.h>

#include "PropertyExactUnitItem.h"

using namespace PMIGui;

int PMIGui::exactDecimals(double value, int least)
{
    constexpr int most = 6;
    least = std::clamp(least, 0, most);
    // The value at the most decimals, as an integer: its trailing zeros are
    // the decimals it does not need
    const double scaled = std::round(std::fabs(value) * 1e6);
    if (!std::isfinite(scaled) || scaled > 9.0e15) {
        return least;
    }
    auto digits = static_cast<long long>(scaled);
    int decimals = most;
    while (decimals > least && digits % 10 == 0) {
        digits /= 10;
        --decimals;
    }
    return decimals;
}

QString PMIGui::exactUserString(Base::Quantity quantity, int least)
{
    auto format = quantity.getFormat();
    format.precision = least;
    quantity.setFormat(format);
    if (format.format != Base::QuantityFormat::Fixed) {
        return QString::fromStdString(quantity.getUserString());
    }
    // The number the user's units show: the value over their factor
    double factor = 1.0;
    std::string unit;
    quantity.getUserString(factor, unit);
    const double shown = factor != 0.0 ? quantity.getValue() / factor : quantity.getValue();
    format.precision = exactDecimals(shown, least);
    quantity.setFormat(format);
    return QString::fromStdString(quantity.getUserString());
}

namespace
{
QVariant exactText(const QVariant& prop, int least, bool expression,
                   const std::string& expressionText)
{
    QString text = exactUserString(prop.value<Base::Quantity>(), least);
    if (expression) {
        text += QStringLiteral("  ( %1 )").arg(Gui::shownFormula(expressionText));
    }
    return {text};
}
}  // namespace

PROPERTYITEM_SOURCE(PMIGui::PropertyExactUnitItem)

PropertyExactUnitItem::PropertyExactUnitItem() = default;

QVariant PropertyExactUnitItem::toString(const QVariant& prop) const
{
    return exactText(prop, decimals(), hasExpression(),
                     hasExpression() ? getExpressionString() : std::string());
}

PROPERTYITEM_SOURCE(PMIGui::PropertyExactUnitConstraintItem)

PropertyExactUnitConstraintItem::PropertyExactUnitConstraintItem() = default;

QVariant PropertyExactUnitConstraintItem::toString(const QVariant& prop) const
{
    return exactText(prop, decimals(), hasExpression(),
                     hasExpression() ? getExpressionString() : std::string());
}

ExactSpinBox::ExactSpinBox(QWidget* parent)
    : QDoubleSpinBox(parent)
{
    // A file's value whole: 0.0002 in is 0.00508
    setDecimals(6);
}

QString ExactSpinBox::textFromValue(double value) const
{
    return locale().toString(value, 'f', exactDecimals(value, Base::UnitsApi::getDecimals()));
}

#include "moc_PropertyExactUnitItem.cpp"
