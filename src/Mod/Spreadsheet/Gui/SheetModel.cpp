/***************************************************************************
 *   Copyright (c) 2015 Eivind Kvedalen <eivind@kvedalen.name>             *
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

#ifndef _PreComp_
#include <QFont>
#include <QLocale>
#include <QRegularExpression>
#endif

#include <App/AutoTransaction.h>
#include <Base/Interpreter.h>
#include <Base/Tools.h>
#include <Base/UnitsApi.h>
#include <Gui/Application.h>
#include <Gui/Command.h>
#include <Gui/FieldGuard.h>
#include <Mod/Spreadsheet/App/Sheet.h>
#include <Mod/Spreadsheet/App/SheetParams.h>
#include <Mod/Spreadsheet/App/Cell.h>
#include <Mod/Spreadsheet/App/Utils.h>

#include "CellText.h"
#include "SheetModel.h"


using namespace SpreadsheetGui;
using namespace Spreadsheet;
using namespace App;
namespace sp = std::placeholders;

namespace
{
// What a cell's tooltip says when its display unit is of another kind than
// its value, which then shows in its own unit (register 809); empty when the
// display unit applies or there is none.
QString displayUnitNotApplied(const Cell* cell, const App::Property* prop)
{
    auto quantity = dynamic_cast<const App::PropertyQuantity*>(prop);
    DisplayUnit displayUnit;
    if (!quantity || !cell->getDisplayUnit(displayUnit)) {
        return {};
    }
    const Base::Unit& unit = quantity->getUnit();
    if (unit.isEmpty() || unit == displayUnit.unit) {
        return {};
    }
    // "ElectricPotential" -> "electric potential"
    QString kind;
    for (QChar c : QString::fromStdString(unit.getTypeString())) {
        if (c.isUpper() && !kind.isEmpty()) {
            kind += QLatin1Char(' ');
        }
        kind += c.toLower();
    }
    if (kind.isEmpty()) {
        kind = SheetModel::tr("value");
    }
    return SheetModel::tr("Display unit %1 is not applied to this cell's %2 (%3).")
        .arg(QString::fromStdString(displayUnit.stringRep),
             kind,
             QString::fromStdString(quantity->getQuantityValue().getUserString()));
}

// The tooltip of a formula that cannot be read (register 821): why, in plain
// words, and the place under it. The parser's own reason, which names its
// tokens ("unexpected IDENTIFIER, expecting end of input"), is in the Report
// view. \a cell must be Cell::isUnreadable().
QString unreadableToolTip(const Cell* cell)
{
    // the reason, and with a known place two more lines: spaces and a 'v',
    // counted in bytes, over the formula's line
    QList<QByteArray> lines = QByteArray::fromStdString(cell->getException()).split('\n');
    const QString reason = QString::fromUtf8(lines.front());
    QString mark;
    QString line;
    QString found;
    if (lines.size() >= 3 && lines[lines.size() - 2].trimmed() == "v") {
        std::size_t place = lines[lines.size() - 2].indexOf('v');
        line = Gui::shownFormula(lines.back().toStdString(), &place);
        const QByteArray formula = line.toUtf8();
        const auto column = qsizetype(place);
        mark = QString(QString::fromUtf8(formula.left(column)).size(), QLatin1Char(' '))
            + QLatin1Char('v');
        const QString rest = QString::fromUtf8(formula.mid(column));
        static const QRegularExpression word(QStringLiteral("^(?:[\\w.]+|.)"),
                                             QRegularExpression::UseUnicodePropertiesOption);
        found = word.match(rest).captured();
    }

    std::string content;
    cell->getStringContent(content);
    QString why;
    if (QString::fromStdString(content).trimmed() == QLatin1String("=")) {
        why = SheetModel::tr("This formula can't be read: '=' needs a formula after it.");
        line.clear();
    }
    else if (reason.startsWith(QLatin1String("syntax error, unexpected end of input"))) {
        why = SheetModel::tr("This formula can't be read: it ends too early.");
    }
    else if (reason.startsWith(QLatin1String("syntax error, unexpected ")) && !found.isEmpty()) {
        why = SheetModel::tr("This formula can't be read: unexpected '%1'.").arg(found);
    }
    else if (reason.startsWith(QLatin1String("Write '"))) {
        // plain advice already ("Write 'inch' ...", register 804)
        why = reason;
    }
    else {
        why = SheetModel::tr("This formula can't be read.");
    }

    QString tip;
    std::string alias;
    if (cell->getAlias(alias)) {
        tip += QStringLiteral("<p>%1</p>").arg(QString::fromStdString(alias).toHtmlEscaped());
    }
    tip += QStringLiteral("<p>%1</p>").arg(why.toHtmlEscaped());
    if (!line.isEmpty()) {
        tip += QStringLiteral("<pre>%1\n%2</pre>").arg(mark, line.toHtmlEscaped());
    }
    return tip;
}

}  // namespace

SheetModel::SheetModel(Sheet* _sheet, QObject* parent)
    : QAbstractTableModel(parent)
    , sheet(_sheet)
{
    // NOLINTBEGIN
    cellUpdatedConnection =
        sheet->cellUpdated.connect(std::bind(&SheetModel::cellUpdated, this, sp::_1));
    rangeUpdatedConnection =
        sheet->rangeUpdated.connect(std::bind(&SheetModel::rangeUpdated, this, sp::_1));
    tableRefreshConnection =
        sheet->tableRefresh.connect([this]() {
            beginResetModel();
            endResetModel();
        });
    // NOLINTEND

    readColors();
    // The colors were read once, here. A theme sets them, and one applied
    // to a running session left an open sheet in the old ones: light text on
    // a sheet that had turned light, until the view was opened again.
    paramHandlers.addDelayedHandler(
        "BaseApp/Preferences/Mod/Spreadsheet",
        {"AliasedCellBackgroundColor", "AliasedCellForegroundColor", "LockedAliasedCellColor",
         "TextColor", "PositiveNumberColor", "NegativeNumberColor"},
        [this](ParameterGrp::handle) {
            readColors();
            if (rowCount() > 0 && columnCount() > 0) {
                Q_EMIT dataChanged(index(0, 0),
                                   index(rowCount() - 1, columnCount() - 1),
                                   {Qt::ForegroundRole, Qt::BackgroundRole});
            }
        });
}

void SheetModel::readColors()
{
    aliasBgColor = QColor(Base::Tools::fromStdString(SheetParams::getAliasedCellBackgroundColor()));
    lockedAliasColor = QColor(Base::Tools::fromStdString(SheetParams::getLockedAliasedCellColor()));
    setForegroundColor(QColor(Base::Tools::fromStdString(SheetParams::getTextColor())));
}

SheetModel::~SheetModel()
{
    cellUpdatedConnection.disconnect();
    rangeUpdatedConnection.disconnect();
}

QColor SheetModel::foregroundColor() const
{
    return textFgColor;
}

QColor SheetModel::getForeground(const Spreadsheet::Cell *cell, int number) const
{
    Color color;
    if (cell->getForeground(color))
        return QColor(255.0 * color.r, 255.0 * color.g, 255.0 * color.b, 255.0 * color.a);
    else if (cell->hasAlias()) {
        if (aliasFgColor.rgb() & 0xff)
            return aliasFgColor;
        return QColor(Base::Tools::fromStdString(SheetParams::getAliasedCellForegroundColor()));
    }
    else if (number < 0)
        return negativeFgColor;
    else if (number > 0)
        return positiveFgColor;
    else
        return textFgColor;
}

void SheetModel::setForegroundColor(const QColor &c)
{
    textFgColor = c;
    std::string color = SheetParams::getPositiveNumberColor();
    positiveFgColor = color.empty() ? textFgColor : QColor(Base::Tools::fromStdString(color));
    color = SheetParams::getNegativeNumberColor();
    negativeFgColor = color.empty() ? textFgColor: QColor(Base::Tools::fromStdString(color));
}

QColor SheetModel::aliasForegroundColor() const
{
    return aliasFgColor;
}

void SheetModel::setAliasForegroundColor(const QColor &c)
{
    aliasFgColor = c;
}

int SheetModel::rowCount(const QModelIndex& parent) const
{
    Q_UNUSED(parent);
    return 16384;
}

int SheetModel::columnCount(const QModelIndex& parent) const
{
    Q_UNUSED(parent);
    return 26 * 26 + 26;
}

namespace
{
QVariant formatCellDisplay(QString value, const Cell* cell)
{
    std::string alias;
    if (cell->getAlias(alias) && SheetParams::getshowAliasName()) {
        QString formatStr = QString::fromStdString(SheetParams::getDisplayAliasFormatString());
        if (formatStr.contains(QStringLiteral("%V")) || formatStr.contains(QStringLiteral("%A"))) {
            formatStr.replace(QStringLiteral("%A"), QString::fromStdString(alias));
            formatStr.replace(QStringLiteral("%V"), value);
            return QVariant(formatStr);
        }
    }
    return QVariant(value);
}
}  // namespace

QVariant SheetModel::data(const QModelIndex& index, int role) const
{
    static const Cell* emptyCell = new Cell(CellAddress(0, 0), nullptr);
    int row = index.row();
    int col = index.column();
    const Cell* cell = sheet->getCell(CellAddress(row, col));

    if (!cell) {
        cell = emptyCell;
    }

// #define DEBUG_DEPS
#ifdef DEBUG_DEPS
    if (role == Qt::ToolTipRole) {
        QString v;

        std::set<std::string> deps = sheet->dependsOn(CellAddress(row, col));
        std::set<std::string> provides;

        sheet->providesTo(CellAddress(row, col), provides);

        if (deps.size() > 0) {
            v += QString::fromUtf8("Depends on:");
            for (std::set<std::string>::const_iterator i = deps.begin(); i != deps.end(); ++i) {
                v += QString::fromUtf8("\n\t") + Tools::fromStdString(*i);
            }
            v += QString::fromUtf8("\n");
        }
        if (provides.size() > 0) {
            v += QString::fromUtf8("Used by:");
            for (std::set<std::string>::const_iterator i = provides.begin(); i != provides.end();
                 ++i) {
                v += QString::fromUtf8("\n\t") + Tools::fromStdString(*i);
            }
            v += QString::fromUtf8("\n");
        }
        return QVariant(v);
    }
#else
    if (!cell->hasException() && role == Qt::ToolTipRole) {
        std::string alias;
        QString tip;
        if (cell->getAlias(alias)) {
            tip = Base::Tools::fromStdString(alias);
        }
        QString note = displayUnitNotApplied(
            cell,
            sheet->getPropertyByName(CellAddress(row, col).toString().c_str()));
        if (!note.isEmpty()) {
            tip = tip.isEmpty() ? note : tip + QLatin1Char('\n') + note;
        }
        if (!tip.isEmpty()) {
            return QVariant(tip);
        }
    }
#endif

    if (cell->hasException()) {
        switch (role) {
            case Qt::ToolTipRole: {
                if (cell->isUnreadable()) {
                    return QVariant(unreadableToolTip(cell));
                }
                QString txt(Base::Tools::fromStdString(cell->getException()).toHtmlEscaped());
                return QVariant(QStringLiteral("<pre>%1</pre>").arg(txt));
            }
            case Qt::DisplayRole: {
#ifdef DEBUG_DEPS
                return QVariant::fromValue(
                    QString::fromUtf8("#ERR: %1").arg(Tools::fromStdString(cell->getException())));
#else
                const QString str = shownContent(sheet, CellAddress(row, col));
                if (!str.isEmpty()) {
                    return QVariant::fromValue(str);
                }
                return QVariant::fromValue(QString::fromUtf8("#ERR"));
#endif
            }
            case Qt::ForegroundRole:
                return QVariant::fromValue(QColor(255.0, 0, 0));
            case Qt::TextAlignmentRole:
                return QVariant(Qt::AlignVCenter | Qt::AlignLeft);
            default:
                break;
        }
    }

    // Get edit value by querying the sheet
    if (role == Qt::EditRole) {
        try {
            return cell->getEditData(true);
        } catch (Base::Exception &e) {
            e.ReportException();
        }
        return {};
    }

    if(cell == emptyCell)
        return QVariant();

    // Get display value as computed property
    std::string address = CellAddress(row, col).toString();
    Property* prop = sheet->getPropertyByName(address.c_str());

    if (role == Qt::BackgroundRole) {
        Color color;

        if (cell->getBackground(color)) {
            return QVariant::fromValue(
                    QColor(255.0 * color.r, 255.0 * color.g, 255.0 * color.b, 255.0 * color.a));
        }
        else if (cell->hasAlias()) {
            return QVariant::fromValue(cell->isAliasLocked() ? lockedAliasColor : aliasBgColor);
        }
        else {
            return {};
        }
    }

    int qtAlignment = 0;

    int alignment;
    cell->getAlignment(alignment);

    if (alignment & Cell::ALIGNMENT_LEFT) {
        qtAlignment |= Qt::AlignLeft;
    }
    if (alignment & Cell::ALIGNMENT_HCENTER) {
        qtAlignment |= Qt::AlignHCenter;
    }
    if (alignment & Cell::ALIGNMENT_RIGHT) {
        qtAlignment |= Qt::AlignRight;
    }
    if (alignment & Cell::ALIGNMENT_TOP) {
        qtAlignment |= Qt::AlignTop;
    }
    if (alignment & Cell::ALIGNMENT_VCENTER) {
        qtAlignment |= Qt::AlignVCenter;
    }
    if (alignment & Cell::ALIGNMENT_BOTTOM) {
        qtAlignment |= Qt::AlignBottom;
    }

    std::set<std::string> style;
    if (role == Qt::FontRole && cell->getStyle(style)) {
        QFont f;

        for (const auto& i : style) {
            if (i == "bold") {
                f.setBold(true);
            }
            else if (i == "italic") {
                f.setItalic(true);
            }
            else if (i == "underline") {
                f.setUnderline(true);
            }
        }

        return QVariant::fromValue(f);
    }

    auto dirtyCells = sheet->getCells()->getDirty();
    auto dirty = (dirtyCells.find(CellAddress(row, col)) != dirtyCells.end());

    if (!prop || dirty) {
        switch (role) {
            case Qt::ForegroundRole: {
                return QColor(0,
                              0,
                              255.0);  // TODO: Remove this hardcoded color, replace with preference
            }
            case Qt::TextAlignmentRole: {
                qtAlignment = Qt::AlignHCenter | Qt::AlignVCenter;
                return QVariant::fromValue(qtAlignment);
            }
            case Qt::DisplayRole:
                if(cell->getExpression()) {
                    std::string str;
                    if (cell->getStringContent(str)) {
                        if (!str.empty() && str[0] == '=') {
                            // If this is a real computed value, indicate that a recompute is
                            // needed before we can display it
                            return QVariant(QStringLiteral("#PENDING"));
                        }
                        else {
                            // If it's just a simple value, display the new value, but still
                            // format it as a pending value to indicate to the user that
                            // a recompute is needed
                            return QVariant(shownContent(sheet, CellAddress(row, col)));
                        }
                    }
                    else {
                        return {};
                    }
                }
                return {};
            default:
                return {};
        }
    }
    else if (prop->isDerivedFrom(App::PropertyString::getClassTypeId())) {
        /* String */
        const App::PropertyString* stringProp = static_cast<const App::PropertyString*>(prop);

        switch (role) {
            case Qt::ForegroundRole:
                return getForeground(cell);
            case Qt::DisplayRole: {
                QString v = QString::fromUtf8(stringProp->getValue());
                return formatCellDisplay(v, cell);
            }
            case Qt::TextAlignmentRole: {
                if (alignment & Cell::ALIGNMENT_HIMPLIED) {
                    qtAlignment &= ~(Qt::AlignLeft | Qt::AlignHCenter | Qt::AlignRight);
                    qtAlignment |= Qt::AlignLeft;
                }
                if (alignment & Cell::ALIGNMENT_VIMPLIED) {
                    qtAlignment &= ~(Qt::AlignTop | Qt::AlignVCenter | Qt::AlignBottom);
                    qtAlignment |= Qt::AlignVCenter;
                }
                return QVariant::fromValue(qtAlignment);
            }
            default:
                return {};
        }
    }
    else if (prop->isDerivedFrom(App::PropertyQuantity::getClassTypeId())) {
        /* Number */
        const App::PropertyQuantity* floatProp = static_cast<const App::PropertyQuantity*>(prop);

        switch (role) {
            case  Qt::ForegroundRole:
                // a display unit that does not apply is not an error: the
                // value shows in its own unit, and the tooltip says why
                // (register 809)
                return getForeground(cell, floatProp->getValue() < 0 ? -1 : 1);
            case Qt::TextAlignmentRole: {
                if (alignment & Cell::ALIGNMENT_HIMPLIED) {
                    qtAlignment &= ~(Qt::AlignLeft | Qt::AlignHCenter | Qt::AlignRight);
                    qtAlignment |= Qt::AlignRight;
                }
                if (alignment & Cell::ALIGNMENT_VIMPLIED) {
                    qtAlignment &= ~(Qt::AlignTop | Qt::AlignVCenter | Qt::AlignBottom);
                    qtAlignment |= Qt::AlignVCenter;
                }
                return QVariant::fromValue(qtAlignment);
            }
            case Qt::DisplayRole: {
                QString v;
                const Base::Unit& computedUnit = floatProp->getUnit();
                DisplayUnit displayUnit;

                // Display locale specific decimal separator (#0003875,#0003876)
                // A display unit applies only to a value of that unit: a plain
                // number is not taken as millimetres, and a value of another
                // unit shows in its own (register 809).
                if (cell->getDisplayUnit(displayUnit) && !computedUnit.isEmpty()
                    && computedUnit == displayUnit.unit) {
                    QString number = QLocale().toString(floatProp->getValue() / displayUnit.scaler,
                                                        'f',
                                                        Base::UnitsApi::getDecimals());
                    v = number + Base::Tools::fromStdString(" " + displayUnit.stringRep);
                }
                else {

                    // When displaying a quantity then use the globally set scheme
                    // See: https://forum.freecad.org/viewtopic.php?f=3&t=50078
                    Base::Quantity value = floatProp->getQuantityValue();
                    v = QString::fromStdString(value.getUserString());
                }
                return formatCellDisplay(v, cell);
            }
            default:
                return {};
        }
    }
    else if (prop->isDerivedFrom(App::PropertyFloat::getClassTypeId())
             || prop->isDerivedFrom(App::PropertyInteger::getClassTypeId())) {
        /* Number */
        double d {};
        long l {};
        bool isInteger = false;
        if (prop->isDerivedFrom(App::PropertyFloat::getClassTypeId())) {
            d = static_cast<const App::PropertyFloat*>(prop)->getValue();
        }
        else {
            isInteger = true;
            l = static_cast<const App::PropertyInteger*>(prop)->getValue();
            d = l;
        }

        switch (role) {
            case  Qt::ForegroundRole:
                return getForeground(cell, d < 0 ? -1 : 1);
            case Qt::TextAlignmentRole: {
                if (alignment & Cell::ALIGNMENT_HIMPLIED) {
                    qtAlignment &= ~(Qt::AlignLeft | Qt::AlignHCenter | Qt::AlignRight);
                    qtAlignment |= Qt::AlignRight;
                }
                if (alignment & Cell::ALIGNMENT_VIMPLIED) {
                    qtAlignment &= ~(Qt::AlignTop | Qt::AlignVCenter | Qt::AlignBottom);
                    qtAlignment |= Qt::AlignVCenter;
                }
                return QVariant::fromValue(qtAlignment);
            }
            case Qt::DisplayRole: {
                QString v;

                // Display locale specific decimal separator (#0003875,#0003876)
                // A plain number has no unit to convert: a display unit does
                // not apply to it (register 809).
                if (!isInteger) {
                    v = QLocale().toString(d, 'f', Base::UnitsApi::getDecimals());
                    // v = QString::number(d);
                }
                else {
                    v = QString::number(l);
                }
                return formatCellDisplay(v, cell);
            }
            default:
                return {};
        }
    }
    else {
        switch (role) {
            case  Qt::ForegroundRole:
                return getForeground(cell);
            case Qt::TextAlignmentRole: {
                if (alignment & Cell::ALIGNMENT_HIMPLIED) {
                    qtAlignment &= ~(Qt::AlignLeft | Qt::AlignHCenter | Qt::AlignRight);
                    qtAlignment |= Qt::AlignHCenter;
                }
                if (alignment & Cell::ALIGNMENT_VIMPLIED) {
                    qtAlignment &= ~(Qt::AlignTop | Qt::AlignVCenter | Qt::AlignBottom);
                    qtAlignment |= Qt::AlignVCenter;
                }
                return QVariant::fromValue(qtAlignment);
            }
            case Qt::DisplayRole: {
                Base::PyGILStateLocker lock;
                std::string value;
                try {
                    if(cell->getEditMode())
                        return cell->getDisplayData(true);
                    PropertyString tmp;
                    tmp.setPyObject(Py::asObject(prop->getPyObject()).ptr());
                    value = tmp.getValue();
                    QString v = QString::fromUtf8(value.c_str());
                    return formatCellDisplay(v, cell);
                }
                catch (Py::Exception&) {
                    Base::PyException e;
                    value = "#ERR: ";
                    value += e.what();
                }
                catch (Base::Exception& e) {
                    value = "#ERR: ";
                    value += e.what();
                }
                catch (...) {
                    value = "#ERR: unknown exception";
                }
                return QVariant(QString::fromUtf8(value.c_str()));
            }
            default:
                return {};
        }
    }

    return {};
}

QVariant SheetModel::headerData(int section, Qt::Orientation orientation, int role) const
{
    if (role == Qt::SizeHintRole) {
        if (orientation == Qt::Horizontal) {
            return QVariant(
                QSize(sheet->getColumnWidth(section), PropertyRowHeights::defaultHeight));
        }
        else {
            return QVariant(
                QSize(PropertyColumnWidths::defaultHeaderWidth, sheet->getRowHeight(section)));
        }
    }
    if (role == Qt::DisplayRole) {
        if (orientation == Qt::Horizontal) {
            static QString labels = QString::fromUtf8("ABCDEFGHIJKLMNOPQRSTUVWXYZ");
            if (section < 26) {
                return QVariant(labels[section]);
            }
            else {
                section -= 26;
                return QVariant(QString(labels[section / 26]) + QString(labels[section % 26]));
            }
        }
        else {
            return QString::number(section + 1);
        }
    } else if (role == Qt::ForegroundRole) {
        if((orientation == Qt::Horizontal && sheet->hiddenColumns.getValues().count(section)) ||
           (orientation == Qt::Vertical && sheet->hiddenRows.getValues().count(section)))
           return QColor(0,0,255);
    }
    return {};
}

bool SheetModel::setData(const QModelIndex & index, const QVariant & value, int role)
{
    if (role == Qt::DisplayRole) {
        // Nothing to do, it will get updated by the sheet in the application logic
    }
    else if (role == Qt::EditRole || role == Qt::UserRole) {
        CellAddress address(index.row(), index.column());
        std::ostringstream ss;
        ss << tr("Edit cell").toUtf8().constData() << " " << address.toString();
        if (const auto * cell = sheet->getCell(address)) {
            std::string str;
            if (cell->getAlias(str))
                ss << " (" << str << ")";
        }
        App::AutoTransaction guard(ss.str().c_str());
        try {
            if (role == Qt::UserRole) {
                sheet->setCell(address, value.toString().toUtf8().constData());
            }
            else if(!sheet->editCell(address, value))
                return true;
            Gui::Command::doCommand(Gui::Command::Doc, "App.ActiveDocument.recompute()");
        } catch (Base::Exception & e) {
            e.ReportException();
            guard.close(true);
            return false;
        }
    }
    return true;
}

Qt::ItemFlags SheetModel::flags(const QModelIndex& /*index*/) const
{
    return Qt::ItemIsSelectable | Qt::ItemIsEditable | Qt::ItemIsEnabled;
}

void SheetModel::cellUpdated(CellAddress address)
{
    QModelIndex i = index(address.row(), address.col());

    Q_EMIT dataChanged(i, i);
}

void SheetModel::rangeUpdated(const Range& range)
{
    QModelIndex i = index(range.from().row(), range.from().col());
    QModelIndex j = index(range.to().row(), range.to().col());

    Q_EMIT dataChanged(i, j);
}

#include "moc_SheetModel.cpp"
