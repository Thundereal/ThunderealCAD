// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef TECHDRAWGUI_REATTACHPICKER_H
#define TECHDRAWGUI_REATTACHPICKER_H

#include <functional>
#include <set>
#include <string>
#include <vector>

#include <QObject>
#include <QPointer>
#include <QString>
#include <QStringList>

#include <App/DocumentObserver.h>
#include <Gui/Selection.h>
#include <Gui/WidgetBlinker.h>
#include <Mod/TechDraw/TechDrawGlobal.h>

class QListWidget;
class QListWidgetItem;
class QPushButton;

namespace TechDraw
{
class DrawViewPart;
}

namespace TechDrawGui
{
class QGIView;

/** Reattach in a panel's reference list: the references walked one after
 * another, each put on the element picked for it on the page (register 369,
 * the user: "Techdraw reattach mode has no visual feedback for user to know
 * when it is in the selection mode. the mode should support multiple
 * selection ... check PartDesign feature's selection mode and visual
 * feedback with blinking buttons. also maybe considering mouse pointer
 * change").
 *
 * Pressed, Reattach blinks "Selecting" (Gui::WidgetBlinker, as PartDesign's
 * pick buttons), the page shows a cross pointer, and the row being replaced
 * is bold in the list and its element marked on the page in the preselect
 * colour -- drawn so, not selected. The status bar's hints say which row,
 * out of how many, what to pick and that Esc ends.
 *
 * The rows walked are the ones selected in the list, in list order; with
 * none selected, all of them. Elements of the view, of the kinds taken,
 * selected before the press (and after the panel opened: not what opened
 * it) go on the rows first, one each; what else is selected is left so and
 * named. The mode ends after the last row, on a
 * second press, on Esc (on the page or in the panel), or with the panel.
 * Each row put on an element is one undo step, as the replacer makes it.
 *
 * Or, set with gatherSets(), the picks gathered into a new set of
 * references, not walked one for one (a dimension's: one edge, two edges,
 * two vertices, an edge and a vertex). Each pick that leaves a set the
 * check finds valid puts it on the references at once; one that leaves a
 * set that can grow waits for more, still armed; a full set ends it. The
 * status bar says what the set still needs.
 *
 * Armed, the view's vertex dots are shown, with its frame, as if the
 * page's frames were on (QGIView::holdFrame()), where the kinds taken
 * include vertices: frames off, the page draws none to pick.
 */
class ReattachPicker: public QObject, public Gui::SelectionObserver
{
    Q_OBJECT

public:
    /// The view the references are into
    using View = std::function<TechDraw::DrawViewPart*()>;
    /// Reference `index` put on `subName`; false if it could not be
    using Replacer = std::function<bool(int index, const std::string& subName)>;

    /** `kinds`: the element types taken ("Edge", "Vertex", "Face"); `what`:
     * them as a user reads them ("an edge or a vertex"). A list row's
     * Qt::UserRole is the reference's index; a disabled row is not walked.
     */
    ReattachPicker(QListWidget* list, QPushButton* button, View view, QStringList kinds,
                   QString what, Replacer replacer, QObject* parent);
    ~ReattachPicker() override;

    /// What a set of picks makes, as the panel's check says
    struct SetVerdict
    {
        /// Makes the references: put on them
        bool valid = false;
        /// Can take no more: valid, it ends the picking
        bool full = false;
        /// The last pick can be in no valid set with the others: dropped
        bool refused = false;
        /// The status bar's words for it: what it still needs, or why the
        /// pick was dropped
        QString said;
    };
    using SetCheck = std::function<SetVerdict(const std::vector<std::string>& subs)>;
    /// The set put on the references; `first`: the first of this press
    using SetApplier = std::function<bool(const std::vector<std::string>& subs, bool first)>;
    /// Picks gathered into sets, checked with `check`, put on the
    /// references with `apply` -- not walked one for one
    void gatherSets(SetCheck check, SetApplier apply);
    /// Picks gathered that make no references yet: what they wait for;
    /// empty otherwise
    QString waitingFor() const;

    /// Whether Reattach is waiting for a pick
    bool isPicking() const
    {
        return m_gathering || !m_walk.empty();
    }
    /// End the waiting, the references as they are
    void end();
    /// The list was filled anew: its row being replaced shown again
    void refreshed();

private:
    void onToggled(bool checked);
    /// The button blinking, its width held
    void armButton();
    /// Gathering started: what was selected before taken first
    void armSet();
    /// `sub` added to the set gathered
    void gather(const std::string& sub);
    /// The page's dots of the view shown while armed, or no longer
    void holdOwner(bool on);
    void onSelectionChanged(const Gui::SelectionChanges& msg) override;
    /// The rows to walk, their reference indices: the selected ones, or with
    /// none selected all of them (`all` then true)
    std::vector<int> rowsToWalk(bool* all) const;
    QListWidgetItem* rowOf(int index) const;
    /// Put the current row on `sub`, and go on to the next; false if `sub`
    /// is not of the view or of the kinds taken
    bool take(const std::string& docName, const std::string& objName, const std::string& sub);
    void next();
    /// The current row's look: bold, its element marked, the hints
    void show();
    /// What show() put up taken down
    void unshow();
    void setCursorOnPage(bool on);
    void markOnPage(const std::vector<std::string>& elements);
    void markOne(QGIView* qgiv, TechDraw::DrawViewPart* dvp, const std::string& element);
    QString rowName(int index) const;

    QPointer<QListWidget> m_list;
    QPointer<QPushButton> m_button;
    View m_view;
    QStringList m_kinds;
    QString m_what;
    Replacer m_replacer;
    Gui::WidgetBlinker m_blinker;
    /// Reference indices still to do, the current one first
    std::vector<int> m_walk;
    int m_walked = 0;
    int m_total = 0;
    /// None selected at the press: all rows walked
    bool m_all = false;
    /// What was selected when the panel opened -- what opened it, a
    /// centre line's own edge say: not taken at the press
    std::set<std::string> m_atOpen;
    /// The page the cursor and the mark were put on
    App::DocumentObjectT m_page;
    bool m_hints = false;
    int m_ownMinWidth = 0;
    bool m_busy = false;

    SetCheck m_check;
    SetApplier m_applySet;
    bool m_gathering = false;
    std::vector<std::string> m_set;
    /// The set gathered is valid, put on the references
    bool m_setValid = false;
    /// Something of this press put on the references
    bool m_applied = false;
    /// What the set gathered still needs, and what the status bar says
    QString m_need;
    QString m_said;
    /// The view whose frame and dots are held shown (its full name)
    std::string m_heldFrame;
};

}  // namespace TechDrawGui

#endif  // TECHDRAWGUI_REATTACHPICKER_H
