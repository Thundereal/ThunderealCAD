// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef TECHDRAWGUI_DRAGSTEPOWNER_H
#define TECHDRAWGUI_DRAGSTEPOWNER_H

#include <Gui/Application.h>
#include <Gui/Document.h>

namespace App
{
class DocumentObject;
}

namespace TechDrawGui
{

/** The step a drag on a page opens is the dragged object's own (register
 * 358): a step of its edit when that object is the one in edit, else of
 * nobody's. Without it the step is the edit's that runs in the page --
 * every press and release on the page is in that edit's EditStepScope --
 * and the edit's Cancel takes another object's drag back.
 *
 * Made where the drag writes the document, around the first change: the
 * step is counted as an edit's when it opens, which is with the first
 * change, not when it is named.
 */
class DragStepOwner
{
public:
    /// For a drag that writes \a obj, or its view provider
    explicit DragStepOwner(App::DocumentObject* obj)
        : scope(obj ? Gui::Application::Instance->getViewProvider(obj) : nullptr)
    {}

private:
    Gui::EditStepScope scope;
};

}  // namespace TechDrawGui

#endif  // TECHDRAWGUI_DRAGSTEPOWNER_H
