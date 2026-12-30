/***************************************************************************
 *   Copyright (c) 2004 Jürgen Riegel <juergen.riegel@web.de>              *
 *   Copyright (c) 2012 Luke Parry <l.parry@warwick.ac.uk>                 *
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
# include <QAction>
# include <QList>
# include <QMdiSubWindow>
# include <QMenu>
# include <QMessageBox>
# include <QPointer>
# include <QTextStream>

# include <fastsignals/signal.h>
# include <fastsignals/signal.h>
#endif

#include <App/Document.h>
#include <App/DocumentObject.h>
#include <Base/Tools.h>
#include <Gui/Application.h>
#include <Gui/BitmapFactory.h>
#include <Gui/Document.h>
#include <Gui/MainWindow.h>
#include <Gui/ViewArea.h>
#include <Gui/ViewPlacement.h>
#include <Gui/ViewProviderDocumentObject.h>
#include <Mod/TechDraw/App/DrawHatch.h>
#include <Mod/TechDraw/App/DrawLeaderLine.h>
#include <Mod/TechDraw/App/DrawPage.h>
#include <Mod/TechDraw/App/DrawProjGroupItem.h>
#include <Mod/TechDraw/App/DrawRichAnno.h>
#include <Mod/TechDraw/App/DrawTemplate.h>
#include <Mod/TechDraw/App/DrawView.h>
#include <Mod/TechDraw/App/DrawViewBalloon.h>
#include <Mod/TechDraw/App/DrawViewDimension.h>
#include <Mod/TechDraw/App/DrawWeldSymbol.h>

#include "ViewProviderPage.h"
#include "MDIViewPage.h"
#include "PreferencesGui.h"
#include "QGITemplate.h"
#include "TemplateTextField.h"
#include "QGSPage.h"
#include "QGVPage.h"
#include "ViewProviderPageExtension.h"
#include "ViewProviderTemplate.h"
#include "ViewProviderViewPart.h"


using namespace TechDrawGui;
using namespace TechDraw;
namespace sp = std::placeholders;

#define _SHOWDRAWING 10
#define _TOGGLEUPDATE 11

PROPERTY_SOURCE(TechDrawGui::ViewProviderPage, Gui::ViewProviderDocumentObject)


//**************************************************************************
// Construction/Destruction

ViewProviderPage::ViewProviderPage()
    : m_mdiView(nullptr), m_pageName(""), m_graphicsView(nullptr), m_graphicsScene(nullptr)
{
    initExtension(this);

    sPixmap = "TechDraw_TreePage";
    // No eye in the tree: the page is not drawn in a 3D view, its view is
    // opened and closed like a spreadsheet's, and whether it is open is
    // kept by the document's record of its views (docs/HandsOnQueue.md
    // entry 134)
    setToggleVisibility(ToggleVisibilityMode::NoToggleVisibility);
    static const char* group = "Grid";

    // Off for a new page and shown in the property editor; a page saved
    // with frames on keeps them (docs/HandsOnQueue.md entry 230, the
    // reporter 2026-10-28: "I want to make it default off"; "make the
    // property visible, leave existing object as it is"). With frames off
    // a view shows its frame while anything of it is selected
    // (QGIView::getFrameState).
    ADD_PROPERTY_TYPE(ShowFrames, (false), group, App::Prop_None,
                      "Show or hide View frames and Labels on this Page");
    ADD_PROPERTY_TYPE(ShowGrid, (PreferencesGui::showGrid()), group, App::Prop_None,
                      "Show or hide a grid on this Page");
    ADD_PROPERTY_TYPE(GridSpacing, (PreferencesGui::gridSpacing()), group,
                      (App::PropertyType::Prop_None), "Grid line spacing in mm");

    // Do not show in property editor   why? wf  WF: because DisplayMode applies only to coin and we
    // don't use coin.
    DisplayMode.setStatus(App::Property::Hidden, true);

    m_graphicsScene = new QGSPage(this);
    m_graphicsScene->setItemIndexMethod(
        QGraphicsScene::NoIndex);//this prevents crash when deleting dims.
                                 //scene(view?) indices of dirty regions gets
                                 //out of sync.  missing prepareGeometryChange
                                 //somewhere???? QTBUG-18021???
}

ViewProviderPage::~ViewProviderPage()
{
    removeMDIView();//if the MDIViewPage is still in MainWindow, remove it.
    // one that was not in the main window outlives this provider too
    if (m_mdiView) {
        m_mdiView->forgetViewProvider();
    }
    m_graphicsScene->deleteLater();
}

void ViewProviderPage::attach(App::DocumentObject* pcFeat)
{
    ViewProviderDocumentObject::attach(pcFeat);

    //NOLINTBEGIN
    auto bnd = std::bind(&ViewProviderPage::onGuiRepaint, this, sp::_1);
    //NOLINTEND
    TechDraw::DrawPage* feature = dynamic_cast<TechDraw::DrawPage*>(pcFeat);
    if (feature) {
        connectGuiRepaint = feature->signalGuiPaint.connect(bnd);
        if (feature->isAttachedToDocument()) {
            // it could happen that feature is not completely in the document yet and getNameInDocument returns
            // nullptr, so we only update m_myName if we got a valid string.
            m_pageName = feature->getNameInDocument();
        }
        m_graphicsScene->setObjectName(QString::fromLocal8Bit(m_pageName.c_str()));
    }
}

void ViewProviderPage::onChanged(const App::Property* prop)
{
    if (prop == &(ShowGrid)) {
        setGrid();
    }
    else if (prop == &(GridSpacing)) {
        setGrid();
    }
    else if (prop == &ShowFrames) {
        // set in the property editor as well as by Toggle Frames
        if (!m_quietFrames) {
            refreshFrames();
        }
    }
    else if (prop == &Visibility) {
        //Visibility changes are handled in VPDO::onChanged -> show() or hide()
    }

    Gui::ViewProviderDocumentObject::onChanged(prop);
}

void ViewProviderPage::updateData(const App::Property* prop)
{
    auto page = getDrawPage();
    if (!page) {
        Gui::ViewProviderDocumentObject::updateData(prop);
        return;
    }
    // Not kept up to date, or drawn from PMI views whose cameras changed
    // since (PMIOutOfSync, set after a recompute by TechDrawPMI): either way
    // what the page shows is behind its sources
    auto pmiStale = [page]() {
        auto stale = freecad_cast<App::PropertyBool*>(page->getPropertyByName("PMIOutOfSync"));
        return stale && stale->getValue();
    };
    if (prop == &(page->KeepUpdated) || (prop && prop == page->getPropertyByName("PMIOutOfSync"))) {
        if (getDrawPage()->KeepUpdated.getValue() && !pmiStale()) {
            sPixmap = "TechDraw_TreePage";
        }
        else {
            sPixmap = "TechDraw_TreePageUnsync";
        }
        signalChangeIcon();
        //if the template is changed, rebuild the visual
    }
    else if (prop == &(page->Template)) {
        if (!page->isUnsetting()) {
            //check if a template has been added to scene first?
            m_graphicsScene->matchSceneRectToTemplate();
            auto templ = freecad_cast<TechDraw::DrawTemplate*>(page->Template.getValue());
            auto drawn = m_graphicsScene->getTemplate();
            if (templ && m_graphicsScene->isPopulated()
                && (!drawn || drawn->getTemplate() != templ)) {
                // another one than is drawn: updateTemplate() draws it only
                // if it has itself changed, and one the page had before has
                // not (register 1303)
                m_graphicsScene->attachTemplate(templ);
            }
            else if (!templ) {
                m_graphicsScene->removeTemplate();
            }
            else {
                m_graphicsScene->updateTemplate();
            }
        }
    }
    else if (prop == &(page->Label)) {
        if (m_mdiView && !page->isUnsetting()) {
            m_mdiView->setTabText(page->Label.getValue());
        }
    }
    else if (prop == &page->Views) {
        if (!page->isUnsetting())
            m_graphicsScene->fixOrphans();
    }

    Gui::ViewProviderDocumentObject::updateData(prop);
}

bool ViewProviderPage::onDelete(const std::vector<std::string>&)
{
    // warn the user if the Page is not empty
    // but don't do this if there is just the template

    // check if there are items in the group
    auto objs = claimChildren();

    // check if there is just a template
    // if there are several objects, the template is never the last one
    // the ExportName of a template always begins with "Template"
    bool isTemplate = false;
    for (auto objsIterator : objs) {
        if (objsIterator->getExportName().substr(0, 8).compare(std::string("Template")) == 0)
            isTemplate = true;
        else
            isTemplate = false;
    }

    if (!objs.empty() && !isTemplate) {
        // generate dialog
        QString bodyMessage;
        QTextStream bodyMessageStream(&bodyMessage);
        bodyMessageStream << qApp->translate(
            "Std_Delete",
            "The page is not empty, therefore the\nfollowing referencing objects might be lost:");
        bodyMessageStream << '\n';
        for (auto ObjIterator : objs)
            bodyMessageStream << '\n' << QString::fromUtf8(ObjIterator->Label.getValue());
        bodyMessageStream << "\n\n" << QObject::tr("Are you sure you want to continue?");
        // show and evaluate the dialog
        int DialogResult = QMessageBox::warning(
            Gui::getMainWindow(), qApp->translate("Std_Delete", "Object dependencies"), bodyMessage,
            QMessageBox::Yes, QMessageBox::No);
        if (DialogResult == QMessageBox::Yes) {
            removeMDIView();
            return true;
        }
        else
            return false;
    }
    else {
        removeMDIView();
        return true;
    }
}

void ViewProviderPage::setupContextMenu(QMenu* menu, QObject* receiver, const char* member)
{
    Gui::ViewProviderDocumentObject::setupContextMenu(menu, receiver, member);
    QAction* act = menu->addAction(QObject::tr("Show drawing"), receiver, member);
    act->setData(QVariant((int)_SHOWDRAWING));
    QAction* act2 = menu->addAction(QObject::tr("Toggle KeepUpdated"), receiver, member);
    act2->setData(QVariant((int)_TOGGLEUPDATE));
}

bool ViewProviderPage::setEdit(int ModNum)
{
    if (ModNum == _SHOWDRAWING) {
        showMDIViewPage();// show the drawing
        return false;     //finished editing
    }
    else if (ModNum == _TOGGLEUPDATE) {
        auto page = getDrawPage();
        if (page) {
            page->KeepUpdated.setValue(!page->KeepUpdated.getValue());
            page->recomputeFeature();
        }
        return false;
    }
    else {
        return Gui::ViewProviderDocumentObject::setEdit(ModNum);
    }
}

void ViewProviderPage::unsetEdit(int ModNum)
{
    Q_UNUSED(ModNum);
    return;
}

bool ViewProviderPage::doubleClicked(void)
{
    // Whether the page was already open decides what Alt means here: a
    // view the policy just placed is placed inverted already, an
    // existing one gets relocated (docs/ViewPlacement.md sec 4.2).
    forgetReleasedView();
    const bool alreadyOpen = (m_mdiView != nullptr);
    show();
    if (m_mdiView) {
        Gui::ViewPlacement::reveal(m_mdiView, getDocument(), alreadyOpen);
    }
    return true;
}

void ViewProviderPage::show(void)
{
    // The restored Visibility opens nothing: the views open at the save are
    // what the document reopens (Gui::Document's layout records), and a
    // file without them is answered in finishRestoring(). Nor while those
    // records wait to be applied: the document shows the page again then
    if (!isRestoring() && !m_finishingRestore) {
        Gui::Document* doc = getDocument();
        if (!doc || !doc->holdObjectView(this)) {
            showMDIViewPage();
        }
    }
    ViewProviderDocumentObject::show();
}

void ViewProviderPage::finishRestoring()
{
    // The base takes Visibility from the App object when the record had
    // none, after the restoring flag is down: that opens nothing either
    m_finishingRestore = true;
    try {
        ViewProviderDocumentObject::finishRestoring();
    }
    catch (...) {
        m_finishingRestore = false;
        throw;
    }
    m_finishingRestore = false;
    Gui::Document* doc = getDocument();
    if (doc && !doc->hasObjectViewRecords() && Visibility.getValue()) {
        showMDIViewPage();
    }
}

void ViewProviderPage::hide(void)
{
    if (getMDIView()) {
        getMDIView()->hide();//this doesn't remove the mdiViewPage from the mainWindow
        removeMDIView();
    }
    ViewProviderDocumentObject::hide();
}

bool ViewProviderPage::showMDIViewPage()
{
    forgetReleasedView();
    if (m_mdiView.isNull()) {
        createMDIViewPage();
        m_graphicsScene->addChildrenToPage();
        m_graphicsScene->updateTemplate(true);
        m_graphicsScene->redrawAllViews();
        m_graphicsScene->fixOrphans(true);
        if (!getDrawPage()->hasValidTemplate() && !m_saidNoTemplate) {
            m_saidNoTemplate = true;
            Base::Console().Warning("%s has no template with a size, and is shown as A3 landscape\n",
                                    getDrawPage()->Label.getValue());
        }
    }
    else {
        m_graphicsScene->redrawAllViews();
        m_graphicsScene->fixOrphans(true);
        m_graphicsView->update();
    }
    m_graphicsView->centerOnPage();

    m_mdiView->viewAll();
    // Maximizing is MDI-tab behavior; a view embedded in a split view
    // cell keeps the cell's geometry.
    if (qobject_cast<QMdiSubWindow*>(m_mdiView->parentWidget()))
        m_mdiView->showMaximized();

    setGrid();

    Visibility.setValue(true);

    return true;
}

//! A view replaced out of a split view cell by another one -- another page
//! opened there -- is on its way out: no parent, still a child view (not
//! undocked), its deferred delete pending until the event loop runs. A
//! page opened again before that, in the same turn -- a macro, Python
//! opening two pages one after the other -- showed that view, which is
//! nowhere, and then lost it: no drawing at all (register 659). It is let
//! go of, as removeMDIView() does, and a new view is made.
void ViewProviderPage::forgetReleasedView()
{
    if (m_mdiView.isNull() || m_mdiView->parentWidget()
        || m_mdiView->currentViewMode() != Gui::MDIView::Child) {
        return;
    }
    m_mdiView->forgetViewProvider();
    m_mdiView = nullptr;
    m_graphicsView = nullptr;
}

void ViewProviderPage::createMDIViewPage()
{
    Gui::Document* doc = Gui::Application::Instance->getDocument(pcObject->getDocument());
    m_mdiView = new MDIViewPage(this, doc, Gui::getMainWindow());
    // m_graphicsView dies with the view (it is a Qt child of it), and a
    // view can go without passing through removeMDIView -- a split view
    // cell (Gui::ViewArea) closed by the user. Both are QPointers and
    // clear themselves. Not a `destroyed` handler writing into this
    // object: the view is deleted by a deferred delete, which runs
    // after a closing document has freed its view providers, and the
    // handler then wrote into freed memory (a crash on exit, and heap
    // corruption at any document closed with its page open).
    if (!m_graphicsView) {
        m_graphicsView = new QGVPage(this, m_graphicsScene, m_mdiView);
        std::string objName = m_pageName + "View";
        m_graphicsView->setObjectName(QString::fromLocal8Bit(objName.c_str()));
    }
    m_mdiView->setScene(m_graphicsScene, m_graphicsView);
    QString tabTitle = QString::fromUtf8(getDrawPage()->Label.getValue());

    m_mdiView->setDocumentObject(getDrawPage()->getNameInDocument());
    m_mdiView->setDocumentName(pcObject->getDocument()->getName());

    m_mdiView->setWindowTitle(tabTitle + QStringLiteral("[*]"));
    m_mdiView->setWindowIcon(Gui::BitmapFactory().pixmap("TechDraw_TreePage"));
    Gui::ViewPlacement::place(m_mdiView,
            Gui::ViewPlacement::Category::DocView, doc);
}

//NOTE: removing MDIViewPage (parent) destroys QGVPage (eventually)
void ViewProviderPage::removeMDIView(void)
{
    // The page's tool ends with its window, before the page and the
    // document go: the window itself is deleted later (register 577).
    if (m_graphicsView) {
        m_graphicsView->deactivateHandler();
    }
    if (!m_mdiView.isNull()) {//m_mdiView is a QPointer
        // The view is one of the main window's own windows, or it sits in
        // a split view cell (Gui::ViewArea) -- where a page is placed by
        // default, and which MainWindow::windows() does not list.
        const bool embedded = Gui::ViewArea::areaOf(m_mdiView) != nullptr;
        QList<QWidget*> wList = Gui::getMainWindow()->windows();
        if (embedded || wList.contains(m_mdiView)) {
            // deleted later: it keeps nothing of this provider meanwhile
            // (register 493)
            m_mdiView->forgetViewProvider();
            Gui::getMainWindow()->removeWindow(m_mdiView);
            m_mdiView = nullptr;     //m_mdiView will eventually be deleted and
            m_graphicsView = nullptr;//will take m_graphicsView with it
            if (embedded) {
                return;
            }
            Gui::MDIView* aw =
                Gui::getMainWindow()
                    ->activeWindow();//WF: this bit should be in the remove window logic, not here.
            if (aw)
                aw->showMaximized();
        }
    }
}

void ViewProviderPage::beforeDelete()
{
    ViewProviderDocumentObject::beforeDelete();
    removeMDIView();
}

QGVPage* ViewProviderPage::getQGVPage()
{
    return m_graphicsView;
}

MDIViewPage* ViewProviderPage::getMDIViewPage() const
{
    if (m_mdiView.isNull()) {
        return nullptr;
    }
    return m_mdiView;
}

DrawTemplate* ViewProviderPage::getTemplate() const
{
    return dynamic_cast<DrawTemplate*>(getDrawPage()->Template.getValue());
}


QGITemplate* ViewProviderPage::getQTemplate() const
{
    Gui::Document* guiDoc = Gui::Application::Instance->getDocument(getDrawPage()->getDocument());
    if (guiDoc) {
        Gui::ViewProvider* vp = guiDoc->getViewProvider(getTemplate());
        auto vpTemplate = dynamic_cast<ViewProviderTemplate*>(vp);
        if (vpTemplate) {
            return vpTemplate->getQTemplate();
        }
    }
    return nullptr;
}

std::vector<App::DocumentObject*> ViewProviderPage::claimChildren(void) const
{
    std::vector<App::DocumentObject*> temp;

    App::DocumentObject* templateFeat = nullptr;
    templateFeat = getDrawPage()->Template.getValue();

    if (templateFeat) {
        temp.push_back(templateFeat);
    }

    // Collect any child views
    // for Page, valid children are any View except: DrawProjGroupItem
    //                                               DrawViewDimension
    //                                               DrawViewBalloon
    //                                               DrawLeaderLine
    //                                               DrawRichAnno
    //                                               any FeatuerView in a DrawViewClip
    //                                               DrawHatch
    //                                               DrawWeldSymbol

    const std::vector<App::DocumentObject*>& views = getDrawPage()->Views.getValues();

    try {
        for (std::vector<App::DocumentObject*>::const_iterator it = views.begin();
             it != views.end(); ++it) {
            TechDraw::DrawView* featView = dynamic_cast<TechDraw::DrawView*>(*it);
            App::DocumentObject* docObj = *it;
            //DrawRichAnno with no parent is child of Page
            TechDraw::DrawRichAnno* dra = dynamic_cast<TechDraw::DrawRichAnno*>(*it);
            if (dra) {
                if (!dra->AnnoParent.getValue()) {
                    temp.push_back(*it);//no parent, belongs to page
                }
                continue;//has a parent somewhere else
            }

            // Don't collect if dimension, projection group item, hatch or member of ClipGroup as these should be grouped elsewhere
            if (docObj->isDerivedFrom(TechDraw::DrawProjGroupItem::getClassTypeId())
                || docObj->isDerivedFrom(TechDraw::DrawViewDimension::getClassTypeId())
                || docObj->isDerivedFrom(TechDraw::DrawHatch::getClassTypeId())
                || docObj->isDerivedFrom(TechDraw::DrawViewBalloon::getClassTypeId())
                || docObj->isDerivedFrom(TechDraw::DrawRichAnno::getClassTypeId())
                || docObj->isDerivedFrom(TechDraw::DrawLeaderLine::getClassTypeId())
                || docObj->isDerivedFrom(TechDraw::DrawWeldSymbol::getClassTypeId())
                || (featView && featView->isInClip()))
                continue;
            else
                temp.push_back(*it);
        }
        return temp;
    }
    catch (...) {
        return std::vector<App::DocumentObject*>();
    }
}

bool ViewProviderPage::isShow(void) const { return true; }

bool ViewProviderPage::getFrameState()
{
    // a print or export draws the page without them (RenderWithoutFrames)
    return !m_renderWithoutFrames && ShowFrames.getValue();
}

ViewProviderPage::RenderWithoutFrames::RenderWithoutFrames(ViewProviderPage* vp)
    : m_vp(vp)
    , m_was(vp->m_renderWithoutFrames)
    , m_marks(vp->templateMarks())
{
    m_vp->m_renderWithoutFrames = true;
    m_vp->setTemplateFieldsShown(false);
    // the page renderer's dots and centre marks follow (register 373)
    if (m_vp->m_graphicsView) {
        m_vp->m_graphicsView->vgFrameStatesChanged();
    }
}

ViewProviderPage::RenderWithoutFrames::~RenderWithoutFrames()
{
    m_vp->m_renderWithoutFrames = m_was;
    m_vp->setTemplateMarks(m_marks);
    // one render inside another: shown again by the outer one
    m_vp->setTemplateFieldsShown(!m_was);
    if (m_vp->m_graphicsView) {
        m_vp->m_graphicsView->vgFrameStatesChanged();
    }
}

std::vector<bool> ViewProviderPage::templateMarks()
{
    std::vector<bool> shown;
    App::DocumentObject* feat = getDrawPage() ? getDrawPage()->Template.getValue() : nullptr;
    auto vpt = feat ? dynamic_cast<ViewProviderTemplate*>(
                          Gui::Application::Instance->getViewProvider(feat))
                    : nullptr;
    QGITemplate* qt = vpt ? vpt->getQTemplate() : nullptr;
    if (qt) {
        for (auto field : qt->getTextFields()) {
            shown.push_back(field && field->isMarked());
        }
    }
    return shown;
}

void ViewProviderPage::setTemplateMarks(const std::vector<bool>& shown)
{
    App::DocumentObject* feat = getDrawPage() ? getDrawPage()->Template.getValue() : nullptr;
    auto vpt = feat ? dynamic_cast<ViewProviderTemplate*>(
                          Gui::Application::Instance->getViewProvider(feat))
                    : nullptr;
    QGITemplate* qt = vpt ? vpt->getQTemplate() : nullptr;
    if (!qt) {
        return;
    }
    const std::vector<TemplateTextField*> fields = qt->getTextFields();
    if (fields.size() != shown.size()) {
        // the template was made again meanwhile: as the frames say
        setTemplateMarkers(getFrameState());
        return;
    }
    for (size_t i = 0; i < fields.size(); i++) {
        if (fields[i]) {
            fields[i]->setMarked(shown[i]);
        }
    }
    qt->updateView(true);
}

void ViewProviderPage::setTemplateFieldsShown(bool shown)
{
    App::DocumentObject* feat = getDrawPage() ? getDrawPage()->Template.getValue() : nullptr;
    auto vpt = feat ? dynamic_cast<ViewProviderTemplate*>(
                          Gui::Application::Instance->getViewProvider(feat))
                    : nullptr;
    QGITemplate* qt = vpt ? vpt->getQTemplate() : nullptr;
    if (!qt) {
        return;
    }
    for (auto field : qt->getTextFields()) {
        if (!field) {
            continue;
        }
        if (!shown) {
            // hidden, it hears of no pointer leaving it
            field->unlight();
        }
        field->setVisible(shown);
    }
}

// The printer and the exporter, which switch frames off around a render and
// draw the views themselves: no refresh of the page for it
void ViewProviderPage::setFrameState(bool state)
{
    Base::StateLocker guard(m_quietFrames);
    ShowFrames.setValue(state);
    // the page renderer's dots and centre marks, fed meanwhile, follow
    // when it is put back (register 373)
    if (m_graphicsView) {
        m_graphicsView->vgFrameStatesChanged();
    }
}

void ViewProviderPage::toggleFrameState() { ShowFrames.setValue(!ShowFrames.getValue()); }

// The views and the template's editable text marks drawn for ShowFrames
void ViewProviderPage::refreshFrames()
{
    if (!m_graphicsScene || isRestoring() || !getDrawPage()) {
        return;
    }
    m_graphicsScene->refreshViews();
    setTemplateMarkers(getFrameState());
    // the page renderer's dots and centre marks are fed with a view's
    // geometry: those of another frame state fed again (register 373)
    if (m_graphicsView) {
        m_graphicsView->vgFrameStatesChanged();
    }
}

void ViewProviderPage::setTemplateMarkers(bool state)
{
    App::DocumentObject* templateFeat = nullptr;
    templateFeat = getDrawPage()->Template.getValue();
    if (!templateFeat) {
        return;
    }
    Gui::Document* guiDoc = Gui::Application::Instance->getDocument(templateFeat->getDocument());
    Gui::ViewProvider* vp = guiDoc->getViewProvider(templateFeat);
    ViewProviderTemplate* vpt = dynamic_cast<ViewProviderTemplate*>(vp);
    if (vpt) {
        vpt->setMarkers(state);
        QGITemplate* t = vpt->getQTemplate();
        if (t) {
            t->updateView(true);
        }
    }
}

bool ViewProviderPage::canDelete(App::DocumentObject* obj) const
{
    // deletions from a page don't necessarily destroy anything
    // thus we can pass this action
    // if an object could break something, like e.g. the template object
    // its ViewProvider handles this in the onDelete() function
    Q_UNUSED(obj)
    return true;
}

bool ViewProviderPage::canDragObjects() const
{
    return getVPPExtension()->extensionCanDragObjects();
}

bool ViewProviderPage::canDragObject(App::DocumentObject* docObj) const
{
    return getVPPExtension()->extensionCanDragObject(docObj);
}

bool ViewProviderPage::canDropObjectEx(App::DocumentObject* obj, App::DocumentObject* owner,
                                       const char* subname,
                                       const std::vector<std::string>& elements) const
{
    return getVPPExtension()->extensionCanDropObjectEx(obj, owner, subname, elements);
}

bool ViewProviderPage::canDropObject(App::DocumentObject* docObj) const
{
    return getVPPExtension()->extensionCanDropObject(docObj);
}

void ViewProviderPage::dropObject(App::DocumentObject* docObj)
{
    getVPPExtension()->extensionDropObject(docObj);
}

//! Redo the whole visual page
void ViewProviderPage::onGuiRepaint(const TechDraw::DrawPage* dp)
{
    if (dp == getDrawPage()) {
        //this signal is for us
        if (!getDrawPage()->isUnsetting()) {
            m_graphicsScene->fixOrphans();
        }
    }
}

TechDraw::DrawPage* ViewProviderPage::getDrawPage() const
{
    //during redo, pcObject can become invalid, but non-zero??
    if (!pcObject) {
        return nullptr;
    }
    return dynamic_cast<TechDraw::DrawPage*>(pcObject);
}

Gui::MDIView* ViewProviderPage::getMDIView() const { return m_mdiView.data(); }

Gui::MDIView* ViewProviderPage::getOrCreateMDIView()
{
    showMDIViewPage();
    return m_mdiView.data();
}

void ViewProviderPage::setGrid()
{
    TechDraw::DrawPage* dp = getDrawPage();
    if (!dp) {
        return;
    }
    int pageWidth = 298;
    int pageHeight = 215;
    double gridStep = GridSpacing.getValue() > 0 ? GridSpacing.getValue() : 10.0;
    if (dp) {
        pageWidth = dp->getPageWidth();
        pageHeight = dp->getPageHeight();
    }
    QGVPage* widget = getQGVPage();
    if (widget) {
        if (ShowGrid.getValue()) {
            widget->showGrid(true);
            widget->makeGrid(pageWidth, pageHeight, gridStep);
        }
        else {
            widget->showGrid(false);
        }
        widget->updateViewport();
    }
}

ViewProviderPageExtension* ViewProviderPage::getVPPExtension() const
{
    auto vpe = getExtensionByType<ViewProviderPageExtension>();
    auto vppe = static_cast<ViewProviderPageExtension*>(vpe);
    return vppe;
}

const char* ViewProviderPage::whoAmI() const { return m_pageName.c_str(); }


void ViewProviderPage::fixSceneDependencies()
{
    App::Document* doc = getDrawPage()->getDocument();
    std::vector<App::DocumentObject*> docObjs =
        doc->getObjectsOfType(TechDraw::DrawViewPart::getClassTypeId());
    for (auto& obj : docObjs) {
        Gui::ViewProvider* vp = Gui::Application::Instance->getViewProvider(obj);
        if (!vp) {
            continue;// can't fix this one
        }
        TechDrawGui::ViewProviderViewPart* vpvp = dynamic_cast<TechDrawGui::ViewProviderViewPart*>(vp);
        if (!vpvp) {
            continue;// can't fix this one
        }
        vpvp->fixSceneDependencies();
    }

}
