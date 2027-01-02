// SPDX-License-Identifier: LGPL-2.1-or-later
/***************************************************************************
 *   Copyright (c) 2027 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 ***************************************************************************/

#include "PreCompiled.h"
#ifndef _PreComp_
# include <algorithm>
# include <cmath>
# include <QAbstractButton>
# include <QAbstractScrollArea>
# include <QApplication>
# include <QDialog>
# include <QDialogButtonBox>
# include <QDoubleSpinBox>
# include <QFocusEvent>
# include <QKeyEvent>
# include <QLabel>
# include <QLineEdit>
# include <QPainter>
# include <QPointer>
# include <QPushButton>
# include <QRegularExpression>
# include <QScrollArea>
# include <QSignalBlocker>
# include <QSpinBox>
# include <QValidator>
# include <QWizard>
#endif

#include <Base/Exception.h>
#include <Base/Quantity.h>

#include <App/FormulaText.h>

#include "FieldGuard.h"
#include "InputField.h"
#include "QuantitySpinBox.h"
#include "SpinBox.h"
#include "TaskView/TaskView.h"

using namespace Gui;

QString Gui::refusedSigns(const QString& text, const QLocale& locale, bool whole)
{
    const QString own(locale.decimalPoint());
    const QString other = own == QLatin1String(",") ? QStringLiteral(".") : QStringLiteral(",");
    static const QRegularExpression number(
        QStringLiteral("(?<![A-Za-z0-9_.,])(?:[0-9][0-9.,]*[.,][0-9.,]*|[.,][0-9][0-9.,]*)"));
    for (auto it = number.globalMatch(text); it.hasNext();) {
        QString typed = it.next().captured();
        static const QRegularExpression ending(QStringLiteral("(?<=[.,])([0-9]+)[.,]$"));
        typed.replace(ending, QStringLiteral("\\1"));  // 1.5 of (1.5, 2)
        if (!whole && !typed.contains(other)) {
            continue;
        }
        const int others = typed.count(other);
        const int owns = typed.count(own);
        QString digits = typed;
        digits.remove(QLatin1Char('.')).remove(QLatin1Char(','));
        static const QRegularExpression thousands(
            QStringLiteral("^[1-9][0-9]{0,2}([.,][0-9]{3})+$"));
        const bool grouped = thousands.match(typed).hasMatch() && (others == 0 || owns == 0);
        if (whole) {
            return grouped ? FieldGuard::tr("Write it without a thousands sign: %1").arg(digits)
                           : FieldGuard::tr("Write a whole number here");
        }
        if (others > 1 || (owns == 1 && typed.indexOf(other) < typed.indexOf(own))) {
            return FieldGuard::tr("Write it without a thousands sign: %1").arg(typed.remove(other));
        }
        if (owns > 0) {
            // both, the other one last: 1.234,5 where the point is set
            return FieldGuard::tr("Write it without a thousands sign: %1")
                .arg(typed.remove(own).replace(other, own));
        }
        QString meant = typed;
        meant.replace(other, own);
        if (meant.startsWith(own)) {
            meant.prepend(QLatin1Char('0'));
        }
        if (meant.endsWith(own)) {
            meant += QLatin1Char('0');
        }
        const bool point = own == QLatin1String(".");
        if (grouped) {
            return (point ? FieldGuard::tr("Use a point for decimals: %1, or write %2")
                          : FieldGuard::tr("Use a comma for decimals: %1, or write %2"))
                .arg(meant, digits);
        }
        return (point ? FieldGuard::tr("Use a point for decimals: %1")
                      : FieldGuard::tr("Use a comma for decimals: %1"))
            .arg(meant);
    }
    return {};
}

/// The decimal sign of formulas; a language with a third one has the point
static char formulaSign()
{
    return QLocale().decimalPoint() == QLatin1String(",") ? ',' : '.';
}

QString Gui::shownFormula(const std::string& stored, std::size_t* position)
{
    return QString::fromStdString(App::FormulaText::toShown(stored, formulaSign(), position));
}

QString Gui::storedFormula(const QString& typed, QString& refusal)
{
    const std::string text = typed.toStdString();
    const auto formula = App::FormulaText::fromTyped(text, formulaSign());
    const QString example = QString::fromStdString(formula.example);
    refusal.clear();
    switch (formula.refusal) {
        case App::FormulaText::None:
            break;
        case App::FormulaText::Separator:
            refusal = FieldGuard::tr("Put a semicolon between values: %1").arg(example);
            break;
        case App::FormulaText::Sign:
            // the words of a number typed alone
            refusal = refusedSigns(QString::fromStdString(text.substr(formula.at)), QLocale());
            if (refusal.isEmpty()) {
                refusal = (formulaSign() == '.'
                               ? FieldGuard::tr("Use a point for decimals: %1")
                               : FieldGuard::tr("Use a comma for decimals: %1")).arg(example);
            }
            break;
    }
    return QString::fromStdString(formula.stored);
}

/// Each number of a value's text with \a sign for its decimals, and no thousands sign.
/// The last sign in it is the decimal one, unless it comes more than once
static QString withDecimalSign(const QString& text, QChar sign)
{
    static const QRegularExpression number(QStringLiteral("[0-9]*[.,][0-9.,]*"));
    QString res;
    qsizetype from = 0;
    for (auto it = number.globalMatch(text); it.hasNext();) {
        const auto match = it.next();
        QString digits = match.captured();
        const qsizetype last = std::max(digits.lastIndexOf(QLatin1Char('.')),
                                        digits.lastIndexOf(QLatin1Char(',')));
        const QString decimals =
            digits.count(digits[last]) == 1 ? sign + digits.mid(last + 1) : digits.mid(last + 1);
        digits.truncate(last);
        digits.remove(QLatin1Char('.')).remove(QLatin1Char(','));
        res += text.mid(from, match.capturedStart() - from) + digits + decimals;
        from = match.capturedEnd();
    }
    return res + text.mid(from);
}

QString Gui::storedValue(const QString& shown)
{
    return withDecimalSign(shown, QLatin1Char('.'));
}

QString Gui::shownValue(const QString& stored)
{
    return withDecimalSign(stored, QLatin1Char(formulaSign()));
}

QString Gui::steppedNumber(double value, int decimals, const QLocale& locale)
{
    QLocale plain(locale);
    plain.setNumberOptions(plain.numberOptions() | QLocale::OmitGroupSeparator);
    const QString text = plain.toString(value, 'f', decimals);
    constexpr double Near = 1e-9;
    if (std::abs(plain.toDouble(text) - value) <= Near * std::max(1.0, std::abs(value))) {
        return text;
    }
    // a step finer than the decimals shown is seen, without the noise of its sum
    constexpr int Digits = 10;
    return plain.toString(value, 'g', Digits);
}

QString Gui::steppedNumber(double value, int decimals, const QLocale& locale, const QString& unit)
{
    static const QString signs = QStringLiteral("\u00b0\u2033\u2032\"'");
    const QString number = steppedNumber(value, decimals, locale);
    const bool close = unit.isEmpty() || (unit.size() == 1 && signs.contains(unit));
    return close ? number + unit : number + QLatin1Char(' ') + unit;
}

/// 1500 for 1 500, with any of the spaces and apostrophes used for thousands
static QString withoutThousands(const QString& typed)
{
    static const QRegularExpression spaced(QStringLiteral(
        "^([+-]?[0-9]{1,3}(?:[ '\\x{a0}\\x{2009}\\x{202f}\\x{2019}][0-9]{3})+)(?![0-9])"));
    const auto match = spaced.match(typed);
    if (!match.hasMatch()) {
        return {};
    }
    static const QRegularExpression space(QStringLiteral("[^0-9+-]"));
    return match.captured(1).remove(space) + typed.mid(match.capturedEnd(1));
}

/// A name with a bracket or a dot: min(1, 5), Pad.Length
static bool isFormula(const QString& typed)
{
    static const QRegularExpression name(QStringLiteral("^[A-Za-z_][A-Za-z0-9_]*\\s*[(.]"));
    return name.match(typed).hasMatch();
}

/// Whether a text is read once the signs of its numbers are: 2 * (1,5 + 3), not
/// min(1,5; 2), as no field without a formula of its own takes that
static bool isReadBesidesSigns(QString typed)
{
    static const QRegularExpression number(QStringLiteral("[0-9]*[.,][0-9.,]*"));
    try {
        Base::Quantity::parse(typed.replace(number, QStringLiteral("1")).toStdString());
        return true;
    }
    catch (const Base::Exception&) {
        return false;
    }
}

QString Gui::refusedQuantity(const QString& text,
                             const QLocale& locale,
                             const Base::Unit& unit,
                             bool bound,
                             const QString& example)
{
    const QString typed = text.trimmed();
    const QString generic = FieldGuard::tr("This cannot be read. Write a value like %1").arg(example);
    if (bound && isFormula(typed)) {
        return FieldGuard::tr("A formula begins with an equals sign: =%1").arg(typed);
    }
    // To mend its signs would not help it
    if (!bound && typed.contains(QLatin1Char('(')) && !isReadBesidesSigns(typed)) {
        return generic;
    }
    const QString signs = refusedSigns(typed, locale);
    if (!signs.isEmpty()) {
        return signs;
    }
    try {
        const Base::Quantity read = Base::Quantity::parse(typed.toStdString());
        if (!read.getUnit().isEmpty() && read.getUnit() != unit) {
            return FieldGuard::tr("This unit does not fit here. Write a value like %1").arg(example);
        }
    }
    catch (const Base::Exception&) {
        const QString number = withoutThousands(typed);
        if (!number.isEmpty()) {
            return FieldGuard::tr("Write it without a thousands sign: %1").arg(number);
        }
    }
    return generic;
}

namespace
{

/// A number field of Qt's own: its signs are looked at before it reads them
class PlainField: public QValidator
{
public:
    explicit PlainField(QAbstractSpinBox* box, QLineEdit* edit)
        : QValidator(edit)
        , box(box)
        , edit(edit)
        , inner(edit->validator())
    {
        // told before the box reads the text, and after
        connect(edit, &QLineEdit::textEdited, this, [this]() {
            if (!typing || value() != last) {
                typing = true;
                start = value();
            }
        });
        connect(edit, &QLineEdit::textChanged, this, [this]() { last = value(); });
        edit->setValidator(this);
        list().append(this);
    }

    ~PlainField() override
    {
        list().removeAll(this);
    }

    /// Ours among the validators, which may be a script's or a library's
    static QList<PlainField*>& list()
    {
        static QList<PlainField*> all;
        return all;
    }

    static PlainField* of(const QLineEdit* edit)
    {
        for (PlainField* plain : list()) {
            if (edit && plain == edit->validator()) {
                return plain;
            }
        }
        return nullptr;
    }

    /// Qt reads a text that it finds right as it is typed, and drops a key it
    /// finds wrong: 1,5 was 15 either way. One refused is let stand, unread.
    State validate(QString& input, int& pos) const override
    {
        const bool hold = box && !refusal(input, pos, false).isEmpty();
        if (hold != held) {
            if (hold) {
                tracking = box->keyboardTracking();
            }
            held = hold;
            box->setKeyboardTracking(hold ? false : tracking);
        }
        if (hold) {
            return Intermediate;
        }
        return inner ? inner->validate(input, pos) : Acceptable;
    }

    void fixup(QString& input) const override
    {
        // Qt's takes the thousands signs out, and 1,5 is 15 again
        if (inner && refusal(input, 0, false).isEmpty()) {
            inner->fixup(input);
        }
    }

    /// What is against the text; \a left: it is to be a value now, and not one on
    /// its way
    QString refusal(QString text, int pos, bool left) const
    {
        QString copy = text;
        const State state = inner ? inner->validate(copy, pos) : Acceptable;
        if (state == Acceptable && !box->specialValueText().isEmpty()
            && text == box->specialValueText()) {
            return {};
        }
        const auto whole = qobject_cast<const QSpinBox*>(box.data());
        const auto real = qobject_cast<const QDoubleSpinBox*>(box.data());
        const QString prefix = whole ? whole->prefix() : real->prefix();
        const QString suffix = whole ? whole->suffix() : real->suffix();
        if (!prefix.isEmpty() && text.startsWith(prefix)) {
            text.remove(0, prefix.size());
        }
        if (!suffix.isEmpty() && text.endsWith(suffix)) {
            text.chop(suffix.size());
        }
        text = text.trimmed();
        if (isFormula(text)) {
            return generic();
        }
        // what shows a thousands sign, or counts in another base, reads its own
        if (!box->isGroupSeparatorShown() && (!whole || whole->displayIntegerBase() == 10)) {
            const QString signs = refusedSigns(text, box->locale(), whole != nullptr);
            if (!signs.isEmpty()) {
                return signs;
            }
        }
        if (state == Acceptable || text.isEmpty() || (!left && state == Intermediate)) {
            return {};
        }
        bool number = false;
        const double read = box->locale().toDouble(text, &number);
        if (number) {
            const auto unsign = qobject_cast<const UIntSpinBox*>(whole);
            const double top = unsign ? unsign->maximum()
                : whole               ? whole->maximum()
                                      : real->maximum();
            const double bottom = unsign ? unsign->minimum()
                : whole                  ? whole->minimum()
                                         : real->minimum();
            if (read > top) {
                return FieldGuard::tr("At most %1 here").arg(written(top));
            }
            if (read < bottom) {
                return FieldGuard::tr("At least %1 here").arg(written(bottom));
            }
            if (whole) {
                return FieldGuard::tr("Write a whole number here");
            }
            return FieldGuard::tr("At most %n decimals here", nullptr, real->decimals());
        }
        const QString plain = withoutThousands(text);
        if (!plain.isEmpty()) {
            return FieldGuard::tr("Write it without a thousands sign: %1").arg(plain);
        }
        return generic();
    }

    void takeBack()
    {
        const QString typed = edit->text();
        const int cursor = edit->cursorPosition();
        if (auto whole = qobject_cast<QSpinBox*>(box.data())) {
            whole->setValue(int(start));
        }
        else if (auto real = qobject_cast<QDoubleSpinBox*>(box.data())) {
            real->setValue(start);
        }
        const QSignalBlocker block(edit);
        edit->setText(typed);
        edit->setCursorPosition(cursor);
        edit->setModified(true);
        typing = false;
    }

    /// The text of its value in place of one refused
    void giveUp()
    {
        takeBack();
        const QSignalBlocker block(box);
        if (auto whole = qobject_cast<QSpinBox*>(box.data())) {
            whole->setValue(whole->value());
        }
        else if (auto real = qobject_cast<QDoubleSpinBox*>(box.data())) {
            real->setValue(real->value());
        }
    }

    void taken()
    {
        typing = false;
    }

private:
    QString generic() const
    {
        return qobject_cast<const QSpinBox*>(box.data())
            ? FieldGuard::tr("Write a whole number here")
            : FieldGuard::tr("This cannot be read. Write a value like %1")
                  .arg(written(typing ? start : value()));
    }

    QString written(double number) const
    {
        const auto real = qobject_cast<const QDoubleSpinBox*>(box.data());
        return steppedNumber(number, real ? real->decimals() : 0, box->locale());
    }

    double value() const
    {
        const auto whole = qobject_cast<const QSpinBox*>(box.data());
        return whole ? whole->value() : qobject_cast<const QDoubleSpinBox*>(box.data())->value();
    }

    QPointer<QAbstractSpinBox> box;
    QLineEdit* edit;
    QPointer<const QValidator> inner;
    double start = 0.0;
    double last = 0.0;
    bool typing = false;
    mutable bool held = false;
    mutable bool tracking = true;
};

QLineEdit* editOf(const QWidget* field)
{
    if (auto edit = qobject_cast<const InputField*>(field)) {
        return const_cast<InputField*>(edit);
    }
    return field ? field->findChild<QLineEdit*>(QString(), Qt::FindDirectChildrenOnly) : nullptr;
}

/// The field an event is for, null where it is none of those watched
QWidget* fieldOf(QObject* obj)
{
    // qobject_cast: obj may be an item of a web page, without type information
    auto widget = qobject_cast<QWidget*>(obj);
    if (!widget) {
        return nullptr;
    }
    if (qobject_cast<QLineEdit*>(widget) && qobject_cast<QAbstractSpinBox*>(widget->parentWidget())) {
        widget = widget->parentWidget();
    }
    if (qobject_cast<QuantitySpinBox*>(widget) || qobject_cast<InputField*>(widget)
        || qobject_cast<QDoubleSpinBox*>(widget) || qobject_cast<QSpinBox*>(widget)) {
        return widget;
    }
    return nullptr;
}

/// Qt's own fields say what they refuse through us, from their first use on
void watch(QWidget* field)
{
    QLineEdit* edit = editOf(field);
    if (edit && !qobject_cast<QuantitySpinBox*>(field) && !qobject_cast<InputField*>(field)
        && !PlainField::of(edit)) {
        new PlainField(qobject_cast<QAbstractSpinBox*>(field), edit);
    }
}

/// What the field has against the text typed into it
QString refusalOf(const QWidget* field)
{
    const QLineEdit* edit = editOf(field);
    if (!edit || !edit->isModified() || edit->isReadOnly() || !field->isEnabled()) {
        return {};
    }
    if (auto box = qobject_cast<const QuantitySpinBox*>(field)) {
        return box->refusal();
    }
    if (auto input = qobject_cast<const InputField*>(field)) {
        return input->refusal();
    }
    const PlainField* plain = PlainField::of(edit);
    return plain ? plain->refusal(edit->text(), edit->cursorPosition(), true) : QString();
}

constexpr auto Red = qRgb(0xb3, 0x26, 0x1e);

/// The red frame over a field, and the sentence under it
class FieldMark: public QWidget
{
public:
    FieldMark(QWidget* field, const QString& says)
        : QWidget(field)
        , field(field)
        , typed(textOf(field))
        , hint(new QLabel(says, hostOf(field)))
        , button(defaultOf(field->window()))
    {
        setAttribute(Qt::WA_TransparentForMouseEvents);
        setFocusPolicy(Qt::NoFocus);
        hint->setObjectName(QStringLiteral("FieldHint"));
        hint->setAttribute(Qt::WA_TransparentForMouseEvents);
        hint->setTextFormat(Qt::PlainText);
        hint->setMargin(4);
        // its own two colours, readable on a light and on a dark look alike
        hint->setStyleSheet(QStringLiteral("QLabel { background-color: #b3261e; color: #ffffff;"
                                           " border: none; border-radius: 3px; }"));
        description = field->accessibleDescription();
        field->setAccessibleDescription(says);
        list().append(this);
        field->setProperty("refusal", says);
        place();
        show();
        raise();
        speak();
    }

    ~FieldMark() override
    {
        list().removeAll(this);
        if (hint) {
            hint->deleteLater();
        }
    }

    /// Gone from sight now, and deleted later: a dialog that closes hides its
    /// children one after the other and does not expect one to be missing
    void dismiss()
    {
        list().removeAll(this);
        field->setProperty("refusal", QVariant());
        if (hint && field->accessibleDescription() == hint->text()) {
            field->setAccessibleDescription(description);
        }
        hide();
        if (hint) {
            hint->hide();
        }
        deleteLater();
    }

    static QList<FieldMark*>& list()
    {
        static QList<FieldMark*> marks;
        return marks;
    }

    static FieldMark* of(const QWidget* field)
    {
        for (FieldMark* mark : list()) {
            if (mark->field == field) {
                return mark;
            }
        }
        return nullptr;
    }

    /// The sentence of this field is the one to be read: one at a time
    void speak()
    {
        for (FieldMark* mark : list()) {
            if (mark->hint) {
                mark->hint->setVisible(mark == this);
            }
        }
        place();
        if (hint) {
            hint->raise();
        }
    }

    bool speaks() const
    {
        return hint && hint->isVisible();
    }

    /// Under the field; over it, where the field being typed into would be covered
    void place()
    {
        setGeometry(field->rect());
        if (!hint) {
            return;
        }
        QWidget* host = hint->parentWidget();
        hint->setWordWrap(false);
        hint->adjustSize();
        if (hint->width() > host->width()) {
            hint->setWordWrap(true);
            hint->setFixedWidth(host->width());
            hint->setFixedHeight(hint->heightForWidth(host->width()));
        }
        QRect typing;
        const QWidget* focus = QApplication::focusWidget();
        if (focus && !field->isAncestorOf(focus) && focus != field && host->isAncestorOf(focus)) {
            typing = QRect(focus->mapTo(host, QPoint()), focus->size());
        }
        const auto fits = [&](const QRect& rect) {
            return host->rect().contains(rect) && !rect.intersects(typing);
        };
        const QPoint corner = field->mapTo(host, QPoint());
        const int left = qBound(0, corner.x(), qMax(0, host->width() - hint->width()));
        const QRect under(QPoint(left, corner.y() + field->height() + 2), hint->size());
        const QRect over(QPoint(left, corner.y() - 2 - hint->height()), hint->size());
        hint->move((!fits(under) && fits(over) ? over : under).topLeft());
    }

    QWidget* field;

protected:
    void paintEvent(QPaintEvent* /*event*/) override
    {
        if (textOf(field) != typed) {
            // a value was set, without a word of Qt's boxes
            QMetaObject::invokeMethod(this, [this]() { dismiss(); }, Qt::QueuedConnection);
            return;
        }
        QPainter painter(this);
        painter.setRenderHint(QPainter::Antialiasing);
        painter.setPen(QPen(QColor(Red), 2));
        painter.drawRoundedRect(QRectF(rect()).adjusted(1, 1, -1, -1), 3, 3);
    }

private:
    /// What scrolls with the field and is wide enough for a sentence
    static QWidget* hostOf(QWidget* field)
    {
        QWidget* host = field->parentWidget();
        while (host && host->parentWidget() && !host->isWindow()) {
            QWidget* parent = host->parentWidget();
            if (qobject_cast<QAbstractScrollArea*>(parent)
                || qobject_cast<QScrollArea*>(parent->parentWidget())) {
                break;
            }
            host = parent;
        }
        return host ? host : field;
    }

    static QString textOf(const QWidget* field)
    {
        if (auto text = qobject_cast<const QPlainTextEdit*>(field)) {
            return text->toPlainText();
        }
        auto line = qobject_cast<const QLineEdit*>(field);
        return line ? line->text() : editOf(field)->text();
    }

    QString typed;
    QString description;
    QPointer<QLabel> hint;

public:
    /// The button that was its dialog's default as the field refused. One that
    /// takes the keyboard, by a click too, becomes the default (QPushButton).
    const QPointer<QPushButton> button;

private:
    static QPushButton* defaultOf(const QWidget* window)
    {
        if (qobject_cast<const QDialog*>(window)) {
            for (QPushButton* push : window->findChildren<QPushButton*>()) {
                if (push->isDefault() && push->window() == window) {
                    return push;
                }
            }
        }
        return nullptr;
    }
};

/// Nothing is said any more
void clear(const QWidget* field)
{
    if (FieldMark* mark = FieldMark::of(field)) {
        mark->dismiss();
    }
}

/// As the field is left or Enter pressed: whether it refuses its text
bool refuse(QWidget* field)
{
    const QString says = refusalOf(field);
    QLineEdit* edit = editOf(field);
    if (says.isEmpty()) {
        clear(field);
        if (auto box = qobject_cast<QuantitySpinBox*>(field)) {
            box->taken();
        }
        else if (auto input = qobject_cast<InputField*>(field)) {
            input->taken();
        }
        if (auto plain = PlainField::of(edit)) {
            plain->taken();
        }
        return false;
    }
    if (FieldMark::of(field)) {
        return true;  // said already, and nothing typed since
    }
    const QString typed = edit->text();
    QPointer<QWidget> alive(field);
    if (auto box = qobject_cast<QuantitySpinBox*>(field)) {
        box->takeBack();
    }
    else if (auto input = qobject_cast<InputField*>(field)) {
        input->takeBack();
    }
    else if (auto plain = PlainField::of(edit)) {
        plain->takeBack();
    }
    if (!alive) {
        return true;
    }
    if (edit->text() != typed) {
        // somebody told of the value put his own text in
        const QSignalBlocker block(edit);
        edit->setText(typed);
        edit->setModified(true);
    }
    auto mark = new FieldMark(field, says);
    QObject::connect(edit, &QLineEdit::textChanged, mark, [mark]() { mark->dismiss(); });
    return true;
}

/// Whether the button is its dialog's default, or was as a field there refused
bool isDefault(const QPushButton* push)
{
    for (const FieldMark* mark : FieldMark::list()) {
        if (mark->field->window() == push->window()) {
            return mark->button == push;
        }
    }
    return push->isDefault();
}

/// Whether the button takes what the fields of its dialog hold
bool isKeeping(const QAbstractButton* button)
{
    if (!button) {
        return false;
    }
    const QWidget* window = button->window();
    if (auto wizard = qobject_cast<const QWizard*>(window)) {
        return button == wizard->button(QWizard::NextButton)
            || button == wizard->button(QWizard::CommitButton)
            || button == wizard->button(QWizard::FinishButton);
    }
    auto box = qobject_cast<const QDialogButtonBox*>(button->parentWidget());
    if (!box) {
        if (button->property("keepsFields").toBool()) {
            return true;
        }
        // the one a dialog has set as its default, unless that gives it up
        auto push = qobject_cast<const QPushButton*>(button);
        static const QRegularExpression leaves(QStringLiteral("cancel|close|reject|abort|discard"),
                                               QRegularExpression::CaseInsensitiveOption);
        return push && isDefault(push) && qobject_cast<const QDialog*>(window)
            && !leaves.match(push->objectName()).hasMatch()
            && !leaves.match(push->text()).hasMatch()
            && push->text() != QCoreApplication::translate("QPlatformTheme", "Cancel")
            && push->text() != QCoreApplication::translate("QPlatformTheme", "Close");
    }
    const auto role = box->buttonRole(const_cast<QAbstractButton*>(button));
    return role == QDialogButtonBox::AcceptRole || role == QDialogButtonBox::YesRole
        || role == QDialogButtonBox::ApplyRole;
}

/// What the button or line decides about: its task panel or its window
QWidget* scopeOf(QWidget* widget)
{
    for (QWidget* w = widget; w; w = w->parentWidget()) {
        if (w->isWindow() || qobject_cast<TaskView::TaskView*>(w)) {
            return w;
        }
    }
    return widget;
}

} // namespace

FieldGuard::FieldGuard(QObject* parent)
    : QObject(parent)
{}

void FieldGuard::install()
{
    static QPointer<FieldGuard> guard;
    if (!guard && qApp) {
        guard = new FieldGuard(qApp);
        qApp->installEventFilter(guard);
    }
}

bool FieldGuard::refuses(QWidget* field)
{
    return field && refuse(field);
}

bool FieldGuard::isRefused(const QWidget* field)
{
    return FieldMark::of(field) != nullptr;
}

QString FieldGuard::sentence(const QWidget* field)
{
    return isRefused(field) ? field->property("refusal").toString() : QString();
}

void FieldGuard::mark(QWidget* editor, const QString& sentence)
{
    if (isRefused(editor)) {
        return;
    }
    auto mark = new FieldMark(editor, sentence);
    const auto dismiss = [mark]() { mark->dismiss(); };
    if (auto text = qobject_cast<QPlainTextEdit*>(editor)) {
        QObject::connect(text, &QPlainTextEdit::textChanged, mark, dismiss);
    }
    else if (auto line = qobject_cast<QLineEdit*>(editor)) {
        QObject::connect(line, &QLineEdit::textChanged, mark, dismiss);
    }
}

void FieldGuard::unmark(const QWidget* editor)
{
    clear(editor);
}

bool FieldGuard::isField(const QWidget* widget)
{
    return widget && fieldOf(const_cast<QWidget*>(widget)) == widget;
}

bool FieldGuard::type(QWidget* field, const QString& text)
{
    QLineEdit* edit = isField(field) ? editOf(field) : nullptr;
    if (!edit || edit->isReadOnly() || !field->isEnabled()) {
        return false;
    }
    watch(field);
    QPointer<QWidget> alive(field);
    edit->selectAll();
    edit->insert(text);
    if (!alive || refuse(field)) {
        return false;
    }
    if (auto box = qobject_cast<QAbstractSpinBox*>(field)) {
        box->interpretText();
        if (alive) {
            Q_EMIT box->editingFinished();
        }
    }
    else {
        Q_EMIT edit->editingFinished();
    }
    return true;
}

bool FieldGuard::holds(QWidget* scope)
{
    if (!scope) {
        return false;
    }
    // a button does not take the keyboard everywhere (macOS)
    QWidget* typing = fieldOf(QApplication::focusWidget());
    if (typing && scope->isAncestorOf(typing)) {
        refuse(typing);
    }
    for (FieldMark* mark : FieldMark::list()) {
        // not isVisible(): a browser's panel is on no screen here
        if (scope->isAncestorOf(mark->field) && mark->field->isVisibleTo(scope)) {
            mark->field->setFocus(Qt::OtherFocusReason);
            mark->place();
            return true;
        }
    }
    return false;
}

bool FieldGuard::eventFilter(QObject* obj, QEvent* event)
{
    switch (event->type()) {
        case QEvent::FocusIn:
        case QEvent::Enter: {
            if (event->type() == QEvent::FocusIn) {
                watch(fieldOf(obj));
            }
            if (FieldMark::list().isEmpty() || !obj->isWidgetType()) {
                break;
            }
            QWidget* field = fieldOf(obj);
            FieldMark* mark = FieldMark::of(field ? field : static_cast<QWidget*>(obj));
            if (mark) {
                mark->speak();
            }
            else if (event->type() == QEvent::FocusIn) {
                for (FieldMark* other : FieldMark::list()) {
                    if (other->speaks()) {
                        other->place();
                    }
                }
            }
            break;
        }
        case QEvent::KeyPress: {
            watch(fieldOf(obj));
            const int key = static_cast<QKeyEvent*>(event)->key();
            const bool enter = key == Qt::Key_Return || key == Qt::Key_Enter;
            if (!enter && key != Qt::Key_Space) {
                break;
            }
            auto widget = qobject_cast<QWidget*>(obj);
            if (!widget) {
                break;
            }
            if (QWidget* field = enter ? fieldOf(obj) : nullptr) {
                if (refuse(field)) {
                    event->accept();
                    return true;
                }
            }
            // Enter in any line of a dialog presses its OK
            const bool pressesOk = enter && qobject_cast<QDialog*>(widget->window())
                && (qobject_cast<QLineEdit*>(widget) || qobject_cast<QAbstractSpinBox*>(widget));
            if ((pressesOk || isKeeping(qobject_cast<QAbstractButton*>(widget)))
                && holds(scopeOf(widget))) {
                event->accept();
                return true;
            }
            break;
        }
        case QEvent::MouseButtonPress:
        case QEvent::MouseButtonDblClick: {
            auto button = qobject_cast<QAbstractButton*>(obj);
            if (isKeeping(button) && holds(scopeOf(button))) {
                return true;
            }
            break;
        }
        case QEvent::Shortcut: {
            auto button = qobject_cast<QAbstractButton*>(obj);
            if (isKeeping(button) && holds(scopeOf(button))) {
                return true;
            }
            break;
        }
        case QEvent::FocusOut: {
            QWidget* field = fieldOf(obj);
            if (field && field->isVisible()
                && static_cast<QFocusEvent*>(event)->reason() != Qt::PopupFocusReason
                && refuse(field)) {
                // Not told that it is left, it does not read its text again, and an
                // editor in a list stays; the caret goes
                if (QLineEdit* edit = editOf(field)) {
                    edit->event(event);
                }
                field->update();
                return true;
            }
            break;
        }
        case QEvent::Hide: {
            // Closed or turned away from: what it could not read goes
            QWidget* field = obj->isWidgetType() && fieldOf(obj) == obj ? fieldOf(obj) : nullptr;
            if (event->spontaneous()) {
                break;  // the window put away: it comes back as it was
            }
            if (field && !refusalOf(field).isEmpty()) {
                if (auto box = qobject_cast<QuantitySpinBox*>(field)) {
                    box->giveUp();
                }
                else if (auto input = qobject_cast<InputField*>(field)) {
                    input->giveUp();
                }
                else if (auto plain = PlainField::of(editOf(field))) {
                    plain->giveUp();
                }
            }
            if (!FieldMark::list().isEmpty() && obj->isWidgetType()) {
                clear(field ? field : static_cast<QWidget*>(obj));
            }
            break;
        }
        case QEvent::Move:
        case QEvent::Resize:
            if (!FieldMark::list().isEmpty() && obj->isWidgetType()) {
                const auto moved = static_cast<QWidget*>(obj);
                for (FieldMark* mark : FieldMark::list()) {
                    if (moved == mark->field || moved->isAncestorOf(mark->field)) {
                        mark->place();
                    }
                }
            }
            break;
        default:
            break;
    }
    return QObject::eventFilter(obj, event);
}

#include "moc_FieldGuard.cpp"
