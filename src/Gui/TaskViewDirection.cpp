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

#ifndef _PreComp_
#include <algorithm>
#include <QFormLayout>
#include <QGridLayout>
#include <QHBoxLayout>
#include <QLabel>
#include <QMouseEvent>
#include <QPainter>
#include <QPushButton>
#include <QRadioButton>
#include <QSignalBlocker>
#include <QStyle>
#include <QVBoxLayout>
#include <Inventor/SbBox3f.h>
#include <Inventor/nodes/SoOrthographicCamera.h>
#endif

#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/DocumentObserver.h>
#include <Base/Unit.h>

#include "TaskViewDirection.h"
#include "BitmapFactory.h"
#include "Control.h"
#include "Document.h"
#include "QuantitySpinBox.h"
#include "TaskView/TaskView.h"
#include "View3DInventor.h"
#include "View3DInventorViewer.h"
#include "ViewParams.h"
#include "ViewProviderDocumentObject.h"
#include "ViewerContext.h"

using namespace Gui;

namespace
{

Base::Rotation rotationOf(const SbRotation& r)
{
    float q0, q1, q2, q3;
    r.getValue(q0, q1, q2, q3);
    return {q0, q1, q2, q3};
}

Base::Vector3d vec(const SbVec3f& v)
{
    return Base::Vector3d(v[0], v[1], v[2]);
}

SbVec3f sb(const Base::Vector3d& v)
{
    return {float(v.x), float(v.y), float(v.z)};
}

/// What is selected, by name, beside its choice: as much of it as the panel has
/// room for. A click on it is one on the choice
class NameLabel: public QWidget
{
public:
    NameLabel(QRadioButton* of, QWidget* parent)
        : QWidget(parent)
        , _of(of)
    {
        setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Preferred);
    }
    void say(const QString& text)
    {
        _text = text;
        setToolTip(text);
        setAccessibleName(text);
        update();
    }
    QSize sizeHint() const override
    {
        return {0, fontMetrics().height()};
    }
    QSize minimumSizeHint() const override
    {
        return sizeHint();
    }

protected:
    void paintEvent(QPaintEvent*) override
    {
        QPainter painter(this);
        style()->drawItemText(&painter,
                              rect(),
                              Qt::AlignLeft | Qt::AlignVCenter,
                              palette(),
                              isEnabled(),
                              fontMetrics().elidedText(_text, Qt::ElideMiddle, width()),
                              foregroundRole());
    }
    void mousePressEvent(QMouseEvent* ev) override
    {
        if (ev->button() == Qt::LeftButton) {
            _of->click();
        }
    }

private:
    QRadioButton* _of;
    QString _text;
};

}  // namespace

ViewDirection::ViewDirection(View3DInventor* mdi, QWidget* parent)
    : QWidget(parent)
    , SelectionObserver(false, ResolveMode::NoResolve)
    , _mdi(mdi)
    , _life(mdi->getViewer()->lifetime())
{
    setObjectName(QStringLiteral("ViewDirection"));
    auto all = new QVBoxLayout(this);

    auto form = new QFormLayout();
    auto field = [&](const char* name, const QString& label, const QString& tip) {
        auto box = new QuantitySpinBox(this);
        box->setObjectName(QLatin1String(name));
        box->setUnit(Base::Unit::Angle);
        // A value typed is one turn, not one a key
        box->setKeyboardTracking(false);
        box->setToolTip(tip);
        const QFontMetrics fm = box->fontMetrics();
        box->setMinimumWidth(fm.horizontalAdvance(QStringLiteral("-000.00 deg")) + 2 * fm.height());
        auto text = new QLabel(label, this);
        text->setToolTip(tip);
        text->setBuddy(box);
        form->addRow(text, box);
        return box;
    };
    _azimuth = field("ViewAzimuth",
                     tr("Azimuth"),
                     tr("Around the vertical axis: 0 is the front, 90 the right"));
    _elevation = field("ViewElevation",
                       tr("Elevation"),
                       tr("Above or below the level: 90 is straight from the top"));
    _roll = field("ViewRoll", tr("Roll"), tr("The picture turned on the screen"));
    _step = field("ViewStep", tr("Step"), tr("How far one press of an arrow turns the view"));
    // Past half a turn it goes on from the other side
    _azimuth->setRange(-1e6, 1e6);
    _elevation->setRange(-90.0, 90.0);
    _roll->setRange(-1e6, 1e6);
    _step->setRange(0.01, 180.0);
    _step->setSingleStep(0.5);
    _step->setValue(ViewParams::getViewDirectionStep());
    all->addLayout(form);

    auto heading = [&](const QString& text, const QString& tip) {
        auto label = new QLabel(text, this);
        QFont font = label->font();
        font.setBold(true);
        label->setFont(font);
        label->setToolTip(tip);
        all->addSpacing(label->fontMetrics().height() / 3);
        all->addWidget(label);
    };
    heading(tr("Center"), tr("The point that stays where it is on the screen while the fields turn "
                             "the view"));
    auto choice = [&](const char* name, const QString& text, const QString& tip) {
        auto one = new QRadioButton(text, this);
        one->setObjectName(QLatin1String(name));
        one->setToolTip(tip);
        return one;
    };
    _ofView = choice("ViewCenterOfView",
                     tr("Middle of the 3D view"),
                     tr("Turn about the middle of the picture, as deep as the part is"));
    all->addWidget(_ofView);
    _ofPart = choice("ViewCenterOfPart",
                     tr("Middle of the part"),
                     tr("Turn about the middle of all that is visible"));
    all->addWidget(_ofPart);
    auto row = new QHBoxLayout();
    _ofSelected = choice("ViewCenterOfSelected",
                         tr("The selected:"),
                         tr("Turn about what is selected: an arc's center, the axis of a round "
                            "face,\nthe middle of anything else. With nothing selected, about "
                            "the middle of the part"));
    row->addWidget(_ofSelected);
    auto name = new NameLabel(_ofSelected, this);
    name->setObjectName(QStringLiteral("ViewCenterName"));
    _name = name;
    row->addWidget(name, 1);
    all->addLayout(row);

    heading(tr("Start from"), QString());
    _starts = new QGridLayout();
    all->addLayout(_starts);
    auto start = [&](const char* name, const QString& text, const QString& tip, ViewAngles to) {
        auto one = new QPushButton(text, this);
        one->setObjectName(QLatin1String(name));
        one->setToolTip(tip);
        one->setAutoDefault(false);
        connect(one, &QPushButton::clicked, this, [this, to]() { turnTo(to); });
        return one;
    };
    _starts->addWidget(start("ViewStartFront", tr("Front"), tr("Look from the front"), {}), 0, 0);
    _starts->addWidget(
        start("ViewStartTop", tr("Top"), tr("Look from the top"), {0.0, 90.0, 0.0}), 0, 1);

    auto steps = [this](double step) {
        for (auto box : {_azimuth, _elevation, _roll}) {
            box->setSingleStep(step);
        }
    };
    steps(_step->rawValue());
    connect(_step, qOverload<double>(&QuantitySpinBox::valueChanged), this, [steps](double step) {
        steps(step);
        ViewParams::setViewDirectionStep(step);
    });
    auto turned = [this](QuantitySpinBox* box, double ViewAngles::* angle, int which) {
        connect(box,
                qOverload<double>(&QuantitySpinBox::valueChanged),
                this,
                [this, angle, which](double v) {
                    if (v == _said[which]) {
                        return;
                    }
                    // The others as they are, not as their fields round them
                    ViewAngles to = _angles;
                    to.*angle = v;
                    turnTo(to);
                });
    };
    turned(_azimuth, &ViewAngles::azimuth, 0);
    turned(_elevation, &ViewAngles::elevation, 1);
    turned(_roll, &ViewAngles::roll, 2);

    _which = Center(std::clamp<int>(int(ViewParams::getViewDirectionCenter()), OfView, OfSelected));
    (_which == OfView ? _ofView : _which == OfPart ? _ofPart : _ofSelected)->setChecked(true);
    for (auto [one, which] : {std::pair {_ofView, OfView}, {_ofPart, OfPart},
                              {_ofSelected, OfSelected}}) {
        connect(one, &QRadioButton::toggled, this, [this, which = which](bool on) {
            if (on) {
                setCenter(which);
            }
        });
    }

    // Many things selected one after the other are looked at once
    _selection.setSingleShot(true);
    _selection.setInterval(0);
    connect(&_selection, &QTimer::timeout, this, &ViewDirection::takeSelected);
    attachSelection();

    _sensor.setFunction(
        [](void* self, SoSensor*) { static_cast<ViewDirection*>(self)->cameraMoved(); });
    _sensor.setData(this);
    _camera = mdi->getViewer()->signalCameraReplaced.connect([this]() {
        watchCamera();
        cameraMoved();
    });
    if (auto gdoc = mdi->getGuiDocument()) {
        _changed = gdoc->getDocument()->signalChangedObject.connect(
            [this](const App::DocumentObject&, const App::Property&) { _stale = true; });
        _shown = gdoc->signalChangedObject.connect(
            [this](const ViewProviderDocumentObject&, const App::Property&) { _stale = true; });
    }
    watchCamera();
    takeSelected();
    refresh();
}

ViewDirection::~ViewDirection()
{
    end();
}

void ViewDirection::end()
{
    _sensor.detach();
    detachSelection();
    if (auto v = viewer()) {
        v->holdRotationCenter(nullptr);
    }
    _mdi.clear();
}

View3DInventorViewer* ViewDirection::viewer() const
{
    return _mdi && !_life.expired() ? _mdi->getViewer() : nullptr;
}

void ViewDirection::addStart(QPushButton* button)
{
    _starts->addWidget(button, _starts->rowCount(), 0, 1, 2);
}

void ViewDirection::watchCamera()
{
    _sensor.detach();
    if (auto v = viewer()) {
        if (auto cam = v->getSoRenderManager()->getCamera()) {
            _sensor.attach(cam);
        }
    }
}

void ViewDirection::cameraMoved()
{
    auto v = viewer();
    auto cam = v ? v->getSoRenderManager()->getCamera() : nullptr;
    if (!cam
        || (cam->position.getValue() == _position && cam->orientation.getValue() == _orientation)) {
        // As the fields left it; its planes or its zoom changed
        return;
    }
    refresh();
}

void ViewDirection::refresh()
{
    auto v = viewer();
    auto cam = v ? v->getSoRenderManager()->getCamera() : nullptr;
    if (!cam) {
        return;
    }
    const Base::Rotation now = rotationOf(cam->orientation.getValue());
    if (!_angles.describes(now)) {
        _angles = ViewAngles::of(now);
    }
    showFields();
    placeCenter();
}

void ViewDirection::showFields()
{
    int which = 0;
    for (auto [box, value] : {std::pair {_azimuth, _angles.azimuth},
                              {_elevation, _angles.elevation},
                              {_roll, _angles.roll}}) {
        if (box->rawValue() != value) {
            const QSignalBlocker quiet(box);
            box->setValue(value);
        }
        // To its decimals
        _said[which++] = box->rawValue();
    }
}

void ViewDirection::look()
{
    if (!_stale) {
        return;
    }
    _stale = false;
    _middle.reset();
    _selected.reset();
    SbBox3f box;
    if (viewer()->getSceneBoundBox(box) || !box.isEmpty()) {
        _middle = box.getCenter();
    }
    SbVec3f at;
    if (_which == OfSelected && viewer()->getSelectionCenter(at)) {
        _selected = at;
    }
}

void ViewDirection::placeCenter()
{
    auto v = viewer();
    auto cam = v ? v->getSoRenderManager()->getCamera() : nullptr;
    if (!cam) {
        return;
    }
    const SbRotation orientation = cam->orientation.getValue();
    const SbVec3f eye = cam->position.getValue();
    SbVec3f ahead;
    orientation.multVec(SbVec3f(0, 0, -1), ahead);
    const float focal = cam->focalDistance.getValue();
    const bool flat = cam->isOfType(SoOrthographicCamera::getClassTypeId());

    look();
    if (_which == OfSelected && _selected) {
        _center = *_selected;
    }
    else if (_which != OfView && _middle) {
        _center = *_middle;
    }
    else {
        // As deep as the part is, where that is in front of the eye
        float depth = _middle ? (*_middle - eye).dot(ahead) : focal;
        if (!flat && depth < 1e-3F * focal) {
            depth = focal;
        }
        _center = eye + ahead * depth;
    }
    _eye = rotationOf(orientation).inverse().multVec(vec(eye) - vec(_center));
    _position = eye;
    _orientation = orientation;
    v->holdRotationCenter(&_center);
}

void ViewDirection::setCenter(int which)
{
    _which = Center(which);
    ViewParams::setViewDirectionCenter(which);
    _stale = true;
    placeCenter();
}

void ViewDirection::turnTo(const ViewAngles& angles)
{
    auto v = viewer();
    auto cam = v ? v->getSoRenderManager()->getCamera() : nullptr;
    if (!cam) {
        return;
    }
    // A turn that goes on would go on from here
    v->stopAnimating();
    if (_stale || cam->position.getValue() != _position
        || cam->orientation.getValue() != _orientation) {
        // Something was moved, or the camera, that has not been heard of yet
        placeCenter();
    }
    _angles = {ViewAngles::wrapped(angles.azimuth),
               std::clamp(angles.elevation, -90.0, 90.0),
               ViewAngles::wrapped(angles.roll)};
    const Base::Rotation to = _angles.rotation();
    double q0, q1, q2, q3;
    to.getValue(q0, q1, q2, q3);
    _orientation.setValue(float(q0), float(q1), float(q2), float(q3));
    _position = sb(vec(_center) + to.multVec(_eye));
    cam->orientation.setValue(_orientation);
    cam->position.setValue(_position);
    // As the camera has them, which cameraMoved() compares
    _orientation = cam->orientation.getValue();
    _position = cam->position.getValue();
    showFields();
}

void ViewDirection::face(const Base::Vector3d& toward)
{
    turnTo(ViewAngles::facing(toward, _angles));
}

void ViewDirection::onSelectionChanged(const SelectionChanges& msg)
{
    switch (msg.Type) {
        case SelectionChanges::AddSelection:
        case SelectionChanges::RmvSelection:
        case SelectionChanges::SetSelection:
        case SelectionChanges::ClrSelection:
            _selection.start();
            break;
        default:
            break;
    }
}

void ViewDirection::takeSelected()
{
    auto v = viewer();
    auto gdoc = v ? _mdi->getGuiDocument() : nullptr;
    if (!gdoc) {
        return;
    }
    const auto sels =
        Selection().getSelectionT(gdoc->getDocument()->getName(), ResolveMode::NoResolve);
    QString text = tr("nothing yet");
    if (sels.size() > 1) {
        text = tr("%1 things").arg(sels.size());
    }
    else if (!sels.empty()) {
        auto obj = sels.front().getSubObject();
        if (!obj) {
            obj = sels.front().getObject();
        }
        // Not what has no place to turn about, as the PMI view whose menu
        // opened the panel
        SbVec3f at;
        if (obj && v->getSelectionCenter(at)) {
            text = QString::fromUtf8(obj->Label.getValue());
            const std::string element = sels.front().getOldElementName();
            if (!element.empty()) {
                text += QStringLiteral(", ") + QString::fromStdString(element);
            }
        }
    }
    static_cast<NameLabel*>(_name)->say(text);
    if (_which == OfSelected) {
        _stale = true;
        placeCenter();
    }
}

// ----------------------------------------------------------------------------

TaskDlgViewDirection::TaskDlgViewDirection(View3DInventor* mdi, const QString& title)
    : _mdi(mdi)
{
    if (auto cam = mdi->getViewer()->getSoRenderManager()->getCamera()) {
        _found = static_cast<SoCamera*>(cam->copy());
    }
    auto box = new TaskView::TaskBox(BitmapFactory().pixmap("Std_ViewDirection"),
                                     title.isEmpty() ? tr("View Direction") : title,
                                     true,
                                     nullptr);
    _widget = new ViewDirection(mdi);
    box->groupLayout()->addWidget(_widget);
    Content.push_back(box);
    // Its view closed, it goes with it and does nothing
    setAutoCloseOnClosedView(true);
}

TaskDlgViewDirection::~TaskDlgViewDirection() = default;

void TaskDlgViewDirection::closed()
{
    // The mark goes now: what is left of the panel is deleted later
    if (_widget) {
        _widget->end();
    }
}

void TaskDlgViewDirection::putBack()
{
    if (_widget) {
        // Nothing of the panel turns it again
        _widget->end();
    }
    if (!_mdi || !_found) {
        return;
    }
    auto viewer = _mdi->getViewer();
    viewer->stopAnimating();
    if (viewer->getSoRenderManager()->getCamera()->getTypeId() != _found->getTypeId()) {
        viewer->setCameraType(_found->getTypeId());
    }
    viewer->getSoRenderManager()->getCamera()->copyFieldValues(_found);
}

bool TaskDlgViewDirection::mayShow()
{
    return Control().mayShowDialog()
        || qobject_cast<TaskDlgViewDirection*>(Control().activeDialog());
}

QString TaskDlgViewDirection::whyNot()
{
    return tr("Close the open task panel first");
}

void TaskDlgViewDirection::show(View3DInventor* mdi)
{
    if (!mdi) {
        return;
    }
    if (auto up = qobject_cast<TaskDlgViewDirection*>(Control().activeDialog())) {
        if (up->mdi() == mdi) {
            Control().showTaskView();
            return;
        }
        Control().reject(up->owner());
    }
    if (Control().mayShowDialog(TaskOwner(mdi))) {
        Control().showDialog(new TaskDlgViewDirection(mdi), TaskOwner(mdi));
    }
}

#include "moc_TaskViewDirection.cpp"
