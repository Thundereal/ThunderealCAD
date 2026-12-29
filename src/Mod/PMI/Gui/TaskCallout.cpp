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

#include <QApplication>
#include <QCheckBox>
#include <QDoubleSpinBox>
#include <QFormLayout>
#include <QHBoxLayout>
#include <QKeyEvent>
#include <QLabel>
#include <QLineEdit>
#include <QListWidget>
#include <QMouseEvent>
#include <QPlainTextEdit>
#include <QPointer>
#include <QPushButton>
#include <QSpinBox>
#include <QTimer>
#include <QToolButton>

#include <App/AutoTransaction.h>
#include <App/Document.h>
#include <App/ElementNamingUtils.h>
#include <Gui/Application.h>
#include <Gui/BitmapFactory.h>
#include <Gui/Command.h>
#include <Gui/Control.h>
#include <Gui/Document.h>
#include <Gui/ElideLabel.h>
#include <Gui/TaskView/TaskView.h>
#include <Gui/Tree.h>
#include <Gui/TreeItemText.h>
#include <Gui/WidgetBlinker.h>
#include <Mod/Part/App/BodyBase.h>
#include <Mod/Part/App/PartFeature.h>
#include <Mod/PMI/App/AnnotationSet.h>
#include <Mod/PMI/App/Api.h>
#include <Mod/PMI/App/Callout.h>
#include <Mod/PMI/App/Datum.h>
#include <Mod/PMI/App/ElementReference.h>
#include <Mod/PMI/App/Geometry.h>
#include <Mod/PMI/App/Dimension.h>
#include <Mod/PMI/App/GeometricTolerance.h>
#include <Mod/PMI/App/Note.h>
#include <Mod/PMI/App/View.h>

#include <Mod/PMI/Gui/PMIGuiParams.h>

#include "PanelWidth.h"
#include "PropertyExactUnitItem.h"
#include "ActiveDatum.h"
#include "TaskCallout.h"
#include "TaskGeometricTolerance.h"
#include "ViewProviderCallout.h"
#include "ViewProviderView.h"

using namespace PMIGui;

namespace
{
/// A number's field: shown whole, as the drawing gives it (register 724)
QDoubleSpinBox* number(QWidget* parent, const char* name, double low, double high, double step,
                       const QString& unit)
{
    auto box = new ExactSpinBox(parent);
    box->setObjectName(QString::fromLatin1(name));
    box->setRange(low, high);
    box->setSingleStep(step);
    if (!unit.isEmpty()) {
        box->setSuffix(QStringLiteral(" ") + unit);
    }
    PanelWidth::giveWay(box);
    return box;
}

/// Why a dimension shows no deviations, for their fields; empty when it does
QString noDeviations(const PMI::Dimension* dim)
{
    if (dim->Reference.getValue()) {
        return TaskCallout::tr("A reference dimension shows none (its property Reference)");
    }
    if (dim->Basic.getValue()) {
        return TaskCallout::tr("A basic dimension shows none (its property Basic)");
    }
    if (!dim->Fit.getStrValue().empty()) {
        return TaskCallout::tr("This dimension shows its fit instead, %1 (its property Fit)")
            .arg(QString::fromUtf8(dim->Fit.getValue()));
    }
    return {};
}

/// What is taken of the elements, as the row says it after their names;
/// nothing for the elements themselves
QString taken(long kind)
{
    switch (kind) {
        case PMI::ElementReference::Axis:
            return TaskCallout::tr("axis");
        case PMI::ElementReference::CentrePlane:
            return TaskCallout::tr("centre plane");
        case PMI::ElementReference::CentrePoint:
            return TaskCallout::tr("centre point");
        case PMI::ElementReference::Apex:
            return TaskCallout::tr("apex");
        case PMI::ElementReference::Group:
            return TaskCallout::tr("as a group");
        case PMI::ElementReference::AllAround:
            return TaskCallout::tr("all around");
        case PMI::ElementReference::Between:
            return TaskCallout::tr("between");
        case PMI::ElementReference::WholePart:
            return TaskCallout::tr("the whole part");
        default:
            return {};
    }
}

/// What a side is on, as the row says it
QString placeText(const PMI::ReferenceSide* side)
{
    if (!side->active()) {
        return TaskCallout::tr("Nothing");
    }
    QStringList names;
    const std::string& missing = Data::missingPrefix();
    for (auto& sub : side->References.getSubValues()) {
        // Without the mark of a missing one: the row says that in words
        names << QString::fromUtf8(sub.compare(0, missing.size(), missing) == 0
                                       ? sub.c_str() + missing.size()
                                       : sub.c_str());
    }
    QString text = names.join(QStringLiteral(", "));
    const QString of = taken(side->Kind.getValue());
    if (!of.isEmpty()) {
        text = text.isEmpty() ? of : TaskCallout::tr("%1 (%2)").arg(text, of);
    }
    return text;
}

/// What a side may take of newly picked elements, in the order tried: as
/// the commands choose for a new annotation -- of holes the axis, for a
/// datum, a tolerance and a side of a distance -- then what it took so far,
/// then the elements themselves
std::vector<long> kindsFor(const PMI::Callout* obj, const PMI::ReferenceSide* side, bool holes)
{
    std::vector<long> kinds;
    auto add = [&kinds](long kind) {
        if (kind != PMI::ElementReference::WholePart
            && std::find(kinds.begin(), kinds.end(), kind) == kinds.end()) {
            kinds.push_back(kind);
        }
    };
    const auto& sides = obj->referenceSides();
    const bool between = sides.size() > 1 && sides[1]->active();
    const long now = side->Kind.getValue();
    if (holes
        && (now == PMI::ElementReference::Axis || between
            || obj->isDerivedFrom<PMI::Datum>()
            || obj->isDerivedFrom<PMI::GeometricTolerance>())) {
        add(PMI::ElementReference::Axis);
    }
    add(now);
    add(PMI::ElementReference::Integral);
    return kinds;
}

QStringList lines(const std::vector<std::string>& text)
{
    QStringList res;
    for (auto& line : text) {
        res << QString::fromUtf8(line.c_str());
    }
    return res;
}
}  // namespace

TaskCallout::TaskCallout(PMI::Callout* obj, QWidget* parent)
    : QWidget(parent)
    , Gui::SelectionObserver(false, Gui::ResolveMode::NoResolve)
    , _obj(obj)
{
    setObjectName(QStringLiteral("PMITaskCallout"));
    // Which annotation the panel is for: its name in the document
    setProperty("annotation", QString::fromUtf8(obj->getNameInDocument()));
    auto form = new QFormLayout(this);
    // Whose panel it is: the panel goes on from one to the next. Cut where
    // the name is long, whole in its tooltip
    _name = new Gui::ElideLabel(this);
    _name->setObjectName(QStringLiteral("annotationLabel"));
    QFont bold = _name->font();
    bold.setBold(true);
    _name->setFont(bold);
    form->addRow(_name);
    _hidden = new QLabel(this);
    _hidden->setObjectName(QStringLiteral("hiddenNote"));
    _hidden->setWordWrap(true);
    _hidden->hide();
    form->addRow(_hidden);
    _nextTarget = new QLabel(this);
    _nextTarget->setObjectName(QStringLiteral("nextTarget"));
    _nextTarget->setWordWrap(true);
    _nextTarget->setTextFormat(Qt::RichText);
    _nextTarget->hide();
    connect(_nextTarget, &QLabel::linkActivated, this, [this](const QString&) {
        if (auto obj = object()) {
            ActiveDatum::letGo(obj->getDocument());
        }
    });
    form->addRow(_nextTarget);
    if (obj->isDerivedFrom<PMI::Datum>()) {
        addLetter(form);
    }
    addSides(form);

    if (auto dim = freecad_cast<PMI::Dimension*>(obj)) {
        const QString unit = QString::fromUtf8(dim->Upper.getUnit().getString().c_str());
        _upper = number(this, "upper", -1e6, 1e6, 0.01, unit);
        // Short, as every text of the panel: the full words are in the
        // tooltips (fill()), on the field and on its label (register 1115)
        form->addRow(tr("Upper"), _upper);
        connect(_upper, qOverload<double>(&QDoubleSpinBox::valueChanged), this, [this](double v) {
            auto dim = freecad_cast<PMI::Dimension*>(object());
            if (!_filling && dim) {
                dim->Upper.setValue(v);
                changed();
            }
        });
        _lower = number(this, "lower", -1e6, 1e6, 0.01, unit);
        form->addRow(tr("Lower"), _lower);
        connect(_lower, qOverload<double>(&QDoubleSpinBox::valueChanged), this, [this](double v) {
            auto dim = freecad_cast<PMI::Dimension*>(object());
            if (!_filling && dim) {
                dim->Lower.setValue(v);
                changed();
            }
        });
        _decimals = new QSpinBox(this);
        _decimals->setObjectName(QStringLiteral("decimals"));
        _decimals->setRange(-1, 8);
        _decimals->setSpecialValueText(tr("As others"));
        PanelWidth::giveWay(_decimals);
        form->addRow(tr("Decimals"), _decimals);
        PanelWidth::fullWords(form, _decimals,
                              tr("Decimal places. The lowest setting: As the part's other "
                                 "annotations"));
        connect(_decimals, qOverload<int>(&QSpinBox::valueChanged), this, [this](int v) {
            auto dim = freecad_cast<PMI::Dimension*>(object());
            if (!_filling && dim) {
                dim->DecimalPlaces.setValue(v);
                changed();
            }
        });
    }
    if (freecad_cast<PMI::Note*>(obj)) {
        _text = new QPlainTextEdit(this);
        _text->setObjectName(QStringLiteral("text"));
        _text->setTabChangesFocus(true);
        _text->setFixedHeight(_text->fontMetrics().lineSpacing() * 5 + 12);
        _text->setToolTip(tr("The note's text, line by line"));
        form->addRow(tr("Text"), _text);
        connect(_text, &QPlainTextEdit::textChanged, this, [this]() {
            auto note = freecad_cast<PMI::Note*>(object());
            if (_filling || !note) {
                return;
            }
            std::vector<std::string> text;
            for (auto& line : _text->toPlainText().split(QLatin1Char('\n'))) {
                text.emplace_back(line.toUtf8().constData());
            }
            if (text != note->Text.getValues()) {
                note->Text.setValues(text);
                changed();
            }
        });
    }

    _textHeight = number(this, "textHeight", 0.001, 1000.0, 0.5, QStringLiteral("mm"));
    _textHeight->setToolTip(tr("The height of a capital letter, in the model's own size"));
    form->addRow(tr("Text height"), _textHeight);
    connect(_textHeight, qOverload<double>(&QDoubleSpinBox::valueChanged), this, [this](double v) {
        auto obj = object();
        if (!_filling && obj) {
            obj->TextHeight.setValue(v);
            _heightGiven = true;
            changed();
        }
    });
    auto all = new QPushButton(tr("Apply to all"), this);
    all->setObjectName(QStringLiteral("applyToAll"));
    all->setToolTip(tr("Apply to all in this part: every annotation gets this text height"));
    form->addRow(QString(), all);
    connect(all, &QPushButton::clicked, this, [this]() { applyToAll(); });
    _autoPlace = new QCheckBox(tr("Automatic"), this);
    _autoPlace->setObjectName(QStringLiteral("autoPlace"));
    _autoPlace->setToolTip(tr("Automatic position: the program places it, until you move it"));
    form->addRow(QString(), _autoPlace);
    connect(_autoPlace, &QCheckBox::toggled, this, [this](bool on) {
        auto obj = object();
        if (!_filling && obj) {
            if (on) {
                readFromHere(obj);
            }
            obj->AutoPlace.setValue(on);
            changed();
            fill();
        }
    });
    _plane = new PanelWidth::ElideComboBox(this);
    _plane->setObjectName(QStringLiteral("plane"));
    _plane->setPlaceholderText(tr("As placed"));
    PanelWidth::giveWay(_plane, tr("The plane it lies in"));
    form->addRow(tr("Plane"), _plane);
    form->labelForField(_plane)->setToolTip(tr("The plane it lies in"));
    // Also the one shown, chosen again: the view was turned since
    connect(_plane, &QComboBox::activated, this, [this](int index) {
        putInPlane(_plane->itemData(index).toString());
    });

    fill();
}

TaskCallout::~TaskCallout()
{
    lightOff();
}

PMI::Callout* TaskCallout::object() const
{
    return freecad_cast<PMI::Callout*>(_obj.getObject());
}

void TaskCallout::sayHidden()
{
    auto obj = object();
    const PMI::View* view = obj && ViewProviderView::seen(obj) == 0
        ? ViewProviderView::active(obj->getDocument())
        : nullptr;
    if (view) {
        _hidden->setText(
            tr("Hidden in the PMI view %1").arg(QString::fromUtf8(view->Label.getValue())));
    }
    _hidden->setVisible(view != nullptr);
}

void TaskCallout::sayNextTarget()
{
    auto obj = object();
    auto datum = obj ? ActiveDatum::of(obj->getDocument()) : nullptr;
    if (datum) {
        const QString letter = QString::fromUtf8(datum->Letter.getValue());
        _nextTarget->setText(
            tr("Next datum target: <b>%1</b>. <a href=\"new\">Start a new datum instead</a>")
                .arg((letter + QString::number(ActiveDatum::next(datum))).toHtmlEscaped()));
        _nextTarget->setToolTip(tr("Datum %1 is active: pick a spot and choose Datum target, and "
                                   "the target is one of this datum. It ends when this panel "
                                   "closes.")
                                    .arg(letter));
    }
    _nextTarget->setVisible(datum != nullptr);
}

void TaskCallout::fill()
{
    auto obj = object();
    if (!obj) {
        return;
    }
    _filling = true;
    const QString name = QString::fromUtf8(obj->Label.getValue());
    // As its line in the tree reads: a target A1
    auto vp = freecad_cast<Gui::ViewProviderDocumentObject*>(
        Gui::Application::Instance->getViewProvider(obj));
    _name->setText(vp ? Gui::TreeItemText::of(*vp) : name);
    _name->setToolTip(name);
    sayHidden();
    sayNextTarget();
    if (auto datum = freecad_cast<PMI::Datum*>(obj)) {
        const QString letter = QString::fromUtf8(datum->Letter.getValue());
        if (_letter->text() != letter && !_letter->hasFocus()) {
            _letter->setText(letter);
        }
    }
    if (auto dim = freecad_cast<PMI::Dimension*>(obj)) {
        _upper->setValue(dim->Upper.getValue());
        _lower->setValue(dim->Lower.getValue());
        _decimals->setValue(static_cast<int>(dim->DecimalPlaces.getValue()));
        // Not shown by a dimension with a fit, a basic or a reference one:
        // typing them would be without effect
        const QString why = noDeviations(dim);
        _upper->setEnabled(why.isEmpty());
        _lower->setEnabled(why.isEmpty());
        auto form = qobject_cast<QFormLayout*>(layout());
        PanelWidth::fullWords(
            form,
            _upper,
            tr("Upper deviation: how much larger the size may be")
                + (why.isEmpty() ? QString() : QStringLiteral("\n") + why));
        PanelWidth::fullWords(
            form,
            _lower,
            tr("Lower deviation: how much smaller, as a negative number: -0.1")
                + (why.isEmpty() ? QString() : QStringLiteral("\n") + why));
    }
    if (auto note = freecad_cast<PMI::Note*>(obj)) {
        const QString text = lines(note->Text.getValues()).join(QLatin1Char('\n'));
        if (_text->toPlainText() != text) {
            _text->setPlainText(text);
        }
    }
    _textHeight->setValue(obj->TextHeight.getValue());
    _autoPlace->setChecked(obj->AutoPlace.getValue());
    showPlanes();
    showSides();
    _filling = false;
}

void TaskCallout::addLetter(QFormLayout* form)
{
    _letter = new QLineEdit(this);
    _letter->setObjectName(QStringLiteral("letter"));
    // AA to ZZ once A to Z are used up
    _letter->setMaxLength(2);
    form->addRow(tr("Letter"), _letter);
    PanelWidth::fullWords(form, _letter,
                          tr("The datum's letter. The tolerances that refer to this datum "
                             "change with it."));
    _letterNote = new QLabel(this);
    _letterNote->setObjectName(QStringLiteral("letterNote"));
    _letterNote->setWordWrap(true);
    _letterNote->setStyleSheet(QStringLiteral("color: #d9363e;"));
    _letterNote->hide();
    form->addRow(QString(), _letterNote);
    connect(_letter, &QLineEdit::textEdited, this, [this](const QString& text) {
        typedLetter(text);
    });
    // Left with a letter it can not have: the one it has again. Why stays
    // said until something else is typed
    connect(_letter, &QLineEdit::editingFinished, this, [this]() {
        if (auto datum = freecad_cast<PMI::Datum*>(object())) {
            _letter->setText(QString::fromUtf8(datum->Letter.getValue()));
        }
    });
}

void TaskCallout::typedLetter(const QString& text)
{
    auto datum = freecad_cast<PMI::Datum*>(object());
    if (_filling || !datum) {
        return;
    }
    const QString capital = text.toUpper();
    if (capital != text) {
        const int at = _letter->cursorPosition();
        _letter->setText(capital);
        _letter->setCursorPosition(at);
    }
    const std::string letter = capital.toUtf8().constData();
    std::string why;
    // Emptied to type another: nothing to say yet
    const bool refused = !letter.empty() && !datum->canHaveLetter(letter, why);
    _letterNote->setText(QString::fromUtf8(why.c_str()));
    _letterNote->setVisible(refused);
    if (refused || letter.empty() || letter == datum->Letter.getStrValue()) {
        return;
    }
    datum->Letter.setValue(letter);
    changed();
    // Its targets draw the letter, and the tolerances' frames
    for (auto target : datum->getTargets()) {
        ViewProviderCallout::redraw(target);
    }
    for (auto gt : datum->citedBy()) {
        if (auto frame = gt->getDatumSystem()) {
            frame->recomputeFeature();
        }
        ViewProviderCallout::redraw(gt);
    }
}

void TaskCallout::addSides(QFormLayout* form)
{
    auto obj = object();
    const auto& sides = obj->referenceSides();
    auto set = obj->getSet();
    for (std::size_t i = 0; i < sides.size(); ++i) {
        // A size has one side; the other row is there for when it is made a
        // distance (showSides())
        Side row;
        // Cut where the names are long, whole in its tooltip: the row gives
        // way, never the panel
        row.label = new Gui::ElideLabel(this);
        row.label->setObjectName(QStringLiteral("reference%1").arg(i));
        row.pick = new QPushButton(tr("Pick"), this);
        row.pick->setObjectName(QStringLiteral("pick%1").arg(i));
        row.pick->setCheckable(true);
        row.pick->setToolTip(
            tr("Pick\n"
               "Put it on something else: click this button, then a face, edge or\n"
               "point in the 3D view. What you click takes the place of what is\n"
               "named here.\n\n"
               "With several lines in the list and one of them selected, only that\n"
               "line is replaced. Ctrl+click adds one, or takes it out. Esc ends picking."));
        auto line = new PanelWidth::NameAndButton(
            row.label, row.pick, Gui::BitmapFactory().iconFromTheme("view-select"), this);
        row.row = line;
        if (i == 0) {
            _add = new QToolButton(this);
            _add->setObjectName(QStringLiteral("addElement"));
            _add->setText(QStringLiteral("+"));
            _add->setCheckable(true);
            _add->setToolTip(
                tr("Add to what it is on: click this button, then a face, edge or point\n"
                   "in the 3D view. What is in the list stays, and each one you click is\n"
                   "added to it, for example a second hole of the same size: 2X.\n"
                   "Esc ends picking.\n\n"
                   "To replace what is there instead, use Pick."));
            line->add(_add);
            connect(_add, &QToolButton::toggled, this, [this](bool on) {
                // Its own way of waiting: the pick of the first row, that adds
                if (on != _sides[0].pick->isChecked()) {
                    _sides[0].pick->setChecked(on);
                }
            });
        }
        row.name = new QLabel(tr("Reference"), this);
        row.name->installEventFilter(this);
        row.label->installEventFilter(this);
        form->addRow(row.name, row.row);
        if (i == 0) {
            addElements(form);
        }
        connect(row.pick, &QPushButton::toggled, this, [this, i](bool on) { arm(i, on); });

        // The others on the same place, as they are now
        if (set && sides[i]->active()) {
            for (auto member : set->Group.getValues()) {
                auto other = freecad_cast<PMI::Callout*>(member);
                if (!other || other == obj) {
                    continue;
                }
                const auto& theirs = other->referenceSides();
                for (std::size_t j = 0; j < theirs.size(); ++j) {
                    if (!theirs[j]->active()
                        || !PMI::ElementReference::samePlace(theirs[j]->get(),
                                                             sides[i]->get())) {
                        continue;
                    }
                    Other same;
                    same.obj = App::DocumentObjectT(other);
                    same.side = j;
                    same.was = other->keptProperties();
                    row.same.push_back(same);
                }
            }
        }
        if (!row.same.empty()) {
            row.others = new QListWidget(this);
            row.others->setObjectName(QStringLiteral("others%1").arg(i));
            row.others->setToolTip(tr("Annotations on the same place: ticked ones move along"));
            for (auto& same : row.same) {
                auto there = same.obj.getObject();
                auto item = new QListWidgetItem(
                    Gui::BitmapFactory().pixmap(ViewProviderCallout::iconName(there)),
                    QString::fromUtf8(there->Label.getValue()),
                    row.others);
                item->setData(Qt::UserRole, QString::fromUtf8(same.obj.getObjectName().c_str()));
                item->setFlags(item->flags() | Qt::ItemIsUserCheckable);
                item->setCheckState(Qt::Checked);
            }
            row.others->setFixedHeight(
                row.others->sizeHintForRow(0) * std::min<int>(4, int(row.same.size())) + 8);
            form->addRow(tr("Also there"), row.others);
            connect(row.others, &QListWidget::itemChanged, this,
                    [this, i](QListWidgetItem* item) {
                        if (!_filling && !_picking) {
                            moveOther(i, _sides[i].others->row(item));
                            restack();
                            fill();
                        }
                    });
        }
        _sides.push_back(row);
    }
    addKind(form);
    auto stood = [this](PMI::Callout* c) {
        for (auto& known : _stack) {
            if (known.first.getObject() == c) {
                return;
            }
        }
        _stack.emplace_back(App::DocumentObjectT(c),
                            App::DocumentObjectT(c->AttachedTo.getValue()));
    };
    stood(obj);
    for (auto& row : _sides) {
        for (auto& same : row.same) {
            if (auto other = freecad_cast<PMI::Callout*>(same.obj.getObject())) {
                stood(other);
            }
        }
    }
    if (!_sides.empty()) {
        _pickNote = new QLabel(this);
        _pickNote->setObjectName(QStringLiteral("pickNote"));
        _pickNote->setWordWrap(true);
        _pickNote->setStyleSheet(QStringLiteral("color: #d9363e;"));
        _pickNote->hide();
        form->addRow(QString(), _pickNote);
    }
}

void TaskCallout::addElements(QFormLayout* form)
{
    _elements = new QListWidget(this);
    _elements->setObjectName(QStringLiteral("elements"));
    _elements->setToolTip(tr("What it is on. With a line selected, Pick puts another in its "
                             "place."));
    PanelWidth::giveWay(_elements);
    _elements->setMouseTracking(true);
    _elements->installEventFilter(this);
    _elements->viewport()->installEventFilter(this);
    _remove = new QToolButton(this);
    _remove->setObjectName(QStringLiteral("removeElement"));
    _remove->setText(QStringLiteral("-"));
    _remove->setToolTip(tr("Take the selected line out"));
    auto row = new QWidget(this);
    row->setObjectName(QStringLiteral("elementsRow"));
    auto line = new QHBoxLayout(row);
    line->setContentsMargins(0, 0, 0, 0);
    line->addWidget(_elements, 1);
    line->addWidget(_remove, 0, Qt::AlignTop);
    form->addRow(QString(), row);
    connect(_remove, &QToolButton::clicked, this, [this]() { removeElement(); });
    connect(_elements, &QListWidget::itemSelectionChanged, this, [this]() {
        _remove->setEnabled(!_elements->selectedItems().isEmpty());
    });
}

void TaskCallout::addKind(QFormLayout* form)
{
    if (freecad_cast<PMI::Dimension*>(object())) {
        auto kind = new PanelWidth::ElideComboBox(this);
        _kind = kind;
        _kind->setObjectName(QStringLiteral("kind"));
        PanelWidth::giveWay(_kind, tr("What is measured"));
        form->addRow(tr("Kind"), _kind);
        form->labelForField(_kind)->setToolTip(tr("What is measured"));
        connect(_kind, &QComboBox::activated, this, [this](int index) {
            auto obj = object();
            if (_filling || !obj || obj->referenceSides().empty()) {
                return;
            }
            std::string why;
            Base::StateLocker guard(_picking);
            _pickNote->hide();
            auto part = obj->referenceSides()[0]->reference.part();
            if (putOn(part, present(), _kind->itemData(index).toInt(), why)) {
                moved(0);
            }
            else {
                refuse(QString::fromUtf8(why.c_str()));
                fill();
            }
        });
    }
}

namespace
{
/// What a dimension of the kind measures, as the panel says it
QString kindText(long type)
{
    switch (type) {
        case PMI::Dimension::Diameter:
        case PMI::Dimension::SphericalDiameter:
            return TaskCallout::tr("Diameter");
        case PMI::Dimension::Radius:
        case PMI::Dimension::SphericalRadius:
            return TaskCallout::tr("Radius");
        case PMI::Dimension::Width:
            return TaskCallout::tr("Width");
        case PMI::Dimension::Distance:
            return TaskCallout::tr("Distance");
        case PMI::Dimension::CurveLength:
            return TaskCallout::tr("Length");
        case PMI::Dimension::Depth:
            return TaskCallout::tr("Depth");
        default:
            return TaskCallout::tr("Angle");
    }
}

/// The name without the mark of a missing one
QString elementText(const std::string& name)
{
    const std::string& missing = Data::missingPrefix();
    return name.compare(0, missing.size(), missing) == 0
        ? TaskCallout::tr("%1 -- missing").arg(QString::fromUtf8(name.c_str() + missing.size()))
        : QString::fromUtf8(name.c_str());
}
}  // namespace

std::vector<std::string> TaskCallout::present() const
{
    std::vector<std::string> out;
    if (auto obj = object()) {
        for (auto side : obj->referenceSides()) {
            if (side->active()) {
                const auto& subs = side->References.getSubValues();
                out.insert(out.end(), subs.begin(), subs.end());
            }
        }
    }
    return out;
}

void TaskCallout::showElements()
{
    auto obj = object();
    auto form = qobject_cast<QFormLayout*>(layout());
    if (!obj || !form || !_elements) {
        return;
    }
    const auto& sides = obj->referenceSides();
    const bool between = sides.size() > 1 && sides[1]->active();
    const auto names = present();
    lightOff();
    _elements->clear();
    for (auto& name : names) {
        // Its name whole, which a narrow list cuts
        auto item = new QListWidgetItem(elementText(name), _elements);
        item->setToolTip(item->text() + QLatin1Char('\n') + _elements->toolTip());
    }
    // One is said by its row, and so are the two of a distance
    const bool several = names.size() > 1 && !between;
    if (several) {
        _elements->setFixedHeight(_elements->sizeHintForRow(0) * std::min<int>(4, int(names.size()))
                                  + 2 * _elements->frameWidth() + 2);
    }
    form->setRowVisible(_elements->parentWidget(), several);
    _remove->setEnabled(false);
    // Nothing to add to where it is of the whole part
    _add->setVisible(!names.empty());

    auto dim = freecad_cast<PMI::Dimension*>(obj);
    if (!dim || !_kind) {
        return;
    }
    const QSignalBlocker quiet(_kind);
    _kind->clear();
    std::string why;
    const auto part = sides[0]->reference.part();
    if (part && sides[0]->Condition.getValue() != PMI::Annotation::Broken) {
        for (auto& choice : PMI::Api::dimensionsOn(part, names, why)) {
            _kind->addItem(kindText(choice.type), int(choice.type));
        }
    }
    const int now = _kind->findData(int(dim->Type.getValue()));
    // What a file's is and the command would not make of these: no choice
    form->setRowVisible(_kind, _kind->count() > 1 && now >= 0);
    _kind->setCurrentIndex(now);
    PanelWidth::say(_kind, tr("What is measured"));
    PanelWidth::fitList(_kind);
}

void TaskCallout::light(std::size_t side, const std::string& name)
{
    auto obj = object();
    const auto element = Data::oldElementName(name.c_str());
    auto solid = obj && side < obj->referenceSides().size()
        ? obj->referenceSides()[side]->reference.part()
        : nullptr;
    // Nothing to light of the whole part, nor of one that is missing
    if (!solid || element.empty() || Data::hasMissingElement(name.c_str())) {
        lightOff();
        return;
    }
    // Through the Body that shows the solid, and through what that stands in
    App::DocumentObject* top = solid;
    std::string sub = element;
    if (auto body = Part::BodyBase::findBodyOf(solid)) {
        top = body;
        sub = std::string(solid->getNameInDocument()) + "." + element;
    }
    const auto parents = top->getParents();
    if (!parents.empty()) {
        top = parents.front().first;
        sub = parents.front().second + sub;
    }
    const App::SubObjectT to(top, sub.c_str());
    if (to == _lit) {
        return;
    }
    Gui::Selection().setPreselect(to.getDocumentName().c_str(),
                                  to.getObjectName().c_str(),
                                  sub.c_str(),
                                  0,
                                  0,
                                  0,
                                  Gui::SelectionChanges::MsgSource::TreeView);
    _lit = to;
}

void TaskCallout::lightOff()
{
    if (_lit.getObjectName().empty()) {
        return;
    }
    // What the pointer has lit elsewhere since is not this panel's to take off
    if (Gui::Selection().getPreselection().Object == _lit) {
        Gui::Selection().rmvPreselect();
    }
    _lit = App::SubObjectT();
}

bool TaskCallout::eventFilter(QObject* watched, QEvent* event)
{
    if (_elements && watched == _elements
        && (event->type() == QEvent::ShortcutOverride || event->type() == QEvent::KeyPress)) {
        auto key = static_cast<QKeyEvent*>(event);
        if (key->key() == Qt::Key_Delete && key->modifiers() == Qt::NoModifier) {
            // The list's while it has the focus: the program's Delete would
            // delete the annotation, which is what is selected
            key->accept();
            if (event->type() == QEvent::KeyPress) {
                removeElement();
            }
            return true;
        }
    }
    if (_elements && watched == _elements->viewport()) {
        if (event->type() == QEvent::MouseMove) {
            const auto names = present();
            auto item = _elements->itemAt(static_cast<QMouseEvent*>(event)->pos());
            const int row = item ? _elements->row(item) : -1;
            light(0, row >= 0 && row < int(names.size()) ? names[row] : std::string());
        }
        else if (event->type() == QEvent::Leave) {
            lightOff();
        }
    }
    for (std::size_t i = 0; i < _sides.size(); ++i) {
        if (watched != _sides[i].label && watched != _sides[i].name) {
            continue;
        }
        if (event->type() == QEvent::Leave) {
            lightOff();
        }
        else if (event->type() == QEvent::Enter || event->type() == QEvent::MouseMove) {
            // Of several the list below has a line for each
            std::vector<std::string> subs;
            if (auto obj = object(); obj && i < obj->referenceSides().size()) {
                auto side = obj->referenceSides()[i];
                if (side->active()) {
                    subs = side->References.getSubValues();
                }
            }
            light(i, subs.size() == 1 ? subs[0] : std::string());
        }
        break;
    }
    return QWidget::eventFilter(watched, event);
}

void TaskCallout::hideEvent(QHideEvent* event)
{
    lightOff();
    QWidget::hideEvent(event);
}

void TaskCallout::showSides()
{
    auto obj = object();
    auto form = qobject_cast<QFormLayout*>(layout());
    if (!obj || !form) {
        return;
    }
    const auto& sides = obj->referenceSides();
    const bool between = sides.size() > 1 && sides[1]->active();
    for (std::size_t i = 0; i < _sides.size() && i < sides.size(); ++i) {
        const bool there = i == 0 || between;
        form->setRowVisible(_sides[i].row, there);
        if (_sides[i].others) {
            form->setRowVisible(_sides[i].others, there);
        }
        _sides[i].name->setText(between ? (i == 0 ? tr("From") : tr("To")) : tr("Reference"));
    }
    showElements();
    for (std::size_t i = 0; i < _sides.size() && i < sides.size(); ++i) {
        const long state = sides[i]->Condition.getValue();
        const bool lost = sides[i]->active()
            && (state == PMI::Annotation::Broken || state == PMI::Annotation::Invalid);
        QString text = placeText(sides[i]);
        if (lost) {
            text = tr("%1 -- missing").arg(text);
        }
        auto label = _sides[i].label;
        label->setText(text);
        // In red while it is lost, with what is missing
        label->setProperty("lost", lost);
        label->setStyleSheet(lost ? QStringLiteral("color: #d9363e;") : QString());
        const QString message = QString::fromUtf8(sides[i]->Message.getValue());
        label->setToolTip(message.isEmpty() ? text : text + QStringLiteral("\n") + message);
    }
}

void TaskCallout::startPick()
{
    auto obj = object();
    if (!obj || _sides.empty()) {
        return;
    }
    const auto& sides = obj->referenceSides();
    std::size_t first = 0;
    for (std::size_t i = 0; i < _sides.size() && i < sides.size(); ++i) {
        if (sides[i]->active() && sides[i]->Condition.getValue() != PMI::Annotation::Ok) {
            first = i;
            break;
        }
    }
    _sides[first].pick->setChecked(true);
}

void TaskCallout::endPick()
{
    for (auto& row : _sides) {
        if (row.pick->isChecked()) {
            row.pick->setChecked(false);
        }
    }
    _armed = -1;
    detachSelection();
}

void TaskCallout::arm(std::size_t side, bool on)
{
    auto button = _sides[side].pick;
    if (!on) {
        if (_blinker) {
            _blinker->remove(button);
        }
        if (_armed == int(side)) {
            _armed = -1;
            detachSelection();
        }
        if (side == 0 && _add && _add->isChecked()) {
            _add->setChecked(false);
        }
        return;
    }
    // One at a time
    for (std::size_t i = 0; i < _sides.size(); ++i) {
        if (i != side && _sides[i].pick->isChecked()) {
            _sides[i].pick->setChecked(false);
        }
    }
    _armed = int(side);
    _base.clear();
    _at = -1;
    _had = 0;
    {
        // Emptied, so that the first pick is the first element
        Base::StateLocker guard(_picking);
        Gui::Selection().clearSelection();
    }
    attachSelection();
    if (!_blinker) {
        _blinker = new Gui::WidgetBlinker(this);
    }
    // Esc ends the picking; the panel stays
    _blinker->add(button, tr("Picking"), [button]() { button->setChecked(false); });
}

void TaskCallout::onSelectionChanged(const Gui::SelectionChanges& msg)
{
    if (_armed < 0 || _picking) {
        return;
    }
    if (msg.Type == Gui::SelectionChanges::AddSelection
        || msg.Type == Gui::SelectionChanges::SetSelection) {
        picked(false);
    }
    else if (msg.Type == Gui::SelectionChanges::RmvSelection) {
        picked(true);
    }
    else if (msg.Type == Gui::SelectionChanges::ClrSelection) {
        _had = 0;
    }
}

void TaskCallout::refuse(const QString& why)
{
    if (_pickNote) {
        _pickNote->setText(tr("Not taken: %1").arg(why));
        _pickNote->show();
    }
}

void TaskCallout::picked(bool removed)
{
    auto obj = object();
    if (!obj || _armed < 0) {
        return;
    }
    const auto& sides = obj->referenceSides();
    const std::size_t at = std::size_t(_armed);
    if (at >= sides.size()) {
        return;
    }
    // What is selected, as elements of the part's solid
    App::DocumentObject* part = nullptr;
    std::vector<std::string> subs;
    std::string why;
    std::unique_ptr<Base::Placement> space;
    for (auto& sel : Gui::Selection().getSelectionEx(nullptr,
                                                    App::DocumentObject::getClassTypeId(),
                                                    Gui::ResolveMode::NoResolve)) {
        for (auto& sub : sel.getSubNames()) {
            App::DocumentObject* solid = nullptr;
            std::string element;
            if (!PMI::Api::solidReference(sel.getObject(), sub, solid, element, why)) {
                refuse(QString::fromUtf8(why.c_str()));
                return;
            }
            if (part && part != solid) {
                refuse(tr("pick elements of one part"));
                return;
            }
            // The other side picked in this panel counts too
            const Base::Placement at = PMI::Api::spaceAt(sel.getObject(), sub, solid);
            const auto other = _seen.find(1 - _armed);
            if ((space && !space->isSame(at, 1e-7))
                || (other != _seen.end() && !other->second.isSame(at, 1e-7))) {
                refuse(tr("this is one part seen in two places, and the annotation is of the "
                          "part itself: pick on one of them"));
                return;
            }
            space = std::make_unique<Base::Placement>(at);
            part = solid;
            if (std::find(subs.begin(), subs.end(), element) == subs.end()) {
                subs.push_back(element);
            }
        }
    }
    const bool between = sides.size() > 1 && sides[1]->active();
    const bool ctrl = QApplication::keyboardModifiers().testFlag(Qt::ControlModifier);
    const auto now = present();
    if (!removed && _had == 0) {
        // The first since the selection was empty: what it comes to
        _base.clear();
        _at = -1;
        if (ctrl || _add->isChecked()) {
            _base = now;
        }
        else if (between) {
            // The one of this side
            _base = now;
            _at = int(at);
        }
        else if (!_elements->selectedItems().isEmpty() && now.size() > 1) {
            _base = now;
            _at = _elements->currentRow();
        }
        if (_at >= 0 && _at < int(_base.size())) {
            _base.erase(_base.begin() + _at);
        }
    }
    _had = subs.size();
    if (!part && !removed) {
        return;
    }
    if (!part) {
        part = sides[0]->active() ? sides[0]->reference.part() : nullptr;
    }
    std::vector<std::string> wanted = _base;
    for (auto& sub : subs) {
        auto it = std::find(wanted.begin(), wanted.end(), sub);
        if (it == wanted.end()) {
            wanted.insert(_at >= 0 && _at <= int(wanted.size()) ? wanted.begin() + _at
                                                                : wanted.end(),
                          sub);
        }
        else if (ctrl) {
            wanted.erase(it);
        }
    }
    if (wanted.empty()) {
        refuse(tr("one at least stays"));
        return;
    }
    if (space && between) {
        _seen[_armed] = *space;
    }
    if (wanted == now) {
        _pickNote->hide();
        return;
    }
    // An annotation is of one part: the one this side or the other is on
    for (auto side : sides) {
        auto on = side->active() ? side->reference.part() : nullptr;
        if (on && on != part) {
            refuse(tr("that is another part than the one the annotation is on"));
            return;
        }
    }

    Base::StateLocker guard(_picking);
    _pickNote->hide();
    // One side of a distance by itself, the other left as it is, missing
    // even; what makes something else of the two is for both
    const Base::Vector3d reader = obj->Reader.getValue();
    readFromHere(obj, space.get());
    const bool done = between && subs.size() == 1 && _at == int(at)
        ? putSide(at, part, subs, why) || putOn(part, wanted, -1, why)
        : putOn(part, wanted, -1, why);
    // An angle between two that are parallel says nothing: what they have is
    // a distance. Where they have none either, the angle stays
    auto dim = freecad_cast<PMI::Dimension*>(obj);
    if (done && between && dim && dim->getType() == PMI::Dimension::Angle) {
        const double turned = std::fmod(std::fabs(dim->Nominal.getValue()), 180.0);
        std::string none;
        if (turned < 1e-6 || 180.0 - turned < 1e-6) {
            putOn(part, wanted, -1, none);
        }
    }
    if (!done) {
        obj->Reader.setValue(reader);
        refuse(QString::fromUtf8(why.c_str()));
        return;
    }
    moved(at);
}

void TaskCallout::readFromHere(PMI::Callout* callout, const Base::Placement* seen)
{
    auto vp = freecad_cast<ViewProviderCallout*>(
        Gui::Application::Instance->getViewProvider(callout));
    const Base::Vector3d reader = vp ? vp->readerNow(seen) : Base::Vector3d();
    if (reader.Length() > 0.5) {
        callout->Reader.setValue(reader);
    }
}

bool TaskCallout::putSide(std::size_t side, App::DocumentObject* part,
                          const std::vector<std::string>& elements, std::string& why)
{
    auto obj = object();
    bool holes = true;
    for (auto& element : elements) {
        auto shape = Part::Feature::getTopoShape(part, element.c_str(), true);
        holes = holes
            && PMI::Geom::ofElement(shape.getShape()).type == PMI::Primitive::Cylinder;
    }
    return obj
        && obj->reattach(side,
                         part,
                         elements,
                         kindsFor(obj, obj->referenceSides()[side], holes),
                         why);
}

bool TaskCallout::putOn(App::DocumentObject* part, const std::vector<std::string>& elements,
                        long type, std::string& why)
{
    auto dim = freecad_cast<PMI::Dimension*>(object());
    if (!dim) {
        return putSide(0, part, elements, why);
    }
    if (type < 0 && elements.size() == 1 && !dim->referenceSides()[1]->active()
        && putSide(0, part, elements, why)) {
        // A size put on another of its kind keeps what it says of it
        return true;
    }
    const bool angular = dim->isAngular();
    if (!angular) {
        _deviations = std::make_unique<std::tuple<double, double, std::string>>(
            dim->Upper.getValue(), dim->Lower.getValue(), dim->Fit.getStrValue());
    }
    if (!dim->putOn(part, elements, type, why)) {
        return false;
    }
    keepDeviations(angular);
    return true;
}

void TaskCallout::keepDeviations(bool wasAngular)
{
    auto dim = freecad_cast<PMI::Dimension*>(object());
    if (!dim || !_deviations || dim->isAngular() == wasAngular) {
        return;
    }
    const auto& [upper, lower, fit] = *_deviations;
    if (wasAngular) {
        dim->Upper.setValue(upper);
        dim->Lower.setValue(lower);
        dim->Fit.setValue(fit);
        dim->recomputeFeature();
    }
    else if (upper != 0.0 || lower != 0.0 || !fit.empty()) {
        _pickNote->setText(tr("An angle now: the length's deviations are taken off. They come "
                              "back if you make it a length again."));
        _pickNote->show();
    }
}

void TaskCallout::removeElement()
{
    auto obj = object();
    auto names = present();
    const int row = _elements->currentRow();
    if (!obj || _elements->selectedItems().isEmpty() || row < 0 || row >= int(names.size())
        || names.size() < 2) {
        return;
    }
    names.erase(names.begin() + row);
    std::string why;
    Base::StateLocker guard(_picking);
    _pickNote->hide();
    if (putOn(obj->referenceSides()[0]->reference.part(), names, -1, why)) {
        moved(0);
    }
    else {
        refuse(QString::fromUtf8(why.c_str()));
    }
}

void TaskCallout::moved(std::size_t at)
{
    // The ticked ones of the same place go along
    if (auto list = _sides[at].others) {
        for (int row = 0; row < list->count(); ++row) {
            if (list->item(row)->checkState() == Qt::Checked) {
                moveOther(at, row);
            }
        }
    }
    restack();
    fill();
}

void TaskCallout::restack()
{
    auto stoodUnder = [this](const PMI::Callout* c, bool& known) -> PMI::Callout* {
        for (auto& each : _stack) {
            if (each.first.getObject() == c) {
                known = true;
                return freecad_cast<PMI::Callout*>(each.second.getObject());
            }
        }
        known = false;
        return nullptr;
    };
    for (auto& each : _stack) {
        auto c = freecad_cast<PMI::Callout*>(each.first.getObject());
        if (!c) {
            continue;
        }
        // Up the stack as it was, to the first that is on this one's place
        // now; one that is not of the panel's is taken as it is
        bool known = true;
        auto under = stoodUnder(c, known);
        if (PMI::Api::ownLines(c)) {
            under = nullptr;  // it stands by itself, wherever it stood
        }
        for (int steps = 0; under && steps < 64; ++steps) {
            bool listed = false;
            auto above = stoodUnder(under, listed);
            if (!listed
                || PMI::ElementReference::samePlace(c->calloutReference(),
                                                    under->calloutReference())) {
                break;
            }
            under = above;
        }
        if (c->AttachedTo.getValue() != under) {
            c->AttachedTo.setValue(under);
        }
    }
    // Each after the one it stands under
    auto depth = [](const PMI::Callout* c) {
        int steps = 0;
        for (auto above = c->attachedParent(); above && steps < 64;
             above = above->attachedParent()) {
            ++steps;
        }
        return steps;
    };
    std::vector<std::pair<int, PMI::Callout*>> all;
    for (auto& each : _stack) {
        if (auto c = freecad_cast<PMI::Callout*>(each.first.getObject())) {
            all.emplace_back(depth(c), c);
        }
    }
    std::stable_sort(all.begin(), all.end(), [](const auto& a, const auto& b) {
        return a.first < b.first;
    });
    for (auto& [steps, c] : all) {
        (void)steps;
        ViewProviderCallout::redraw(c);
    }
}

void TaskCallout::moveOther(std::size_t side, int row)
{
    auto obj = object();
    if (!obj || side >= _sides.size() || row < 0 || row >= int(_sides[side].same.size())) {
        return;
    }
    const Other& same = _sides[side].same[std::size_t(row)];
    auto other = freecad_cast<PMI::Callout*>(same.obj.getObject());
    const auto& sides = obj->referenceSides();
    if (!other || side >= sides.size() || same.side >= other->referenceSides().size()) {
        return;
    }
    Base::StateLocker guard(_picking);
    std::string why;
    bool moved = false;
    if (_sides[side].others->item(row)->checkState() == Qt::Checked) {
        // Along with this one: on what it is on now
        if (sides[side]->active()) {
            moved = other->reattach(same.side, sides[side]->reference.part(),
                                    sides[side]->References.getSubValues(),
                                    {sides[side]->Kind.getValue()}, why);
        }
    }
    else {
        // As it was when the panel opened, missing if it was: all of it
        // but the text height, which "Apply to all" may have given since
        const double height = other->TextHeight.getValue();
        other->putBack(same.was);
        if (other->TextHeight.getValue() != height) {
            other->TextHeight.setValue(height);
        }
        moved = true;
        _pickNote->hide();
    }
    if (!moved && !why.empty()) {
        _pickNote->setText(tr("%1 stays where it is: %2")
                               .arg(QString::fromUtf8(other->Label.getValue()),
                                    QString::fromUtf8(why.c_str())));
        _pickNote->show();
    }
}

void TaskCallout::typeText()
{
    if (_text) {
        // Once the panel is shown
        QTimer::singleShot(0, _text, [text = _text]() {
            text->setFocus();
            text->selectAll();
        });
    }
}

double TaskCallout::givenTextHeight() const
{
    auto obj = object();
    return _heightGiven && obj ? obj->TextHeight.getValue() : 0.0;
}

void TaskCallout::applyToAll()
{
    auto obj = object();
    auto set = obj ? obj->getSet() : nullptr;
    if (!set) {
        return;
    }
    const double height = obj->TextHeight.getValue();
    std::vector<PMI::Callout*> changed;
    for (auto member : set->Group.getValues()) {
        auto other = freecad_cast<PMI::Callout*>(member);
        if (other && other != obj && other->TextHeight.getValue() != height) {
            other->TextHeight.setValue(height);
            changed.push_back(other);
        }
    }
    _heightGiven = true;
    // Each with what is stacked under it; one stacked itself is drawn again
    // with the one it is under, and once more here does no harm
    for (auto other : changed) {
        ViewProviderCallout::redraw(other);
    }
}

void TaskCallout::showPlanes()
{
    auto obj = object();
    auto form = qobject_cast<QFormLayout*>(layout());
    if (!obj || !form) {
        return;
    }
    // The plane of a stack is its top one's
    auto top = ViewProviderCallout::placedBy(obj);
    const auto choices = top->planeChoices();
    gp_Ax3 view;
    Base::Placement there;
    auto vp = freecad_cast<ViewProviderCallout*>(
        Gui::Application::Instance->getViewProvider(obj));
    const bool viewed = vp && vp->presentView(view);
    form->setRowVisible(_plane, !choices.empty() || (viewed && top->placeIn(view, there)));

    const QSignalBlocker quiet(_plane);
    _plane->clear();
    _plane->add(tr("Automatic"),
                tr("Automatic: the plane the program chooses for what it is on"),
                QStringLiteral("Auto"));
    int now = top->AutoPlace.getValue() ? 0 : -1;
    const Base::Rotation is = top->Plane.getValue().getRotation();
    auto offer = [&](const QString& name, const QString& text, const QString& full,
                     const Base::Rotation& plane) {
        _plane->add(text, full, name);
        if (now != 0 && is.isSame(plane, 1e-6) && (now < 0 || name == _planeName)) {
            now = _plane->count() - 1;
        }
    };
    for (auto& choice : choices) {
        const QString name = QString::fromLatin1(choice.name);
        const Base::Rotation plane = choice.plane.getRotation();
        if (name == QLatin1String("Face")) {
            offer(name, tr("Along face"), tr("Along the face it is on"), plane);
        }
        else if (name == QLatin1String("Top")) {
            offer(name, tr("Top"), tr("The part's plane seen from the top (XY)"), plane);
        }
        else if (name == QLatin1String("Front")) {
            offer(name, tr("Front"), tr("The part's plane seen from the front (XZ)"), plane);
        }
        else {
            offer(name, tr("Right"), tr("The part's plane seen from the right (YZ)"), plane);
        }
    }
    _plane->add(tr("Present view"),
                tr("Facing you as the 3D view is turned now"),
                QStringLiteral("View"));
    if (now != 0 && _planeName == QLatin1String("View") && is.isSame(_viewPlane, 1e-6)) {
        now = _plane->count() - 1;
    }
    _plane->setCurrentIndex(now);
    PanelWidth::say(_plane, tr("The plane it lies in"));
    PanelWidth::fitList(_plane);
}

void TaskCallout::putInPlane(const QString& name)
{
    auto obj = object();
    if (_filling || !obj) {
        return;
    }
    if (_pickNote) {
        _pickNote->hide();
    }
    auto top = ViewProviderCallout::placedBy(obj);
    Base::Placement plane;
    bool found = false;
    if (name == QLatin1String("Auto")) {
        readFromHere(top);
        top->AutoPlace.setValue(true);
    }
    else if (name == QLatin1String("View")) {
        auto vp = freecad_cast<ViewProviderCallout*>(
            Gui::Application::Instance->getViewProvider(obj));
        gp_Ax3 view;
        found = vp && vp->presentView(view) && top->placeIn(view, plane);
        if (!found && _pickNote) {
            // A width looked at along its line
            _pickNote->setText(tr("It cannot be read in the present view: turn the view to see "
                                  "what it measures from the side."));
            _pickNote->show();
        }
        _viewPlane = plane.getRotation();
    }
    else {
        for (auto& choice : top->planeChoices()) {
            if (name == QLatin1String(choice.name)) {
                plane = choice.plane;
                found = true;
            }
        }
    }
    if (found) {
        // By hand: its automatic position goes off, also where the plane is
        // the one it has -- the face's is the automatic one -- and setting it
        // is no change
        top->Plane.setValue(plane);
        top->AutoPlace.setValue(false);
    }
    if (found || name == QLatin1String("Auto")) {
        _planeName = name;
        ViewProviderCallout::redraw(top);
    }
    fill();
}

void TaskCallout::changed()
{
    // With what is stacked under it, which follows its size
    ViewProviderCallout::redraw(object());
}

// ---- the dialog ----

TaskDlgCallout::TaskDlgCallout(PMI::Callout* obj, bool made)
    : _host(obj)
{
    // Both boxes stay as long as the panel does; what is in them is the
    // annotation's
    _frameBox = new Gui::TaskView::TaskBox(Gui::BitmapFactory().pixmap("PMI_GeometricTolerance"),
                                           tr("Feature control frame"), true, nullptr);
    Content.push_back(_frameBox);
    _box =
        new Gui::TaskView::TaskBox(Gui::BitmapFactory().pixmap(ViewProviderCallout::iconName(obj)),
                                   tr("Annotation"), true, nullptr);
    Content.push_back(_box);
    show(obj);
    if (made) {
        // The step of the command that made it is still open: the panel
        // goes on in it
        App::GetApplication().getActiveTransaction(&_step, obj->getDocument());
        _widget->typeText();
    }
    else {
        openStep();
    }
    // An undo or a redo closes the open step: what is changed after it is
    // Cancel's too
    auto stepClosed = [this](const App::Document&) {
        goOnLater();
    };
    _undone = obj->getDocument()->signalUndo.connect(stepClosed);
    _redone = obj->getDocument()->signalRedo.connect(stepClosed);
    // The edited one deleted, the document ends its edit; another shown is
    // the panel's own to look after
    _deleted = obj->getDocument()->signalDeletedObject.connect(
        [this](const App::DocumentObject& gone) {
            if (_ended || &gone == host() || &gone != object()) {
                return;
            }
            QTimer::singleShot(0, this, [this]() {
                auto host = this->host();
                auto gdoc = host && !_ended
                    ? Gui::Application::Instance->getDocument(host->getDocument())
                    : nullptr;
                if (gdoc) {
                    gdoc->resetEditOf(Gui::Application::Instance->getViewProvider(host));
                }
            });
        });
}

TaskDlgCallout::~TaskDlgCallout() = default;

void TaskDlgCallout::show(PMI::Callout* obj)
{
    _obj = App::DocumentObjectT(obj);
    // The old fields go later: one of them may be what brought us here
    auto drop = [](QWidget* old) {
        if (old) {
            old->hide();
            old->setObjectName(QString());
            old->deleteLater();
        }
    };
    drop(_frame);
    _frame = nullptr;
    auto gt = freecad_cast<PMI::GeometricTolerance*>(obj);
    if (gt) {
        _frame = new TaskGeometricTolerance(gt);
        _frameBox->groupLayout()->addWidget(_frame);
    }
    // Shown before it is in the panel it would be a window of its own for a
    // moment, which takes the keyboard from the main window; the panel shows
    // what it takes in
    if (!gt || _frameBox->parentWidget()) {
        _frameBox->setVisible(gt != nullptr);
    }
    drop(_widget);
    _widget = new TaskCallout(obj);
    _box->groupLayout()->addWidget(_widget);
    _box->setHeaderIcon(Gui::BitmapFactory().pixmap(ViewProviderCallout::iconName(obj)));
}

void TaskDlgCallout::openStep()
{
    Gui::Command::openCommand(object() && object()->isDerivedFrom<PMI::GeometricTolerance>()
                                  ? QT_TRANSLATE_NOOP("Command", "Edit geometric tolerance")
                                  : QT_TRANSLATE_NOOP("Command", "Edit annotation"));
    _step = 0;
    if (auto host = this->host()) {
        App::GetApplication().getActiveTransaction(&_step, host->getDocument());
        // Undo is offered for it also where it changes another than the host
        if (auto gdoc = Gui::Application::Instance->getDocument(host->getDocument())) {
            gdoc->addEditSteps(Gui::Application::Instance->getViewProvider(host), {_step});
        }
    }
}

void TaskDlgCallout::addStep(int step)
{
    if (step && std::find(_steps.begin(), _steps.end(), step) == _steps.end()) {
        _steps.push_back(step);
    }
    // Undo in the view offers the edit's own steps alone, and knows only
    // those that change the annotation in edit for that
    auto host = this->host();
    auto gdoc = host && !_ended ? Gui::Application::Instance->getDocument(host->getDocument())
                                : nullptr;
    if (step && gdoc) {
        gdoc->addEditSteps(Gui::Application::Instance->getViewProvider(host), {step});
    }
}

void TaskDlgCallout::holdStep()
{
    auto host = this->host();
    if (_ended || !host) {
        return;
    }
    int now = 0;
    App::GetApplication().getActiveTransaction(&now, host->getDocument());
    if (now && now == _step && std::find(_steps.begin(), _steps.end(), now) == _steps.end()) {
        return;
    }
    addStep(_step);
    openStep();
}

void TaskDlgCallout::takeStep()
{
    auto host = this->host();
    if (_ended || !host) {
        return;
    }
    int now = 0;
    App::GetApplication().getActiveTransaction(&now, host->getDocument());
    addStep(_step);
    addStep(now);
    // A step of its own, also once the edit is over
    if (auto gdoc = Gui::Application::Instance->getDocument(host->getDocument())) {
        gdoc->keepEditStepsApart(Gui::Application::Instance->getViewProvider(host));
    }
    goOnLater();
}

void TaskDlgCallout::stepEnds(bool whole)
{
    auto host = this->host();
    if (_ended || !host) {
        return;
    }
    int now = 0;
    App::GetApplication().getActiveTransaction(&now, host->getDocument());
    // Once, however many are deleted
    if (whole && now && now == _step) {
        endStep();
    }
    goOnLater();
}

void TaskDlgCallout::goOnLater()
{
    if (_goingOn || _ended) {
        return;
    }
    _goingOn = true;
    QTimer::singleShot(0, this, [this]() {
        _goingOn = false;
        auto host = this->host();
        if (_ended || !host) {
            return;
        }
        if (App::TransactionLocker::isLocked()
            || host->getDocument()->testStatus(App::Document::Recomputing)) {
            // In the middle of it still: a question asked, a recompute
            QTimer::singleShot(20, this, [this]() { goOnLater(); });
            return;
        }
        holdStep();
    });
}

PMI::Callout* TaskDlgCallout::nextOf(PMI::Callout* from, const Gui::ViewerContext* viewer,
                                     const std::vector<App::DocumentObject*>& going)
{
    auto set = from->getSet();
    if (!set) {
        return nullptr;
    }
    const std::vector<App::DocumentObject*> group = set->Group.getValues();
    // In the group's order, which the tree has under a view too
    auto next = [&](const PMI::View* view) -> PMI::Callout* {
        auto takes = [&](App::DocumentObject* obj) -> PMI::Callout* {
            auto callout = freecad_cast<PMI::Callout*>(obj);
            return callout && callout != from && !callout->isFreezed()
                    && (!view || callout->inView(view))
                    && std::find(going.begin(), going.end(), obj) == going.end()
                ? callout
                : nullptr;
        };
        const auto at = std::find(group.begin(), group.end(), from);
        for (auto it = at; it != group.end(); ++it) {
            if (auto callout = takes(*it)) {
                return callout;
            }
        }
        for (auto it = std::make_reverse_iterator(at); it != group.rend(); ++it) {
            if (auto callout = takes(*it)) {
                return callout;
            }
        }
        return nullptr;
    };
    // The view the 3D view shows, else the first it is in
    const PMI::View* view = viewer ? ViewProviderView::activeIn(viewer) : nullptr;
    if (!view || !from->inView(view)) {
        view = nullptr;
        for (auto obj : group) {
            auto one = freecad_cast<PMI::View*>(obj);
            if (one && from->inView(one)) {
                view = one;
                break;
            }
        }
    }
    auto found = view ? next(view) : nullptr;
    return found ? found : next(nullptr);
}

void TaskDlgCallout::makeWay(const std::vector<App::DocumentObject*>& going)
{
    auto goes = [&](App::DocumentObject* obj) {
        return std::find(going.begin(), going.end(), obj) != going.end();
    };
    auto host = freecad_cast<PMI::Callout*>(this->host());
    auto now = freecad_cast<PMI::Callout*>(object());
    auto gdoc = host ? Gui::Application::Instance->getDocument(host->getDocument()) : nullptr;
    if (_ended || !gdoc || !now || (!goes(host) && !goes(now))) {
        return;
    }
    auto hostView = Gui::Application::Instance->getViewProvider(host);
    auto next = goes(now) ? nextOf(now, hostView->getEditViewer(), going) : now;
    if (next && !goes(host)) {
        setObject(next);
        ViewProviderCallout::select(next);
        return;
    }
    gdoc->keepEditStepsApart(hostView);
    if (!next) {
        gdoc->resetEditOf(hostView);
        return;
    }
    // The keyboard stays where it is, in the tree or the 3D view: Delete goes on
    QPointer<QWidget> keys = QApplication::focusWidget();
    if (keys && (_box->isAncestorOf(keys) || _frameBox->isAncestorOf(keys))) {
        keys = nullptr;
    }
    takeHeight();
    endStep();
    _ended = true;
    if (auto shown =
            freecad_cast<ViewProviderCallout*>(Gui::Application::Instance->getViewProvider(now))) {
        shown->letGo();
    }
    const std::vector<int> steps = _steps;
    const double height = _height;
    // This panel is gone before the next one opens, which would be refused
    // beside it; deleted it is later
    gdoc->resetEditOf(hostView);
    if (Gui::Control().activeDialog() == this) {
        Gui::Control().closeDialog();
    }
    ViewProviderCallout::select(next);
    gdoc->setEdit(Gui::Application::Instance->getViewProvider(next));
    auto dlg = qobject_cast<TaskDlgCallout*>(Gui::Control().activeDialog());
    if (dlg && dlg != this && dlg->host() == next) {
        dlg->_steps = steps;
        // Undo goes on past the edit's beginning, each step one of its own
        auto nextView = Gui::Application::Instance->getViewProvider(next);
        gdoc->addEditSteps(nextView, steps);
        gdoc->keepEditStepsApart(nextView);
        if (dlg->_height <= 0.0) {
            dlg->_height = height;
        }
    }
    else if (height > 0.0) {
        PMIGuiParams::setTextHeight(height);
    }
    if (keys && keys->isVisible()) {
        keys->setFocus();
    }
}

void TaskDlgCallout::endStep()
{
    // What is typed in a field and not confirmed yet is this one's
    auto typing = QApplication::focusWidget();
    if (typing && (_widget->isAncestorOf(typing) || (_frame && _frame->isAncestorOf(typing)))) {
        typing->clearFocus();
    }
    _widget->endPick();
    auto obj = object();
    if (!obj) {
        obj = host();
    }
    int step = 0;
    if (obj) {
        obj->getDocument()->recompute();
        App::GetApplication().getActiveTransaction(&step, obj->getDocument());
    }
    Gui::Command::commitCommand();
    addStep(_step);
    addStep(step);
}

void TaskDlgCallout::setObject(PMI::Callout* next)
{
    auto host = this->host();
    if (_ended || !next || next == object() || !host
        || next->getDocument() != host->getDocument()) {
        return;
    }
    takeHeight();
    endStep();
    if (auto old = freecad_cast<ViewProviderCallout*>(
            Gui::Application::Instance->getViewProvider(object()))) {
        old->letGo();
    }
    // Each annotation an undo of its own, also after OK
    if (auto gdoc = Gui::Application::Instance->getDocument(host->getDocument())) {
        gdoc->keepEditStepsApart(Gui::Application::Instance->getViewProvider(host));
    }
    show(next);
    openStep();
    // The edit stays the host's; the tree marks the one shown
    auto edit = freecad_cast<ViewProviderCallout*>(
        Gui::Application::Instance->getViewProvider(host));
    auto shown = freecad_cast<ViewProviderCallout*>(
        Gui::Application::Instance->getViewProvider(next));
    if (edit && shown) {
        Gui::TreeWidget::moveEditMark(*edit, *shown);
    }
}

TaskDlgCallout* TaskDlgCallout::takingNew(const App::Document* doc)
{
    auto mine = qobject_cast<TaskDlgCallout*>(Gui::Control().activeDialog());
    auto host = mine ? mine->host() : nullptr;
    return host && !mine->_ended && host->getDocument() == doc && !mine->isPicking() ? mine
                                                                                    : nullptr;
}

void TaskDlgCallout::aboutToMake()
{
    if (_ended) {
        return;
    }
    takeHeight();
    endStep();
}

void TaskDlgCallout::made(PMI::Callout* obj, int step)
{
    auto host = this->host();
    if (_ended || !host || !obj) {
        return;
    }
    addStep(step);
    if (auto gdoc = Gui::Application::Instance->getDocument(host->getDocument())) {
        gdoc->keepEditStepsApart(Gui::Application::Instance->getViewProvider(host));
    }
    if (obj != object()) {
        setObject(obj);
    }
    else {
        holdStep();
    }
    if (obj->isDerivedFrom<PMI::Note>()) {
        _widget->typeText();
    }
}

void TaskDlgCallout::madeNone()
{
    if (!_ended) {
        holdStep();
    }
}

void TaskDlgCallout::onSelectionChanged(const Gui::SelectionChanges& msg)
{
    if (_ended || _following || isPicking()
        || (msg.Type != Gui::SelectionChanges::AddSelection
            && msg.Type != Gui::SelectionChanges::RmvSelection
            && msg.Type != Gui::SelectionChanges::SetSelection)) {
        return;
    }
    // Once whoever selects is through with it, however many there are
    _following = true;
    QTimer::singleShot(0, this, [this]() {
        _following = false;
        follow();
    });
}

void TaskDlgCallout::follow()
{
    if (_ended || isPicking()) {
        return;
    }
    App::DocumentObject* one = nullptr;
    for (auto& sel : Gui::Selection().getSelectionEx("*")) {
        auto obj = sel.getObject();
        if (!obj || (one && one != obj)) {
            // Several: none of them is meant
            return;
        }
        one = obj;
    }
    if (auto callout = freecad_cast<PMI::Callout*>(one)) {
        setObject(callout);
    }
}

void TaskDlgCallout::refill()
{
    _widget->fill();
}

void TaskDlgCallout::eyesChanged(const App::Document* doc)
{
    auto mine = qobject_cast<TaskDlgCallout*>(Gui::Control().activeDialog());
    if (mine && !mine->_ended && mine->object() && mine->object()->getDocument() == doc) {
        mine->_widget->sayHidden();
    }
}

void TaskDlgCallout::nextTargetChanged(const App::Document* doc)
{
    auto mine = qobject_cast<TaskDlgCallout*>(Gui::Control().activeDialog());
    if (mine && !mine->_ended && mine->object() && mine->object()->getDocument() == doc) {
        mine->_widget->sayNextTarget();
    }
}

void TaskDlgCallout::startPick()
{
    _widget->startPick();
}

void TaskDlgCallout::keep()
{
    if (_ended) {
        return;
    }
    _ended = true;
    takeHeight();
    endStep();
    if (_height > 0.0) {
        PMIGuiParams::setTextHeight(_height);
    }
    if (auto host = this->host()) {
        ActiveDatum::letGo(host->getDocument());
    }
}

void TaskDlgCallout::takeHeight()
{
    const double height = _widget->givenTextHeight();
    if (height > 0.0) {
        _height = height;
    }
}

bool TaskDlgCallout::accept()
{
    keep();
    Gui::Command::doCommand(Gui::Command::Gui, "Gui.ActiveDocument.resetEdit()");
    return true;
}

bool TaskDlgCallout::reject()
{
    _ended = true;
    _widget->endPick();
    // Everything since the panel opened, the present one's too: by their
    // ids, so that a step of somebody else's in between stays, and as one
    // from then on, so that a redo brings back all or nothing. Undone and
    // not aborted: what was cancelled is offered for Redo (1190)
    auto host = this->host();
    auto gdoc = host ? Gui::Application::Instance->getDocument(host->getDocument()) : nullptr;
    if (host) {
        ActiveDatum::letGo(host->getDocument());
    }
    endStep();
    Gui::Command::doCommand(Gui::Command::Gui, "Gui.ActiveDocument.resetEdit()");
    if (gdoc && !_steps.empty()) {
        gdoc->undoOwnSteps(_steps);
        gdoc->getDocument()->groupSteps(_steps);
    }
    auto obj = _obj.getObject();
    if (!obj) {
        obj = _host.getObject();
    }
    if (obj) {
        obj->getDocument()->recompute();
    }
    return true;
}

#include "moc_TaskCallout.cpp"
