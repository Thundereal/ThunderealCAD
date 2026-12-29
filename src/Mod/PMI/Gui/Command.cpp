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
#include <cstring>
#include <set>

#include <QMessageBox>
#include <QPointer>

#include <Bnd_Box.hxx>
#include <BRepBndLib.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRepExtrema_DistShapeShape.hxx>
#include <BRepGProp_Face.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Face.hxx>

#include <Inventor/nodes/SoCamera.h>
#include <Inventor/nodes/SoOrthographicCamera.h>
#include <Inventor/nodes/SoPerspectiveCamera.h>

#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/GeoFeature.h>
#include <App/GeoFeatureGroupExtension.h>
#include <Gui/ActiveObjectList.h>
#include <Gui/Application.h>
#include <Gui/Command.h>
#include <Gui/Control.h>
#include <Gui/Document.h>
#include <Gui/MainWindow.h>
#include <Gui/MDIView.h>
#include <Gui/Selection/Selection.h>
#include <Gui/Selection/SelectionObject.h>
#include <Gui/ToolContext.h>
#include <Gui/Notifications.h>
#include <Gui/View3DInventor.h>
#include <Gui/View3DInventorViewer.h>
#include <Gui/Workbench.h>
#include <Gui/WorkbenchManager.h>
#include <Mod/Part/App/BodyBase.h>
#include <Mod/Part/App/PartFeature.h>
#include <Mod/PMI/App/Annotation.h>
#include <Mod/PMI/App/AnnotationSet.h>
#include <Mod/PMI/App/Api.h>
#include <Mod/PMI/App/Check.h>
#include <Mod/PMI/App/Datum.h>
#include <Mod/PMI/App/Dimension.h>
#include <Mod/PMI/App/ElementReference.h>
#include <Mod/PMI/App/Geometry.h>
#include <Mod/PMI/App/View.h>

#include <Mod/PMI/Gui/PMIGuiParams.h>

#include "ActiveDatum.h"
#include "TaskCallout.h"
#include "TaskQuery.h"
#include "ViewProviderCallout.h"
#include "ViewProviderView.h"

// The PMI commands (docs/GDandT.md sec 5-8). Each resolves the faces picked
// to what an annotation refers to, in C++, then writes plain Python with
// the names in it -- the macro of a command replays it.

namespace
{
struct Pick
{
    App::DocumentObject* solid = nullptr;
    std::string face;
    PMI::Primitive surface;
    /// Where the face was picked, and where the annotations' coordinates
    /// were seen there: what takes the point into them
    Base::Vector3d point;
    Base::Placement space;
};

/// Where the coordinates of the annotation being made were seen by its picks
Base::Placement seenAt;

/// The faces picked, as solid references; empty, with a message shown, if
/// the pick is not faces of one solid. A Body picked that has no annotation
/// set is given one first -- with it the Body gives its solid a solid body,
/// which is what the faces are named through (docs/GDandT.md sec 3).
std::vector<Pick> pickedFaces(Gui::Command* cmd, const char* what)
{
    std::vector<Pick> picks;
    std::string why;
    auto selection = Gui::Selection().getSelectionEx(nullptr,
                                                     App::DocumentObject::getClassTypeId(),
                                                     Gui::ResolveMode::NoResolve);
    // A Body picked that has no solid body is given one here, in the
    // command's own transaction: with an annotation set it would get one at
    // its next recompute, but that recompute may keep the shape it has and
    // never come to it -- a Body that already had a set said "the Body has no
    // solid body yet: recompute it once it holds an annotation set", and the
    // reporter: "which the user (even me) has no clue what to do next. how
    // about just auto create the SolidBody, add the group for annotation and
    // then create the PMI object"
    static const Base::Type solidBodyType = Base::Type::fromName("PartDesign::SolidBody");
    auto hasSolidBody = [](Part::BodyBase* body) {
        for (auto obj : body->Group.getValues()) {
            if (obj && !solidBodyType.isBad() && obj->isDerivedFrom(solidBodyType)) {
                return true;
            }
        }
        return false;
    };
    bool made = false;
    std::set<Part::BodyBase*> done;
    for (auto& sel : selection) {
        for (auto& sub : sel.getSubNames()) {
            App::DocumentObject* owner = nullptr;
            Part::Feature::getTopoShape(sel.getObject(), sub.c_str(), true, nullptr, &owner);
            auto body = owner ? Part::BodyBase::findBodyOf(owner) : nullptr;
            if (!body || !done.insert(body).second) {
                continue;
            }
            const std::string name = body->getFullName(true);
            if (!PMI::Api::getSet(body, false)) {
                cmd->doCommand(Gui::Command::Doc, "import PMI");
                cmd->doCommand(Gui::Command::Doc, "PMI.getSet(%s)", name.c_str());
                made = true;
            }
            if (!hasSolidBody(body)) {
                // the set in it, which is what asks for a solid body
                // (Part::BodyBase::requireSolidBody). A Body from a file
                // older than AddSolidBody has it off, and with it off a sync
                // takes every solid body away: the reporter got the message
                // "by opening a legacy file where body does not have
                // SolidBody". A set coming in switches it on (Body::
                // insertObject); one that was already there did not.
                cmd->doCommand(Gui::Command::Doc,
                               "if not getattr(%s, 'AddSolidBody', True): %s.AddSolidBody = True",
                               name.c_str(), name.c_str());
                cmd->doCommand(Gui::Command::Doc,
                               "if hasattr(%s, 'syncSolidBodies'): %s.syncSolidBodies()",
                               name.c_str(), name.c_str());
                made = true;
            }
        }
    }
    if (made) {
        cmd->doCommand(Gui::Command::Doc, "App.ActiveDocument.recompute()");
    }
    for (auto& sel : selection) {
        const auto& points = sel.getPickedPoints();
        const auto& subs = sel.getSubNames();
        for (std::size_t i = 0; i < subs.size(); ++i) {
            const std::string& sub = subs[i];
            Pick pick;
            if (i < points.size()) {
                pick.point = points[i];
            }
            if (!PMI::Api::solidReference(sel.getObject(), sub, pick.solid, pick.face, why)) {
                QMessageBox::warning(Gui::getMainWindow(), QObject::tr("PMI"),
                                     QObject::tr("%1: %2").arg(QString::fromUtf8(what),
                                                               QString::fromUtf8(why.c_str())));
                return {};
            }
            auto shape = Part::Feature::getTopoShape(pick.solid, pick.face.c_str(), true);
            pick.surface = PMI::Geom::ofElement(shape.getShape());
            pick.space = PMI::Api::spaceAt(sel.getObject(), sub, pick.solid);
            if (!picks.empty() && picks.front().solid != pick.solid) {
                QMessageBox::warning(Gui::getMainWindow(), QObject::tr("PMI"),
                                     QObject::tr("%1: pick faces of one solid")
                                         .arg(QString::fromUtf8(what)));
                return {};
            }
            // Two components of one part, two links to it: it knows nothing
            // of how they stand to each other, and what was measured would
            // be inside the one
            if (!picks.empty() && !picks.front().space.isSame(pick.space, 1e-7)) {
                QMessageBox::warning(
                    Gui::getMainWindow(), QObject::tr("PMI"),
                    QObject::tr("%1: this is one part seen in two places. An annotation is of the "
                                "part itself: pick on one of them")
                        .arg(QString::fromUtf8(what)));
                return {};
            }
            seenAt = pick.space;
            picks.push_back(pick);
        }
    }
    if (picks.empty()) {
        QMessageBox::information(Gui::getMainWindow(), QObject::tr("PMI"),
                                 QObject::tr("%1: pick a face, an edge or a vertex of a part first")
                                     .arg(QString::fromUtf8(what)));
    }
    return picks;
}

std::string pyObject(const App::DocumentObject* obj)
{
    return obj->getFullName(true);
}

std::string pyFaces(const std::vector<Pick>& picks, std::size_t from = 0, std::size_t to = ~0u)
{
    std::string s = "[";
    for (std::size_t i = from; i < picks.size() && i < to; ++i) {
        s += (i > from ? ", '" : "'") + picks[i].face + "'";
    }
    return s + "]";
}

/// Whether the annotation being made is its part's first: its set, which the
/// reading of the picks may have made already, holds none (makeSet)
bool firstOfPart = false;

/// The set of the picked solid, made if need be, as the Python name _set
void makeSet(Gui::Command* cmd, const std::vector<Pick>& picks)
{
    cmd->doCommand(Gui::Command::Doc, "import PMI");
    cmd->doCommand(Gui::Command::Doc, "_set = PMI.getSet(%s)", pyObject(picks[0].solid).c_str());
    firstOfPart = true;
    if (auto set = PMI::Api::getSet(picks[0].solid, false)) {
        for (auto obj : set->Group.getValues()) {
            if (freecad_cast<PMI::Callout*>(obj)) {
                firstOfPart = false;
                break;
            }
        }
    }
}

/// The kind an annotation already says of these very faces, if one does. One
/// made on them with no kind asked takes it, and so is on the same place: a
/// hole's diameter is stacked under the position frame of its axis
std::string kindSaid(const std::vector<Pick>& picks, std::size_t from, std::size_t to)
{
    std::vector<std::string> faces;
    for (std::size_t i = from; i < picks.size() && i < to; ++i) {
        faces.push_back(picks[i].face);
    }
    auto solid = picks[0].solid;
    for (auto obj : solid->getDocument()->getObjects()) {
        for (std::size_t side = 0; side < 2; ++side) {
            auto ref = PMI::ElementReference::of(obj, side);
            if (ref && ref->refersTo(solid, faces)) {
                return ref->kindName();
            }
        }
    }
    return {};
}

/// _obj put on the picked faces, as \a kind if one is given: what it is on,
/// or with \a second the other side of a distance or an angle
void refer(Gui::Command* cmd, const std::vector<Pick>& picks, const char* kind,
           std::size_t from = 0, std::size_t to = ~0u, bool second = false)
{
    const std::string said = kind ? std::string(kind) : kindSaid(picks, from, to);
    cmd->doCommand(Gui::Command::Doc, "_obj.%s = [(%s, %s)]",
                   second ? "SecondReferences" : "References",
                   pyObject(picks[0].solid).c_str(), pyFaces(picks, from, to).c_str());
    if (!said.empty()) {
        cmd->doCommand(Gui::Command::Doc, "_obj.%s = '%s'", second ? "SecondKind" : "ReferenceKind",
                       said.c_str());
    }
}

/// Made in a workbench that takes the PMI tool bar as a context
/// (PartDesign), a part's first annotation switches the bar's toggle on: one
/// made from the Part Design menu's PMI submenu brings the rest (docs/GDandT.md
/// sec 3). Only the first, so that the bar taken away stays away.
void offerTools()
{
    auto spec = Gui::ToolContext::find("PMI");
    auto wb = Gui::WorkbenchManager::instance()->active();
    if (!firstOfPart || !spec || !wb
        || std::find(spec->workbenches.begin(), spec->workbenches.end(), wb->name())
            == spec->workbenches.end()) {
        return;
    }
    Gui::ToolContext::setPinned("PMI", true);
}

/// \a var, a new annotation, at the size the user last gave one in its panel
/// (PMIGuiParams::TextHeight)
void sized(Gui::Command* cmd, const char* var)
{
    double height = PMIGui::PMIGuiParams::getTextHeight();
    auto gdoc = cmd->getActiveGuiDocument();
    auto panel = gdoc ? PMIGui::TaskDlgCallout::takingNew(gdoc->getDocument()) : nullptr;
    if (panel && panel->givenHeight() > 0.0) {
        // Given in the panel that is up, which keeps it with OK
        height = panel->givenHeight();
    }
    if (height > 0.0) {
        cmd->doCommand(Gui::Command::Doc, "%s.TextHeight = %.17g", var, height);
    }
}

void addToSet(Gui::Command* cmd, const char* type, const char* name)
{
    cmd->doCommand(Gui::Command::Doc, "_obj = _set.Document.addObject('PMI::%s', '%s')", type,
                   name);
    cmd->doCommand(Gui::Command::Doc, "_set.addObject(_obj)");
    if (std::strcmp(type, "View") != 0) {
        sized(cmd, "_obj");
    }
}

/// What a new annotation, _obj, gets before its step ends: stacked, shown in
/// the active PMI view, the document recomputed, itself selected. A \a target
/// goes with its datum, _datum: both in the active view, and it wherever that is
void settle(Gui::Command* cmd, bool target)
{
    // On a feature that has one already: stacked under it (sec 6.4)
    cmd->doCommand(Gui::Command::Doc, "_obj.AttachedTo = PMI.stackUnder(_obj)");
    // Made in an active PMI view: shown in it, in its plane (sec 6.3)
    auto gdoc = cmd->getActiveGuiDocument();
    if (auto view = gdoc ? PMIGui::ViewProviderView::active(gdoc->getDocument()) : nullptr) {
        cmd->doCommand(Gui::Command::Doc, "_obj.Views = [_set.Document.getObject('%s')]",
                       view->getNameInDocument());
        if (target) {
            cmd->doCommand(Gui::Command::Doc, "PMI.show(_obj.Views[0], [_datum])");
        }
    }
    if (target) {
        cmd->doCommand(Gui::Command::Doc, "_obj.Views = _datum.Views");
    }
    // Read from where the user looks (register 1273). Python has it: the
    // object is the last one made
    if (gdoc) {
        const auto& all = gdoc->getDocument()->getObjects();
        auto made = std::find_if(all.rbegin(), all.rend(), [](App::DocumentObject* obj) {
            return obj->isDerivedFrom<PMI::Callout>();
        });
        auto vp = made == all.rend() ? nullptr : freecad_cast<PMIGui::ViewProviderCallout*>(
            Gui::Application::Instance->getViewProvider(*made));
        const Base::Vector3d reader = vp ? vp->readerNow(&seenAt) : Base::Vector3d();
        if (reader.Length() > 0.5) {
            cmd->doCommand(Gui::Command::Doc, "_obj.Reader = App.Vector(%.6g, %.6g, %.6g)",
                           reader.x, reader.y, reader.z);
        }
    }
    cmd->doCommand(Gui::Command::Doc, "_set.Document.recompute()");
    cmd->doCommand(Gui::Command::Gui, "Gui.Selection.clearSelection()");
    cmd->doCommand(Gui::Command::Gui, "Gui.Selection.addSelection(_obj)");
}

/** The step of a command that makes an annotation (register 1254), while an
 * annotation's panel is up or not. It goes through a panel that is up, which
 * goes on to the new one; with none the new one's panel opens. Either way it
 * is a step of its own, that Cancel in the panel takes back with the rest.
 * The panel is not in the recorded macro: replayed, it is not to open.
 */
class Making
{
public:
    Making(Gui::Command* cmd, const char* name)
        : cmd(cmd)
        , gdoc(cmd->getActiveGuiDocument())
        , panel(gdoc ? PMIGui::TaskDlgCallout::takingNew(gdoc->getDocument()) : nullptr)
    {
        if (panel) {
            panel->aboutToMake();
        }
        cmd->openCommand(name);
    }

    ~Making()
    {
        // Thrown out of: the panel that is up has a step again all the same
        if (!over && panel) {
            panel->madeNone();
        }
    }

    Making(const Making&) = delete;
    Making& operator=(const Making&) = delete;

    void none()
    {
        over = true;
        cmd->abortCommand();
        if (panel) {
            panel->madeNone();
        }
    }

    void done(bool target = false)
    {
        settle(cmd, target);
        over = true;
        int step = 0;
        App::GetApplication().getActiveTransaction(&step, gdoc->getDocument());
        cmd->commitCommand();
        offerTools();
        const auto made = Gui::Selection().getObjectsOfType<PMI::Callout>();
        if (made.empty()) {
            if (panel) {
                panel->madeNone();
            }
            return;
        }
        if (!panel) {
            gdoc->setEdit(Gui::Application::Instance->getViewProvider(made.front()));
            panel = PMIGui::TaskDlgCallout::takingNew(gdoc->getDocument());
        }
        if (panel) {
            // Picked there, and read from there
            panel->setSeenAt(seenAt);
            panel->made(made.front(), step);
        }
    }

    bool hasPanel() const
    {
        return !panel.isNull();
    }

private:
    Gui::Command* cmd;
    Gui::Document* gdoc;
    QPointer<PMIGui::TaskDlgCallout> panel;
    bool over = false;
};

bool haveDocument(Gui::Command* cmd)
{
    return cmd->getActiveGuiDocument() != nullptr;
}

/// Whether an annotation may be made now: with no panel up, or beside that of
/// an annotation of the same document (register 1254)
bool mayMake(Gui::Command* cmd)
{
    auto gdoc = cmd->getActiveGuiDocument();
    return gdoc
        && (!Gui::Control().activeDialog()
            || PMIGui::TaskDlgCallout::takingNew(gdoc->getDocument()));
}
}  // namespace

// ---- PMI_Datum ----

DEF_STD_CMD_A(CmdPMIDatum)

CmdPMIDatum::CmdPMIDatum()
    : Command("PMI_Datum")
{
    sAppModule = "PMI";
    sGroup = QT_TR_NOOP("PMI");
    sMenuText = QT_TR_NOOP("Datum feature");
    sToolTipText = QT_TR_NOOP("Make the picked face a datum (A, B, C...): the part is held on the "
                              "whole face and measured from it. On a hole, the axis is the datum.");
    sWhatsThis = "PMI_Datum";
    sStatusTip = QT_TR_NOOP("Make the picked face a datum (A, B, C...)");
    sPixmap = "PMI_Datum";
    // Beside an annotation's panel too: isActive() says when
    eType |= ForEdit;
}

void CmdPMIDatum::activated(int)
{
    Making making(this, QT_TRANSLATE_NOOP("Command", "PMI datum"));
    auto picks = pickedFaces(this, "Datum");
    if (picks.empty()) {
        making.none();
        return;
    }
    // A cylinder's datum is its axis
    const char* kind = picks[0].surface.type == PMI::Primitive::Cylinder ? "Axis" : nullptr;
    makeSet(this, picks);
    addToSet(this, "Datum", "Datum");
    doCommand(Doc, "_obj.Letter = PMI.nextDatumLetter(_set, %s)",
              pyObject(picks[0].solid).c_str());
    refer(this, picks, kind);
    making.done();
}

bool CmdPMIDatum::isActive()
{
    return mayMake(this);
}

// ---- PMI_DatumTarget ----

namespace
{
/// Where on the picked face a target goes, in the set's coordinates, z out
/// of the part: the point picked if it is on the face, else the face's
/// point nearest its middle
bool targetOn(const Pick& pick, Base::Placement& out)
{
    auto shape = Part::Feature::getTopoShape(pick.solid, pick.face.c_str(), true);
    if (shape.isNull() || shape.getShape().ShapeType() != TopAbs_FACE) {
        return false;
    }
    const TopoDS_Face face = TopoDS::Face(shape.getShape());
    Base::Vector3d local;
    pick.space.inverse().multVec(pick.point, local);
    Bnd_Box box;
    BRepBndLib::Add(face, box);
    double size = std::sqrt(box.SquareExtent());
    auto nearest = [&](const gp_Pnt& p, gp_Pnt& on, gp_Vec& n) {
        BRepExtrema_DistShapeShape dist(BRepBuilderAPI_MakeVertex(p).Vertex(), face);
        if (!dist.IsDone() || dist.NbSolution() == 0) {
            return -1.0;
        }
        on = dist.PointOnShape2(1);
        n = gp_Vec();
        if (dist.SupportTypeShape2(1) == BRepExtrema_IsInFace) {
            double u, v;
            dist.ParOnFaceS2(1, u, v);
            gp_Pnt q;
            BRepGProp_Face(face).Normal(u, v, q, n);
        }
        return dist.Value();
    };
    gp_Pnt on;
    gp_Vec n;
    double d = nearest(gp_Pnt(local.x, local.y, local.z), on, n);
    if (d < 0 || d > 1e-3 * std::max(1.0, size) || n.Magnitude() < 1e-12) {
        double x0, y0, z0, x1, y1, z1;
        box.Get(x0, y0, z0, x1, y1, z1);
        if (nearest(gp_Pnt((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2), on, n) < 0
            || n.Magnitude() < 1e-12) {
            return false;
        }
    }
    n.Normalize();
    out = Base::Placement(Base::Vector3d(on.X(), on.Y(), on.Z()),
                          Base::Rotation(Base::Vector3d(0, 0, 1),
                                         Base::Vector3d(n.X(), n.Y(), n.Z())));
    return true;
}
}  // namespace

DEF_STD_CMD_A(CmdPMIDatumTarget)

CmdPMIDatumTarget::CmdPMIDatumTarget()
    : Command("PMI_DatumTarget")
{
    sAppModule = "PMI";
    sGroup = QT_TR_NOOP("PMI");
    sMenuText = QT_TR_NOOP("Datum target");
    sToolTipText = QT_TR_NOOP("Hold the part on chosen spots of a face instead of the whole face. "
                              "A target always belongs to a datum: the first spot starts a new "
                              "one, and the next spots join it while it is active (bold in the "
                              "tree). Drag a target onto another datum to move it there, or onto "
                              "the PMI set to start a new datum. Its kind (point, line, area...) "
                              "is set in its properties.");
    sWhatsThis = "PMI_DatumTarget";
    sStatusTip = QT_TR_NOOP("Hold the part on chosen spots of a face instead of the whole face");
    sPixmap = "PMI_DatumTarget";
    // Beside an annotation's panel too: isActive() says when
    eType |= ForEdit;
}

void CmdPMIDatumTarget::activated(int)
{
    // The datum picked with the face, if any, or the one of a target picked
    // with it: kept before the face pick is read, as it is not a face. It may be selected itself or through a
    // path (Body, "Datum001."): the entry it was selected by is taken out
    PMI::Datum* datum = nullptr;
    auto datumOf = [](App::DocumentObject* obj) -> PMI::Datum* {
        if (auto target = freecad_cast<PMI::DatumTarget*>(obj)) {
            return target->getDatum();
        }
        return freecad_cast<PMI::Datum*>(obj);
    };
    std::vector<std::pair<App::DocumentObject*, std::string>> picked;
    for (auto& sel : Gui::Selection().getSelectionEx(nullptr,
                                                     App::DocumentObject::getClassTypeId(),
                                                     Gui::ResolveMode::NoResolve)) {
        auto obj = sel.getObject();
        if (sel.getSubNames().empty()) {
            if (auto d = datumOf(obj)) {
                datum = d;
                picked.emplace_back(obj, std::string());
            }
            continue;
        }
        for (auto& sub : sel.getSubNames()) {
            if (auto d = datumOf(obj->getSubObject(sub.c_str()))) {
                datum = d;
                picked.emplace_back(obj, sub);
            }
        }
    }
    for (auto& [obj, sub] : picked) {
        Gui::Selection().rmvSelection(obj->getDocument()->getName(), obj->getNameInDocument(),
                                      sub.empty() ? nullptr : sub.c_str());
    }
    Making making(this, QT_TRANSLATE_NOOP("Command", "PMI datum target"));
    auto picks = pickedFaces(this, "Datum target");
    if (picks.empty()) {
        making.none();
        return;
    }
    Base::Placement at;
    if (!targetOn(picks[0], at)) {
        making.none();
        QMessageBox::warning(Gui::getMainWindow(), QObject::tr("PMI"),
                             QObject::tr("Datum target: no point on the picked face"));
        return;
    }
    makeSet(this, picks);
    if (!datum) {
        // The active one, where the spot is on its part
        auto active = PMIGui::ActiveDatum::of(getActiveGuiDocument()->getDocument());
        if (active && active->getSet() == PMI::Api::getSet(picks[0].solid, false)) {
            datum = active;
        }
    }
    addToSet(this, "DatumTarget", "DatumTarget");
    refer(this, picks, nullptr, 0, 1);
    Base::Vector3d p = at.getPosition();
    double q0, q1, q2, q3;
    at.getRotation().getValue(q0, q1, q2, q3);
    doCommand(Doc, "_obj.Target = App.Placement(App.Vector(%.17g, %.17g, %.17g), "
                   "App.Rotation(%.17g, %.17g, %.17g, %.17g))",
              p.x, p.y, p.z, q0, q1, q2, q3);
    if (datum) {
        doCommand(Doc, "_datum = _set.Document.getObject('%s')", datum->getNameInDocument());
    }
    else {
        doCommand(Doc, "_datum = _set.Document.addObject('PMI::Datum', 'Datum')");
        doCommand(Doc, "_set.addObject(_datum)");
        sized(this, "_datum");
        doCommand(Doc, "_datum.Letter = PMI.nextDatumLetter(_set, %s)",
                  pyObject(picks[0].solid).c_str());
    }
    doCommand(Doc, "_obj.Number = max([t.Number for t in _datum.Targets] + [0]) + 1");
    doCommand(Doc, "_datum.Targets = _datum.Targets + [_obj]");
    making.done(true);
    for (auto target : Gui::Selection().getObjectsOfType<PMI::DatumTarget>()) {
        auto of = target->getDatum();
        if (!of) {
            continue;
        }
        PMIGui::ActiveDatum::set(of);
        Gui::getMainWindow()->showMessage(
            QObject::tr("Datum target %1 made. Next: %2")
                .arg(QString::fromUtf8(target->label().c_str()),
                     QString::fromUtf8(of->Letter.getValue())
                         + QString::number(PMIGui::ActiveDatum::next(of))),
            8000);
    }
}

bool CmdPMIDatumTarget::isActive()
{
    return mayMake(this);
}

// ---- PMI_GeometricTolerance ----

DEF_STD_CMD_A(CmdPMIGeometricTolerance)

CmdPMIGeometricTolerance::CmdPMIGeometricTolerance()
    : Command("PMI_GeometricTolerance")
{
    sAppModule = "PMI";
    sGroup = QT_TR_NOOP("PMI");
    sMenuText = QT_TR_NOOP("Geometric tolerance");
    sToolTipText = QT_TR_NOOP("A feature control frame on the picked faces: flatness of a plane, "
                              "position of a hole's axis, profile of anything else. Edit it in "
                              "its properties.");
    sWhatsThis = "PMI_GeometricTolerance";
    sStatusTip = sToolTipText;
    sPixmap = "PMI_GeometricTolerance";
    // Beside an annotation's panel too: isActive() says when
    eType |= ForEdit;
}

void CmdPMIGeometricTolerance::activated(int)
{
    Making making(this, QT_TRANSLATE_NOOP("Command", "PMI geometric tolerance"));
    auto picks = pickedFaces(this, "Geometric tolerance");
    if (picks.empty()) {
        making.none();
        return;
    }
    const auto type = picks[0].surface.type;
    // A width or a slot is positioned; holes, a counterbore's too, by their
    // axes, whichever face was picked first
    std::vector<PMI::Primitive> all;
    for (auto& pick : picks) {
        all.push_back(pick.surface);
    }
    double width = 0;
    std::size_t hole = 0;
    bool slot = picks.size() > 1 && PMI::Geom::width(all, width);
    bool holes = !slot && PMI::Geom::holes(all, hole);
    const char* kind = type == PMI::Primitive::Cylinder || holes ? "Axis" : nullptr;
    makeSet(this, picks);
    addToSet(this, "GeometricTolerance", "Tolerance");
    if (type == PMI::Primitive::Plane && picks.size() == 1) {
        doCommand(Doc, "_obj.Characteristic = 'Flatness'");
    }
    else if (slot) {
        doCommand(Doc, "_obj.Characteristic = 'Position'");
    }
    else if (type == PMI::Primitive::Cylinder || type == PMI::Primitive::Circle || holes) {
        doCommand(Doc, "_obj.Characteristic = 'Position'");
        doCommand(Doc, "_obj.ZoneShape = 'Diameter'");
    }
    else if (type == PMI::Primitive::Line) {
        // A line element of the part
        doCommand(Doc, "_obj.Characteristic = 'Straightness'");
    }
    else if (type == PMI::Primitive::Point) {
        doCommand(Doc, "_obj.Characteristic = 'Position'");
    }
    else {
        doCommand(Doc, "_obj.Characteristic = 'ProfileOfSurface'");
    }
    refer(this, picks, kind);
    making.done();
}

bool CmdPMIGeometricTolerance::isActive()
{
    return mayMake(this);
}

// ---- PMI_Dimension ----

DEF_STD_CMD_A(CmdPMIDimension)

CmdPMIDimension::CmdPMIDimension()
    : Command("PMI_Dimension")
{
    sAppModule = "PMI";
    sGroup = QT_TR_NOOP("PMI");
    sMenuText = QT_TR_NOOP("Dimension");
    sToolTipText = QT_TR_NOOP("A dimension measured from the model: a hole's diameter, one "
                              "diameter for several equal holes, an arc's radius, an edge's "
                              "length, the width between two opposed faces, the distance "
                              "between two elements");
    sWhatsThis = "PMI_Dimension";
    sStatusTip = sToolTipText;
    sPixmap = "PMI_Dimension";
    // Beside an annotation's panel too: isActive() says when
    eType |= ForEdit;
}

void CmdPMIDimension::activated(int)
{
    Making making(this, QT_TRANSLATE_NOOP("Command", "PMI dimension"));
    auto picks = pickedFaces(this, "Dimension");
    if (picks.empty()) {
        making.none();
        return;
    }
    // What the elements have: a size, a distance or an angle between two
    std::vector<std::string> elements;
    for (auto& pick : picks) {
        elements.push_back(pick.face);
    }
    std::string why;
    const auto choices = PMI::Api::dimensionsOn(picks[0].solid, elements, why);
    if (choices.empty()) {
        // Never a distance between the first two, the rest dropped
        QMessageBox::information(
            Gui::getMainWindow(), QObject::tr("PMI"),
            picks.size() == 1
                ? QObject::tr("Dimension: one face has a size when it is a cylinder, a sphere, a "
                              "cone or a fillet, and an edge its length; pick two elements for "
                              "the distance between them")
                : QObject::tr("Dimension: %1 elements are picked. More than two make one dimension "
                              "when they are holes of the same diameter, arcs of the same radius, "
                              "or the faces of a slot; pick two elements for the distance "
                              "between them")
                      .arg(int(picks.size())));
        making.none();
        return;
    }
    const auto& choice = choices.front();
    makeSet(this, picks);
    addToSet(this, "Dimension", "Dimension");
    doCommand(Doc, "_obj.Type = '%s'", PMI::Dimension::TypeEnums[choice.type]);
    if (choice.between) {
        auto axis = [](long kind) {
            return kind == PMI::ElementReference::Axis ? "Axis" : nullptr;
        };
        refer(this, picks, axis(choice.kind), 0, 1);
        refer(this, picks, axis(choice.secondKind), 1, 2, true);
    }
    else {
        refer(this, picks, nullptr);
    }
    making.done();
}

bool CmdPMIDimension::isActive()
{
    return mayMake(this);
}

// ---- PMI_Note ----

DEF_STD_CMD_A(CmdPMINote)

CmdPMINote::CmdPMINote()
    : Command("PMI_Note")
{
    sAppModule = "PMI";
    sGroup = QT_TR_NOOP("PMI");
    sMenuText = QT_TR_NOOP("Note");
    sToolTipText = QT_TR_NOOP("A note on the picked face; type its text in the panel that opens");
    sWhatsThis = "PMI_Note";
    sStatusTip = sToolTipText;
    sPixmap = "PMI_Note";
    // Beside an annotation's panel too: isActive() says when
    eType |= ForEdit;
}

void CmdPMINote::activated(int)
{
    Making making(this, QT_TRANSLATE_NOOP("Command", "PMI note"));
    auto picks = pickedFaces(this, "Note");
    if (picks.empty()) {
        making.none();
        return;
    }
    makeSet(this, picks);
    addToSet(this, "Note", "Note");
    doCommand(Doc, "_obj.Text = ['NOTE']");
    refer(this, picks, nullptr);
    if (making.hasPanel()) {
        making.done();
        return;
    }
    // Its text is typed in its panel, which opens at once and inside this
    // step: OK ends the step with the text, Cancel takes the note away again
    settle(this, false);
    PMIGui::ViewProviderCallout::editAsMade(true);
    const auto made = Gui::Selection().getObjectsOfType<PMI::Callout>();
    if (!made.empty()) {
        getActiveGuiDocument()->setEdit(
            Gui::Application::Instance->getViewProvider(made.front()));
    }
    PMIGui::ViewProviderCallout::editAsMade(false);
    auto gdoc = getActiveGuiDocument();
    if (!gdoc || !gdoc->getInEdit()) {
        // No panel came up (another one is in the way): the note stays as made
        commitCommand();
    }
    offerTools();
}

bool CmdPMINote::isActive()
{
    return mayMake(this);
}

// ---- PMI_Reattach ----

DEF_STD_CMD_A(CmdPMIReattach)

CmdPMIReattach::CmdPMIReattach()
    : Command("PMI_Reattach")
{
    sAppModule = "PMI";
    sGroup = QT_TR_NOOP("PMI");
    sMenuText = QT_TR_NOOP("Reattach");
    sToolTipText = QT_TR_NOOP("Pick anew the face, edge or point of the part the selected "
                              "annotation is on; its panel opens and waits for the pick");
    sWhatsThis = "PMI_Reattach";
    sStatusTip = sToolTipText;
}

void CmdPMIReattach::activated(int)
{
    auto picked = Gui::Selection().getObjectsOfType<PMI::Callout>();
    auto vp = picked.size() == 1
        ? freecad_cast<PMIGui::ViewProviderCallout*>(
              Gui::Application::Instance->getViewProvider(picked[0]))
        : nullptr;
    if (vp) {
        vp->reattach();
    }
}

bool CmdPMIReattach::isActive()
{
    return haveDocument(this) && Gui::Selection().countObjectsOfType<PMI::Callout>() == 1;
}

// ---- PMI_Check ----

DEF_STD_CMD_A(CmdPMICheck)

CmdPMICheck::CmdPMICheck()
    : Command("PMI_Check")
{
    sAppModule = "PMI";
    sGroup = QT_TR_NOOP("PMI");
    sMenuText = QT_TR_NOOP("Check");
    sToolTipText = QT_TR_NOOP("Check every annotation of the document against its standard and "
                              "its model");
    sWhatsThis = "PMI_Check";
    sStatusTip = sToolTipText;
    sPixmap = "PMI_Check";
}

void CmdPMICheck::activated(int)
{
    auto doc = getActiveGuiDocument();
    if (!doc) {
        return;
    }
    int errors = 0, warnings = 0;
    QStringList lines;
    for (auto obj : doc->getDocument()->getObjectsOfType(PMI::AnnotationSet::getClassTypeId())) {
        for (auto& issue : PMI::Check::set(static_cast<PMI::AnnotationSet*>(obj))) {
            bool error = issue.severity == PMI::Check::Error;
            (error ? errors : warnings)++;
            QString line = QStringLiteral("%1 %2: %3")
                               .arg(error ? QStringLiteral("Error") : QStringLiteral("Warning"),
                                    issue.object
                                        ? QString::fromUtf8(issue.object->Label.getValue())
                                        : QString(),
                                    QString::fromUtf8(issue.message.c_str()));
            lines << line;
            Base::Console().Message("PMI check: %s\n", line.toUtf8().constData());
        }
    }
    QString summary = lines.isEmpty()
        ? QObject::tr("No problems found.")
        : QObject::tr("%1 error(s), %2 warning(s):\n\n%3")
              .arg(errors)
              .arg(warnings)
              .arg(lines.mid(0, 30).join(QLatin1Char('\n')));
    QMessageBox::information(Gui::getMainWindow(), QObject::tr("PMI check"), summary);
}

bool CmdPMICheck::isActive()
{
    return haveDocument(this);
}

// ---- PMI view ----

DEF_STD_CMD_A(CmdPMIQuery)

CmdPMIQuery::CmdPMIQuery()
    : Command("PMI_Query")
{
    sAppModule = "PMI";
    sGroup = QT_TR_NOOP("PMI");
    sMenuText = QT_TR_NOOP("What applies");
    sToolTipText = QT_TR_NOOP("Pick a face: list the annotations on it and the tolerances that "
                              "cite a datum on it");
    sWhatsThis = "PMI_Query";
    sStatusTip = sToolTipText;
    sPixmap = "PMI_Query";
}

void CmdPMIQuery::activated(int)
{
    if (Gui::Control().activeDialog()) {
        return;
    }
    Gui::Control().showDialog(new PMIGui::TaskDlgQuery);
}

bool CmdPMIQuery::isActive()
{
    return haveDocument(this) && !Gui::Control().activeDialog();
}

// ---- PMI_SelectAttached ----

namespace
{
/// Whether \a sub names a face, an edge or a point, and not an object
bool namesElement(const char* sub)
{
    const char* element = sub ? Data::findElementName(sub) : nullptr;
    return element && *element;
}

/// The annotation a selection is of, or null
PMI::Callout* calloutOf(const Gui::SelectionSingleton::SelObj& sel)
{
    if (!sel.pObject || namesElement(sel.SubName)) {
        return nullptr;
    }
    const bool through = sel.SubName && *sel.SubName;
    return freecad_cast<PMI::Callout*>(through ? sel.pObject->getSubObject(sel.SubName)
                                               : sel.pObject);
}
}  // namespace

DEF_STD_CMD_A(CmdPMISelectAttached)

CmdPMISelectAttached::CmdPMISelectAttached()
    : Command("PMI_SelectAttached")
{
    sAppModule = "PMI";
    sGroup = QT_TR_NOOP("PMI");
    sMenuText = QT_TR_NOOP("Select attached");
    sToolTipText = QT_TR_NOOP("Select the annotations attached to the selected faces, edges or "
                              "points. With annotations selected, select the geometry they are "
                              "attached to");
    sWhatsThis = "PMI_SelectAttached";
    sStatusTip = sToolTipText;
    sPixmap = "PMI_SelectAttached";
}

void CmdPMISelectAttached::activated(int)
{
    // What to select, each once: an annotation by itself, an element through
    // the Body whose solid has it
    using Item = std::pair<App::DocumentObject*, std::string>;
    std::vector<Item> found;
    auto add = [&found](App::DocumentObject* obj, const std::string& sub) {
        Item item(obj, sub);
        if (std::find(found.begin(), found.end(), item) == found.end()) {
            found.push_back(item);
        }
    };
    // Of a selection of both kinds, the kind picked last decides
    const auto picked = Gui::Selection().getCompleteSelection(Gui::ResolveMode::NoResolve);
    bool fromCallouts = false;
    for (auto& sel : picked) {
        if (calloutOf(sel)) {
            fromCallouts = true;
        }
        else if (namesElement(sel.SubName)) {
            fromCallouts = false;
        }
    }
    for (auto& sel : picked) {
        auto callout = calloutOf(sel);
        if ((callout != nullptr) != fromCallouts) {
            continue;
        }
        if (callout) {
            for (auto ref : PMI::Api::referencesOf(callout)) {
                // Its names lead to nothing, or to something else
                if (ref->getState() == PMI::Annotation::Broken) {
                    continue;
                }
                const auto& solids = ref->references().getValues();
                const auto subs = ref->references().getSubValues(false);
                for (std::size_t i = 0; i < solids.size() && i < subs.size(); ++i) {
                    if (!solids[i]) {
                        continue;
                    }
                    const std::string element = Data::oldElementName(subs[i].c_str());
                    if (auto body = Part::BodyBase::findBodyOf(solids[i])) {
                        add(body, element.empty() ? element
                                                  : std::string(solids[i]->getNameInDocument())
                                    + "." + element);
                    }
                    else {
                        add(solids[i], element);
                    }
                }
            }
            continue;
        }
        App::DocumentObject* solid = nullptr;
        std::string element, why;
        if (!sel.pObject || !namesElement(sel.SubName)
            || !PMI::Api::solidReference(sel.pObject, sel.SubName, solid, element, why)) {
            continue;
        }
        for (auto& a : PMI::Api::query(solid, element)) {
            // Those on it: neither those on the whole part, nor a tolerance
            // that cites a datum on it. "What applies" lists them all
            if (a.how == "on") {
                add(a.callout, std::string());
            }
        }
    }
    if (found.empty()) {
        Gui::getMainWindow()->showMessage(
            QObject::tr("Nothing is attached to what is selected."), 5000);
        return;
    }
    std::vector<std::pair<App::DocumentObjectT, std::string>> items;
    for (auto& [obj, sub] : found) {
        items.emplace_back(App::DocumentObjectT(obj), sub);
    }
    Gui::Selection().clearSelection();
    for (auto& [obj, sub] : items) {
        Gui::Selection().addSelection(obj.getDocumentName().c_str(), obj.getObjectName().c_str(),
                                      sub.empty() ? nullptr : sub.c_str());
    }
}

bool CmdPMISelectAttached::isActive()
{
    if (!haveDocument(this)) {
        return false;
    }
    for (auto& sel : Gui::Selection().getCompleteSelection(Gui::ResolveMode::NoResolve)) {
        if (namesElement(sel.SubName) || calloutOf(sel)) {
            return true;
        }
    }
    return false;
}

// ---- PMI_View ----

DEF_STD_CMD_A(CmdPMIView)

CmdPMIView::CmdPMIView()
    : Command("PMI_View")
{
    sAppModule = "PMI";
    sGroup = QT_TR_NOOP("PMI");
    sMenuText = QT_TR_NOOP("PMI view");
    sToolTipText = QT_TR_NOOP("A saved look at the part that shows only its own annotations, "
                              "and becomes a view of a drawing. Made from the 3D view as it "
                              "is turned now, with the annotations selected, or else those "
                              "that face you and are in no PMI view yet; what is annotated while it is active joins it. "
                              "Double-click it to activate it or let it go.");
    sWhatsThis = "PMI_View";
    sStatusTip = sToolTipText;
    sPixmap = "PMI_View";
}

namespace
{
/// The part an object picked belongs to, for its annotations: its Body, or
/// itself where it is a shape with a solid; else null
App::DocumentObject* partOf(App::DocumentObject* obj)
{
    if (!obj) {
        return nullptr;
    }
    if (obj->isDerivedFrom<Part::BodyBase>()) {
        return obj;
    }
    if (auto body = Part::BodyBase::findBodyOf(obj)) {
        return body;
    }
    auto shape = freecad_cast<Part::Feature*>(obj);
    return shape && shape->Shape.getShape().hasSubShape(TopAbs_SOLID) ? obj : nullptr;
}

/// The only part of a document: its one Body, or without any its one shape
/// with a solid that stands by itself; null where there are more
App::DocumentObject* onlyPart(App::Document* doc)
{
    std::vector<App::DocumentObject*> bodies, shapes;
    for (auto obj : doc->getObjects()) {
        if (obj->isDerivedFrom<Part::BodyBase>()) {
            bodies.push_back(obj);
        }
        else if (partOf(obj) == obj && obj->getInList().empty()) {
            shapes.push_back(obj);
        }
    }
    const auto& parts = bodies.empty() ? shapes : bodies;
    return parts.size() == 1 ? parts.front() : nullptr;
}
}  // namespace

void CmdPMIView::activated(int)
{
    auto gdoc = getActiveGuiDocument();
    auto mdi = gdoc ? qobject_cast<Gui::View3DInventor*>(gdoc->getActiveView()) : nullptr;
    if (!mdi) {
        return;
    }
    // Whose view it is: the set of what is selected, the part picked, the
    // active Body, or the document's only part
    App::DocumentObject* set = nullptr;
    App::DocumentObject* part = nullptr;
    std::vector<PMI::Callout*> chosen;
    for (auto& sel : Gui::Selection().getSelectionEx()) {
        auto obj = sel.getObject();
        App::DocumentObject* of = nullptr;
        if (obj && obj->isDerivedFrom<PMI::AnnotationSet>()) {
            of = obj;
        }
        else if (auto anno = freecad_cast<PMI::Annotation*>(obj)) {
            of = anno->getSet();
        }
        else if (!part) {
            part = partOf(obj);
        }
        if (of && !set) {
            set = of;
        }
        auto callout = freecad_cast<PMI::Callout*>(obj);
        if (callout && of == set) {
            chosen.push_back(callout);
        }
    }
    if (!set && !part) {
        part = mdi->getActiveObject<App::DocumentObject*>("pdbody");
    }
    if (!set && !part) {
        auto sets = gdoc->getDocument()->getObjectsOfType(PMI::AnnotationSet::getClassTypeId());
        if (sets.size() == 1) {
            set = sets.front();
        }
        else if (sets.empty()) {
            part = onlyPart(gdoc->getDocument());
        }
    }
    if (!set && !part) {
        QMessageBox::information(Gui::getMainWindow(), QObject::tr("PMI view"),
                                 QObject::tr("Select the part it is to be a view of, or some of "
                                             "its annotations, first."));
        return;
    }
    auto shownSet = freecad_cast<PMI::AnnotationSet*>(set);
    App::DocumentObject* of = shownSet ? shownSet->getPart() : part;
    const Base::Placement own = of ? PMI::Api::space(of) : Base::Placement();
    Base::Placement seen = own;
    if (of && !PMIGui::ViewProviderView::whereSeen(mdi, of, seen)) {
        seen = own;
    }

    SoCamera* cam = mdi->getViewer()->getSoRenderManager()->getCamera();
    SbRotation rot = cam->orientation.getValue();
    float q0, q1, q2, q3;
    rot.getValue(q0, q1, q2, q3);
    SbVec3f z;
    rot.multVec(SbVec3f(0, 0, 1), z);
    SbVec3f target = cam->position.getValue() - z * cam->focalDistance.getValue();
    bool ortho = cam->isOfType(SoOrthographicCamera::getClassTypeId());

    openCommand(QT_TRANSLATE_NOOP("Command", "PMI view"));
    doCommand(Doc, "import PMI");
    if (set) {
        doCommand(Doc, "_set = %s", Gui::Command::getObjectCmd(set).c_str());
    }
    else {
        doCommand(Doc, "_set = PMI.getSet(%s)", Gui::Command::getObjectCmd(part).c_str());
    }
    addToSet(this, "View", "PMIView");
    // Numbered as its name is
    doCommand(Doc, "_obj.Label = _obj.Name.replace('PMIView', 'PMI View')");
    doCommand(Doc,
              "_obj.Camera = App.Placement(App.Vector(%.9g, %.9g, %.9g), "
              "App.Rotation(%.9g, %.9g, %.9g, %.9g))",
              target[0], target[1], target[2], q0, q1, q2, q3);
    if (ortho) {
        doCommand(Doc, "_obj.Height = %.9g",
                  static_cast<SoOrthographicCamera*>(cam)->height.getValue());
    }
    else if (cam->isOfType(SoPerspectiveCamera::getClassTypeId())) {
        // The height seen at the focal distance, as the view gives it back
        // (none was kept: shown again, it was fitted to the whole model)
        auto persp = static_cast<SoPerspectiveCamera*>(cam);
        double height = 2.0 * cam->focalDistance.getValue()
            * std::tan(persp->heightAngle.getValue() / 2.0);
        doCommand(Doc, "_obj.Perspective = True");
        doCommand(Doc, "_obj.Height = %.9g", height);
    }
    else {
        doCommand(Doc, "_obj.Perspective = True");
    }
    if (!seen.isSame(own, 1e-7)) {
        PMIGui::ViewProviderView::writeSeenAt("_obj", &seen);
    }
    // From a slant it gives its plane to nothing: what is made in it lies as
    // it would without it, and shows so in every other view
    const Base::Rotation toPart = of
        ? (seen * own.inverse() * App::GeoFeature::getGlobalPlacement(of)).getRotation().inverse()
        : Base::Rotation();
    const Base::Vector3d toward = toPart.multVec(Base::Vector3d(z[0], z[1], z[2]));
    if (std::max({std::fabs(toward.x), std::fabs(toward.y), std::fabs(toward.z)}) < 1 - 1e-6) {
        doCommand(Doc, "_obj.AnnotationPlane = False");
    }
    // With what is selected; else with what faces the reader and is in no
    // view yet: one in two views is hidden by neither's eye alone, and the
    // first view's did nothing any more (register 1256)
    if (chosen.empty()) {
        doCommand(Doc, "PMI.show(_obj, [a for a in PMI.facing(_obj) if not a.Views])");
    }
    else {
        std::string names;
        for (auto callout : chosen) {
            names += (names.empty() ? "" : ", ") + Gui::Command::getObjectCmd(callout);
        }
        doCommand(Doc, "PMI.show(_obj, [%s])", names.c_str());
    }
    doCommand(Doc, "_set.Document.recompute()");
    commitCommand();
    doCommand(Gui, "Gui.ActiveDocument.ActiveView.setActiveObject('%s', _obj)",
              PMIGui::PMIVIEWKEY);

    // What is in it, and how the rest gets there
    auto made = freecad_cast<PMI::View*>(PMIGui::ViewProviderView::active(gdoc->getDocument()));
    auto madeOf = made ? made->getSet() : nullptr;
    if (!madeOf) {
        return;
    }
    int all = 0;
    for (auto obj : madeOf->Group.getValues()) {
        all += obj && obj->isDerivedFrom<PMI::Callout>() ? 1 : 0;
    }
    const int in = int(made->members().size());
    // Those that face it and were left to the views they are in
    const int others = chosen.empty() ? int(PMI::Api::facing(made).size()) - in : 0;
    const QString name = QString::fromUtf8(made->Label.getValue());
    QString text;
    if (!all) {
        text = QObject::tr("%1 has no annotation yet: those you make now are shown in it.")
                   .arg(name);
    }
    else if (!in && others > 0) {
        text = others == 1
            ? QObject::tr("%1 is empty: the annotation that faces you is in another PMI view. To "
                          "have it in this one too, right-click it and choose %1 under PMI views.")
                  .arg(name)
            : QObject::tr("%1 is empty: the %2 annotations that face you are in other PMI views. "
                          "To have one in this one too, right-click it and choose %1 under PMI "
                          "views.")
                  .arg(name)
                  .arg(others);
    }
    else if (!in) {
        text = QObject::tr("%1 is empty: none of the part's %2 annotations faces you. To put one "
                           "in it, right-click the annotation and choose it under PMI views.")
                   .arg(name)
                   .arg(all);
    }
    else if (others > 0) {
        text = QObject::tr("%1 shows %2 of the part's %3 annotations: those that face you and are "
                           "in no other PMI view. To put another in it, right-click the "
                           "annotation and choose it under PMI views.")
                   .arg(name)
                   .arg(in)
                   .arg(all);
    }
    else if (chosen.empty()) {
        text = QObject::tr("%1 shows %2 of the part's %3 annotations: those that face you. To put "
                           "another in it, right-click the annotation and choose it under PMI "
                           "views.")
                   .arg(name)
                   .arg(in)
                   .arg(all);
    }
    else {
        text = QObject::tr("%1 shows the %2 selected of the part's %3 annotations.")
                   .arg(name)
                   .arg(in)
                   .arg(all);
    }
    Gui::TranslatedNotification(gdoc->getDocument(), QObject::tr("PMI view"),
                                text + QLatin1Char('\n'));
}

bool CmdPMIView::isActive()
{
    return haveDocument(this);
}

DEF_STD_CMD_A(CmdPMIViewNewWindow)

CmdPMIViewNewWindow::CmdPMIViewNewWindow()
    : Command("PMI_ViewNewWindow")
{
    sAppModule = "PMI";
    sGroup = QT_TR_NOOP("PMI");
    sMenuText = QT_TR_NOOP("Show in new 3D view");
    sToolTipText = QT_TR_NOOP("Make the selected PMI view active in a new 3D view of the "
                              "document, beside the views there are: each 3D view shows a PMI "
                              "view of its own");
    sWhatsThis = "PMI_ViewNewWindow";
    sStatusTip = sToolTipText;
    sPixmap = "PMI_View";
}

namespace
{
PMIGui::ViewProviderView* selectedView()
{
    for (auto& sel : Gui::Selection().getSelectionEx()) {
        auto obj = sel.getObject();
        if (obj && obj->isDerivedFrom<PMI::View>()) {
            return freecad_cast<PMIGui::ViewProviderView*>(
                Gui::Application::Instance->getViewProvider(obj));
        }
    }
    return nullptr;
}
}  // namespace

void CmdPMIViewNewWindow::activated(int)
{
    if (auto vp = selectedView()) {
        vp->showInNewView();
    }
}

bool CmdPMIViewNewWindow::isActive()
{
    return selectedView() != nullptr;
}

void CreatePMICommands()
{
    Gui::CommandManager& mgr = Gui::Application::Instance->commandManager();
    mgr.addCommand(new CmdPMIDatum());
    mgr.addCommand(new CmdPMIDatumTarget());
    mgr.addCommand(new CmdPMIGeometricTolerance());
    mgr.addCommand(new CmdPMIDimension());
    mgr.addCommand(new CmdPMINote());
    mgr.addCommand(new CmdPMIReattach());
    mgr.addCommand(new CmdPMIView());
    mgr.addCommand(new CmdPMIViewNewWindow());
    mgr.addCommand(new CmdPMICheck());
    mgr.addCommand(new CmdPMIQuery());
    mgr.addCommand(new CmdPMISelectAttached());
}
