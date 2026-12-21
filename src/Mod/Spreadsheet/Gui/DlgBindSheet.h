/****************************************************************************
 *   Copyright (c) 2019 Zheng, Lei (realthunder) <realthunder.dev@gmail.com>*
 *                                                                          *
 *   This file is part of the FreeCAD CAx development system.               *
 *                                                                          *
 *   This library is free software; you can redistribute it and/or          *
 *   modify it under the terms of the GNU Library General Public            *
 *   License as published by the Free Software Foundation; either           *
 *   version 2 of the License, or (at your option) any later version.       *
 *                                                                          *
 *   This library  is distributed in the hope that it will be useful,       *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of         *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the          *
 *   GNU Library General Public License for more details.                   *
 *                                                                          *
 *   You should have received a copy of the GNU Library General Public      *
 *   License along with this library; see the file COPYING.LIB. If not,     *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,          *
 *   Suite 330, Boston, MA  02111-1307, USA                                 *
 *                                                                          *
 ****************************************************************************/

#ifndef DLG_BINDSHEET_H
#define DLG_BINDSHEET_H

#include <Mod/Spreadsheet/App/Sheet.h>
#include <QDialog>

namespace Ui
{
class DlgBindSheet;
}

namespace Gui
{
class PrefWidgetStates;
}

namespace SpreadsheetGui
{

/// The cell's current value as content that sets it to that value: a
/// quantity with its unit in the fewest digits that read back exactly, a
/// number, a boolean, text; empty for no value (registers 812, 811).
std::string cellValueAsContent(Spreadsheet::Sheet* sheet, App::CellAddress address);

/// Sets each (address, content) of \a values with one command line per cell
/// in the open command, so an unbind keeps what the cells showed.
void keepCellValues(Spreadsheet::Sheet* sheet,
                    const std::vector<std::pair<std::string, std::string>>& values);


class DlgBindSheet: public QDialog
{
    Q_OBJECT

public:
    explicit DlgBindSheet(Spreadsheet::Sheet* sheet,
                          const std::vector<App::Range>& range,
                          QWidget* parent = nullptr);
    ~DlgBindSheet() override;

    void accept() override;

public Q_SLOTS:
    void onDiscard();

private:
    Spreadsheet::Sheet* sheet;
    App::Range range;
    Ui::DlgBindSheet* ui;
    std::unique_ptr<Gui::PrefWidgetStates> widgetStates; /** for managing widget sizes */
};

}  // namespace SpreadsheetGui

#endif  // DLG_BINDSHEET_H
