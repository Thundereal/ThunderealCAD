// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef SPREADSHEETGUI_CELLTEXT_H
#define SPREADSHEETGUI_CELLTEXT_H

#include <QString>

#include <App/Range.h>

namespace Spreadsheet
{
class Sheet;
}

namespace SpreadsheetGui
{

/** What a cell holds, as a person reads and types it.
 *
 * Stored, in the file and for scripts, numbers and formulas have a point. An editor
 * shows and takes them with the decimal sign that is set (App::FormulaText). Import,
 * paste and scripts do not come by here, and a text stays as it is.
 */
QString shownContent(const Spreadsheet::Sheet* sheet, App::CellAddress address);

/** A text typed for a cell, as it is stored.
 *
 * What was not changed is what is stored already, whatever it looks like. A text that is
 * one number, with a unit or without, and has the decimal sign that is not set is
 * refused, and so are the signs of a formula. Any other text is taken as typed.
 * \param refusal a sentence that says what to write; empty where the text is taken
 */
QString storedContent(Spreadsheet::Sheet* sheet,
                      App::CellAddress address,
                      const QString& typed,
                      QString& refusal);

}  // namespace SpreadsheetGui

#endif  // SPREADSHEETGUI_CELLTEXT_H
