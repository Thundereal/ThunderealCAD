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

#ifndef TECHDRAWGUI_VIEWPROVIDERVIEW_H
#define TECHDRAWGUI_VIEWPROVIDERVIEW_H

#include <Mod/TechDraw/TechDrawGlobal.h>

#include <fastsignals/signal.h>

#include <Gui/ViewProviderDocumentObject.h>
#include <Mod/TechDraw/App/DrawView.h>

#include "ViewProviderDrawingViewExtension.h"

namespace TechDraw {
class DrawView;
}

namespace Gui {
namespace TaskView {
class TaskDialog;
}
}

namespace TechDrawGui {
class QGIView;
class MDIViewPage;
class ViewProviderPage;

class TechDrawGuiExport ViewProviderDrawingView : public Gui::ViewProviderDocumentObject,
                                                  public ViewProviderDrawingViewExtension
{
    PROPERTY_HEADER_WITH_OVERRIDE(TechDrawGui::ViewProviderDrawingView);

public:
    /// constructor
    ViewProviderDrawingView();
    /// destructor
    ~ViewProviderDrawingView() override;

    App::PropertyBool  KeepLabel;
    App::PropertyInteger StackOrder;

    void attach(App::DocumentObject *) override;
    bool useNewSelectionModel() const override {return false;}
    /// Hide the object in the view
    void hide() override;
    /// Show the object in the view
    void show() override;
    bool isShow() const override;

    void dropObject(App::DocumentObject* docObj) override;

    void onChanged(const App::Property *prop) override;
    void updateData(const App::Property*) override;

    QGIView* getQView();
    MDIViewPage* getMDIViewPage() const;
    /** Its page's view: on several pages, the one in front if it shows it,
     * else the first page's (entry 217)
     */
    Gui::MDIView *getMDIView() const override;
    /// Its page's view, opened if closed -- not show(), which would make a
    /// hidden view visible (entry 217)
    Gui::MDIView *getOrCreateMDIView() override;
    bool hasOwnView() const override
    {
        return true;
    }
    ViewProviderPage* getViewProviderPage() const;

    /** @name Restoring view provider from document load */
    //@{
    void startRestoring() override;
    void finishRestoring() override;
    //@}

    virtual TechDraw::DrawView* getViewObject() const;
    /// A warning the view's workers left (DrawView::reportLateWarning), ahead
    /// of the usual tool tip (docs/TechDrawErrors.md 3.1)
    QString getToolTip(const QByteArray& iconTag) const override;
    void showProgressMessage(const std::string featureName, const std::string text) const;

    void onGuiRepaint(const TechDraw::DrawView* dv);
    void onProgressMessage(const TechDraw::DrawView* dv,
                         const std::string featureName,
                         const std::string text);
    using Connection = fastsignals::scoped_connection;
    Connection connectGuiRepaint;
    Connection connectProgressMessage;

    virtual void stackUp();
    virtual void stackDown();
    virtual void stackTop();
    virtual void stackBottom();
    virtual int getZ() {return StackOrder.getValue();}

    const char* whoAmI() const;

    /// A colour the document stored with no opacity reads as opaque
    /// (upstream's): see the definition. The static form is for the view
    /// providers of this module that are not drawing views -- the hatches.
    void fixColorAlphaValues();
    static void fixColorAlphaValues(Gui::ViewProviderDocumentObject* vp);

    /// Ask the view to be painted once its document is no longer being
    /// restored: a page item draws no view of a restoring document. Asked
    /// by the view provider at the end of its restore, and by a page item
    /// that skipped its draw for it (QGIViewPart::draw)
    static void paintOnceRestored(const std::string& docName,
                                  const std::string& viewName,
                                  int tries);

    /// Shows \a dlg as the dialog of \a vp's edit, marked as one: a double
    /// click on another TechDraw object ends it as OK ends it
    /// (makeWayForEdit()). For the view providers' setEdit().
    static void showEditDialog(Gui::TaskView::TaskDialog* dlg,
                               const Gui::ViewProviderDocumentObject* vp);
    /// Before an edit of \a next starts from a double click: the dialog in
    /// the way of its panel -- where the panel would land, which with
    /// PerViewEdit may be no other view's (Control's blockerOf()) -- is
    /// ended. Another TechDraw object's edit as OK ends it, its values
    /// kept as their own undo step; another workbench's edit as
    /// Gui::Document::setEdit ends one, its changes kept; neither asks. A
    /// dialog that is no edit's is asked about, as Sketcher and PartDesign
    /// ask, and No keeps it. Whether the edit may start: not when the question was answered
    /// No, OK was declined, or \a next is the one in edit already.
    /// (register 315)
    static bool makeWayForEdit(const Gui::ViewProviderDocumentObject* next);
    /// The default edit of \a vp from a double click: the way made, then
    /// started; the "Edit" command it opened taken back when the edit did
    /// not start after all, and nothing else touched.
    static void startEditFor(Gui::ViewProviderDocumentObject* vp);

private:
    void multiParentPaint(std::vector<TechDraw::DrawPage*>& pages);
    void singleParentPaint(const TechDraw::DrawView* dv);

    std::string m_myName;
};

} // namespace TechDrawGui


#endif // TECHDRAWGUI_VIEWPROVIDERVIEW_H
