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

#include <QCheckBox>
#include <QCoreApplication>
#include <QFormLayout>
#include <QGridLayout>
#include <QHBoxLayout>
#include <QLabel>
#include <QPushButton>
#include <QResizeEvent>
#include <QSignalBlocker>
#include <QTimer>
#include <QVBoxLayout>

#include <Bnd_Box.hxx>
#include <BRepAdaptor_Curve.hxx>
#include <BRepAdaptor_Surface.hxx>
#include <BRepBndLib.hxx>
#include <BRepGProp.hxx>
#include <GProp_GProps.hxx>
#include <Standard_Failure.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Edge.hxx>
#include <TopoDS_Face.hxx>
#include <gp_Circ.hxx>
#include <gp_Cone.hxx>
#include <gp_Cylinder.hxx>
#include <gp_Pln.hxx>

#include <Inventor/draggers/SoDragger.h>
#include <Inventor/nodes/SoClipPlane.h>
#include <Inventor/nodes/SoGroup.h>

#include <App/Application.h>
#include <App/Document.h>
#include <App/GeoFeature.h>
#include <Base/Quantity.h>
#include <Base/Tools.h>
#include <Base/Unit.h>
#include <Gui/ActiveObjectList.h>
#include <Gui/Application.h>
#include <Gui/BitmapFactory.h>
#include <Gui/ClipDragger.h>
#include <Gui/Command.h>
#include <Gui/Document.h>
#include <Gui/QuantitySpinBox.h>
#include <Gui/Selection/Selection.h>
#include <Gui/Selection/SelectionObject.h>
#include <Gui/TaskView/TaskView.h>
#include <Gui/View3DInventorViewer.h>
#include <Mod/PMI/App/AnnotationSet.h>
#include <Mod/PMI/App/View.h>
#include <Mod/Part/App/PartFeature.h>

#include "PanelWidth.h"
#include "PMIGuiParams.h"
#include "TaskClip.h"
#include "ViewProviderView.h"

using namespace PMIGui;

namespace
{
const Base::Vector3d X(1, 0, 0);
const Base::Vector3d Y(0, 1, 0);
const Base::Vector3d Z(0, 0, 1);

/// The panels that are up: one a 3D view at the most
std::vector<TaskDlgClip*>& panels()
{
    static std::vector<TaskDlgClip*> up;
    return up;
}

Base::Vector3d vec(const gp_XYZ& p)
{
    return Base::Vector3d(p.X(), p.Y(), p.Z());
}

SbVec3f sb(const Base::Vector3d& v)
{
    return {float(v.x), float(v.y), float(v.z)};
}

/// How square to the reader a cut must be for a section: 1 deg, as
/// TechDrawPMI.PARALLEL
const double SquareTo = std::cos(Base::toRadians(1.0));

/// The side that is cut away
Base::Vector3d sideOf(const Base::Placement& plane)
{
    return plane.getRotation().multVec(Z);
}

/// \a from turned by as little as brings its z to \a z. Within what the
/// handle's single precision can say it is \a from
Base::Rotation turned(const Base::Rotation& from, const Base::Vector3d& z)
{
    const Base::Vector3d was = from.multVec(Z);
    if (was.Cross(z).Length() < 1e-5) {
        // Right about: by its own up, which stays
        return was * z > 0 ? from : from * Base::Rotation(Y, M_PI);
    }
    return Base::Rotation(was, z) * from;
}

/// The same plane, whatever its place on it
bool samePlane(const Base::Placement& one, const Base::Placement& other)
{
    const Base::Vector3d z = sideOf(one);
    return z.IsEqual(sideOf(other), 1e-7)
        && std::fabs(z * (one.getPosition() - other.getPosition())) < 1e-6;
}

Base::Rotation readerOf(const PMI::View* view)
{
    return view->Camera.getValue().getRotation();
}
}  // namespace

TaskClip::TaskClip(PMI::View* view, Gui::View3DInventor* mdi, QWidget* parent)
    : QWidget(parent)
    , _view(view)
    , _mdi(mdi)
    , _life(mdi->getViewer()->lifetime())
{
    setObjectName(QStringLiteral("PMITaskClip"));
    auto all = new QVBoxLayout(this);
    _on = new QCheckBox(tr("Cut the part open"), this);
    _on->setObjectName(QStringLiteral("PMIClipOn"));
    _on->setToolTip(tr("Cut away what is in front of the plane while this PMI view is active"));
    all->addWidget(_on);
    _show = new QCheckBox(tr("Show handle"), this);
    _show->setObjectName(QStringLiteral("PMIClipShowHandle"));
    _show->setToolTip(tr("The handle in the 3D view that moves and tilts the cut.\n"
                         "While it shows, nothing else is picked there"));
    _show->setChecked(PMIGuiParams::getShowClipHandle());
    all->addWidget(_show);

    auto form = new QFormLayout();
    auto field = [this](const char* name, const Base::Unit& unit, const QString& tip) {
        auto box = new Gui::QuantitySpinBox(this);
        box->setObjectName(QLatin1String(name));
        box->setUnit(unit);
        // A value typed is one change, not one a key
        box->setKeyboardTracking(false);
        box->setToolTip(tip);
        PanelWidth::giveWay(box);
        return box;
    };
    _position = field("PMIClipPosition",
                      Base::Unit::Length,
                      tr("Where the cut is along its own direction, from the document's origin"));
    _position->setRange(-1e9, 1e9);
    auto where = new QLabel(tr("Position"), this);
    where->setToolTip(_position->toolTip());
    form->addRow(where, _position);
    _tiltUp = field("PMIClipTiltUp",
                    Base::Unit::Angle,
                    tr("How far the cut leans up or down from facing the reader"));
    _tiltSide = field("PMIClipTiltSide",
                      Base::Unit::Angle,
                      tr("How far the cut turns left or right from facing the reader"));
    for (auto box : {_tiltUp, _tiltSide}) {
        box->setRange(-90.0, 90.0);
        box->setMinimumWidth(box->fontMetrics().horizontalAdvance(QStringLiteral("-00.00 deg"))
                             + box->fontMetrics().height());
    }
    auto both = new QHBoxLayout();
    both->addWidget(_tiltUp);
    both->addWidget(_tiltSide);
    auto tilt = new QLabel(tr("Tilt"), this);
    tilt->setToolTip(tr("How far the cut is from facing the reader: up or down, left or right"));
    form->addRow(tilt, both);
    all->addLayout(form);

    auto grid = new QGridLayout();
    auto button = [&](const char* name, const QString& text, const QString& tip, int row, int col) {
        auto one = new QPushButton(text, this);
        one->setObjectName(QLatin1String(name));
        one->setToolTip(tip);
        one->setAutoDefault(false);
        grid->addWidget(one, row, col);
        return one;
    };
    _flip = button("PMIClipFlip", tr("Flip Side"), tr("Cut away the other half"), 0, 0);
    _face = button("PMIClipFace",
                   tr("Face the Reader"),
                   tr("Turn the cut square to where this PMI view looks from.\nIts place stays"),
                   0,
                   1);
    // The two long names in one column, which keeps the panel narrow
    _through = button("PMIClipThrough",
                      tr("Through Selected"),
                      tr("Cut along the axis of the selected hole or pin, facing the reader as\n"
                         "far as it can, or in the plane of the selected flat face"),
                      1,
                      1);
    _over = button("PMIClipOver",
                   tr("Start Over"),
                   tr("Back to the plane this panel was opened with"),
                   1,
                   0);
    all->addLayout(grid);
    _hint = new QLabel(this);
    _hint->setObjectName(QStringLiteral("PMIClipHint"));
    _hint->setWordWrap(true);
    all->addWidget(_hint);
    say(QString());

    connect(_on, &QCheckBox::toggled, this, [this](bool on) {
        if (auto view = this->view(); view && !_busy) {
            change(on ? QT_TRANSLATE_NOOP("Command", "Cut the part open")
                      : QT_TRANSLATE_NOOP("Command", "Leave the part whole"),
                   view->ClipPlane.getValue(),
                   on);
        }
    });
    _selected.setSingleShot(true);
    _selected.setInterval(0);
    connect(&_selected, &QTimer::timeout, this, &TaskClip::showThrough);
    connect(_show, &QCheckBox::toggled, this, [this](bool on) {
        PMIGuiParams::setShowClipHandle(on);
        say(QString());
        refresh();
    });
    connect(_position, qOverload<double>(&Gui::QuantitySpinBox::valueChanged), this,
            &TaskClip::setPosition);
    connect(_tiltUp, qOverload<double>(&Gui::QuantitySpinBox::valueChanged), this,
            &TaskClip::setTilt);
    connect(_tiltSide, qOverload<double>(&Gui::QuantitySpinBox::valueChanged), this,
            &TaskClip::setTilt);
    connect(_flip, &QPushButton::clicked, this, &TaskClip::flip);
    connect(_face, &QPushButton::clicked, this, &TaskClip::faceReader);
    connect(_through, &QPushButton::clicked, this, &TaskClip::takeSelected);
    connect(_over, &QPushButton::clicked, this, [this]() {
        place(QT_TRANSLATE_NOOP("Command", "Start the clipping over"), _first);
    });
}

TaskClip::~TaskClip()
{
    end();
}

PMI::View* TaskClip::view() const
{
    return freecad_cast<PMI::View*>(_view.getObject());
}

void TaskClip::say(const QString& what)
{
    _saying = what;
    showHint();
}

namespace
{
QString dragHint()
{
    return QCoreApplication::translate("PMIGui::TaskClip",
                                       "Drag the blue arrow to move the cut, a ring to tilt it.");
}

QString tiltedHint()
{
    return QCoreApplication::translate("PMIGui::TaskClip",
                                       "Tilted: a drawing page shows this view whole. \"Face the "
                                       "Reader\" makes it a section.");
}
}  // namespace

void TaskClip::showHint()
{
    _hint->setText(!_saying.isEmpty()     ? _saying
                   : isTilted()           ? tiltedHint()
                   : _show->isChecked()   ? dragHint()
                                          : QString());
}

bool TaskClip::isTilted() const
{
    auto view = this->view();
    return view && view->Clip.getValue()
        && std::fabs(sideOf(view->ClipPlane.getValue()) * readerOf(view).multVec(Z)) < SquareTo;
}

/// The hint's place is as high as the longer of the two: the panel stands
/// still as one comes for the other in a drag
void TaskClip::resizeEvent(QResizeEvent* event)
{
    QWidget::resizeEvent(event);
    const QMargins m = _hint->contentsMargins();
    const int width = std::max(1, _hint->width() - m.left() - m.right() - 2 * _hint->margin());
    int high = 0;
    for (const auto& text : {dragHint(), tiltedHint()}) {
        high = std::max(high, _hint->fontMetrics()
                                  .boundingRect(0, 0, width, 1000, Qt::TextWordWrap, text)
                                  .height());
    }
    _hint->setMinimumHeight(high + m.top() + m.bottom() + 2 * _hint->margin());
}

Base::Vector3d TaskClip::middle(double& size) const
{
    auto view = this->view();
    auto set = view->getSet();
    auto part = set ? set->getPart() : nullptr;
    size = 0.0;
    if (part) {
        try {
            auto shape = Part::Feature::getTopoShape(part, nullptr, false, nullptr, nullptr, true,
                                                     false);
            if (!shape.isNull()) {
                // Where it is seen, which may be through a link
                shape.setPlacement(view->toOwnPlace().inverse()
                                   * App::GeoFeature::getGlobalPlacement(part));
                Bnd_Box box;
                BRepBndLib::Add(shape.getShape(), box);
                if (!box.IsVoid()) {
                    size = std::sqrt(box.SquareExtent());
                    return vec((box.CornerMin().XYZ() + box.CornerMax().XYZ()) / 2);
                }
            }
        }
        catch (const Standard_Failure&) {
            // No box of it: as for a view of nothing
        }
    }
    return view->Camera.getValue().getPosition();
}

std::optional<Base::Placement> TaskClip::throughSelected(const PMI::View* view)
{
    const Base::Rotation reader = readerOf(view);
    const Base::Vector3d toward = reader.multVec(Z);
    auto along = [&](const gp_Ax1& axis, const Base::Vector3d& at) {
        const Base::Vector3d d = vec(axis.Direction().XYZ());
        const Base::Vector3d o = vec(axis.Location().XYZ());
        Base::Vector3d z = toward - d * (d * toward);
        if (z.Length() < 1e-6) {
            // Looked at along its axis: the upper half goes
            z = reader.multVec(Y);
            z = z - d * (d * z);
        }
        z.Normalize();
        return Base::Placement(o + d * (d * (at - o)), turned(reader, z));
    };
    for (auto& sel : Gui::Selection().getSelectionEx(nullptr,
                                                     App::DocumentObject::getClassTypeId(),
                                                     Gui::ResolveMode::NoResolve)) {
        for (auto& sub : sel.getSubNames()) {
            try {
                const TopoDS_Shape shape =
                    Part::Feature::getShape(sel.getObject(), sub.c_str(), true);
                if (shape.IsNull()) {
                    continue;
                }
                GProp_GProps props;
                if (shape.ShapeType() == TopAbs_FACE) {
                    BRepGProp::SurfaceProperties(shape, props);
                    const Base::Vector3d at = vec(props.CentreOfMass().XYZ());
                    BRepAdaptor_Surface surface(TopoDS::Face(shape));
                    if (surface.GetType() == GeomAbs_Plane) {
                        Base::Vector3d z = vec(surface.Plane().Axis().Direction().XYZ());
                        if (shape.Orientation() == TopAbs_REVERSED) {
                            z = -z;
                        }
                        if (z * toward < -1e-6) {
                            z = -z;
                        }
                        return Base::Placement(at, turned(reader, z));
                    }
                    if (surface.GetType() == GeomAbs_Cylinder) {
                        return along(surface.Cylinder().Axis(), at);
                    }
                    if (surface.GetType() == GeomAbs_Cone) {
                        return along(surface.Cone().Axis(), at);
                    }
                }
                else if (shape.ShapeType() == TopAbs_EDGE) {
                    BRepAdaptor_Curve curve(TopoDS::Edge(shape));
                    if (curve.GetType() == GeomAbs_Circle) {
                        return along(curve.Circle().Axis(),
                                     vec(curve.Circle().Location().XYZ()));
                    }
                }
            }
            catch (const Base::Exception&) {
                // Of no shape, as an annotation
            }
            catch (const Standard_Failure&) {
                // Nothing to cut by
            }
        }
    }
    return {};
}

void TaskClip::begin(const std::optional<Base::Placement>& selected)
{
    auto view = this->view();
    if (!view) {
        return;
    }
    const Base::Vector3d mid = middle(_size);
    _first = view->ClipPlane.getValue();
    const bool has = view->Clip.getValue() || !_first.isSame(Base::Placement(), 1e-9);
    if (!has) {
        _first = selected ? *selected : Base::Placement(mid, readerOf(view));
    }
    setUpHandle();
    if (!has || !view->Clip.getValue()) {
        change(QT_TRANSLATE_NOOP("Command", "Set up clipping"), _first, true);
    }
    refresh();
}

void TaskClip::setUpHandle()
{
    if (!_mdi || _life.expired()) {
        return;
    }
    auto viewer = _mdi->getViewer();
    _picking = std::make_unique<Gui::HandlesOnlyPicked>(viewer);
    // The handle's own plane is in no 3D view: what cuts there is the PMI
    // view's, in each one it is active in
    _clip = new SoClipPlane;
    _handle = new ClipDragger(_clip, true);
    _handle->draggerSize.setValue(0.02F);
    if (_size > 0.0) {
        _handle->planeSize.setValue(float(_size));
    }
    _handle->setUpAutoScale(viewer->getSoRenderManager()->getCamera());
    _handle->addMotionCallback(
        [](void* self, SoDragger*) { static_cast<TaskClip*>(self)->moved(); }, this);
    _handle->addFinishCallback(
        [](void* self, SoDragger*) { static_cast<TaskClip*>(self)->dropped(); }, this);
}

void TaskClip::end()
{
    if (_step) {
        // In the middle of a drag: as far as it came
        dropped();
    }
    if (_in && _handle && _mdi && !_life.expired()) {
        _mdi->getViewer()->getAuxSceneGraph()->removeChild(_handle);
    }
    _in = false;
    _picking.reset();
    _handle = nullptr;
    _view = App::DocumentObjectT();
}

void TaskClip::showHandle()
{
    auto view = this->view();
    if (!view || !_handle || !_mdi || _life.expired()) {
        return;
    }
    const bool on = view->Clip.getValue() && _show->isChecked();
    _picking->set(on);
    auto root = _mdi->getViewer()->getAuxSceneGraph();
    if (on != _in) {
        if (on) {
            root->insertChild(_handle, 0);
        }
        else {
            root->removeChild(_handle);
        }
        _in = on;
    }
    const Base::Placement plane = view->ClipPlane.getValue();
    // Moved in the plane by hand it stays there, while that is on it
    const SbVec3f t = _handle->translation.getValue();
    const Base::Vector3d stands(t[0], t[1], t[2]);
    const Base::Vector3d n = -sideOf(plane);
    const SbPlane now = _clip->plane.getValue();
    const bool same = (now.getNormal() - sb(n)).length() < 1e-5F
        && std::fabs(n * (stands - plane.getPosition())) < 1e-3;
    if (same) {
        return;
    }
    _clip->plane.setValue(SbPlane(sb(n), sb(plane.getPosition())));
    _handle->translation.setValue(sb(plane.getPosition()));
}

void TaskClip::showFields()
{
    auto view = this->view();
    if (!view) {
        return;
    }
    Base::StateLocker busy(_busy);
    const bool on = view->Clip.getValue();
    const Base::Placement plane = view->ClipPlane.getValue();
    const Base::Vector3d z = sideOf(plane);
    const QSignalBlocker a(_on), b(_position), c(_tiltUp), d(_tiltSide);
    _on->setChecked(on);
    // No minus before a nought
    auto plain = [](double v) { return std::fabs(v) < 1e-7 ? 0.0 : v; };
    _position->setValue(plain(-(z * plane.getPosition())));
    // From facing the reader; one that cuts away the far half, from there
    Base::Vector3d r = readerOf(view).inverse().multVec(z);
    if (r.z < -1e-6) {
        r = -r;
    }
    _tiltUp->setValue(plain(Base::toDegrees(-std::asin(std::clamp(r.y, -1.0, 1.0)))));
    _tiltSide->setValue(
        std::hypot(r.x, r.z) < 1e-9 ? 0.0 : plain(Base::toDegrees(std::atan2(r.x, r.z))));
    for (QWidget* w : std::initializer_list<QWidget*> {
             _show, _position, _tiltUp, _tiltSide, _flip, _face, _over}) {
        w->setEnabled(on);
    }
    showThrough();
    showHint();
}

/// Greyed, and why, where the handle is in the way of picking what it takes
void TaskClip::showThrough()
{
    auto view = this->view();
    if (!view) {
        return;
    }
    const bool on = view->Clip.getValue();
    const bool nothing = on && _show->isChecked() && !throughSelected(view);
    _through->setEnabled(on && !nothing);
    _through->setToolTip(
        nothing ? tr("Nothing to cut through is selected. Switch off \"Show handle\" to pick\n"
                     "a hole, a pin or a flat face")
                : tr("Cut along the axis of the selected hole or pin, facing the reader as\n"
                     "far as it can, or in the plane of the selected flat face"));
}

void TaskClip::onSelectionChanged(const Gui::SelectionChanges& what)
{
    if (what.Type == Gui::SelectionChanges::AddSelection
        || what.Type == Gui::SelectionChanges::RmvSelection
        || what.Type == Gui::SelectionChanges::SetSelection
        || what.Type == Gui::SelectionChanges::ClrSelection) {
        _selected.start();
    }
}

void TaskClip::refresh()
{
    showFields();
    if (!_step) {
        showHandle();
    }
}

void TaskClip::write(const Base::Placement& plane, bool on)
{
    auto view = this->view();
    const std::string name = view->getFullName(true);
    if (!view->ClipPlane.getValue().isSame(plane, 0.0) || _step) {
        const Base::Vector3d p = plane.getPosition();
        double q0, q1, q2, q3;
        plane.getRotation().getValue(q0, q1, q2, q3);
        Gui::Command::doCommand(Gui::Command::Doc,
                                "%s.ClipPlane = App.Placement(App.Vector(%.12g, %.12g, %.12g), "
                                "App.Rotation(%.15g, %.15g, %.15g, %.15g))",
                                name.c_str(), p.x, p.y, p.z, q0, q1, q2, q3);
    }
    if (view->Clip.getValue() != on) {
        Gui::Command::doCommand(Gui::Command::Doc, "%s.Clip = %s", name.c_str(),
                                on ? "True" : "False");
    }
    // Of the step, as any command's: the view was left touched (register 1478)
    Gui::Command::doCommand(Gui::Command::Doc, "%s.recompute()",
                            App::DocumentT(view->getDocument()).getDocumentPython().c_str());
}

void TaskClip::change(const char* name, const Base::Placement& plane, bool on)
{
    auto view = this->view();
    if (!view || _step) {
        return;
    }
    say(QString());
    int step = 0;
    Gui::Command::openCommand(name);
    App::GetApplication().getActiveTransaction(&step, view->getDocument());
    write(plane, on);
    Gui::Command::commitCommand();
    Q_EMIT stepMade(step);
    refresh();
}

void TaskClip::place(const char* name, const Base::Placement& plane)
{
    auto view = this->view();
    if (view && !samePlane(plane, view->ClipPlane.getValue())) {
        change(name, plane, view->Clip.getValue());
    }
    else {
        say(QString());
        refresh();
    }
}

Base::Placement TaskClip::byHandle() const
{
    const SbVec3f n = _clip->plane.getValue().getNormal();
    const SbVec3f t = _handle->translation.getValue();
    Base::Vector3d z(-n[0], -n[1], -n[2]);
    z.Normalize();
    // To what single precision can say
    auto round = [](double v) { return std::round(v * 1e5) / 1e5; };
    return {Base::Vector3d(round(t[0]), round(t[1]), round(t[2])),
            turned(view()->ClipPlane.getValue().getRotation(), z)};
}

void TaskClip::moved()
{
    auto view = this->view();
    if (!view || !_handle) {
        return;
    }
    const Base::Placement plane = byHandle();
    if (!_step) {
        const Base::Placement was = view->ClipPlane.getValue();
        if (sideOf(plane).IsEqual(sideOf(was), 1e-7)
            && std::fabs(sideOf(was) * (plane.getPosition() - was.getPosition())) < 1e-3) {
            // The handle alone, in the plane
            return;
        }
        say(QString());
        Gui::Command::openCommand(QT_TRANSLATE_NOOP("Command", "Move the clipping"));
        App::GetApplication().getActiveTransaction(&_step, view->getDocument());
    }
    // Every 3D view it is active in follows; the macro has where it ends
    view->ClipPlane.setValue(plane);
}

void TaskClip::dropped()
{
    auto view = this->view();
    if (!_step) {
        return;
    }
    const int step = _step;
    if (view) {
        write(view->ClipPlane.getValue(), view->Clip.getValue());
    }
    _step = 0;
    Gui::Command::commitCommand();
    Q_EMIT stepMade(step);
    refresh();
}

void TaskClip::setPosition(double value)
{
    auto view = this->view();
    if (!view || _busy) {
        return;
    }
    const Base::Placement plane = view->ClipPlane.getValue();
    const Base::Vector3d n = -sideOf(plane);
    place(QT_TRANSLATE_NOOP("Command", "Move the clipping"),
          {plane.getPosition() + n * (value - n * plane.getPosition()), plane.getRotation()});
}

void TaskClip::setTilt()
{
    auto view = this->view();
    if (!view || _busy) {
        return;
    }
    const Base::Placement plane = view->ClipPlane.getValue();
    const Base::Rotation reader = readerOf(view);
    const bool far = reader.inverse().multVec(sideOf(plane)).z < -1e-6;
    Base::Vector3d z = (Base::Rotation(Y, Base::toRadians(_tiltSide->rawValue()))
                        * Base::Rotation(X, Base::toRadians(_tiltUp->rawValue())))
                           .multVec(Z);
    z = reader.multVec(far ? -z : z);
    place(QT_TRANSLATE_NOOP("Command", "Tilt the clipping"),
          {plane.getPosition(), turned(plane.getRotation(), z)});
}

void TaskClip::flip()
{
    if (auto view = this->view()) {
        const Base::Placement plane = view->ClipPlane.getValue();
        place(QT_TRANSLATE_NOOP("Command", "Flip the clipping"),
              {plane.getPosition(), turned(plane.getRotation(), -sideOf(plane))});
    }
}

void TaskClip::faceReader()
{
    if (auto view = this->view()) {
        place(QT_TRANSLATE_NOOP("Command", "Turn the clipping to the reader"),
              {view->ClipPlane.getValue().getPosition(), readerOf(view)});
    }
}

void TaskClip::takeSelected()
{
    auto view = this->view();
    if (!view) {
        return;
    }
    if (auto plane = throughSelected(view)) {
        place(QT_TRANSLATE_NOOP("Command", "Clip through the selected"), *plane);
    }
    else {
        say(tr("Select a hole, a pin or a flat face first."));
    }
}

// ----------------------------------------------------------------------------

TaskDlgClip::TaskDlgClip(PMI::View* view, Gui::View3DInventor* mdi)
    : _obj(view)
    , _mdi(mdi)
{
    // Before the 3D view is given a selection of its own for the panel
    const auto selected = TaskClip::throughSelected(view);
    if (auto was = mdi->getActiveObject<App::DocumentObject*>(PMIVIEWKEY)) {
        _before = App::DocumentObjectT(was);
    }
    if (_before.getObject() != view) {
        Gui::Command::doCommand(Gui::Command::Gui,
                                "Gui.ActiveDocument.ActiveView.setActiveObject('%s', %s)",
                                PMIVIEWKEY,
                                view->getFullName(true).c_str());
    }
    auto box = new Gui::TaskView::TaskBox(Gui::BitmapFactory().pixmap("PMI_View"),
                                          tr("Clipping of %1").arg(
                                              QString::fromUtf8(view->Label.getValue())),
                                          true,
                                          nullptr);
    _widget = new TaskClip(view, mdi);
    box->groupLayout()->addWidget(_widget);
    Content.push_back(box);
    connect(_widget, &TaskClip::stepMade, this, [this](int step) {
        if (!step || _ended) {
            return;
        }
        _steps.push_back(step);
        // Undo in the 3D view offers the edit's own steps
        auto obj = object();
        if (auto gdoc = obj ? Gui::Application::Instance->getDocument(obj->getDocument())
                            : nullptr) {
            gdoc->addEditSteps(Gui::Application::Instance->getViewProvider(obj), {step});
        }
    });
    panels().push_back(this);
    _widget->begin(selected);
}

TaskDlgClip::~TaskDlgClip()
{
    auto& up = panels();
    up.erase(std::remove(up.begin(), up.end(), this), up.end());
}

TaskDlgClip* TaskDlgClip::of(const App::DocumentObject* view)
{
    for (auto one : panels()) {
        if (!one->_ended && one->object() == view) {
            return one;
        }
    }
    return nullptr;
}

void TaskDlgClip::changed(const App::DocumentObject* view)
{
    if (auto mine = of(view)) {
        mine->_widget->refresh();
    }
}

void TaskDlgClip::left(const Gui::ViewerContext* viewer)
{
    for (auto one : panels()) {
        if (one->_ended || !one->_mdi || one->_mdi->getViewer() != viewer) {
            continue;
        }
        // Once whatever changes it is through: it may be on its way to this one
        QTimer::singleShot(0, one, [one]() {
            auto obj = one->object();
            auto gdoc = obj && !one->_ended && one->_mdi
                ? Gui::Application::Instance->getDocument(obj->getDocument())
                : nullptr;
            if (gdoc && ViewProviderView::activeIn(one->_mdi->getViewer()) != obj) {
                gdoc->resetEditOf(Gui::Application::Instance->getViewProvider(obj));
            }
        });
    }
}

void TaskDlgClip::keep()
{
    if (!_ended) {
        // A drag that goes on ends as a step first
        _widget->end();
        _ended = true;
    }
}

bool TaskDlgClip::accept()
{
    auto obj = object();
    keep();
    if (auto gdoc = obj ? Gui::Application::Instance->getDocument(obj->getDocument()) : nullptr) {
        gdoc->resetEditOf(Gui::Application::Instance->getViewProvider(obj));
    }
    return true;
}

bool TaskDlgClip::reject()
{
    auto obj = object();
    keep();
    auto gdoc = obj ? Gui::Application::Instance->getDocument(obj->getDocument()) : nullptr;
    if (!gdoc) {
        return true;
    }
    gdoc->resetEditOf(Gui::Application::Instance->getViewProvider(obj));
    // Undone and not aborted: what was cancelled is offered for Redo, as one
    if (!_steps.empty()) {
        gdoc->undoOwnSteps(_steps);
        gdoc->getDocument()->groupSteps(_steps);
    }
    auto before = _before.getObject();
    if (_mdi && before != obj
        && _mdi->getActiveObject<App::DocumentObject*>(PMIVIEWKEY) == obj) {
        _mdi->setActiveObject(before, PMIVIEWKEY);
    }
    return true;
}

#include "moc_TaskClip.cpp"
