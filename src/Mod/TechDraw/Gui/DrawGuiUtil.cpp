/***************************************************************************
 *   Copyright (c) 2016 WandererFan <wandererfan@gmail.com>                *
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
# include <sstream>

# include <QApplication>
# include <QBitmap>
# include <QComboBox>
# include <QKeyEvent>
# include <QListView>
# include <QMessageBox>
# include <QPointF>
# include <QRectF>
# include <QStandardItemModel>
# include <QString>
# include <QTimer>

# include <BRepAdaptor_Surface.hxx>
# include <BRepLProp_SLProps.hxx>
# include <gp_Dir.hxx>
#endif

#include <algorithm>
#include <memory>
#include <set>

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/GroupExtension.h>
#include <App/Link.h>
#include <App/PropertyPythonObject.h>
#include <Base/Console.h>
#include <Base/Exception.h>
#include <Base/Parameter.h>
#include <Base/Tools.h>
#include <Base/Type.h>
#include <Gui/Action.h>
#include <Gui/Application.h>
#include <Gui/Command.h>
#include <Gui/Control.h>
#include <Gui/Document.h>
#include <Gui/MainWindow.h>
#include <Gui/MDIView.h>
#include <Gui/Selection.h>
#include <Gui/View3DInventor.h>
#include <Gui/View3DInventorViewer.h>
#include <Gui/ViewWorkbench.h>
#include <Gui/PrefWidgets.h>
#include <Gui/SceneControl.h>
#include <Inventor/SbVec3f.h>

#include <Mod/Part/App/PropertyTopoShape.h>
#include <Mod/TechDraw/App/ArrowPropEnum.h>
#include <Mod/TechDraw/App/LineNameEnum.h>
#include <Mod/TechDraw/App/DrawPage.h>
#include <Mod/TechDraw/App/DrawUtil.h>
#include <Mod/TechDraw/App/DrawViewPart.h>
#include <Mod/TechDraw/App/DrawGeomHatch.h>
#include <Mod/TechDraw/App/DrawHatch.h>
#include <Mod/TechDraw/App/DrawViewDimension.h>
#include <Mod/TechDraw/App/DrawWeldSymbol.h>
#include <Mod/TechDraw/App/LineGenerator.h>

#include "DrawGuiUtil.h"
#include "MDIViewPage.h"
#include "QGIEdge.h"
#include "QGIViewPart.h"
#include "QGSPage.h"
#include "ViewProviderPage.h"

using namespace TechDrawGui;
using namespace TechDraw;

void DrawGuiUtil::loadArrowBox(QComboBox* qcb)
{
    qcb->clear();
    int i = 0;
    for (; i < ArrowPropEnum::ArrowCount; i++) {
        qcb->addItem(QCoreApplication::translate("ArrowPropEnum", ArrowPropEnum::ArrowTypeEnums[i]));
        QIcon itemIcon(QString::fromUtf8(ArrowPropEnum::ArrowTypeIcons[i].c_str()));
        qcb->setItemIcon(i, itemIcon);
    }
}

void DrawGuiUtil::loadLineStandardsChoices(QComboBox* combo)
{
    combo->clear();
    std::vector<std::string> choices = LineGenerator::getAvailableLineStandards();
    for (auto& entry : choices) {
        QString qentry = Base::Tools::fromStdString(entry);
        combo->addItem(qentry);
    }
}

void DrawGuiUtil::loadLineStyleChoices(QComboBox* combo, LineGenerator* generator)
{
    combo->clear();
    std::vector<std::string> choices;
    if (generator) {
        choices = generator->getLoadedDescriptions();
    } else {
        choices = LineGenerator::getLineDescriptions();
    }

    LineGenerator own;
    LineGenerator* lines = generator ? generator : &own;
    int itemNumber{0};
    for (auto& entry : choices) {
        QString qentry = Base::Tools::fromStdString(entry);
        combo->addItem(qentry);
        if (!lines->isDrawn(itemNumber + 1)) {
            // Left out of the list, and not to be stepped to -- but its row
            // stays: a row is its line's number, to the callers and in the
            // preferences, and what has the style already still shows it
            // (register 869)
            if (auto view = qobject_cast<QListView*>(combo->view())) {
                view->setRowHidden(itemNumber, true);
            }
            if (auto model = qobject_cast<QStandardItemModel*>(combo->model())) {
                model->item(itemNumber)->setEnabled(false);
            }
        }
        if (generator) {
            combo->setItemIcon(itemNumber, iconForLine(itemNumber + 1, generator));
        }
        itemNumber++;
    }
}


//! make an icon that shows a sample of lineNumber in the current line standard
QIcon DrawGuiUtil::iconForLine(size_t lineNumber, TechDraw::LineGenerator* generator)
{
//    Base::Console().Message("DGU::iconForLine(lineNumber: %d)\n", lineNumber);
    constexpr int iconSize{64};
    constexpr int borderSize{4};
    constexpr double iconLineWeight{1.0};
    size_t lineCount{4};
    double maxLineLength = iconSize - borderSize * 2.0;
    QBitmap bitmap{iconSize, iconSize};
    bitmap.clear();

    QPainter painter(&bitmap);
    QPen linePen = generator->getLinePen(lineNumber, iconLineWeight);
    linePen.setDashOffset(0.0);
    linePen.setCapStyle(Qt::FlatCap);
    linePen.setColor(Qt::color1);

    // handle simple case of continuous line
    if (linePen.style() == Qt::SolidLine) {
        linePen.setWidthF(iconLineWeight * lineCount);
        painter.setPen(linePen);
        painter.drawLine(borderSize, iconSize / 2, iconSize - borderSize, iconSize / 2);
        return QIcon{bitmap};
    }

    // dashed line
    linePen.setWidthF(iconLineWeight);
    painter.setPen(linePen);
    double yHeight = (iconSize / 2) - (lineCount * iconLineWeight);
    size_t iLine = 0;
    // draw multiple lines to stretch the line vertically without horizontal
    // distortion
    for ( ; iLine < lineCount; iLine++){
        painter.drawLine(borderSize, yHeight, maxLineLength, yHeight);
        yHeight += iconLineWeight;
    }
    return QIcon{bitmap};
}


//===========================================================================
// validate helper routines
//===========================================================================

//find a page in Selection, Document or CurrentWindow.
void DrawGuiUtil::showCreationDialog(Gui::TaskView::TaskDialog* dlg)
{
    if (!dlg) {
        return;
    }
    dlg->setEditLike(true);
    Gui::Control().showDialog(dlg);
}

void DrawGuiUtil::removeMade(App::DocumentObject* obj, const char* step)
{
    if (!obj || !obj->isAttachedToDocument()) {
        return;
    }
    App::Document* doc = obj->getDocument();
    Gui::Command::openCommand(step);
    doc->removeObject(obj->getNameInDocument());
    Gui::Command::commitCommand();
}

namespace
{

/// A command that finds no page to put its result on waits for one to be
/// chosen (register 648), in place of the page dialog: a hint in the status
/// bar, and the command runs again for the page whose view is activated next
/// -- a click in it -- or that is picked in the tree, whose view is opened.
/// The selection it started with is put back first: a click on a page's
/// empty spot clears it, and e.g. a projection group needs the solid picked
/// in the 3D view. Its step is the page view's, as the input of a click in
/// that view makes a step (docs/MultiViewEdit.md sec 12.9), the tree's pick
/// included. Esc cancels; so does a document closed.
class PageWaiter: public QObject, public Gui::SelectionObserver
{
public:
    static PageWaiter& instance()
    {
        // as long as the program: it is a filter of the application's
        static auto* waiter = new PageWaiter;
        return *waiter;
    }

    void arm(Gui::Command* cmd, const std::vector<App::DocumentObject*>& candidates,
             DrawGuiUtil::PageUse use)
    {
        QString text = QCoreApplication::translate(cmd->className(), cmd->getMenuText());
        text.remove(QLatin1Char('&'));
        // The click, and the Esc that ends the wait, are this window's: a
        // browser could give neither (register 926)
        if (Gui::refuseForBrowser(
                QObject::tr("%1: there are several drawing pages, and which one is picked in the "
                            "program's own window. Bring the page to the front there, then run "
                            "it again.")
                    .arg(text))) {
            return;
        }
        disarm();
        hold = std::make_unique<Gui::ViewWorkbench::Hold>();
        command = cmd->getName();
        ofPicks = Gui::ModelPick::isAnswering(cmd);
        for (auto obj : candidates) {
            pages.emplace(obj->getDocument()->getName(), obj->getNameInDocument());
        }
        for (auto& sel : Gui::Selection().getCompleteSelection(Gui::ResolveMode::NoResolve)) {
            selection.push_back({sel.DocName ? sel.DocName : "", sel.FeatName ? sel.FeatName : "",
                                 sel.SubName ? sel.SubName : ""});
        }
        qApp->installEventFilter(this);
        attachSelection();
        activated = Gui::Application::Instance->signalActivateView.connect(
            [this](const Gui::MDIView* view) {
                onActivated(view);
            });
        closing = Gui::Application::Instance->signalDeleteDocument.connect(
            [this](const Gui::Document&) {
                disarm();
            });
        hint = hintFor(use).arg(text);
        // as long as it waits: no timeout (a negative one), not the status
        // bar's 5 s
        Gui::getMainWindow()->showMessage(hint, -1);
    }

    /// Whole sentences, for the translators; %1 is the command
    static QString hintFor(DrawGuiUtil::PageUse use)
    {
        switch (use) {
            case DrawGuiUtil::PageUse::WorkOn:
                return QObject::tr("%1: click a drawing page, or pick one in the tree, "
                                   "to work on it. Esc cancels.");
            case DrawGuiUtil::PageUse::Redraw:
                return QObject::tr("%1: click a drawing page, or pick one in the tree, "
                                   "to redraw it. Esc cancels.");
            case DrawGuiUtil::PageUse::Export:
                return QObject::tr("%1: click a drawing page, or pick one in the tree, "
                                   "to export it. Esc cancels.");
            case DrawGuiUtil::PageUse::FillFields:
                return QObject::tr("%1: click a drawing page, or pick one in the tree, "
                                   "to fill in its fields. Esc cancels.");
            case DrawGuiUtil::PageUse::PutOn:
                break;
        }
        return QObject::tr("%1: click a drawing page, or pick one in the tree, to put it on. "
                           "Esc cancels.");
    }

    void disarm()
    {
        if (command.empty()) {
            return;
        }
        command.clear();
        pages.clear();
        selection.clear();
        qApp->removeEventFilter(this);
        detachSelection();
        activated.disconnect();
        closing.disconnect();
        hold.reset();
        if (Gui::getMainWindow()) {
            Gui::getMainWindow()->showMessage(QString());
        }
    }

    /// The page chosen for `cmd` while it runs again, else null
    TechDraw::DrawPage* chosenFor(const Gui::Command* cmd) const
    {
        if (!running || !cmd || runName != cmd->getName()) {
            return nullptr;
        }
        auto doc = App::GetApplication().getDocument(chosenDoc.c_str());
        auto obj = doc ? doc->getObject(chosenName.c_str()) : nullptr;
        return dynamic_cast<TechDraw::DrawPage*>(obj);
    }

    /// Whether `cmd` runs again with what was picked for it in the model
    bool isOfPicks(const Gui::Command* cmd) const
    {
        return running && cmd && runName == cmd->getName() && runsPicks;
    }

protected:
    bool eventFilter(QObject* watched, QEvent* event) override
    {
        if (!command.empty() && event->type() == QEvent::KeyPress
            && static_cast<QKeyEvent*>(event)->key() == Qt::Key_Escape) {
            disarm();
            return true;
        }
        return QObject::eventFilter(watched, event);
    }

    void onSelectionChanged(const Gui::SelectionChanges& msg) override
    {
        // a page picked, in the tree or anywhere
        if (command.empty() || msg.Type != Gui::SelectionChanges::AddSelection
            || !msg.pDocName || !msg.pObjectName) {
            return;
        }
        auto doc = App::GetApplication().getDocument(msg.pDocName);
        auto obj = doc ? doc->getObject(msg.pObjectName) : nullptr;
        if (obj && msg.pSubName && *msg.pSubName) {
            obj = obj->getSubObject(msg.pSubName);
        }
        if (auto page = dynamic_cast<TechDraw::DrawPage*>(obj)) {
            choose(page, true);
        }
    }

private:
    PageWaiter()
        : Gui::SelectionObserver(false, Gui::ResolveMode::NoResolve)
    {}

    void onActivated(const Gui::MDIView* view)
    {
        auto mdi = const_cast<Gui::MDIView*>(view);
        auto pageView = dynamic_cast<MDIViewPage*>(mdi ? mdi->activeSubView() : nullptr);
        if (pageView && pageView->getViewProviderPage()) {
            choose(pageView->getViewProviderPage()->getDrawPage(), false);
        }
    }

    void choose(TechDraw::DrawPage* page, bool openView)
    {
        if (!page || !page->isAttachedToDocument()
            || !pages.count({page->getDocument()->getName(), page->getNameInDocument()})) {
            return;
        }
        std::string name = command;
        auto picked = selection;
        runsPicks = ofPicks;
        disarm();
        if (openView) {
            // picked in the tree: its view, opened or brought to the front
            if (auto vpp = dynamic_cast<ViewProviderPage*>(
                    Gui::Application::Instance->getViewProvider(page))) {
                vpp->showMDIViewPage();
                if (auto mdi = vpp->getMDIViewPage()) {
                    Gui::getMainWindow()->setActiveWindow(mdi);
                }
            }
        }
        // after the input that chose it is done with: a click on the page
        // may still clear the selection, the tree's pick still be told
        std::string docName = page->getDocument()->getName();
        std::string pageName = page->getNameInDocument();
        QTimer::singleShot(0, [this, name, picked, docName, pageName]() {
            run(name, picked, docName, pageName);
        });
    }

    struct Picked
    {
        std::string doc, obj, sub;
    };

    void run(const std::string& name, const std::vector<Picked>& picked,
             const std::string& docName, const std::string& pageName)
    {
        auto doc = App::GetApplication().getDocument(docName.c_str());
        auto page = dynamic_cast<TechDraw::DrawPage*>(doc ? doc->getObject(pageName.c_str())
                                                          : nullptr);
        auto cmd = Gui::Application::Instance->commandManager().getCommandByName(name.c_str());
        auto vpp = page ? dynamic_cast<ViewProviderPage*>(
                              Gui::Application::Instance->getViewProvider(page))
                        : nullptr;
        if (!page || !cmd || !vpp) {
            return;
        }
        Gui::Selection().clearSelection();
        for (auto& sel : picked) {
            Gui::Selection().addSelection(sel.doc.c_str(), sel.obj.c_str(), sel.sub.c_str());
        }
        auto& app = App::GetApplication();
        App::Document* inputDoc = app.getInputDocument();
        const int inputView = app.getInputView();
        app.setInputDocument(page->getDocument());
        if (auto mdi = vpp->getMDIViewPage()) {
            app.setInputView(mdi->undoViewId());
        }
        running = true;
        runName = name;
        chosenDoc = docName;
        chosenName = pageName;
        try {
            cmd->invoke(0);
        }
        catch (...) {
            running = false;
            app.setInputDocument(inputDoc);
            app.setInputView(inputView);
            throw;
        }
        running = false;
        app.setInputDocument(inputDoc);
        app.setInputView(inputView);
    }

    std::string command;
    std::set<std::pair<std::string, std::string>> pages;
    std::vector<Picked> selection;
    QString hint;
    bool running = false;
    /// The selection was picked in the model for the command that waits, and that runs
    bool ofPicks = false, runsPicks = false;
    std::string runName, chosenDoc, chosenName;
    fastsignals::connection activated, closing;
    /// The workbench stays while the user goes to the page
    std::unique_ptr<Gui::ViewWorkbench::Hold> hold;
};

/// The page of the active view, a split view's active cell's too
TechDraw::DrawPage* activePage()
{
    Gui::MDIView* mv = Gui::getMainWindow()->activeWindow();
    auto mvp = dynamic_cast<MDIViewPage*>(mv ? mv->activeSubView() : nullptr);
    if (!mvp || !mvp->getViewProviderPage()) {
        return nullptr;
    }
    return mvp->getViewProviderPage()->getDrawPage();
}

/// The one of `pages` on show beside the active view, in its tab: the one meant by a
/// command run there. Null where none is, or more than one
TechDraw::DrawPage* pageBeside(const std::vector<App::DocumentObject*>& pages)
{
    Gui::MDIView* view = Gui::getMainWindow()->activeWindow();
    TechDraw::DrawPage* beside = nullptr;
    for (auto shown : Gui::ViewWorkbench::shownBeside(view ? view->activeSubView() : nullptr)) {
        auto mvp = dynamic_cast<MDIViewPage*>(shown);
        auto vpp = mvp ? mvp->getViewProviderPage() : nullptr;
        TechDraw::DrawPage* page = vpp ? vpp->getDrawPage() : nullptr;
        if (!page || page == beside
            || std::find(pages.begin(), pages.end(), page) == pages.end()) {
            continue;
        }
        if (beside) {
            return nullptr;
        }
        beside = page;
    }
    return beside;
}

//! The page a command's result goes on books the command's step: that
//! page's view, not the view the command was run from (docs/MultiViewEdit.md
//! sec 12.9, register 643). Run with a 3D view active -- the solid selected
//! there -- a projection group was that view's step: its page never offered
//! it. Gui::Command opens the step under the command's name before the
//! command runs (AutoTransaction), with the view it was run from: the input's
//! view is set and that step rebooked. The page's number, which any view of
//! it has (MDIView::undoViewId), open or opened later.
void bookToPage(TechDraw::DrawPage* page)
{
    if (!page) {
        return;
    }
    if (auto gdoc = Gui::Application::Instance->getDocument(page->getDocument())) {
        App::GetApplication().rebookActiveTransaction(gdoc->undoViewIdOf(page));
    }
}

TechDraw::DrawPage* pageFor(Gui::Command* cmd, bool findAny, DrawGuiUtil::PageUse use);

}  // namespace

bool DrawGuiUtil::pickInModel(Gui::Command* cmd, std::vector<Gui::ModelPick::Step> steps)
{
    // The page worked on is the one meant, also from the view the pick is made in
    std::vector<App::DocumentObject*> with;
    TechDraw::DrawPage* page = activePage();
    if (page && Gui::Selection().getObjectsOfType(TechDraw::DrawPage::getClassTypeId()).empty()) {
        with.push_back(page);
    }
    return Gui::ModelPick::start(cmd, std::move(steps), with);
}

const char* DrawGuiUtil::selectionScope(const Gui::Command* cmd)
{
    return Gui::ModelPick::isAnswering(cmd) || PageWaiter::instance().isOfPicks(cmd) ? "*"
                                                                                     : nullptr;
}

bool DrawGuiUtil::isDrawable(App::DocumentObject* obj)
{
    if (!obj || obj->isDerivedFrom(TechDraw::DrawPage::getClassTypeId())
        || obj->isDerivedFrom(TechDraw::DrawView::getClassTypeId())) {
        return false;
    }
    auto linked = obj->getLinkedObject(true);
    return obj->hasExtension(App::LinkBaseExtension::getExtensionClassTypeId())
        || obj->hasExtension(App::GroupExtension::getExtensionClassTypeId())
        || (linked && dynamic_cast<Part::PropertyPartShape*>(linked->getPropertyByName("Shape")));
}

//! The page a command's result goes on, its step booked to it (bookToPage);
//! null while the command waits for one (PageWaiter)
TechDraw::DrawPage* DrawGuiUtil::findPage(Gui::Command* cmd, bool findAny, PageUse use)
{
    TechDraw::DrawPage* page = pageFor(cmd, findAny, use);
    bookToPage(page);
    return page;
}

namespace
{

TechDraw::DrawPage* pageFor(Gui::Command* cmd, bool findAny, DrawGuiUtil::PageUse use)
{
    //    Base::Console().Message("DGU::findPage()\n");
    // run again for the page that was waited for
    if (auto page = PageWaiter::instance().chosenFor(cmd)) {
        return page;
    }

    if (findAny) {
        //find a page in any open document
        std::vector<App::DocumentObject*> foundPageObjects;
        //no page found in the usual places, but we have been asked to search all
        //open documents for a page.
        auto docsAll = App::GetApplication().getDocuments();
        for (auto& doc : docsAll) {
            auto docPages = doc->getObjectsOfType(TechDraw::DrawPage::getClassTypeId());
            if (docPages.empty()) {
                //this open document has no TD pages
                continue;
            }
            foundPageObjects.insert(foundPageObjects.end(), docPages.begin(), docPages.end());
        }
        if (foundPageObjects.empty()) {
            QMessageBox::warning(Gui::getMainWindow(), QObject::tr("No page found"),
                                 QObject::tr("No Drawing Pages available."));
            return nullptr;
        }
        else if (foundPageObjects.size() > 1) {
            //multiple pages available: the active one, else wait for one
            if (auto page = activePage()) {
                return page;
            }
            if (auto page = pageBeside(foundPageObjects)) {
                return page;
            }
            PageWaiter::instance().arm(cmd, foundPageObjects, use);
            return nullptr;
        }
        else {
            //only 1 page found
            return static_cast<TechDraw::DrawPage*>(foundPageObjects.front());
        }
    }

    //check Selection for a page
    std::vector<App::DocumentObject*> selPages =
        cmd->getSelection().getObjectsOfType(TechDraw::DrawPage::getClassTypeId());
    if (selPages.empty()) {
        //no page in selection, try this document
        auto docPages = cmd->getDocument()->getObjectsOfType(TechDraw::DrawPage::getClassTypeId());
        if (docPages.empty()) {
            //we are only to look in this document, and there is no page in this document
            QMessageBox::warning(Gui::getMainWindow(), QObject::tr("No page found"),
                                 QObject::tr("No Drawing Pages in document."));
            return nullptr;
        }
        else if (docPages.size() > 1) {
            //multiple pages in document, use active page if there is one
            if (auto page = activePage()) {
                return page;
            }
            if (auto page = pageBeside(docPages)) {
                return page;
            }
            // none of pages in document is active: wait for one
            PageWaiter::instance().arm(cmd, docPages, use);
            return nullptr;
        }
        else {
            //only 1 page in document - use it
            return static_cast<TechDraw::DrawPage*>(docPages.front());
        }
    }
    else if (selPages.size() > 1) {
        //multiple pages in selection: wait for one of them
        PageWaiter::instance().arm(cmd, selPages, use);
        return nullptr;
    }
    else {
        //exactly 1 page in selection, use it
        return static_cast<TechDraw::DrawPage*>(selPages.front());
    }

    //we can not actually reach this point.
    return nullptr;
}

}  // namespace

bool DrawGuiUtil::isDraftObject(App::DocumentObject* obj)
{
    bool result = false;
    App::PropertyPythonObject* proxy =
        dynamic_cast<App::PropertyPythonObject*>(obj->getPropertyByName("Proxy"));

    if (proxy) {
        //if no proxy, can not be Draft obj
        //if has proxy, might be Draft obj
        std::stringstream ss;
        Py::Object proxyObj = proxy->getValue();
        Base::PyGILStateLocker lock;
        try {
            if (proxyObj.hasAttr("__module__")) {
                Py::String mod(proxyObj.getAttr("__module__"));
                ss << (std::string)mod;
                if (ss.str().find("Draft") != std::string::npos) {
                    result = true;
                }
                else if (ss.str().find("draft") != std::string::npos) {
                    result = true;
                }
            }
        }
        catch (Py::Exception&) {
            Base::PyException e;// extract the Python error text
            e.ReportException();
            result = false;
        }
    }
    return result;
}

bool DrawGuiUtil::isArchObject(App::DocumentObject* obj)
{
    bool result = false;
    App::PropertyPythonObject* proxy =
        dynamic_cast<App::PropertyPythonObject*>(obj->getPropertyByName("Proxy"));

    if (proxy) {
        //if no proxy, can not be Arch obj
        //if has proxy, might be Arch obj
        Py::Object proxyObj = proxy->getValue();
        std::stringstream ss;
        Base::PyGILStateLocker lock;
        try {
            if (proxyObj.hasAttr("__module__")) {
                Py::String mod(proxyObj.getAttr("__module__"));
                ss << (std::string)mod;
                //does this have to be an ArchSection, or can it be any Arch object?
                if (ss.str().find("Arch") != std::string::npos) {
                    result = true;
                }
            }
        }
        catch (Py::Exception&) {
            Base::PyException e;// extract the Python error text
            e.ReportException();
            result = false;
        }
    }
    return result;
}

bool DrawGuiUtil::isArchSection(App::DocumentObject* obj)
{
    bool result = false;
    App::PropertyPythonObject* proxy =
        dynamic_cast<App::PropertyPythonObject*>(obj->getPropertyByName("Proxy"));

    if (proxy) {
        //if no proxy, can not be Arch obj
        //if has proxy, might be Arch obj
        Py::Object proxyObj = proxy->getValue();
        std::stringstream ss;
        Base::PyGILStateLocker lock;
        try {
            if (proxyObj.hasAttr("__module__")) {
                Py::String mod(proxyObj.getAttr("__module__"));
                ss << (std::string)mod;
                //does this have to be an ArchSection, or can it be other Arch objects?
                if (ss.str().find("ArchSectionPlane") != std::string::npos) {
                    result = true;
                }
            }
        }
        catch (Py::Exception&) {
            Base::PyException e;// extract the Python error text
            e.ReportException();
            result = false;
        }
    }
    return result;
}

Gui::Command* DrawGuiUtil::commandNamed(const char* name, Gui::Command* fallback)
{
    Gui::Command* cmd = name
        ? Gui::Application::Instance->commandManager().getCommandByName(name)
        : nullptr;
    return cmd ? cmd : fallback;
}

void DrawGuiUtil::refuseSelection(Gui::Command* cmd, const QString& what)
{
    // the command's own menu text, translated as its menu entry is -- not
    // the triggering action's text: an entry run from a toolbar group
    // would be named as the group (dell, 619)
    QString name = cmd && cmd->getMenuText()
        ? QCoreApplication::translate(cmd->className(), cmd->getMenuText())
        : QString();
    name.remove(QLatin1Char('&'));
    QMessageBox::warning(Gui::getMainWindow(), QObject::tr("Incorrect Selection"),
                         QObject::tr("%1: %2").arg(name, what));
}

int DrawGuiUtil::decimalPlaces(const TechDraw::DrawViewDimension* dim)
{
    if (!dim) {
        return -1;
    }
    const std::string format = dim->FormatSpec.getStrValue();
    const std::size_t at = format.find("%.");
    if (at == std::string::npos || at + 2 >= format.size()
        || !std::isdigit(static_cast<unsigned char>(format[at + 2]))) {
        return -1;
    }
    return format[at + 2] - '0';
}

bool DrawGuiUtil::canLock(const TechDraw::DrawView* view)
{
    return view && !view->isDerivedFrom(TechDraw::DrawWeldSymbol::getClassTypeId())
        && !view->LockPosition.testStatus(App::Property::Hidden)
        && !view->LockPosition.testStatus(App::Property::ReadOnly);
}

bool DrawGuiUtil::needPage(Gui::Command* cmd, bool findAny)
{
    if (findAny) {
        //look for any page in any open document
        auto docsAll = App::GetApplication().getDocuments();
        for (auto& doc : docsAll) {
            auto docPages = doc->getObjectsOfType(TechDraw::DrawPage::getClassTypeId());
            if (docPages.empty()) {
                //this open document has no TD pages
                continue;
            }
            else {
                //found at least 1 page
                return true;
            }
        }
        //did not find any pages
        return false;
    }

    //need a Document and a Page
    if (cmd->hasActiveDocument()) {
        auto drawPageType(TechDraw::DrawPage::getClassTypeId());
        auto selPages = cmd->getDocument()->getObjectsOfType(drawPageType);
        return !selPages.empty();
    }
    return false;
}

TechDraw::DrawViewPart* DrawGuiUtil::viewPartOf(App::DocumentObject* obj)
{
    // an annotation's owner, an owner's owner: a few steps at most
    for (int step = 0; obj && step < 4; step++) {
        if (auto part = dynamic_cast<TechDraw::DrawViewPart*>(obj)) {
            return part;
        }
        if (auto dim = dynamic_cast<TechDraw::DrawViewDimension*>(obj)) {
            return dim->getViewPart();
        }
        if (auto hatch = dynamic_cast<TechDraw::DrawHatch*>(obj)) {
            return hatch->getSourceView();
        }
        if (auto hatch = dynamic_cast<TechDraw::DrawGeomHatch*>(obj)) {
            return hatch->getSourceView();
        }
        auto view = dynamic_cast<TechDraw::DrawView*>(obj);
        App::PropertyLink* owner = view ? view->getOwnerProperty() : nullptr;
        obj = owner ? owner->getValue() : nullptr;
    }
    return nullptr;
}

bool DrawGuiUtil::needView(Gui::Command* cmd, bool partOnly)
{
    bool haveView = false;
    if (cmd->hasActiveDocument()) {
        if (partOnly) {
            auto drawPartType(TechDraw::DrawViewPart::getClassTypeId());
            auto selParts = cmd->getDocument()->getObjectsOfType(drawPartType);
            if (!selParts.empty()) {
                haveView = true;
            }
        }
        else {
            auto drawViewType(TechDraw::DrawView::getClassTypeId());
            auto selParts = cmd->getDocument()->getObjectsOfType(drawViewType);
            if (!selParts.empty()) {
                haveView = true;
            }
        }
    }
    return haveView;
}

void DrawGuiUtil::dumpRectF(const char* text, const QRectF& r)
{
    Base::Console().Message("DUMP - dumpRectF - %s\n", text);
    double left = r.left();
    double right = r.right();
    double top = r.top();
    double bottom = r.bottom();
    Base::Console().Message("Extents: L: %.3f, R: %.3f, T: %.3f, B: %.3f\n", left, right, top,
                            bottom);
    Base::Console().Message("Size: W: %.3f H: %.3f\n", r.width(), r.height());
    Base::Console().Message("Centre: (%.3f, %.3f)\n", r.center().x(), r.center().y());
}

void DrawGuiUtil::dumpPointF(const char* text, const QPointF& p)
{
    Base::Console().Message("DUMP - dumpPointF - %s\n", text);
    Base::Console().Message("Point: (%.3f, %.3f)\n", p.x(), p.y());
}

std::pair<Base::Vector3d, Base::Vector3d> DrawGuiUtil::get3DDirAndRot()
{
    std::pair<Base::Vector3d, Base::Vector3d> result;
    Base::Vector3d viewDir(0.0, -1.0, 0.0); //default to front
    Base::Vector3d viewUp(0.0, 0.0, 1.0);   //default to top
    Base::Vector3d viewRight(1.0, 0.0, 0.0);//default to right
    std::list<Gui::MDIView*> mdis = Gui::Application::Instance->activeDocument()->getMDIViews();
    Gui::View3DInventor* view;
    Gui::View3DInventorViewer* viewer = nullptr;
    for (auto& m : mdis) {//find the 3D viewer
        view = dynamic_cast<Gui::View3DInventor*>(m);
        if (view) {
            viewer = view->getViewer();
            break;
        }
    }
    if (!viewer) {
        return std::make_pair(viewDir, viewRight);
    }

    // Coin is giving us a values like 0.000000134439 instead of 0.000000000000.
    // This small difference caused circles to be projected as ellipses among other
    // problems.
    // Since SbVec3f is single precision floating point, it is only good to 6-9
    // significant decimal digits, and the rest of TechDraw works with doubles
    // that are good to 15-18 significant decimal digits.
    // But. When a float is promoted to double the value is supposed to be unchanged!
    // So where do the garbage digits come from???
    // In any case, if we restrict directions to 6 digits, we avoid the problem.
    int digits(6);
    SbVec3f dvec = viewer->getViewDirection();
    double dvecX = roundToDigits(dvec[0], digits);
    double dvecY = roundToDigits(dvec[1], digits);
    double dvecZ = roundToDigits(dvec[2], digits);
    viewDir = Base::Vector3d(dvecX, dvecY, dvecZ);
    viewDir = viewDir * (-1.0);// Inventor dir is opposite TD projection dir

    SbVec3f upvec = viewer->getUpDirection();
    double upvecX = roundToDigits(upvec[0], digits);
    double upvecY = roundToDigits(upvec[1], digits);
    double upvecZ = roundToDigits(upvec[2], digits);
    viewUp = Base::Vector3d(upvecX, upvecY, upvecZ);

    Base::Vector3d right = viewUp.Cross(viewDir);

    result = std::make_pair(viewDir, right);
    return result;
}

std::pair<Base::Vector3d, Base::Vector3d> DrawGuiUtil::getProjDirFromFace(App::DocumentObject* obj,
                                                                          std::string faceName)
{
    std::pair<Base::Vector3d, Base::Vector3d> d3Dirs = get3DDirAndRot();
    std::pair<Base::Vector3d, Base::Vector3d> dirs;
    dirs.first = Base::Vector3d(0.0, 0.0, 1.0);//set a default
    dirs.second = Base::Vector3d(1.0, 0.0, 0.0);
    Base::Vector3d projDir, rotVec;
    projDir = d3Dirs.first;
    rotVec = d3Dirs.second;

    auto ts = Part::Feature::getShape(obj, faceName.c_str(), true);
    if (ts.IsNull() || ts.ShapeType() != TopAbs_FACE) {
        Base::Console().Warning("getProjDirFromFace(%s) is not a Face\n", faceName.c_str());
        return dirs;
    }

    const TopoDS_Face& face = TopoDS::Face(ts);
    TopAbs_Orientation orient = face.Orientation();
    BRepAdaptor_Surface adapt(face);

    double u1 = adapt.FirstUParameter();
    double u2 = adapt.LastUParameter();
    double v1 = adapt.FirstVParameter();
    double v2 = adapt.LastVParameter();
    double uMid = (u1 + u2) / 2.0;
    double vMid = (v1 + v2) / 2.0;

    BRepLProp_SLProps props(adapt, uMid, vMid, 2, Precision::Confusion());
    if (props.IsNormalDefined()) {
        gp_Dir vec = props.Normal();
        projDir = Base::Vector3d(vec.X(), vec.Y(), vec.Z());
        if (orient != TopAbs_FORWARD) {
            projDir = projDir * (-1.0);
        }
    }

    return std::make_pair(projDir, rotVec);
}

// converts original value to one with only digits significant figures
double DrawGuiUtil::roundToDigits(double original, int digits)
{
    double factor = std::pow(10.0, digits);
    double temp = original * factor;
    double rounded = std::round(temp);
    temp = rounded / factor;
    return temp;
}

// Returns true if the item or any of its descendants is selected
bool DrawGuiUtil::isSelectedInTree(QGraphicsItem *item)
{
    if (item) {
        if (item->isSelected()) {
            return true;
        }

        for (QGraphicsItem *child : item->childItems()) {
           if (isSelectedInTree(child)) {
               return true;
           }
        }
    }

    return false;
}

// Selects or deselects the item and all its descendants
void DrawGuiUtil::setSelectedTree(QGraphicsItem *item, bool selected)
{
    if (item) {
        item->setSelected(selected);

        for (QGraphicsItem *child : item->childItems()) {
            setSelectedTree(child, selected);
        }
    }
}

//! the view that owns a QGI child item, or nullptr if the child is not
//! parented to a part view.
static DrawViewPart* ownerViewPart(const QGraphicsItem* item)
{
    if (!item) {
        return nullptr;
    }

    auto view = dynamic_cast<QGIViewPart*>(item->parentItem());
    if (!view) {
        return nullptr;
    }
    return dynamic_cast<DrawViewPart*>(view->getViewObject());
}

void DrawGuiUtil::rotateToAlign(const QGIEdge* edge, const Base::Vector2d& direction)
{
    DrawViewPart* dvp = ownerViewPart(edge);
    if (!dvp) {
        return;
    }

    const BaseGeomPtrVector geometry = dvp->getEdgeGeometry();
    int index = edge->getProjIndex();
    if (index < 0 || index >= static_cast<int>(geometry.size())) {
        return;
    }

    std::vector<Base::Vector3d> endPoints = geometry.at(index)->findEndPoints();
    if (endPoints.size() < 2) {
        return;
    }

    Base::Vector3d oldDirection3d = endPoints.at(0) - endPoints.at(1);
    Base::Vector2d oldDirection2d(oldDirection3d.x, oldDirection3d.y);
    rotateToAlign(dvp, oldDirection2d, direction);
}

void DrawGuiUtil::rotateToAlign(DrawViewPart* view, const Base::Vector2d& oldDirection,
                                const Base::Vector2d& newDirection)
{
    if (!view) {
        return;
    }

    // the signed angle from the old direction to the new one: which way to
    // turn follows from the two directions alone, not from which vertex was
    // picked first or which way an edge's ends run (register 699). The old
    // comparison of the two Angle()s took the wrong sense once folding by 180
    // applied: with the lower vertex first, a line at 110 deg aligned
    // vertically turned to 130.
    const double cross = oldDirection.x * newDirection.y - oldDirection.y * newDirection.x;
    const double dot = oldDirection * newDirection;
    double toRotate = Base::toDegrees(std::atan2(cross, dot));

    // a line has no way along it: turn the least amount that aligns it,
    // within (-90, 90] -- correct by -35 rather than by 145
    if (toRotate > 90.0) {
        toRotate -= 180.0;
    }
    else if (toRotate <= -90.0) {
        toRotate += 180.0;
    }

    // the directions are the page's, Y down, so a turn that is anticlockwise
    // there is clockwise on the drawing; Rotation is anticlockwise on the
    // drawing for a positive value, hence the minus
    view->Rotation.setValue(view->Rotation.getValue() - toRotate);
}

void DrawGuiUtil::entriesAsTheirCommands(Gui::ActionGroup* group)
{
    if (!group) {
        return;
    }
    for (QAction* entry : group->actions()) {
        Gui::Command* cmd = Gui::Application::Instance->commandManager().getCommandByName(
            entry->objectName().toLatin1().constData());
        if (!cmd) {
            continue;
        }
        entry->setText(QCoreApplication::translate(cmd->className(), cmd->getMenuText()));
        entry->setToolTip(Gui::Action::commandToolTip(cmd));
        // the status tip as Command::applyCommandData gives the command's own entry
        const char* tip = cmd->getStatusTip() ? cmd->getStatusTip() : cmd->getToolTipText();
        entry->setStatusTip(QCoreApplication::translate(cmd->className(), tip));
    }
}
