// SPDX-License-Identifier: LGPL-2.1-or-later

/****************************************************************************
 *   This file is part of FreeCAD.                                          *
 *                                                                          *
 *   FreeCAD is free software: you can redistribute it and/or modify it     *
 *   under the terms of the GNU Lesser General Public License as            *
 *   published by the Free Software Foundation, either version 2.1 of the   *
 *   License, or (at your option) any later version.                        *
 *                                                                          *
 *   FreeCAD is distributed in the hope that it will be useful, but         *
 *   WITHOUT ANY WARRANTY; without even the implied warranty of             *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU       *
 *   Lesser General Public License for more details.                        *
 *                                                                          *
 *   You should have received a copy of the GNU Lesser General Public       *
 *   License along with FreeCAD. If not, see                                *
 *   <https://www.gnu.org/licenses/>.                                       *
 ***************************************************************************/

#include "PreCompiled.h"

#include <algorithm>

#include <QCoreApplication>
#include <QMdiArea>
#include <QMdiSubWindow>
#include <QMessageBox>
#include <QPainter>
#include <QPushButton>
#include <QTimer>

#include <App/Document.h>
#include <App/DocumentObject.h>

#include "OpenEdits.h"
#include "Application.h"
#include "Control.h"
#include "Document.h"
#include "MDIView.h"
#include "MainWindow.h"
#include "TaskOwner.h"
#include "TaskView/TaskDialog.h"
#include "TreeParams.h"
#include "ViewArea.h"
#include "ViewProviderDocumentObject.h"
#include "ViewerContext.h"

using namespace Gui;

namespace
{

/// The icon a tab had before it was marked
const char* const PlainIcon = "openEditPlainIcon";

/// The panel of the edit of \a vp, and of no other
TaskView::TaskDialog* panelOf(Gui::Document* gdoc, const ViewProvider* vp)
{
    const auto shown = Control().shownDialogs();
    for (auto dlg : shown) {
        const auto& content = dlg->getDialogContent();
        if (!content.empty() && Control().editViewProviderOf(content.front()) == vp)
            return dlg;
    }
    // A view of its own an edit runs in, or a panel without content
    auto view = OpenEdits::viewOf(gdoc, vp);
    auto dlg = view ? Control().activeDialog(TaskOwner(view)) : nullptr;
    return dlg && dlg->owner() == TaskOwner(view) ? dlg : nullptr;
}

/// The window a view has its tab by: the split view it is a cell of, or itself
QWidget* windowOf(MDIView* view)
{
    if (auto area = ViewArea::areaOf(view))
        return area;
    return view;
}

}  // namespace

QIcon OpenEdits::marked(const QIcon& icon)
{
    constexpr int Size = 64;
    QPixmap base = icon.pixmap(QSize(Size, Size), 1.0);
    QPixmap px(Size, Size);
    px.fill(Qt::transparent);
    QPainter painter(&px);
    painter.setRenderHint(QPainter::Antialiasing);
    painter.setRenderHint(QPainter::SmoothPixmapTransform);
    painter.drawPixmap(px.rect(), base);

    // Bright whatever the theme: the row's green is made to be written on
    const auto row = App::Color::fromPackedRGB<QColor>(TreeParams::getTreeEditColor());
    const QColor disc = QColor::fromHsv(row.hsvHue(), std::max(row.hsvSaturation(), 200), 165);
    const QRectF rect(22, 22, 41, 41);
    painter.setPen(QPen(Qt::white, 4));
    painter.setBrush(disc);
    painter.drawEllipse(rect);
    // The pencil, a thick stroke and its point
    painter.setPen(QPen(Qt::white, 9, Qt::SolidLine, Qt::FlatCap));
    painter.drawLine(QPointF(52, 33), QPointF(40, 45));
    painter.setPen(Qt::NoPen);
    painter.setBrush(Qt::white);
    painter.drawPolygon(QPolygonF({QPointF(36.5, 41.5), QPointF(43.5, 48.5), QPointF(32, 53)}));
    painter.end();
    return QIcon(px);
}

std::vector<ViewProviderDocumentObject*> OpenEdits::of(Gui::Document* gdoc)
{
    std::vector<ViewProviderDocumentObject*> vps;
    auto add = [&vps](ViewProvider* vp) {
        auto vpd = freecad_cast<ViewProviderDocumentObject*>(vp);
        if (vpd && std::find(vps.begin(), vps.end(), vpd) == vps.end())
            vps.push_back(vpd);
    };
    add(gdoc->getEditViewProvider());
    for (auto obj : gdoc->getDocument()->getObjects()) {
        auto vp = gdoc->getViewProvider(obj);
        if (gdoc->isEditViewProvider(vp))
            add(vp);
    }
    return vps;
}

MDIView* OpenEdits::viewOf(Gui::Document* gdoc, const ViewProvider* vp)
{
    if (auto viewer = gdoc->editingViewerOf(vp)) {
        if (auto view = TaskOwner(viewer).mdiView())
            return view;
    }
    // One of its own, a TechDraw page's
    auto vpd = freecad_cast<const ViewProviderDocumentObject*>(vp);
    if (vpd && vpd->hasOwnView()) {
        if (auto view = const_cast<ViewProviderDocumentObject*>(vpd)->getMDIView())
            return view;
    }
    return gdoc->getActiveView();
}

bool OpenEdits::goTo(Gui::Document* gdoc, const ViewProvider* vp)
{
    auto view = viewOf(gdoc, vp);
    if (!view)
        return false;
    getMainWindow()->setActiveWindow(view);
    return true;
}

bool OpenEdits::finish(Gui::Document* gdoc, const ViewProvider* vp)
{
    if (!gdoc->isEditViewProvider(vp))
        return true;
    const std::string name = gdoc->getDocument()->getName();
    QPointer<MDIView> before = getMainWindow()->activeWindow();
    // A panel works on the active document as it closes
    goTo(gdoc, vp);
    if (auto dlg = panelOf(gdoc, vp)) {
        Control().accept(dlg->owner());
    }
    else {
        gdoc->resetEditOf(vp);
    }
    gdoc = Application::Instance->getDocument(name.c_str());
    if (gdoc && gdoc->isEditViewProvider(vp))
        return false;
    if (before)
        getMainWindow()->setActiveWindow(before);
    return true;
}

bool OpenEdits::sayInTheWay(const QString& title,
                            const QString& said,
                            Gui::Document* gdoc,
                            const ViewProvider* vp)
{
    auto asking = ViewerContext::current();
    if ((asking && asking->cameraIsRemote()) || !getMainWindow())
        return false;
    auto view = viewOf(gdoc, vp);
    if (!view || view == getMainWindow()->activeWindow())
        return false;

    // One at a time: a key held down asks many times
    static QPointer<QMessageBox> open;
    if (open)
        delete open.data();
    auto box = new QMessageBox(QMessageBox::Information, title, said, QMessageBox::Close,
                               getMainWindow());
    open = box;
    box->setObjectName(QStringLiteral("EditInTheWay"));
    box->setAttribute(Qt::WA_DeleteOnClose);
    box->setModal(false);
    auto go = box->addButton(QObject::tr("Go there"), QMessageBox::AcceptRole);
    auto end = box->addButton(QObject::tr("Finish that edit"), QMessageBox::AcceptRole);
    end->setToolTip(QObject::tr("Ends it as OK in its task panel does. "
                                "Where the panel does not take OK, it is brought to the front."));

    // The edit may have ended, and its document closed, by the time of the click
    auto act = [name = std::string(gdoc->getDocument()->getName()), vp](
                   bool (*what)(Gui::Document*, const ViewProvider*)) {
        auto doc = Application::Instance->getDocument(name.c_str());
        if (doc && doc->isEditViewProvider(vp))
            what(doc, vp);
    };
    QObject::connect(go, &QPushButton::clicked, [act] { act(&OpenEdits::goTo); });
    // After the box has closed: the panel may ask something of its own
    QObject::connect(end, &QPushButton::clicked, [act] {
        QTimer::singleShot(0, getMainWindow(), [act] { act(&OpenEdits::finish); });
    });
    box->show();
    return true;
}

OpenEditMarks::OpenEditMarks(QObject* parent)
    : QObject(parent)
{
    connections.emplace_back(Application::Instance->signalInEdit.connect(
        [this](const ViewProviderDocumentObject&) { later(); }));
    connections.emplace_back(Application::Instance->signalResetEdit.connect(
        [this](const ViewProviderDocumentObject&) { later(); }));
}

OpenEditMarks::~OpenEditMarks() = default;

void OpenEditMarks::later()
{
    if (queued)
        return;
    queued = true;
    QTimer::singleShot(0, this, [this] {
        queued = false;
        refresh();
    });
}

void OpenEditMarks::refresh()
{
    std::vector<QWidget*> marked;
    for (auto gdoc : Application::Instance->editDocuments()) {
        for (auto vp : OpenEdits::of(gdoc)) {
            if (auto view = OpenEdits::viewOf(gdoc, vp))
                marked.push_back(windowOf(view));
        }
    }
    auto area = getMainWindow()->findChild<QMdiArea*>();
    if (!area)
        return;
    const auto windows = area->subWindowList();
    for (auto window : windows) {
        const bool now = window->widget()
            && std::find(marked.begin(), marked.end(), window->widget()) != marked.end();
        const QVariant plain = window->property(PlainIcon);
        if (now == plain.isValid())
            continue;
        if (now) {
            const QIcon icon = window->windowIcon();
            window->setProperty(PlainIcon, icon);
            window->setWindowIcon(OpenEdits::marked(icon));
        }
        else {
            window->setWindowIcon(plain.value<QIcon>());
            window->setProperty(PlainIcon, QVariant());
        }
    }
}

#include "moc_OpenEdits.cpp"
