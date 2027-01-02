/******************************************************************************
 *   Copyright (c) 2012 Jan Rheinländer <jrheinlaender@users.sourceforge.net> *
 *                                                                            *
 *   This file is part of the FreeCAD CAx development system.                 *
 *                                                                            *
 *   This library is free software; you can redistribute it and/or            *
 *   modify it under the terms of the GNU Library General Public              *
 *   License as published by the Free Software Foundation; either             *
 *   version 2 of the License, or (at your option) any later version.         *
 *                                                                            *
 *   This library  is distributed in the hope that it will be useful,         *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of           *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the            *
 *   GNU Library General Public License for more details.                     *
 *                                                                            *
 *   You should have received a copy of the GNU Library General Public        *
 *   License along with this library; see the file COPYING.LIB. If not,       *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,            *
 *   Suite 330, Boston, MA  02111-1307, USA                                   *
 *                                                                            *
 ******************************************************************************/

#include "PreCompiled.h"

#ifndef _PreComp_
# include <QListWidget>
# include <QAction>
# include <QCheckBox>
# include <QSplitter>
# include <QHeaderView>
# include <QHBoxLayout>
# include <QGridLayout>
# include <TopoDS_Shape.hxx>
# include <TopoDS_Face.hxx>
# include <TopoDS.hxx>
# include <BRepAdaptor_Surface.hxx>
# include <BRepBndLib.hxx>
# include <Bnd_Box.hxx>
# include <TopLoc_Location.hxx>
# include <QTimer>
# include <QTreeWidget>
#endif

#include <QScrollBar>
#include <map>
#include <set>
#include <boost/algorithm/string/predicate.hpp>

#include <Base/Console.h>
#include <Base/ExceptionSafeCall.h>
#include <Base/Tools.h>
#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/Origin.h>
#include <App/MappedElement.h>
#include <Gui/Application.h>
#include <Gui/Document.h>
#include <Gui/EditSteps.h>
#include <Gui/BitmapFactory.h>
#include <Gui/ViewProvider.h>
#include <Gui/Selection.h>
#include <Gui/Command.h>
#include <Gui/ViewParams.h>
#include <Gui/DlgPropertyLink.h>
#include <Gui/Placement.h>
#include <Gui/WaitCursor.h>
#include <Gui/WidgetBlinker.h>
#include <Gui/MetaTypes.h>
#include <Gui/Tools.h>

#include <Mod/Part/Gui/PartParams.h>
#include <Mod/Part/App/SubShapeBinder.h>
#include <Mod/PartDesign/App/FeatureTransformed.h>
#include <Mod/PartDesign/App/Body.h>
#include <Mod/PartDesign/App/FeatureAddSub.h>
#include <Mod/PartDesign/App/FeatureTransformed.h>

#include "TaskTransformedParameters.h"
#include "TaskMultiTransformParameters.h"
#include "ReferenceSelection.h"
#include <App/ElementNamingUtils.h>
#include "Utils.h"

namespace sp = std::placeholders;

namespace {

/// The originals of  pattern in its own frame, as execute() takes them:
/// what its transformations move. Located, not copied -- only where they
/// are is wanted, and Scaled's centre of mass.
std::vector<Part::TopoShape> originalsInFrame(const PartDesign::Transformed* pattern)
{
    std::vector<Part::TopoShape> shapes;
    const gp_Trsf placementInv =
        Part::TopoShape::convert(pattern->Placement.getValue().toMatrix()).Inverted();
    const gp_Trsf offset = Part::TopoShape::convert(pattern->TransformOffset.getValue().toMatrix());
    std::set<App::DocumentObject*> seen;
    for (auto obj : pattern->OriginalSubs.getValues()) {
        if (!obj || !seen.insert(obj).second)
            continue;
        auto addsub = Base::freecad_dynamic_cast<PartDesign::FeatureAddSub>(obj);
        if (addsub && pattern->SubTransform.getValue()) {
            if (addsub->Suppress.getValue())
                continue;
            std::vector<std::pair<Part::TopoShape, PartDesign::FeatureAddSub::Type>> addsubshapes;
            addsub->getAddSubShape(addsubshapes);
            const gp_Trsf trsf = offset.Multiplied(
                placementInv.Multiplied(addsub->getLocation().Transformation()));
            for (auto& v : addsubshapes) {
                if (!v.first.isNull())
                    shapes.emplace_back(v.first.getShape().Moved(TopLoc_Location(trsf)));
            }
            continue;
        }
        if (auto feature = Base::freecad_dynamic_cast<Part::Feature>(obj)) {
            // a copy: a reference into getShape()'s TopoShape dangles
            const TopoDS_Shape shape = feature->Shape.getShape().getShape();
            if (!shape.IsNull())
                shapes.emplace_back(shape.Moved(TopLoc_Location(placementInv.Multiplied(offset))));
        }
    }
    return shapes;
}

} // namespace

FC_LOG_LEVEL_INIT("PartDesign",true,true)

using namespace PartDesignGui;
using namespace Gui;
using namespace Gui::Dialog;

/* TRANSLATOR PartDesignGui::TaskTransformedParameters */

TaskTransformedParameters::TaskTransformedParameters(ViewProviderTransformed *TransformedView, QWidget *parent)
    : TaskBox(Gui::BitmapFactory().pixmap(TransformedView->featureIcon().c_str()),
              TransformedView->getMenuName(), true, parent)
    , proxy(nullptr)
    , TransformedView(TransformedView)
    , parentTask(nullptr)
    , insideMultiTransform(false)
    , blockUpdate(false)
{
    Gui::Document* doc = TransformedView->getDocument();
    this->attachDocument(doc);

    onTopEnabled = Gui::ViewParams::getShowSelectionOnTop();
    if(!onTopEnabled)
        Gui::ViewParams::setShowSelectionOnTop(true);
    // Each change a step of its own with PerViewEdit on, so the edit may
    // run beside another view's (docs/HandsOnQueue.md entry 232)
    if (TransformedView->panelOwnsItsSteps())
        steps = new Gui::EditSteps(TransformedView, this);
    // remember initial transaction ID
    App::GetApplication().getActiveTransaction(&transactionID);
    watchRecompute();
}

TaskTransformedParameters::TaskTransformedParameters(TaskMultiTransformParameters *parentTask)
    : TaskBox(QPixmap(), tr(""), true, parentTask),
      proxy(nullptr),
      TransformedView(nullptr),
      parentTask(parentTask),
      insideMultiTransform(true),
      blockUpdate(false)
{
    selectionMode = none;
    watchRecompute();
}

void TaskTransformedParameters::watchRecompute()
{
    // An original edited elsewhere -- in the property view, the console, or
    // in another document the originals come from -- moves the instances
    // and what the labels measure, and only a recompute says so. Every
    // recompute, of the document or of one feature, tells of each object.
    connRecomputedObject = App::GetApplication().signalRecomputedObject.connect(
        [this](const App::Document&, const App::DocumentObject&) {
            // Once, after the recompute: the view providers have the new
            // shapes then
            if (onViewRefreshPending)
                return;
            onViewRefreshPending = true;
            QTimer::singleShot(0, this, [this]() {
                onViewRefreshPending = false;
                if (!insideMultiTransform)
                    updateInstanceMarkers();
                updateLabels();
            });
        });
}

TaskTransformedParameters::~TaskTransformedParameters()
{
    // make sure to remove selection gate in all cases
    Gui::Selection().rmvSelectionGate();

    if(!onTopEnabled)
        Gui::ViewParams::setShowSelectionOnTop(false);
}

void TaskTransformedParameters::slotDeletedObject(const Gui::ViewProviderDocumentObject& Obj)
{
    if (TransformedView == &Obj)
        TransformedView = nullptr;
}

void TaskTransformedParameters::slotUndoDocument(const Gui::Document& Doc)
{
    if (TransformedView && TransformedView->getDocument() == &Doc)
        refreshAfterUndo();
}

void TaskTransformedParameters::slotRedoDocument(const Gui::Document& Doc)
{
    if (TransformedView && TransformedView->getDocument() == &Doc)
        refreshAfterUndo();
}

void TaskTransformedParameters::slotDeleteDocument(const Gui::Document& Doc)
{
    // The view providers go with the document, telling nobody, and the
    // panel is deleted after them: its destructor must not reach the feature
    if (TransformedView && TransformedView->getDocument() == &Doc)
        TransformedView = nullptr;
}

void TaskTransformedParameters::refreshAfterUndo()
{
    refresh();
    // The edit's transaction went with the undo, and an editor sets its
    // property before it asks for one: what follows is still the edit's.
    // Not with steps of its own: there is none to keep, and the undo may be
    // another view's
    if (!ownsItsSteps())
        setupTransaction();
}

bool TaskTransformedParameters::isViewUpdated() const
{
    return (blockUpdate == false);
}

int TaskTransformedParameters::getUpdateViewTimeout() const
{
    return 500;
}

void TaskTransformedParameters::onUpdateViewTimer()
{
    if (!blockUpdate) {
        // With steps of its own the recompute opens none: what it writes is
        // an implicit step, undone with the change it follows
        // (docs/TransactionLogJournal.md sec 33.4), not a step of its own
        if (!ownsItsSteps())
            setupTransaction();
        recomputeFeature();
    }
}

void TaskTransformedParameters::kickUpdateViewTimer() const
{
    if (updateViewTimer) {
        PartDesign::Transformed* pcTransformed = getObject();
        int interval = PartGui::PartParams::getEditRecomputeWait();
        if (pcTransformed && pcTransformed->isRecomputePaused())
            interval /= 3;
        updateViewTimer->start(interval);
    } else if (parentTask)
        parentTask->kickUpdateViewTimer();
}

void TaskTransformedParameters::originalSelectionChanged()
{
    std::vector<App::DocumentObject*> objs;
    std::vector<std::string> subs;
    for(auto &link : linkEditor->currentLinks()) {
        objs.push_back(link.getObject());
        subs.push_back(link.getSubName());
    }

    PartDesign::Transformed* pcTransformed = getObject();
    setupTransaction();
    pcTransformed->OriginalSubs.setValues(std::move(objs),std::move(subs));
    recomputeFeature();
}

Gui::EditSteps *TaskTransformedParameters::editSteps() const
{
    return parentTask ? parentTask->editSteps() : steps;
}

bool TaskTransformedParameters::ownsItsSteps() const
{
    auto s = editSteps();
    return s && s->isOn();
}

void TaskTransformedParameters::setupTransaction()
{
    // A step of its own: the event's, or one for a change made outside an
    // event of the edit's -- the update timer's
    if (ownsItsSteps()) {
        editSteps()->step();
        return;
    }
    if (!isEnabledTransaction())
        return;

    auto obj = getObject();
    if (!obj)
        return;

    int tid = 0;
    const char *name = App::GetApplication().getActiveTransaction(&tid);
    if(tid && tid == transactionID)
        return;

    std::string n("Edit ");
    n += getObject()->getNameInDocument();
    if(!name || n!=name)
        tid = App::GetApplication().setActiveTransaction(n.c_str());

    if(!transactionID)
        transactionID = tid;
}

void TaskTransformedParameters::setEnabledTransaction(bool on)
{
    enableTransaction = on;
}

bool TaskTransformedParameters::isEnabledTransaction() const
{
    return enableTransaction;
}

void TaskTransformedParameters::setupBaseUI() {
    if(!TransformedView || !proxy)
        return;

    updateViewTimer = new QTimer(this);
    updateViewTimer->setSingleShot(true);
    Base::connect(updateViewTimer, &QTimer::timeout,
            this, &TaskTransformedParameters::onUpdateViewTimer);

    instanceMarkers = std::make_unique<Gui::PatternInstanceMarkers>();
    connect(instanceMarkers.get(), &Gui::PatternInstanceMarkers::toggleRequested,
            this, &TaskTransformedParameters::onInstanceToggled);
    // Once the edit has started: the panel is built while it starts, before
    // the view it runs in is recorded
    QTimer::singleShot(0, this, [this]() {
        updateInstanceMarkers();
    });
    
    // remembers the initial transaction ID
    App::GetApplication().getActiveTransaction(&transactionID);

    connMessage = TransformedView->signalDiagnosis.connect(
            std::bind(&TaskTransformedParameters::slotDiagnosis, this,sp::_1));
    labelMessage = new QLabel(this);
    labelMessage->hide();
    labelMessage->setWordWrap(true);

    linkEditor = new DlgPropertyLink(this, DlgPropertyLink::NoButton
                                          |DlgPropertyLink::NoSearchBox
                                          |DlgPropertyLink::NoTypeFilter
                                          |DlgPropertyLink::NoSubObject
                                          |DlgPropertyLink::AllowSubElement);
    auto treeWidget = linkEditor->treeWidget();
    if(treeWidget && treeWidget->header()) {
        treeWidget->header()->setToolTip(
                tr("Select one or more objects as the base for transformation.\n"
                   "Or Leave it unselected to transform the previous feature.\n\n"
                   "Click item in 'Object' column to make selection in both the\n"
                   "feature list and 3D view.\n\n"
                   "Click item in 'Element' column to make selection only in 3D\n"
                   "view without changing the feature list.\n\n"
                   "Element (Face) selection is only effecitive for features with\n"
                   "multiple solids."));
    }

    linkEditor->setElementFilter([](const App::SubObjectT &sobj, std::string &element) {
        if(!boost::starts_with(element, "Face")) {
            element.clear();
        } else {
            auto feature = Base::freecad_dynamic_cast<PartDesign::Feature>(sobj.getSubObject());
            if(!feature || feature->Shape.getShape().countSubShapes("Solid") <= 1)
                element.clear();
        }
        return false;
    });

    checkBoxSubTransform = new QCheckBox(this);
    checkBoxSubTransform->setText(tr("Transform sub-feature"));
    checkBoxSubTransform->setToolTip(tr("Check this option to transform individual sub-features,\n"
                                        "or else, transform the entire history up till the selected base."));
    checkBoxSubTransform->setChecked(getObject()->SubTransform.getValue());

    checkBoxOffsetBaseFeature = new QCheckBox(this);
    checkBoxOffsetBaseFeature->setText(tr("Offset base feature"));
    checkBoxOffsetBaseFeature->setToolTip(tr("Check this option to apply transform offset to base feature if possible"));
    checkBoxOffsetBaseFeature->setChecked(getObject()->OffsetBaseFeature.getValue());

    checkBoxParallel = new QCheckBox(this);
    checkBoxParallel->setText(tr("Operate in parallel"));
    checkBoxParallel->setToolTip(
            tr("Check this option to perform boolean operation on pattern in\n"
               "parallel. Note that this may fail if the pattern shape contains\n"
               "overlap. Uncheck this option to perform operation in sequence."));
    checkBoxParallel->setChecked(getObject()->ParallelTransform.getValue());

    checkBoxNewSolid = new QCheckBox(this);
    checkBoxNewSolid->setText(tr("New shape"));
    checkBoxNewSolid->setToolTip(tr("Make a new shape using the resulting pattern shape"));
    checkBoxNewSolid->setChecked(getObject()->NewSolid.getValue());

    checkBoxHideBase = new QCheckBox(this);
    checkBoxHideBase->setText(tr("Hide base feature"));
    checkBoxHideBase->setToolTip(tr("Hide base feature and leave only the transformed ones"));
    checkBoxHideBase->setChecked(getObject()->HideBaseFeature.getValue());

    auto layout = qobject_cast<QBoxLayout*>(proxy->layout());
    assert(layout);

    auto grid = PartDesignGui::addTaskCheckBox(TransformedView, proxy);
    grid->addWidget(checkBoxNewSolid, 2, 0);
    grid->addWidget(checkBoxSubTransform, 2, 1);
    grid->addWidget(checkBoxParallel, 3, 0);
    grid->addWidget(checkBoxOffsetBaseFeature, 3, 1);
    grid->addWidget(checkBoxHideBase, 4, 0, 1, 2);

    splitter = new QSplitter(Qt::Vertical, this);
    splitter->addWidget(labelMessage);
    splitter->addWidget(linkEditor);
    splitter->addWidget(proxy);
    // The form's least height is its layout's, whatever is shown in it. A
    // minimum set here stood in for that: 150 px for a Linear pattern that
    // needs 480, so the panel said it had room enough, nothing scrolled, and
    // the fields of its two directions were squeezed to nothing (register 936)
    splitter->setStretchFactor(splitter->indexOf(linkEditor), 1);
    splitter->setStretchFactor(splitter->indexOf(proxy), 0);

    this->groupLayout()->addWidget(splitter);

    auto topView = getTopTransformedView();
    auto editDoc = Gui::Application::Instance->editDocumentOf(
        topView ? topView->getObject() : nullptr);
    if(editDoc) {
        ViewProviderDocumentObject *editVp = nullptr;
        std::string subname;
        editDoc->getInEdit(&editVp,&subname);
        if(editVp) {
            auto sobjs = editVp->getObject()->getSubObjectList(subname.c_str());
            while(sobjs.size()) {
                if(Base::freecad_dynamic_cast<PartDesign::Body>(sobjs.back()))
                    break;
                sobjs.pop_back();
            }
            if(sobjs.size()) {
                std::ostringstream ss;
                for(size_t i=1;i<sobjs.size();++i)
                    ss << sobjs[i]->getNameInDocument() << ".";
                linkEditor->setContext(App::SubObjectT(sobjs.front(), ss.str().c_str()));
            }
        }
    }

    PartDesign::Transformed* pcTransformed = getObject();
    auto body = PartDesign::Body::findBodyOf(pcTransformed);
    if(body) {
        std::vector<App::DocumentObjectT> objs;
        for(auto child : body->Group.getValues()) {
            if (child == pcTransformed)
                continue;
            if(child->isDerivedFrom(PartDesign::Transformed::getClassTypeId())) {
                if (static_cast<PartDesign::Transformed*>(child)->getBaseObject(true))
                    objs.emplace_back(child);
                continue;
            }
            if(child->isDerivedFrom(PartDesign::Feature::getClassTypeId())
                    || child->isDerivedFrom(Part::SubShapeBinder::getClassTypeId())
                    || child->isDerivedFrom(Part::Part2DObject::getClassTypeId()))
                objs.emplace_back(child);
        }
        linkEditor->setInitObjects(std::move(objs));
    }

    auto values = pcTransformed->OriginalSubs.getValues();
    auto itValue = values.begin();
    const auto &shadows = pcTransformed->OriginalSubs.getShadowSubs();
    auto itShadow = shadows.begin();
    PartDesign::Feature *feat = 0;
    auto subs = pcTransformed->OriginalSubs.getSubValues(false);
    bool touched = false;
    // An element that is gone, by what answers for it by its name's
    // history: all that do, in its place -- a face cut in two is its two
    // parts. Kept to be shown (ruled 2026-11-11: not taken silently; the
    // first that answered was taken before).
    std::map<App::DocumentObject*, std::set<std::string>> used;
    {
        auto it = values.begin();
        for (const auto &shadow : shadows) {
            used[*it].insert(shadow.first);
            used[*it].insert(shadow.second);
            ++it;
        }
    }
    std::vector<App::DocumentObject*> newValues;
    std::vector<std::string> newSubs;
    for(auto &sub : subs) {
        auto obj = *itValue++;
        const auto &shadow = *itShadow++;
        if(feat!=obj)
            feat = Base::freecad_dynamic_cast<PartDesign::Feature>(obj);
        std::vector<std::string> answers;
        bool related = false;
        int several = 0;
        if(feat && shadow.first.size()) {
            try {
                feat->Shape.getShape().getSubShape(shadow.first.c_str());
            }catch(...) {
                answers = PartDesignGui::refoundAnswers(obj, shadow.first, used[obj], false,
                                                        &related, &several);
                if(answers.empty())
                    sub = shadow.first; // use new style name for future guessing
            }
        }
        std::string was = shadow.second;
        if (boost::starts_with(was, Data::missingPrefix()))
            was.erase(0, Data::missingPrefix().size());
        if (answers.empty()) {
            newValues.push_back(obj);
            newSubs.push_back(sub);
            // several could be meant: none taken, and said
            if (several)
                refound.push_back({obj, was, shadow.second, false, related, several});
            continue;
        }
        for (const auto &now : answers) {
            FC_WARN("guess element reference: " << shadow.first << " -> " << now
                    << (related ? " (related, not the same element)" : ""));
            used[obj].insert(now);
            newValues.push_back(obj);
            newSubs.push_back(now);
            refound.push_back({obj, was, now, false, related});
        }
        touched = true;
    }

    // what could not be taken is said in the panel's line too
    if(!touched && !refound.empty())
        slotDiagnosis(QString());

    if(touched) {
        setupTransaction();
        pcTransformed->OriginalSubs.setValues(newValues,newSubs);
        recomputeFeature();
        // said in the panel's line, and selected in the view once the panel
        // is up, unheard by the panel's list of originals
        slotDiagnosis(QString());
        QTimer::singleShot(0, this, [this]() {
            bool blocked = blockSelection(true);
            PartDesignGui::selectRefound(refound);
            blockSelection(blocked);
        });
    }

    linkEditor->init(App::DocumentObjectT(&pcTransformed->OriginalSubs),false);

    // The first to give up its room in a low window: down to its header, four
    // rows and the scroll bar across. Again once the panel is in its place,
    // with the style it has there: an overlay's header is higher
    auto fitList = [this]() {
        auto tree = linkEditor->treeWidget();
        if (!tree || !tree->header() || !linkEditor->layout()) {
            return;
        }
        // What the editor has around the list: its margins, and on macOS a
        // spacing below for its hidden rows, 7 px, by which the list was too
        // low for its fourth row (register 935)
        const int around = linkEditor->layout()->minimumSize().height()
            - std::max(tree->minimumHeight(), tree->minimumSizeHint().height());
        const int row = std::max(tree->sizeHintForRow(0), tree->fontMetrics().height() + 4);
        linkEditor->setMinimumHeight(std::max(0, around) + 2 * tree->frameWidth()
                                     + tree->header()->sizeHint().height() + 4 * row
                                     + tree->horizontalScrollBar()->sizeHint().height());
    };
    fitList();
    QTimer::singleShot(0, this, fitList);

    QMetaObject::connectSlotsByName(this);
    Base::connect(checkBoxSubTransform, &QCheckBox::toggled, this, &TaskTransformedParameters::onChangedSubTransform);
    Base::connect(checkBoxOffsetBaseFeature, &QCheckBox::toggled, this, &TaskTransformedParameters::onChangedOffsetBaseFeature);
    Base::connect(checkBoxParallel, &QCheckBox::toggled, this, &TaskTransformedParameters::onChangedParallelTransform);
    Base::connect(checkBoxNewSolid, &QCheckBox::toggled, this, &TaskTransformedParameters::onChangedNewSolid);
    Base::connect(checkBoxHideBase, &QCheckBox::toggled, this, &TaskTransformedParameters::onChangedHideBase);
    Base::connect(linkEditor, &DlgPropertyLink::linkChanged, this, &TaskTransformedParameters::originalSelectionChanged);
}

std::vector<PartDesignGui::RefoundReference> TaskTransformedParameters::listedRefound() const
{
    std::vector<PartDesignGui::RefoundReference> listed;
    if (auto pcTransformed = getObject()) {
        const auto &objs = pcTransformed->OriginalSubs.getValues();
        const auto &subs = pcTransformed->OriginalSubs.getSubValues();
        for (const auto &found : refound) {
            for (std::size_t i = 0; i < objs.size() && i < subs.size(); ++i) {
                // one of which nothing was taken: while it is still missing
                if (objs[i] == found.object
                        && (subs[i] == found.now
                            || (found.several && Data::hasMissingElement(subs[i].c_str())
                                && boost::ends_with(subs[i], found.was)))) {
                    listed.push_back(found);
                    break;
                }
            }
        }
    }
    return listed;
}

QStringList TaskTransformedParameters::guessedNote() const
{
    return PartDesignGui::refoundSaid(listedRefound());
}

void TaskTransformedParameters::guessMarkChanged()
{
    auto pcTransformed = getObject();
    const char *error = pcTransformed && pcTransformed->isError()
        ? pcTransformed->getStatusString() : nullptr;
    if (PartDesignGui::isGuessedError(error))
        showError();
}

void TaskTransformedParameters::showErrorAtOpen()
{
    // what a recompute of the opening edit said stays: it says more
    if (diagnosis.isEmpty())
        showError();
}

void TaskTransformedParameters::showError()
{
    auto pcTransformed = getObject();
    const char *error = pcTransformed && pcTransformed->isError()
        ? pcTransformed->getStatusString() : nullptr;
    if (error && error[0])
        slotDiagnosis(PartDesignGui::errorLine(error));
}

void TaskTransformedParameters::slotDiagnosis(QString msg)
{
    diagnosis = msg;
    if(labelMessage) {
        // under it, what was found again by name while the feature has it
        // (refound)
        const QString note = PartDesignGui::refoundNote(listedRefound());
        if (!note.isEmpty()) {
            if (!msg.isEmpty())
                msg += QStringLiteral("<br/>");
            msg += QStringLiteral("<font color='%1'>%2</font>")
                    .arg(PartDesignGui::refoundColor().name(), note.toHtmlEscaped());
        }
        if(msg.isEmpty())
            labelMessage->hide();
        else {
            labelMessage->show();
            labelMessage->setText(msg);
        }
    }
}

void TaskTransformedParameters::refresh()
{
    if(TransformedView) {
        auto pcTransformed = static_cast<PartDesign::Transformed*>(TransformedView->getObject());
        if(linkEditor) {
            QSignalBlocker blocker(linkEditor);
            linkEditor->init(App::DocumentObjectT(&pcTransformed->OriginalSubs),false);
        }
        if(checkBoxNewSolid) {
            QSignalBlocker blocker(checkBoxNewSolid);
            checkBoxNewSolid->setChecked(getObject()->NewSolid.getValue());
        }
        if(checkBoxHideBase) {
            QSignalBlocker blocker(checkBoxHideBase);
            checkBoxHideBase->setChecked(getObject()->HideBaseFeature.getValue());
        }
        if(checkBoxSubTransform) {
            QSignalBlocker blocker(checkBoxSubTransform);
            checkBoxSubTransform->setChecked(getObject()->SubTransform.getValue());
        }
        if(checkBoxOffsetBaseFeature) {
            QSignalBlocker blocker(checkBoxOffsetBaseFeature);
            checkBoxOffsetBaseFeature->setChecked(getObject()->OffsetBaseFeature.getValue());
        }
        if(checkBoxParallel) {
            QSignalBlocker blocker(checkBoxParallel);
            checkBoxParallel->setChecked(getObject()->ParallelTransform.getValue());
        }
        if (transformOffsetPlacement)
            transformOffsetPlacement->setPlacement(pcTransformed->TransformOffset.getValue());

    }
    updateUI();
    updateInstanceMarkers();
}

void TaskTransformedParameters::onSelectionChanged(const Gui::SelectionChanges& msg)
{
    if(selectionMode == none && linkEditor)
        linkEditor->selectionChanged(msg);
}

void TaskTransformedParameters::fillAxisCombo(ComboLinks &combolinks,
                                              Part::Part2DObject* sketch)
{
    combolinks.clear();

    //add sketch axes
    if (sketch){
        combolinks.addLink(sketch, "N_Axis",tr("Normal sketch axis"));
        combolinks.addLink(sketch,"V_Axis",tr("Vertical sketch axis"));
        combolinks.addLink(sketch,"H_Axis",tr("Horizontal sketch axis"));
        for (int i=0; i < sketch->getAxisCount(); i++) {
            QString itemText = tr("Construction line %1").arg(i+1);
            std::stringstream sub;
            sub << "Axis" << i;
            combolinks.addLink(sketch,sub.str(),itemText);
        }
    }

    //add part axes
    App::DocumentObject* obj = getObject();
    PartDesign::Body * body = PartDesign::Body::findBodyOf ( obj );

    if (body) {
        try {
            App::Origin* orig = body->getOrigin();
            combolinks.addLink(orig->getX(),"",tr("Base X axis"));
            combolinks.addLink(orig->getY(),"",tr("Base Y axis"));
            combolinks.addLink(orig->getZ(),"",tr("Base Z axis"));
        } catch (const Base::Exception &ex) {
            Base::Console().Error ("%s\n", ex.what() );
        }
    }

    //add "Select reference"
    combolinks.addLink(nullptr,std::string(),tr("Select reference..."));
}

void TaskTransformedParameters::fillPlanesCombo(ComboLinks &combolinks,
                                                Part::Part2DObject* sketch)
{
    combolinks.clear();

    //add sketch axes
    if (sketch){
        combolinks.addLink(sketch,"V_Axis",QObject::tr("Vertical sketch axis"));
        combolinks.addLink(sketch,"H_Axis",QObject::tr("Horizontal sketch axis"));
        for (int i=0; i < sketch->getAxisCount(); i++) {
            QString itemText = tr("Construction line %1").arg(i+1);
            std::stringstream sub;
            sub << "Axis" << i;
            combolinks.addLink(sketch,sub.str(),itemText);
        }
    }

    //add part baseplanes
    App::DocumentObject* obj = getObject();
    PartDesign::Body * body = PartDesign::Body::findBodyOf ( obj );

    if (body) {
        try {
            App::Origin* orig = body->getOrigin();
            combolinks.addLink(orig->getXY(),"",tr("Base XY plane"));
            combolinks.addLink(orig->getYZ(),"",tr("Base YZ plane"));
            combolinks.addLink(orig->getXZ(),"",tr("Base XZ plane"));
        } catch (const Base::Exception &ex) {
            Base::Console().Error ("%s\n", ex.what() );
        }
    }

    //add "Select reference"
    combolinks.addLink(nullptr,std::string(),tr("Select reference..."));
}

void TaskTransformedParameters::recomputeFeature() {
    Gui::WaitCursor cursor;
    getTopTransformedView()->recomputeFeature();
    // After it: a rewritten history moves the pattern to its base's placement
    updateInstanceMarkers();
}

void TaskTransformedParameters::updateInstanceMarkers()
{
    if (insideMultiTransform) {
        if (parentTask)
            static_cast<TaskTransformedParameters*>(parentTask)->updateInstanceMarkers();
        return;
    }
    if (!instanceMarkers)
        return;
    auto vp = getTopTransformedView();
    PartDesign::Transformed* pattern = getTopTransformedObject();
    Gui::ViewerContext* view = vp ? vp->getEditViewer() : nullptr;
    if (!pattern || !view) {
        instanceMarkers->clear();
        return;
    }

    // Each at the middle of the originals, moved as the instance is
    std::vector<Part::TopoShape> originals = originalsInFrame(pattern);
    Bnd_Box box;
    for (const auto& shape : originals)
        BRepBndLib::Add(shape.getShape(), box);
    std::list<gp_Trsf> transformations;
    if (!box.IsVoid()) {
        try {
            transformations = pattern->getTransformations(originals);
        }
        catch (const Base::Exception&) {
        }
        catch (const Standard_Failure&) {
        }
    }
    // One instance is none left out
    if (transformations.size() < 2) {
        instanceMarkers->clear();
        return;
    }
    double xmin, ymin, zmin, xmax, ymax, zmax;
    box.Get(xmin, ymin, zmin, xmax, ymax, zmax);
    const gp_Pnt center((xmin + xmax) / 2.0, (ymin + ymax) / 2.0, (zmin + zmax) / 2.0);
    const Base::Matrix4D& toWorld = vp->getDocument()->getEditingTransform();

    std::vector<Gui::PatternInstanceMarkers::Instance> instances;
    instances.reserve(transformations.size());
    int index = 0;
    for (const gp_Trsf& trsf : transformations) {
        gp_Pnt p = center.Transformed(trsf);
        Gui::PatternInstanceMarkers::Instance instance;
        instance.index = index;
        instance.center = toWorld * Base::Vector3d(p.X(), p.Y(), p.Z());
        instance.suppressed = pattern->isTransformationSuppressed(index);
        instances.push_back(instance);
        ++index;
    }
    instanceMarkers->show(view, instances);
}

void TaskTransformedParameters::onInstanceToggled(int index, bool suppress)
{
    PartDesign::Transformed* pattern = getTopTransformedObject();
    if (!pattern || pattern->isTransformationSuppressed(index) == suppress)
        return;
    setupTransaction();
    pattern->setTransformationSuppressed(index, suppress);
    recomputeFeature();
}

PartDesignGui::ViewProviderTransformed *TaskTransformedParameters::getTopTransformedView(bool silent) const {
    PartDesignGui::ViewProviderTransformed *rv;

    if (insideMultiTransform) {
        rv = parentTask->TransformedView;
    } else {
        rv = TransformedView;
    }

    if(!rv && !silent)
        THROWM(Base::RuntimeError, "No Transformed object")

    return rv;
}

PartDesign::Transformed *TaskTransformedParameters::getTopTransformedObject(bool silent) const {
    auto view = getTopTransformedView(silent);
    if(!view)
        return nullptr;
    App::DocumentObject *transform = view->getObject();
    assert (transform->isDerivedFrom(PartDesign::Transformed::getClassTypeId()));
    return static_cast<PartDesign::Transformed*>(transform);
}

PartDesign::Transformed *TaskTransformedParameters::getObject() const {
    if (insideMultiTransform)
        return parentTask->getSubFeature();
    else if (TransformedView)
        return static_cast<PartDesign::Transformed*>(TransformedView->getObject());
    else
        return nullptr;
}

App::DocumentObject *TaskTransformedParameters::getBaseObject() const {
    PartDesign::Feature* feature = getTopTransformedObject ();
    if (!feature)
        return nullptr;

    // NOTE: getBaseObject() throws if there is no base; shouldn't happen here.
    App::DocumentObject *base = feature->getBaseObject(true);
    if(!base) {
        auto body = feature->getFeatureBody();
        if(body)
            base = body->getPrevSolidFeature(feature);
    }
    return base;
}

App::DocumentObject* TaskTransformedParameters::getSketchObject() const {
    PartDesign::Transformed* feature = getTopTransformedObject();
    return feature ? feature->getSketchObject() : nullptr;
}

void TaskTransformedParameters::blinkWhileSelecting(QComboBox *combo)
{
    if (!blinker)
        blinker = new Gui::WidgetBlinker(this);
    if (blinking && blinking != combo)
        blinker->remove(blinking);
    blinking = combo;
    blinker->add(combo, tr("Selecting"), [this]() {
        exitSelectionMode();
        onPickEscaped();
    });
}

void TaskTransformedParameters::exitSelectionMode()
{
    if (blinker && blinking)
        blinker->remove(blinking);
    blinking = nullptr;
    try {
        selectionMode = none;
        Gui::Selection().rmvSelectionGate();
        Gui::Selection().clearSelection();
    } catch(Base::Exception &e) {
        e.ReportException();
    }
}

void TaskTransformedParameters::addReferenceSelectionGate(bool edge, bool face)
{
    AllowSelectionFlags allow = AllowSelection::PLANAR;
    allow.setFlag(AllowSelection::EDGE, edge);
    allow.setFlag(AllowSelection::FACE, face);
    addReferenceSelectionGate(allow);
}

void TaskTransformedParameters::addReferenceSelectionGate(AllowSelectionFlags allow)
{
    std::unique_ptr<Gui::SelectionFilterGate> gateRefPtr(
            new ReferenceSelection(getBaseObject(), allow));
    std::unique_ptr<Gui::SelectionFilterGate> gateDepPtr(new NoDependentsSelection(getTopTransformedObject()));
    Gui::Selection().addSelectionGate(new CombineSelectionFilterGates(gateRefPtr, gateDepPtr));
}

void TaskTransformedParameters::onChangedSubTransform(bool checked) {
    setupTransaction();
    getObject()->SubTransform.setValue(checked);
    recomputeFeature();
}

void TaskTransformedParameters::onChangedOffsetBaseFeature(bool checked) {
    setupTransaction();
    getObject()->OffsetBaseFeature.setValue(checked);
    recomputeFeature();
}

void TaskTransformedParameters::onChangedParallelTransform(bool checked) {
    setupTransaction();
    getObject()->ParallelTransform.setValue(checked);
    recomputeFeature();
}

void TaskTransformedParameters::onChangedNewSolid(bool checked) {
    setupTransaction();
    getObject()->NewSolid.setValue(checked);
    recomputeFeature();
}

void TaskTransformedParameters::onChangedHideBase(bool checked) {
    setupTransaction();
    getObject()->HideBaseFeature.setValue(checked);
    recomputeFeature();
}

void TaskTransformedParameters::onChangedOffset(const QVariant &data, bool incr, bool)
{
    setupTransaction();
    auto pla = qvariant_cast<Base::Placement>(data);
    if (incr)
        getObject()->TransformOffset.setValue(getObject()->TransformOffset.getValue() * pla);
    else
        getObject()->TransformOffset.setValue(pla);
    kickUpdateViewTimer();
}

void TaskTransformedParameters::onToggledExpansion()
{
    if (this->isGroupVisible())
        exitSelectionMode();
    else
        selectionMode = placement;
}

//**************************************************************************
//**************************************************************************
// TaskDialog
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

TaskDlgTransformedParameters::TaskDlgTransformedParameters(
        ViewProviderTransformed *TransformedView_, TaskTransformedParameters *parameter)
    : TaskDlgFeatureParameters(TransformedView_), parameter(parameter)
{
    assert(vp);

    Content.push_back(parameter);

    auto feat = Base::freecad_dynamic_cast<PartDesign::Transformed>(vp->getObject());
    if (feat) {
        auto widget = new Gui::Dialog::Placement();
        parameter->transformOffsetPlacement = widget;
        widget->showDefaultButtons(false);
        widget->bindObject(&feat->TransformOffset);
        widget->setPlacement(feat->TransformOffset.getValue());
        taskTransformOffset = new Gui::TaskView::TaskBox(QPixmap(), tr("Transform offset"), true, 0);
        taskTransformOffset->groupLayout()->addWidget(widget);

        Content.push_back(taskTransformOffset);
        taskTransformOffset->hideGroupBox();

        Base::connect(widget, &Gui::Dialog::Placement::placementChanged,
                parameter, &TaskTransformedParameters::onChangedOffset);
        Base::connect(taskTransformOffset, &Gui::TaskView::TaskBox::toggledExpansion,
                this, &TaskDlgTransformedParameters::onToggledTaskOffset);
        Base::connect(parameter, &TaskTransformedParameters::toggledExpansion,
                this, &TaskDlgTransformedParameters::onToggledTaskParameters);
    }
}

//==== calls from the TaskView ===============================================================

bool TaskDlgTransformedParameters::accept()
{
    parameter->exitSelectionMode();
    // OK's work a step of its own, as each change was one
    if (parameter->ownsItsSteps())
        parameter->editSteps()->step();
    // the values are set already; this records them in the Python console
    parameter->apply();

    // Continue (usually in virtual method accept())
    return TaskDlgFeatureParameters::accept ();
}

bool TaskDlgTransformedParameters::reject()
{
    // ensure that we are not in selection mode
    parameter->exitSelectionMode();

    // Its own steps taken back, and no other view's; the edit ended
    if (parameter->ownsItsSteps() && parameter->editSteps()->reject())
        return true;

    auto editDoc = Gui::Application::Instance->editDocumentOf(vp ? vp->getObject() : nullptr);
    if(editDoc && parameter->getTransactionID())
        editDoc->getDocument()->undo(parameter->getTransactionID());

    return TaskDlgFeatureParameters::reject ();
}

bool TaskDlgTransformedParameters::holdsTransaction() const
{
    return !parameter->ownsItsSteps();
}

bool TaskDlgTransformedParameters::panelsShowError()
{
    parameter->showErrorAtOpen();
    return true;
}

void TaskDlgTransformedParameters::onToggledTaskOffset()
{
    if (taskTransformOffset->foldDirection() == parameter->foldDirection()) {
        parameter->showHide();
        parameter->onToggledExpansion();
    }
}

void TaskDlgTransformedParameters::onToggledTaskParameters()
{
    if (taskTransformOffset->foldDirection()>0 && parameter->foldDirection()>0)
        taskTransformOffset->showHide();
}

#include "moc_TaskTransformedParameters.cpp"
