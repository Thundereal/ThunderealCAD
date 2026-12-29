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

#ifndef CELL_H
#define CELL_H

#include <QVariant>
#include <set>
#include <string>

#include <App/Expression.h>
#include <App/MaterialAppearance.h>
#include <App/Range.h>

#include "DisplayUnit.h"
#include "Utils.h"


namespace Base
{
class Unit;
class XMLReader;
class Writer;
}  // namespace Base

namespace Spreadsheet
{

class PropertySheet;
class DisplayUnit;

class SpreadsheetExport Cell
{
private:
    Cell(const Cell& other);

public:
    Cell(const App::CellAddress& _address, PropertySheet* _owner);

    Cell(PropertySheet* _owner, const Cell& other);

    Cell& operator=(const Cell& rhs);

    ~Cell();

    const App::Expression* getExpression(bool withFormat = false) const;

    bool getStringContent(std::string& s, bool persistent = false) const;

    void setContent(const char * value, bool eval=false);

    void setAlignment(int _alignment);
    bool getAlignment(int& _alignment) const;

    void setStyle(const std::set<std::string>& _style);
    bool getStyle(std::set<std::string>& style) const;

    void setForeground(const App::Color& color);
    bool getForeground(App::Color& color) const;

    void setBackground(const App::Color& color);
    bool getBackground(App::Color& color) const;

    void setDisplayUnit(const std::string& unit);
    bool getDisplayUnit(DisplayUnit& unit) const;
    /// whether the display unit converts a value of \a unit: only a value
    /// of the display unit's own unit, never a plain number (register 809)
    bool displayUnitApplies(const Base::Unit& unit) const;

    void setAlias(const std::string & n, bool silent = false);
    bool getAlias(std::string & n ) const;
    bool hasAlias() const
    {
        return isUsed(ALIAS_SET);
    }

    bool isAliasLocked(App::CellAddress *addr = nullptr) const;

    void setComputedUnit(const Base::Unit& unit);
    bool getComputedUnit(Base::Unit& unit) const;

    void setSpans(int rows, int columns);
    bool getSpans(int& rows, int& columns) const;

    void setException(const std::string& e, bool silent = false);

    void clearException();

    void clearDirty();

    void setDirty();

    void setResolveException(const std::string& e);

    void clearResolveException();

    const std::string& getException() const
    {
        return exceptionStr;
    }

    bool hasException() const
    {
        return isUsed(EXCEPTION_SET) || isUsed(PARSE_EXCEPTION_SET)
            || isUsed(RESOLVE_EXCEPTION_SET);
    }

    /// whether the cell holds a formula that cannot be read ("=1 +"), kept as
    /// the text typed, and has no other error: getException() is then the
    /// parser's reason (register 821)
    bool isUnreadable() const
    {
        return isUsed(PARSE_EXCEPTION_SET) && !isUsed(EXCEPTION_SET)
            && !isUsed(RESOLVE_EXCEPTION_SET);
    }

    /// read the content again, as a recompute does for a cell with an error;
    /// a formula already said to be unreadable is not reported again
    void rereadContent();

    /// take over that \a other, whose expression this cell was given, holds a
    /// formula that cannot be read
    void copyParseException(const Cell& other);

    void moveAbsolute(App::CellAddress newAddress);

    enum PasteType {
        PasteValue = 1,
        PasteFormat = 2,
        PasteFormula = 4,
        PasteTransposed = 8,
        PasteAll = PasteFormat | PasteFormula,
    };
    void restore(Base::XMLReader &reader, bool checkAlias=false, int type=PasteAll);

    void restoreFormat(Base::XMLReader &reader, bool checkAlias);

    /// The content read while the sheet was restored is parsed, once: what the
    /// cell has from then on is no content of a file, but the text itself
    void afterRestore();

    /// The mapped names a file gave for the element paths of the cell's
    /// expression, and the string ids they hold, go to the paths, once the
    /// expression is parsed (docs/TransactionLogJournal.md sec 31.22, 31.24)
    void giveShadows();

    /// The string ids the element paths hold are marked for a save, as a
    /// link property marks its own (sec 27.75, 31.24)
    void markShadowIds() const;

    void save(Base::Writer &writer) const;

    bool isUsed() const;

    void mark()
    {
        setUsed(MARK_SET);
    }

    bool isMarked() const
    {
        return isUsed(MARK_SET);
    }

    void visit(App::ExpressionVisitor& v);

    App::ExpressionPtr tryParseExpression(const char *) const;

    /// Whether the given cell text must be stored with a leading quote to survive a round trip
    bool needsQuotePrefix(const std::string &) const;

    App::CellAddress getAddress() const
    {
        return address;
    }

    /*[[[cog
    import os, sys
    sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(cog.inFile)), '.')))
    import SheetParams
    SheetParams.declare_edit_modes()
    ]]]*/

    // Auto generated code (Mod/Spreadsheet/App/SheetParams.py:declare_edit_modes)
    enum EditMode {
        EditNormal = 0,
        EditButton = 1,
        EditCombo = 2,
        EditLabel = 3,
        EditQuantity = 4,
        EditCheckBox = 5,
        EditAutoAlias = 6,
        EditAutoAliasV = 7,
        EditColor = 8,
        EditModeMax,
    };

    // Auto generated code (Mod/Spreadsheet/App/SheetParams.py:declare_edit_modes)
    static const char *editModeName(EditMode mode);
    static const char *editModeLabel(EditMode mode);
    static const char *editModeToolTips(EditMode mode);
    bool setEditMode(const char *name, bool silent=false);
    //[[[end]]]

    bool setEditMode(EditMode mode, bool silent=false);
    bool setPersistentEditMode(bool enable);

    EditMode getEditMode() const;
    bool setEditData(const QVariant &data);
    QVariant getEditData(bool silent=false) const;
    QVariant getDisplayData(bool silent=false) const;

    Py::Object getPyValue() const;

    bool isPersistentEditMode() const;

    std::string getFormattedQuantity();

    /* Alignment */
    static const int ALIGNMENT_LEFT;
    static const int ALIGNMENT_HCENTER;
    static const int ALIGNMENT_RIGHT;
    static const int ALIGNMENT_HORIZONTAL;
    static const int ALIGNMENT_HIMPLIED;
    static const int ALIGNMENT_TOP;
    static const int ALIGNMENT_VCENTER;
    static const int ALIGNMENT_BOTTOM;
    static const int ALIGNMENT_VERTICAL;
    static const int ALIGNMENT_VIMPLIED;

    /* Static functions */
    static int decodeAlignment(const std::string& itemStr, int alignment);
    static std::string encodeAlignment(int alignment);

    static std::string encodeStyle(const std::set<std::string>& style);

    static std::string encodeColor(const App::Color& color);
    static App::Color decodeColor(const std::string& color, const App::Color& defaultColor);

    void checkAutoAlias();

private:
    /** Evaluate a WHOLE cell expression the way a recompute would --
     * through PropertySheet::eval, so it carries the sheet's own eval
     * options (call frame, python mode) and goes through the sandbox
     * router when routing is on.  The edit-mode and paste-value paths
     * below evaluate stored cell expressions too; leaving them on
     * Expression::eval() would run cell code in-process behind the
     * boundary, and would also make an editor show a different value
     * than the recompute produced.  Falls back to the expression's own
     * eval only for an ownerless cell, which has no sheet and so no
     * routing decision to make.
     *
     * The edit-mode config lists evaluate one ITEM of the stored
     * expression rather than the whole of it; they go through here too.
     * That is still one round trip for one expression -- not the
     * per-value crossing the switch-over rejected, which was about
     * every identifier inside a single walk.
     */
    App::ExpressionPtr evalWhole(const App::Expression* expr) const;

    void setParseException(const std::string& e, bool silent = false);

    void readContent(const char* value, bool eval, bool silent);

    void setExpression(App::ExpressionPtr &&expr, int type=PasteAll);

    void _setAlias(const std::string & n);

    void applyAutoAlias();

    void saveStyle(std::ostream &os, bool endTag=true) const;

    void setUsed(int mask, bool state = true);

    bool isUsed(int mask) const;

    void freeze();

    void unfreeze();

    /* Used */
    static const int EXPRESSION_SET;
    static const int ALIGNMENT_SET;
    static const int STYLE_SET;
    static const int BACKGROUND_COLOR_SET;
    static const int FOREGROUND_COLOR_SET;
    static const int DISPLAY_UNIT_SET;
    static const int COMPUTED_UNIT_SET;
    static const int ALIAS_SET;
    static const int SPANS_SET;
    static const int MARK_SET;
    static const int EXCEPTION_SET;
    static const int PARSE_EXCEPTION_SET;
    static const int RESOLVE_EXCEPTION_SET;

    App::CellAddress address;
    PropertySheet* owner;

    int used;
    mutable App::ExpressionPtr expression;
    int alignment;
    std::set<std::string> style;
    App::Color foregroundColor;
    App::Color backgroundColor;
    DisplayUnit displayUnit;
    std::string alias;
    /// Read with the cell and not yet given: the expression is parsed later
    struct GivenShadow
    {
        std::string first;      ///< the mapped name, as saved
        std::string stored;     ///< the name in the owner's table, of a path into another
        std::vector<long> ids;  ///< the string ids the name holds
    };
    std::vector<GivenShadow> givenShadows;
    Base::Unit computedUnit;
    int rowSpan;
    int colSpan;
    std::string exceptionStr;
    App::CellAddress anchor;

    EditMode editMode;
    bool editPersistent;
    /// The expression is the content as the file has it, still to be parsed
    /// (afterRestore())
    bool contentRead = false;

    friend class PropertySheet;
    friend class Sheet;
};

}  // namespace Spreadsheet

#endif  // CELL_H
