// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef TECHDRAWGUI_TECHDRAWHANDLER_H
#define TECHDRAWGUI_TECHDRAWHANDLER_H

#include <functional>

#include <Gui/ToolHandler.h>

#include <Mod/TechDraw/TechDrawGlobal.h>

class QAction;
class QKeyEvent;
class QKeySequence;
class QMenu;
class QMouseEvent;
class QPoint;

namespace TechDraw
{
class DrawPage;
}

namespace TechDrawGui
{
class QGVPage;

/** A tool that runs in a page (upstream 26.3's TechDrawHandler, register
 * 541): the page hands it the mouse and the keys while it is active
 * (QGVPage::activateHandler()). On our Gui::ToolHandler, which names the
 * page as the widget its cursor is set on: a page is no 3D view.
 *
 * A click mode, not a drag (docs/DragAbort.md sec 2): nothing is held down
 * between its clicks, so its own Esc ends it, and Exit in the menu its right
 * button opens (fillMenu()).
 */
class TechDrawGuiExport TechDrawHandler: public Gui::ToolHandler
{
public:
    TechDrawHandler() = default;
    ~TechDrawHandler() override = default;

    //! taken by \a page; false if there is no page to run in
    bool activate(QGVPage* page);
    void deactivate() override;
    //! ends the tool: the page lets go of it
    void quit() override;

    virtual void mouseMoveEvent(QMouseEvent* event) = 0;
    virtual void mousePressEvent(QMouseEvent* event);
    //! the right button opens the tool's menu (fillMenu())
    virtual void mouseReleaseEvent(QMouseEvent* event);
    virtual void keyPressEvent(QKeyEvent* event);
    //! Esc ends the tool
    virtual void keyReleaseEvent(QKeyEvent* event);
    /** Whether the tool takes \a event's key before any shortcut does: Esc,
     * and what the tool adds. A key that starts a shortcut ("M, M") would
     * otherwise never reach the tool -- Qt keeps it for the shortcut's next
     * key.
     */
    virtual bool takesKey(const QKeyEvent* event) const;

    /// whether the tool has modes to go through (TechDraw_NextToolMode)
    virtual bool canIterateToolMode() const
    {
        return false;
    }
    /// the tool's next mode: what TechDraw_NextToolMode's key does
    virtual void iterateToolMode()
    {}
    /** Whether \a event is the key TechDraw_NextToolMode is bound to (M
     * unless rebound in Customize > Keyboard): a tool with modes takes it
     * itself while the page has the focus.
     */
    static bool isNextToolModeKey(const QKeyEvent* event);

    /** Puts into \a menu all the tool can do at this moment, for a user with
     * no keyboard at hand (register 924): what its keys do, and what they do
     * not. The page opens it at \a viewportPos -- by the right button, the menu
     * key, a finger held on the page, Python (MDIViewPage::showMenuAt()) -- and
     * adds its own menu below. A tool puts its entries in first and calls this,
     * which adds the one every tool has: Exit.
     */
    virtual void fillMenu(QMenu* menu, const QPoint& viewportPos);
    //! Something is about to be deleted by a command: a preview made in a step
    //! of the tool's goes with its step, which that command would keep
    virtual void dropPreview()
    {}

    TechDraw::DrawPage* getPage() const;
    /** Whether the tool's page is the active window: what a tool picks is
     * picked on its page, and the selection made elsewhere is no business
     * of it (register 577).
     */
    bool isPageActive() const;

protected:
    /** An entry of the tool's menu: \a key, the key that does the same, stands
     * beside its text. \a run is called only while this is still the page's
     * tool.
     */
    QAction* addMenuEntry(QMenu* menu,
                          const char* name,
                          const QString& text,
                          const QKeySequence& key,
                          std::function<void()> run);
    //! what TechDraw_NextToolMode is bound to, or nothing
    static QKeySequence nextToolModeKeys();

    QWidget* getCursorWidget() override;

    QGVPage* viewPage = nullptr;
};

}// namespace TechDrawGui

#endif// TECHDRAWGUI_TECHDRAWHANDLER_H
