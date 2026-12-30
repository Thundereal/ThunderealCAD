/***************************************************************************
 *   Copyright (c) 2007 Jürgen Riegel <juergen.riegel@web.de>              *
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

#ifndef DrawPage_h_
#define DrawPage_h_

#include <set>
#include <fastsignals/signal.h>

#include <App/DocumentObject.h>
#include <App/PropertyStandard.h>
#include <Mod/TechDraw/TechDrawGlobal.h>

#include "DrawViewPart.h"


namespace TechDraw
{
class DrawTemplate;


class TechDrawExport DrawPage: public App::DocumentObject
{
    PROPERTY_HEADER_WITH_OVERRIDE(TechDraw::DrawPage);

public:
    DrawPage();
    ~DrawPage() override;

    App::PropertyLinkList Views;
    App::PropertyLink Template;
    App::PropertyBool KeepUpdated;

    App::PropertyFloatConstraint Scale;
    App::PropertyEnumeration ProjectionType;// First or Third Angle

    App::PropertyInteger NextBalloonIndex;

    /** @name methods override Feature */
    //@{
    /// recalculate the Feature
    App::DocumentObjectExecReturn* execute() override;
    //@}
    void Restore(Base::XMLReader& reader) override;
    void handleChangedPropertyType(Base::XMLReader& reader, const char* TypeName,
                                   App::Property* prop) override;

    int addView(App::DocumentObject* docObj);
    int removeView(App::DocumentObject* docObj);
    short mustExecute() const override;
    fastsignals::signal<void(const DrawPage*)> signalGuiPaint;

    /// returns the type name of the ViewProvider
    const char* getViewProviderName() const override { return "TechDrawGui::ViewProviderPage"; }

    PyObject* getPyObject() override;

    //App::DocumentObjectExecReturn * recompute(void);

    /// Check whether we've got a valid template
    /*!
     * \return boolean answer to the question: "Doest thou have a valid template?"
     */
    bool hasValidTemplate() const;
    /// The sheet of a page without a template, or with one that has not both
    /// sizes: A3 landscape, in mm (register 1470)
    static constexpr double NoTemplateWidth = 420.0;
    static constexpr double NoTemplateHeight = 297.0;
    /// Returns width of the template, or of the sheet without one
    double getPageWidth() const;
    /// Returns height of the template, or of the sheet without one
    double getPageHeight() const;
    const char* getPageOrientation() const;
    int getOrientation() const;
    bool isUnsetting() { return nowUnsetting; }
    void requestPaint();
    std::vector<App::DocumentObject*> getAllViews();

    int getNextBalloonIndex();

    //! recompute every view on the page.  reuseStored leaves alone the
    //! views that brought their projection back from the document and have
    //! not been touched since -- there is nothing for them to recompute.
    void updateAllViews(bool reuseStored = false);
    //! the dimensions, balloons, hatches and leaders, which are derived
    //! from the part views rather than from the model; but those in
    //! `madeByTheirViews`, which their part view's making makes when it ends
    //! (DrawViewPart::postHlrTasks, postFaceExtractionTasks -- register 297)
    void updateDerivedViews(const std::set<App::DocumentObject*>& madeByTheirViews = {},
                            bool enforce = false);
    //! whether any view on the page brought a projection back with it
    bool hasStoredGeometry();
    static bool GlobalUpdateDrawings();
    static bool AllowPageOverride();
    void forceRedraw(bool b) { m_forceRedraw = b; }
    bool forceRedraw() const { return m_forceRedraw; }
    void redrawCommand();

    bool canUpdate() const;

    bool hasObject(App::DocumentObject* obj);

    /** What a page owns (docs/TransactionLogJournal.md sec 37.9): its views and its
     * template, which it removes with itself. Pasted onto a live page, the
     * template stands for the live one's, a view for the live page's view
     * of its UID; both follow the page.
     */
    std::vector<App::DocumentObject*> getOwnedObjects() const override;
    App::DocumentObject* getOwnedCounterpart(const App::DocumentObject* owned,
                                             const App::DocumentObject* liveOwner,
                                             App::OwnedPaste& how) const override;

    void translateLabel(std::string context, std::string baseName, std::string uniqueName);


protected:
    void onBeforeChange(const App::Property* prop) override;
    void onChanged(const App::Property* prop) override;
    void onDocumentRestored() override;
    void unsetupObject() override;

    bool m_forceRedraw;

private:
    /// The template, if it has both sizes
    const TechDraw::DrawTemplate* sizedTemplate() const;

    static const char* ProjectionTypeEnums[];
    bool nowUnsetting;
    static App::PropertyFloatConstraint::Constraints scaleRange;
};

using DrawPagePython = App::FeaturePythonT<DrawPage>;

}//namespace TechDraw


#endif
