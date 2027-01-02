/***************************************************************************
 *   Copyright (c) 2009 Jürgen Riegel <FreeCAD@juergen-riegel.net>         *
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

#include <cmath>
#include <algorithm>
#include <iomanip>
#include <limits>
#include <memory>
#include <mutex>
#include <sstream>
#include <string>

#include <unicode/decimfmt.h>
#include <unicode/dcfmtsym.h>
#include <unicode/locid.h>
#include <unicode/numfmt.h>
#include <unicode/unistr.h>

#include "NumberSigns.h"
#include "UnitsSchema.h"
#include "UnitsSchemasData.h"
#include "UnitsSchemasSpecs.h"
#include "Exception.h"
#include "Quantity.h"

using Base::UnitsSchema;
using Base::UnitsSchemaSpec;

namespace
{
/// The numbers' language and signs, worked out once
struct NumberStyle
{
    Base::NumberSigns signs;
    icu::Locale locale;
    icu::DecimalFormatSymbols symbols;
};

/// What setNumberSigns() was told, null before. The window's thread puts it
/// while others write lengths.
std::shared_ptr<const NumberStyle> toldStyle;
std::mutex toldStyleMutex;

std::shared_ptr<const NumberStyle> getToldStyle()
{
    std::lock_guard<std::mutex> guard(toldStyleMutex);
    return toldStyle;
}

std::string toUtf8(const icu::UnicodeString& s)
{
    std::string out;
    s.toUTF8String(out);
    return out;
}

bool useQtLikeGeneralScientific(const double value, const int precision)
{
    if (!std::isfinite(value) || value == 0.0 || precision <= 0) {
        return false;
    }

    const auto exponent = static_cast<int>(std::floor(std::log10(std::abs(value))));
    return exponent < -4 || exponent >= precision;
}

std::string localizeDecimalSeparator(std::string value, const icu::DecimalFormatSymbols& symbols)
{
    const std::string decimal = toUtf8(
        symbols.getSymbol(icu::DecimalFormatSymbols::kDecimalSeparatorSymbol)
    );
    if (decimal == ".") {
        return value;
    }

    auto pos = value.find('.');
    while (pos != std::string::npos) {
        value.replace(pos, 1, decimal);
        pos = value.find('.', pos + decimal.size());
    }

    return value;
}

std::string formatDefaultScientificLikeQt(
    const double value,
    const Base::QuantityFormat& format,
    const icu::DecimalFormatSymbols* symbols
)
{
    std::ostringstream out;
    out << std::setprecision(std::max(1, format.getPrecision())) << value;
    return symbols ? localizeDecimalSeparator(out.str(), *symbols) : out.str();
}

std::string formatNumberIcu(const double value, const Base::QuantityFormat& format)
{
    UErrorCode status = U_ZERO_ERROR;
    const auto told = getToldStyle();
    const icu::Locale locale = told ? told->locale : icu::Locale::getDefault();

    std::unique_ptr<icu::NumberFormat> nf(icu::NumberFormat::createInstance(locale, status));
    if (!U_SUCCESS(status) || !nf) {
        // Fallback: locale-independent formatting.
        std::ostringstream out;
        switch (format.format) {
            case Base::QuantityFormat::Fixed:
                out << std::fixed;
                break;
            case Base::QuantityFormat::Scientific:
                out << std::scientific;
                break;
            case Base::QuantityFormat::Default:
            default:
                break;
        }
        out << std::setprecision(format.getPrecision()) << value;
        return out.str();
    }

    if (told) {
        if (auto* df = dynamic_cast<icu::DecimalFormat*>(nf.get())) {
            df->setDecimalFormatSymbols(told->symbols);
        }
    }

    if (format.option & Base::QuantityFormat::OmitGroupSeparator) {
        nf->setGroupingUsed(false);
    }

    const int precision = format.getPrecision();
    switch (format.format) {
        case Base::QuantityFormat::Fixed:
            nf->setMinimumFractionDigits(precision);
            nf->setMaximumFractionDigits(precision);
            break;
        case Base::QuantityFormat::Scientific:
            if (auto* df = dynamic_cast<icu::DecimalFormat*>(nf.get())) {
                df->setScientificNotation(true);
                df->setMinimumFractionDigits(precision);
                df->setMaximumFractionDigits(precision);
                break;
            }
            [[fallthrough]];
        case Base::QuantityFormat::Default:
            if (useQtLikeGeneralScientific(value, precision)) {
                const auto* df = dynamic_cast<icu::DecimalFormat*>(nf.get());
                return formatDefaultScientificLikeQt(
                    value,
                    format,
                    df ? df->getDecimalFormatSymbols() : nullptr
                );
            }
            if (auto* df = dynamic_cast<icu::DecimalFormat*>(nf.get()); precision > 0 && df) {
                df->setSignificantDigitsUsed(true);
                df->setMinimumSignificantDigits(1);
                df->setMaximumSignificantDigits(precision);
                break;
            }
            [[fallthrough]];
        default:
            nf->setMaximumFractionDigits(precision);
            break;
    }

    icu::UnicodeString s;
    nf->format(value, s);
    return toUtf8(s);
}
}  // namespace


UnitsSchema::UnitsSchema(UnitsSchemaSpec spec)
    : spec {std::move(spec)}
{}

void Base::setNumberSigns(const NumberSigns& signs)
{
    UErrorCode status = U_ZERO_ERROR;
    icu::Locale locale = icu::Locale::forLanguageTag(signs.language, status);
    if (!U_SUCCESS(status) || locale.isBogus()) {
        locale = icu::Locale::getRoot();
    }
    // the digits 0 to 9 in every language: no others are read
    status = U_ZERO_ERROR;
    locale.setKeywordValue("numbers", "latn", status);

    status = U_ZERO_ERROR;
    icu::DecimalFormatSymbols symbols(locale, status);
    if (!U_SUCCESS(status)) {
        resetNumberSigns();
        return;
    }
    using Symbols = icu::DecimalFormatSymbols;
    symbols.setSymbol(Symbols::kDecimalSeparatorSymbol, icu::UnicodeString::fromUTF8(signs.decimal));
    symbols.setSymbol(Symbols::kGroupingSeparatorSymbol, icu::UnicodeString::fromUTF8(signs.group));
    symbols.setSymbol(Symbols::kMinusSignSymbol, icu::UnicodeString(u'-'));

    std::shared_ptr<const NumberStyle> style(new NumberStyle {signs, locale, symbols});
    std::lock_guard<std::mutex> guard(toldStyleMutex);
    toldStyle = style;
}

std::optional<Base::NumberSigns> Base::toldNumberSigns()
{
    const auto told = getToldStyle();
    return told ? std::optional<Base::NumberSigns>(told->signs) : std::nullopt;
}

void Base::resetNumberSigns()
{
    std::lock_guard<std::mutex> guard(toldStyleMutex);
    toldStyle.reset();
}

std::string UnitsSchema::translate(const Quantity& quant) const
{  // to satisfy GCC
    double dummy1 {};
    std::string dummy2;
    return translate(quant, dummy1, dummy2);
}

std::string UnitsSchema::translate(const Quantity& quant, double& factor, std::string& unitString) const
{
    // Use defaults without schema-level translation.
    factor = 1.0;
    unitString = quant.getUnit().getString();

    if (spec.translationSpecs.empty()) {
        return toLocale(quant, factor, unitString);
    }

    const auto unitName = quant.getUnit().getTypeString();
    if (!spec.translationSpecs.contains(unitName)) {
        return toLocale(quant, factor, unitString);
    }

    const auto value = quant.getValue();
    const auto magnitude = std::abs(value);
    auto isSuitable = [&](const UnitTranslationSpec& row) {
        // Shrink threshold slightly so values at exact threshold boundaries
        // (e.g. "1 S/m" = 1e-9 at threshold 1e-9) fall through to the next unit.
        constexpr double relEps = 1e-12;
        return row.threshold * (1.0 - relEps) > magnitude
            || row.threshold == 0;  // zero indicates default
    };

    auto unitSpecs = spec.translationSpecs.at(unitName);
    const auto unitSpec = std::find_if(unitSpecs.begin(), unitSpecs.end(), isSuitable);
    if (unitSpec == unitSpecs.end()) {
        THROWM(RuntimeError,
            "Suitable threshold not found. Schema: " + spec.name + " value: " + std::to_string(value)
        );
    }

    if (unitSpec->factor == 0) {
        const QuantityFormat& format = quant.getFormat();
        return UnitsSchemasData::runSpecial(
            unitSpec->unitString,
            value,
            format.getPrecision(),
            format.getDenominator(),
            factor,
            unitString
        );
    }

    factor = unitSpec->factor;
    unitString = unitSpec->unitString;

    return toLocale(quant, factor, unitString);
}

std::string UnitsSchema::toLocale(const Quantity& quant, const double factor, const std::string& unitString)
{
    const QuantityFormat& format = quant.getFormat();
    const double v = quant.getValue() / factor;
    const std::string valueString = std::isfinite(v) ? formatNumberIcu(v, format) : std::to_string(v);

    auto notUnit = [](auto s) {
        return s.empty() || s == "°" || s == "″" || s == "′" || s == "\"" || s == "'";
    };

    return fmt::format("{}{}{}", valueString, notUnit(unitString) ? "" : " ", unitString);
}

bool UnitsSchema::isMultiUnitLength() const
{
    return spec.isMultUnitLen;
}

bool UnitsSchema::isMultiUnitAngle() const
{
    return spec.isMultUnitAngle;
}

std::string UnitsSchema::getBasicLengthUnit() const
{
    return spec.basicLengthUnitStr;
}

std::string UnitsSchema::getName() const
{
    return spec.name;
}

std::string UnitsSchema::getDescription() const
{
    return spec.description;
}

int UnitsSchema::getNum() const
{
    return static_cast<int>(spec.num);
}
