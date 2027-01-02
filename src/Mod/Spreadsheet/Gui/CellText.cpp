// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#ifndef _PreComp_
#include <QCoreApplication>
#include <QLocale>
#include <QRegularExpression>
#endif

#include <App/ExpressionParser.h>
#include <Gui/FieldGuard.h>
#include <Mod/Spreadsheet/App/Cell.h>
#include <Mod/Spreadsheet/App/Sheet.h>

#include "CellText.h"

using namespace SpreadsheetGui;

namespace
{

std::string contentOf(const Spreadsheet::Sheet* sheet, App::CellAddress address)
{
    std::string content;
    if (const auto* cell = sheet->getCell(address)) {
        (void)cell->getStringContent(content);
    }
    return content;
}

/// A number written with thousands signs without them, with a point; empty for any other
/// text, as 1.5.2027
QString withoutThousands(const QString& text)
{
    static const QRegularExpression grouped(
        QStringLiteral("^(\\s*[+-]?)([0-9]{1,3}(?:([.,])[0-9]{3})(?:\\3[0-9]{3})*)"
                       "(?:(?!\\3)[.,]([0-9]+))?(?![0-9.,])(.*)$"),
        QRegularExpression::DotMatchesEverythingOption);
    const auto match = grouped.match(text);
    if (!match.hasMatch()) {
        return {};
    }
    QString digits = match.captured(2);
    digits.remove(match.captured(3));
    const QString decimals = match.captured(4);
    return match.captured(1) + digits
        + (decimals.isEmpty() ? QString() : QLatin1Char('.') + decimals) + match.captured(5);
}

}  // namespace

QString SpreadsheetGui::shownContent(const Spreadsheet::Sheet* sheet, App::CellAddress address)
{
    const std::string content = contentOf(sheet, address);
    if (content.empty()) {
        return {};
    }
    if (content.front() == '=') {
        return QLatin1Char('=') + Gui::shownFormula(content.substr(1));
    }
    const auto* expression = sheet->getCell(address)->getExpression();
    if (App::SimpleStatement::cast<App::StringExpression>(expression)) {
        return QString::fromStdString(content);
    }
    return Gui::shownFormula(content);
}

QString SpreadsheetGui::storedContent(Spreadsheet::Sheet* sheet,
                                      App::CellAddress address,
                                      const QString& typed,
                                      QString& refusal)
{
    refusal.clear();
    if (typed == shownContent(sheet, address)) {
        return QString::fromStdString(contentOf(sheet, address));
    }
    if (typed.startsWith(QLatin1Char('='))) {
        return QLatin1Char('=') + Gui::storedFormula(typed.mid(1), refusal);
    }
    if (typed.startsWith(QLatin1Char('\''))) {
        return typed;
    }

    // as the cell itself tells a number from a text
    const Spreadsheet::Cell reader(address, sheet->getCells());
    const auto isNumber = [&reader](const QString& text) {
        return !text.isEmpty() && reader.tryParseExpression(text.toUtf8().constData()) != nullptr;
    };
    const auto refuse = [&refusal](const QString& says) {
        refusal = says + QLatin1Char('\n')
            + QCoreApplication::translate("SpreadsheetGui::SheetView",
                                          "To keep it as text, begin with an apostrophe.");
    };

    QString says;
    const QString stored = Gui::storedFormula(typed, says);
    // 1.5.2027 is no number, though one could begin it
    static const QRegularExpression several(QStringLiteral("[0-9][.,][0-9]+[.,][0-9]"));
    if (!several.match(typed).hasMatch()) {
        if (!isNumber(stored)) {
            return typed;
        }
        if (!says.isEmpty()) {
            refuse(says);
        }
        return stored;
    }
    if (isNumber(withoutThousands(typed))) {
        const QString signs = Gui::refusedSigns(typed, QLocale());
        if (!signs.isEmpty()) {
            refuse(signs);
        }
    }
    return typed;
}
