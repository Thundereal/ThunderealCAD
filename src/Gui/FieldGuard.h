// SPDX-License-Identifier: LGPL-2.1-or-later
/***************************************************************************
 *   Copyright (c) 2027 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 ***************************************************************************/

#ifndef GUI_FIELDGUARD_H
#define GUI_FIELDGUARD_H

#include <QLocale>
#include <QObject>
#include <QString>

#include <FCGlobal.h>

class QLineEdit;
class QWidget;

namespace Base
{
class Unit;
}

namespace Gui {

/** What is against a number's signs as a person typed it, as a sentence that
 * says what to write instead; empty where nothing is.
 *
 * One decimal sign is read, the one of \a locale. The other one is not taken
 * for a thousands sign, which made 15 of 1,5, and a thousands sign is not read
 * either, as 1,500 may be meant both ways. With \a whole no decimal sign is.
 */
GuiExport QString refusedSigns(const QString& text, const QLocale& locale, bool whole = false);

/// A formula as it is stored, as the person reads it: with the decimal sign that is
/// set, and a semicolon between values where that is the comma (App::FormulaText).
/// \a position, a byte of \a stored, becomes the one of the text shown
GuiExport QString shownFormula(const std::string& stored, std::size_t* position = nullptr);

/** The formula a person typed, without its equals sign, as it is stored.
 * \param refusal a sentence that says what to write instead, where its signs are
 *        not taken; empty where they are
 */
GuiExport QString storedFormula(const QString& typed, QString& refusal);

/// A value's text as a field's history keeps it, 15.25 mm: with a point in each
/// language, as it is read in another one than it was written in
GuiExport QString storedValue(const QString& shown);

/// The same as the person reads it, with the decimal sign that is set. One kept with
/// the sign of its language, as they were before, is taken by that
GuiExport QString shownValue(const QString& stored);

/// A number as a step of the arrow keys or the wheel writes it: with the decimals
/// set, more where the step is finer, and no thousands sign
GuiExport QString steppedNumber(double value, int decimals, const QLocale& locale);

/// The same with its unit, which has a space before it or not as a quantity's
/// text has (Base::UnitsSchema): 2.00 mm, but 45.00 and the degree sign
GuiExport QString steppedNumber(double value, int decimals, const QLocale& locale,
                                const QString& unit);

/** Why a text typed for a quantity is not read, as a sentence that says what to
 * write. For a text that was found unfit: it always says something.
 * \param bound whether the field takes a formula, behind an equals sign
 * \param example a value as the field writes it
 */
GuiExport QString refusedQuantity(const QString& text,
                                  const QLocale& locale,
                                  const Base::Unit& unit,
                                  bool bound,
                                  const QString& example);

/** Fields for numbers that hold on to a text they cannot read.
 *
 * While a text is typed nothing is said. On Enter and as the field is left, a
 * text that is not read stays as it was typed, the field takes back the value
 * it had, is framed in red and says under itself what to write. OK of its
 * dialog or task panel then does nothing but lead there; Cancel works. So do
 * the other buttons of a button box that accept or apply, a wizard's Next and
 * Finish, a dialog's default button, and one with the property "keepsFields".
 *
 * It holds for QuantitySpinBox and InputField, which say themselves what they
 * refuse, and for every QDoubleSpinBox and QSpinBox, by the signs alone. What a
 * script sets is not typed and not looked at.
 */
class GuiExport FieldGuard: public QObject
{
    Q_OBJECT

public:
    /// Watches the program's fields from now on
    static void install();

    /// Whether a field inside \a scope holds a text it refuses. The one with the
    /// keyboard is asked as if it were left; the first gets the keyboard.
    static bool holds(QWidget* scope);
    /// As if the field were left: whether it refuses its text, and shows it
    static bool refuses(QWidget* field);
    /// Whether the field shows that it refuses its text
    static bool isRefused(const QWidget* field);
    /// What it says then, empty else. The field has it as the property
    /// "refusal" as well, whose change is told as any dynamic property's.
    static QString sentence(const QWidget* field);

    /// Whether \a widget is one of the fields watched
    static bool isField(const QWidget* widget);
    /// \a text typed into the field as if by hand, and the field left: how a
    /// browser writes one. Whether it took the text.
    static bool type(QWidget* field, const QString& text);

    /// An editor that is none of these fields, a line or a text of several, refuses
    /// what was typed: red, with \a sentence under it, until its text changes.
    /// isRefused() and sentence() answer for it as well
    static void mark(QWidget* editor, const QString& sentence);
    /// Takes the mark away, as the editor shows something else
    static void unmark(const QWidget* editor);

    bool eventFilter(QObject* obj, QEvent* event) override;

private:
    explicit FieldGuard(QObject* parent);
};

} // namespace Gui

#endif // GUI_FIELDGUARD_H
