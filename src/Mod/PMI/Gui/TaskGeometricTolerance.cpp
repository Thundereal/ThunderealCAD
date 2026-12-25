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

#include <QCheckBox>
#include <QComboBox>
#include <QDoubleSpinBox>
#include <QFormLayout>
#include <QGridLayout>
#include <QHBoxLayout>
#include <QLabel>
#include <QVBoxLayout>

#include <Base/Tools.h>
#include <App/Document.h>
#include <Gui/BitmapFactory.h>
#include <Gui/Command.h>
#include <Gui/TaskView/TaskView.h>
#include <Mod/PMI/App/Advisor.h>
#include <Mod/PMI/App/AnnotationSet.h>
#include <Mod/PMI/App/Api.h>
#include <Mod/PMI/App/Check.h>
#include <Mod/PMI/App/Datum.h>
#include <Mod/PMI/App/GeometricTolerance.h>
#include <Mod/PMI/App/TolerancedFeature.h>

#include "PanelWidth.h"
#include "PropertyExactUnitItem.h"
#include "TaskGeometricTolerance.h"

using namespace PMIGui;
using GT = PMI::GeometricTolerance;

namespace
{
QString label(int characteristic)
{
    switch (characteristic) {
        case GT::ProfileOfLine:
            return QObject::tr("Profile of a line");
        case GT::ProfileOfSurface:
            return QObject::tr("Profile of a surface");
        case GT::CircularRunout:
            return QObject::tr("Circular runout");
        case GT::TotalRunout:
            return QObject::tr("Total runout");
        default:
            return QString::fromLatin1(GT::CharacteristicEnums[characteristic]);
    }
}

/// The zone's shape as the characteristic makes it: a line element's zone
/// is two lines, a circular element's two circles (ASME Y14.5 5.4.1, 5.4.3,
/// 11.4.1, 12.4.1). In a word or two, and the full words for the tooltip
std::pair<QString, QString> zoneLabel(int zone, int characteristic)
{
    switch (zone) {
        case GT::DiameterZone:
            return {QObject::tr("Cylinder"), QObject::tr("Diameter (cylinder)")};
        case GT::SphericalDiameterZone:
            return {QObject::tr("Sphere"), QObject::tr("Spherical diameter")};
        default:
            break;
    }
    switch (characteristic) {
        case GT::Straightness:
        case GT::ProfileOfLine:
            return {QObject::tr("Two lines"), QObject::tr("Between two lines")};
        case GT::Circularity:
        case GT::CircularRunout:
            return {QObject::tr("Two circles"), QObject::tr("Between two circles")};
        default:
            return {QObject::tr("Two surfaces"), QObject::tr("Between two surfaces")};
    }
}

/// "B(M)" into "B" and "M"
void splitCompartment(const std::string& text, std::string& datum, std::string& modifier)
{
    auto open = text.find('(');
    datum = text.substr(0, open);
    modifier.clear();
    if (open != std::string::npos && text.back() == ')') {
        modifier = text.substr(open + 1, text.size() - open - 2);
    }
}
}  // namespace

TaskGeometricTolerance::TaskGeometricTolerance(GT* gt, QWidget* parent)
    : QWidget(parent)
    , _obj(gt)
{
    setObjectName(QStringLiteral("PMITaskGeometricTolerance"));
    auto layout = new QVBoxLayout(this);
    auto form = new QFormLayout;
    layout->addLayout(form);

    _characteristic = new PanelWidth::ElideComboBox(this);
    _characteristic->setObjectName(QStringLiteral("characteristic"));
    form->addRow(tr("Characteristic"), _characteristic);
    // The panel is narrow (PanelWidth.h): a box asks for the room of a few
    // letters and says what is chosen whole in its tooltip
    PanelWidth::giveWay(_characteristic, tr("Characteristic"));

    _zone = new PanelWidth::ElideComboBox(this);
    _zone->setObjectName(QStringLiteral("zone"));
    form->addRow(tr("Zone"), _zone);
    PanelWidth::giveWay(_zone, tr("Tolerance zone"));

    // A file's value whole (0.0002 in is 0.00508), read as the drawing gives
    // it: "0.254 mm", not "0.254000 mm" (register 724)
    _value = new ExactSpinBox(this);
    _value->setObjectName(QStringLiteral("value"));
    _value->setRange(0.0, 1.0e6);
    _value->setSingleStep(0.01);
    _value->setSuffix(QStringLiteral(" mm"));
    PanelWidth::giveWay(_value);
    form->addRow(tr("Tolerance"), _value);

    // Short texts, the full words in the tooltips: of an entry, of the box
    // and of the row's label
    _material = new PanelWidth::ElideComboBox(this);
    _material->setObjectName(QStringLiteral("material"));
    _material->add(tr("None"), tr("None"));
    _material->add(tr("Maximum (M)"), tr("Maximum material (M)"));
    _material->add(tr("Least (L)"), tr("Least material (L)"));
    form->addRow(tr("Material"), _material);
    PanelWidth::giveWay(_material, tr("Material condition"));
    form->labelForField(_material)->setToolTip(tr("Material condition"));
    PanelWidth::fitList(_material);

    auto mods = new QGridLayout;
    _free = new QCheckBox(tr("Free"), this);
    _free->setObjectName(QStringLiteral("free"));
    _free->setToolTip(tr("Free state (F)"));
    _tangent = new QCheckBox(tr("Tangent"), this);
    _tangent->setObjectName(QStringLiteral("tangent"));
    _tangent->setToolTip(tr("Tangent plane (T)"));
    _common = new QCheckBox(tr("Common"), this);
    _common->setObjectName(QStringLiteral("common"));
    _common->setToolTip(tr("Common zone (CZ)"));
    _statistical = new QCheckBox(tr("Statistical"), this);
    _statistical->setObjectName(QStringLiteral("statistical"));
    _statistical->setToolTip(tr("Statistical tolerance (ST)"));
    _projected = new QCheckBox(tr("Projected"), this);
    _projected->setObjectName(QStringLiteral("projected"));
    _projected->setToolTip(tr("Projected tolerance zone (P), of the length beside it"));
    // The same: at the spin box's own 2 decimals a file's 0.254 was set back
    // as 0.25 when the panel was accepted (register 724)
    _projectedLength = new ExactSpinBox(this);
    _projectedLength->setObjectName(QStringLiteral("projectedLength"));
    _projectedLength->setRange(0.0, 10000.0);
    _projectedLength->setSuffix(QStringLiteral(" mm"));
    _projectedLength->setToolTip(tr("The length of the projected tolerance zone"));
    PanelWidth::giveWay(_projectedLength);
    mods->addWidget(_free, 0, 0);
    mods->addWidget(_tangent, 0, 1);
    mods->addWidget(_common, 1, 0);
    mods->addWidget(_statistical, 1, 1);
    mods->addWidget(_projected, 2, 0);
    mods->addWidget(_projectedLength, 2, 1);
    // Under their name, over the whole width: two columns of them beside
    // the labels' column were the widest row of the panel
    form->addRow(new QLabel(tr("Modifiers"), this));
    form->addRow(mods);

    // A row for each, its letter and its modifier side by side over the
    // whole width: three of them abreast beside the labels' column left a
    // box no room for its letter in a narrow panel
    auto datums = new QGridLayout;
    datums->setColumnStretch(1, 1);
    datums->setColumnStretch(2, 1);
    const char* names[] = {"primary", "secondary", "tertiary"};
    for (int i = 0; i < 3; ++i) {
        _datum[i] = new QComboBox(this);
        _datum[i]->setObjectName(QString::fromLatin1(names[i]));
        _datum[i]->setEditable(true);
        _datumMaterial[i] = new QComboBox(this);
        _datumMaterial[i]->setObjectName(QStringLiteral("%1Material").arg(QLatin1String(names[i])));
        _datumMaterial[i]->addItems({QString(), QStringLiteral("M"), QStringLiteral("L")});
        // Any a frame may have ("M,BSC", "F", "P"): shown and kept, not only
        // the two offered
        _datumMaterial[i]->setEditable(true);
        const QString which = i == 0 ? tr("Primary datum")
            : i == 1 ? tr("Secondary datum")
                     : tr("Tertiary datum");
        PanelWidth::giveWay(_datum[i], which, 1);
        PanelWidth::giveWay(_datumMaterial[i],
                            tr("%1, its material condition or modifier").arg(which),
                            2);
        auto order = new QLabel(QString::number(i + 1), this);
        order->setToolTip(which);
        datums->addWidget(order, i, 0);
        datums->addWidget(_datum[i], i, 1);
        datums->addWidget(_datumMaterial[i], i, 2);
    }
    form->addRow(new QLabel(tr("Datums"), this));
    form->addRow(datums);

    _issues = new QLabel(this);
    _issues->setObjectName(QStringLiteral("issues"));
    _issues->setWordWrap(true);
    layout->addWidget(_issues);

    fill();

    auto changed = [this]() {
        if (!_filling) {
            apply();
        }
    };
    connect(_characteristic, qOverload<int>(&QComboBox::currentIndexChanged), this, [this]() {
        if (!_filling) {
            apply();
            offer();
            // The zone the new characteristic is offered, shown, is the one set
            apply();
        }
    });
    connect(_zone, qOverload<int>(&QComboBox::currentIndexChanged), this, changed);
    connect(_value, qOverload<double>(&QDoubleSpinBox::valueChanged), this, changed);
    connect(_material, qOverload<int>(&QComboBox::currentIndexChanged), this, changed);
    for (auto box : {_free, _tangent, _common, _statistical, _projected}) {
        connect(box, &QCheckBox::toggled, this, changed);
    }
    connect(_projectedLength, qOverload<double>(&QDoubleSpinBox::valueChanged), this, changed);
    for (int i = 0; i < 3; ++i) {
        connect(_datum[i], &QComboBox::currentTextChanged, this, changed);
        connect(_datumMaterial[i], &QComboBox::currentTextChanged, this, changed);
    }
}

GT* TaskGeometricTolerance::object() const
{
    return freecad_cast<GT*>(_obj.getObject());
}

void TaskGeometricTolerance::fill()
{
    auto gt = object();
    if (!gt) {
        return;
    }
    Base::StateLocker guard(_filling);
    auto feat = gt->getReference();
    _chars = PMI::Advisor::characteristics(feat);
    if (std::find(_chars.begin(), _chars.end(), gt->Characteristic.getValue()) == _chars.end()) {
        // What it is stays offered, even if the advisor would not
        _chars.push_back(gt->Characteristic.getValue());
    }
    _characteristic->clear();
    for (int c : _chars) {
        _characteristic->addItem(label(c));
    }
    _characteristic->setCurrentIndex(int(std::find(_chars.begin(), _chars.end(),
                                                   gt->Characteristic.getValue())
                                         - _chars.begin()));
    _value->setValue(gt->Value.getValue());
    _material->setCurrentIndex(gt->MaterialCondition.getValue());
    const auto& mods = gt->Modifiers.getValues();
    auto has = [&](const char* m) {
        return std::find(mods.begin(), mods.end(), m) != mods.end();
    };
    _free->setChecked(has("F"));
    _tangent->setChecked(has("T"));
    _common->setChecked(has("CZ"));
    _statistical->setChecked(has("ST"));
    _projected->setChecked(has("P"));
    _projectedLength->setValue(gt->ProjectedLength.getValue());

    // The letters of the feature's solid
    QStringList letters {QString()};
    if (auto set = gt->getSet()) {
        auto solid = PMI::AnnotationSet::solidOf(feat);
        for (auto obj : set->Group.getValues()) {
            if (auto d = freecad_cast<PMI::Datum*>(obj)) {
                if (!solid || PMI::AnnotationSet::solidOf(d->getReference()) == solid) {
                    letters << QString::fromUtf8(d->Letter.getValue());
                }
            }
        }
    }
    std::vector<std::string> comps;
    if (auto drf = gt->getDatumSystem()) {
        comps = drf->Compartments.getValues();
    }
    for (int i = 0; i < 3; ++i) {
        _datum[i]->clear();
        _datum[i]->addItems(letters);
        std::string datum, modifier;
        if (i < int(comps.size())) {
            splitCompartment(comps[i], datum, modifier);
        }
        _datum[i]->setCurrentText(QString::fromUtf8(datum.c_str()));
        _datumMaterial[i]->setCurrentText(QString::fromUtf8(modifier.c_str()));
    }
    PanelWidth::fitList(_characteristic);
    offer();
}

void TaskGeometricTolerance::offer()
{
    auto gt = object();
    if (!gt) {
        return;
    }
    Base::StateLocker guard(_filling);
    auto feat = gt->getReference();
    int c = gt->Characteristic.getValue();
    _zones = PMI::Advisor::zoneShapes(feat, c);
    _zone->clear();
    for (int z : _zones) {
        const auto [text, full] = zoneLabel(z, c);
        _zone->add(text, full);
    }
    auto it = std::find(_zones.begin(), _zones.end(), gt->ZoneShape.getValue());
    _zone->setCurrentIndex(it == _zones.end() ? 0 : int(it - _zones.begin()));
    PanelWidth::say(_zone, tr("Tolerance zone"));
    PanelWidth::fitList(_zone);
    _material->setEnabled(PMI::Advisor::materialCondition(feat, c));
    int datums = PMI::Advisor::datums(c);
    for (int i = 0; i < 3; ++i) {
        _datum[i]->setEnabled(datums >= 0);
        _datumMaterial[i]->setEnabled(datums >= 0);
    }
    report();
}

void TaskGeometricTolerance::apply()
{
    auto gt = object();
    if (!gt) {
        return;
    }
    int ci = _characteristic->currentIndex();
    if (ci >= 0 && ci < int(_chars.size())) {
        gt->Characteristic.setValue(long(_chars[ci]));
    }
    int zi = _zone->currentIndex();
    if (zi >= 0 && zi < int(_zones.size())) {
        gt->ZoneShape.setValue(long(_zones[zi]));
    }
    gt->Value.setValue(_value->value());
    gt->MaterialCondition.setValue(_material->isEnabled() ? long(_material->currentIndex()) : 0L);
    std::vector<std::string> mods;
    if (_free->isChecked()) {
        mods.emplace_back("F");
    }
    if (_tangent->isChecked()) {
        mods.emplace_back("T");
    }
    if (_common->isChecked()) {
        mods.emplace_back("CZ");
    }
    if (_statistical->isChecked()) {
        mods.emplace_back("ST");
    }
    if (_projected->isChecked()) {
        mods.emplace_back("P");
    }
    // Those the panel does not show (U, CZ's kin, a file's) stay as they are
    for (auto& m : gt->Modifiers.getValues()) {
        if (m != "F" && m != "T" && m != "CZ" && m != "ST" && m != "P") {
            mods.push_back(m);
        }
    }
    if (mods != gt->Modifiers.getValues()) {
        gt->Modifiers.setValues(mods);
    }
    gt->ProjectedLength.setValue(_projected->isChecked() ? _projectedLength->value() : 0.0);

    // The frame: one per distinct set of compartments, shared
    std::vector<std::string> comps;
    if (PMI::Advisor::datums(gt->Characteristic.getValue()) >= 0) {
        for (int i = 0; i < 3; ++i) {
            std::string d = _datum[i]->currentText().trimmed().toUtf8().constData();
            if (d.empty()) {
                break;
            }
            std::string m = _datumMaterial[i]->currentText().toUtf8().constData();
            comps.push_back(m.empty() ? d : d + "(" + m + ")");
        }
    }
    App::DocumentObject* drf = nullptr;
    if (!comps.empty()) {
        drf = PMI::Api::frame(gt->getSet(), comps);
        if (drf) {
            drf->recomputeFeature();
        }
    }
    App::DocumentObject* before = gt->DatumSystem.getValue();
    if (before != drf) {
        gt->DatumSystem.setValue(drf);
        // The frame left behind, of no tolerance now (one made for each
        // letter typed on the way to this one): gone, a cancel brings it back
        if (before && before->getDocument()) {
            bool used = false;
            for (auto in : before->getInList()) {
                used = used || in->isDerivedFrom<PMI::GeometricTolerance>();
            }
            if (!used) {
                before->getDocument()->removeObject(before->getNameInDocument());
            }
        }
    }
    gt->recomputeFeature();
    report();
}

void TaskGeometricTolerance::report()
{
    auto gt = object();
    if (!gt) {
        return;
    }
    QStringList lines;
    std::vector<PMI::Check::Issue> issues;
    if (auto set = gt->getSet()) {
        for (auto& issue : PMI::Check::set(set)) {
            if (issue.object == gt
                || (gt->getDatumSystem() && issue.object == gt->getDatumSystem())) {
                issues.push_back(issue);
            }
        }
    }
    for (auto& issue : issues) {
        lines << QStringLiteral("<span style='color:%1'>%2</span>")
                     .arg(issue.severity == PMI::Check::Error ? QStringLiteral("#c00000")
                                                              : QStringLiteral("#a06000"),
                          QString::fromUtf8(issue.message.c_str()).toHtmlEscaped());
    }
    QString frame = QString::fromUtf8(gt->EquivalentText.getValue()).toHtmlEscaped();
    _issues->setText(QStringLiteral("<b>%1</b><br/>%2")
                         .arg(frame, lines.isEmpty() ? tr("No problems.") : lines.join(QStringLiteral("<br/>"))));
}

#include "moc_TaskGeometricTolerance.cpp"
