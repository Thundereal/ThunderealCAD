// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include <algorithm>

#include <QFont>
#include <QFontMetrics>
#include <QGraphicsItem>
#include <QListWidget>
#include <QPainterPath>
#include <QPushButton>
#include <QTimer>

#include <App/Document.h>
#include <Gui/Application.h>
#include <Gui/Document.h>
#include <Gui/InputHint.h>
#include <Gui/MainWindow.h>
#include <Mod/TechDraw/App/DrawPage.h>
#include <Mod/TechDraw/App/DrawUtil.h>
#include <Mod/TechDraw/App/DrawViewPart.h>

#include <Mod/TechDraw/App/Geometry.h>

#include "QGIEdge.h"
#include "PreferencesGui.h"
#include "QGIFace.h"
#include "QGIVertex.h"
#include "QGIView.h"
#include "QGSPage.h"
#include "QGVPage.h"
#include "ReattachPicker.h"
#include "Rez.h"
#include "ViewProviderPage.h"
#include "ViewProviderViewPart.h"
#include "ZVALUE.h"

using namespace TechDrawGui;

namespace
{
std::string selKey(const char* doc, const char* obj, const std::string& sub)
{
    return std::string(doc) + "#" + obj + "." + sub;
}

/// A vertex dot the picker put on the page itself, to be marked where the
/// view draws none (frames off): QGraphicsItem::data(MarkerKey)
constexpr int MarkerKey = 0x369;

/// That dot: a path item of its own, not a QGIVertex -- a view that keeps a
/// hidden item for each vertex (frames off, the point mode of register 442)
/// shows or hides its QGIVertex children as its frame comes and goes, and
/// would hide this one with them. Drawn only: not hovered, selected or
/// clicked, the page's own items under it answer those.
class MarkerDot: public QGIPrimPath
{
public:
    explicit MarkerDot(double diameter)
    {
        QPainterPath path;
        path.addEllipse(-diameter / 2.0, -diameter / 2.0, diameter, diameter);
        setPath(path);
        setFill(PreferencesGui::vertexQColor(), Qt::SolidPattern);
        setFlag(QGraphicsItem::ItemIsSelectable, false);
        setAcceptHoverEvents(false);
        setAcceptedMouseButtons(Qt::NoButton);
    }
};

ViewProviderPage* pageVP(App::DocumentObject* page)
{
    if (!page || !page->isAttachedToDocument()) {
        return nullptr;
    }
    auto gdoc = Gui::Application::Instance->getDocument(page->getDocument());
    return gdoc ? dynamic_cast<ViewProviderPage*>(gdoc->getViewProvider(page)) : nullptr;
}

/// Every element marked on the page's scene put back as it is drawn
void unmarkAll(ViewProviderPage* vp)
{
    QGSPage* scene = vp ? vp->getQGSPage() : nullptr;
    if (!scene) {
        return;
    }
    std::vector<QGraphicsItem*> markers;
    for (QGraphicsItem* item : scene->items()) {
        if (item->data(MarkerKey).toBool()) {
            markers.push_back(item);
        }
        else if (auto prim = dynamic_cast<QGIPrimPath*>(item)) {
            if (prim->isMarked()) {
                prim->setMarked(false);
            }
        }
    }
    for (QGraphicsItem* item : markers) {
        scene->removeItem(item);
        delete item;
    }
}
}  // namespace

ReattachPicker::ReattachPicker(QListWidget* list, QPushButton* button, View view,
                               QStringList kinds, QString what, Replacer replacer,
                               QObject* parent)
    : QObject(parent),
      m_list(list),
      m_button(button),
      m_view(std::move(view)),
      m_kinds(std::move(kinds)),
      m_what(std::move(what)),
      m_replacer(std::move(replacer))
{
    // several rows walked at one press: the selected ones
    m_list->setSelectionMode(QAbstractItemView::ExtendedSelection);
    m_button->setCheckable(true);
    m_button->setProperty("blinkText", tr("Selecting"));
    for (auto& sel : Gui::Selection().getSelectionEx(nullptr, App::DocumentObject::getClassTypeId(),
                                                     Gui::ResolveMode::NoResolve)) {
        for (const std::string& sub : sel.getSubNames()) {
            m_atOpen.insert(selKey(sel.getDocName(), sel.getFeatName(), sub));
        }
    }
    connect(m_button, &QPushButton::toggled, this, &ReattachPicker::onToggled);
}

ReattachPicker::~ReattachPicker()
{
    end();
}

QListWidgetItem* ReattachPicker::rowOf(int index) const
{
    if (!m_list) {
        return nullptr;
    }
    for (int row = 0; row < m_list->count(); ++row) {
        QListWidgetItem* item = m_list->item(row);
        if (item->data(Qt::UserRole).toInt() == index && (item->flags() & Qt::ItemIsEnabled)) {
            return item;
        }
    }
    return nullptr;
}

QString ReattachPicker::rowName(int index) const
{
    QListWidgetItem* item = rowOf(index);
    return item ? item->text() : QString();
}

std::vector<int> ReattachPicker::rowsToWalk(bool* all) const
{
    std::vector<int> selected;
    std::vector<int> every;
    for (int row = 0; row < m_list->count(); ++row) {
        QListWidgetItem* item = m_list->item(row);
        if (!(item->flags() & Qt::ItemIsEnabled)) {
            continue;
        }
        const int index = item->data(Qt::UserRole).toInt();
        every.push_back(index);
        if (item->isSelected()) {
            selected.push_back(index);
        }
    }
    if (all) {
        *all = selected.empty();
    }
    return selected.empty() ? every : selected;
}

void ReattachPicker::onToggled(bool checked)
{
    if (!checked) {
        // a second press: the rows not reached are left as they are
        end();
        return;
    }
    if (m_check) {
        armSet();
        return;
    }
    TechDraw::DrawViewPart* dvp = m_view ? m_view() : nullptr;
    m_walk = dvp ? rowsToWalk(&m_all) : std::vector<int>();
    m_total = int(m_walk.size());
    m_walked = 0;
    if (m_walk.empty()) {
        QSignalBlocker block(m_button);
        m_button->setChecked(false);
        return;
    }

    // What was selected before the press: the view's elements of the kinds
    // taken go on the rows first, one each; the rest is left and named
    QStringList left;
    std::vector<Gui::SelectionObject> taken;
    for (auto& sel : Gui::Selection().getSelectionEx(nullptr, App::DocumentObject::getClassTypeId(),
                                                     Gui::ResolveMode::NoResolve)) {
        const std::vector<std::string>& subs = sel.getSubNames();
        for (const std::string& full : subs) {
            if (m_atOpen.count(selKey(sel.getDocName(), sel.getFeatName(), full))) {
                // what opened the panel: left as it is
                continue;
            }
            std::string sub = full;
            std::string::size_type dot = sub.rfind('.');
            if (dot != std::string::npos) {
                sub = sub.substr(dot + 1);
            }
            if (m_walk.empty()
                || !take(sel.getDocName(), sel.getFeatName(), sub)) {
                left << QStringLiteral("%1.%2").arg(QString::fromUtf8(sel.getFeatName()),
                                                    QString::fromStdString(full));
            }
            else {
                Gui::Selection().rmvSelection(sel.getDocName(), sel.getFeatName(), full.c_str());
            }
        }
        if (subs.empty()) {
            left << QString::fromUtf8(sel.getFeatName());
        }
    }
    if (!left.isEmpty()) {
        Gui::getMainWindow()->showMessage(
            tr("Reattach: not %1 of %2, left selected: %3")
                .arg(m_what, QString::fromUtf8(dvp->Label.getValue()),
                     left.join(QStringLiteral(", "))),
            10000);
    }
    if (m_walk.empty()) {
        // every row taken from what was selected: nothing to wait for
        m_walk.clear();
        QSignalBlocker block(m_button);
        m_button->setChecked(false);
        return;
    }

    armButton();
    setCursorOnPage(true);
    holdOwner(true);
    show();
}

void ReattachPicker::armButton()
{
    // armed: the button blinks, its width held for the wider text, so the
    // panel does not jump with it
    m_ownMinWidth = m_button->minimumWidth();
    const QFontMetrics fm(m_button->font());
    const QString own = m_button->text();
    const QString alt = m_button->property("blinkText").toString();
    const int widest = m_button->sizeHint().width() - fm.horizontalAdvance(own)
        + std::max(fm.horizontalAdvance(own), fm.horizontalAdvance(alt));
    m_button->setMinimumWidth(std::max(m_button->width(), widest));
    m_blinker.add(m_button, alt, [this]() { end(); });
}

void ReattachPicker::gatherSets(SetCheck check, SetApplier apply)
{
    m_check = std::move(check);
    m_applySet = std::move(apply);
}

QString ReattachPicker::waitingFor() const
{
    return m_gathering && !m_set.empty() && !m_setValid ? m_need : QString();
}

void ReattachPicker::armSet()
{
    TechDraw::DrawViewPart* dvp = m_view ? m_view() : nullptr;
    if (!dvp || rowsToWalk(nullptr).empty()) {
        QSignalBlocker block(m_button);
        m_button->setChecked(false);
        return;
    }
    m_gathering = true;
    m_set.clear();
    m_setValid = false;
    m_applied = false;
    m_need = m_said = m_check(m_set).said;

    // What was selected before the press, of the view and of the kinds
    // taken, gathered first; the rest left and named
    QStringList left;
    for (auto& sel : Gui::Selection().getSelectionEx(nullptr, App::DocumentObject::getClassTypeId(),
                                                     Gui::ResolveMode::NoResolve)) {
        const std::vector<std::string>& subs = sel.getSubNames();
        for (const std::string& full : subs) {
            if (m_atOpen.count(selKey(sel.getDocName(), sel.getFeatName(), full))) {
                continue;
            }
            std::string sub = full;
            std::string::size_type dot = sub.rfind('.');
            if (dot != std::string::npos) {
                sub = sub.substr(dot + 1);
            }
            if (!m_gathering || !take(sel.getDocName(), sel.getFeatName(), sub)) {
                left << QStringLiteral("%1.%2").arg(QString::fromUtf8(sel.getFeatName()),
                                                    QString::fromStdString(full));
            }
            else {
                Gui::Selection().rmvSelection(sel.getDocName(), sel.getFeatName(), full.c_str());
            }
        }
        if (subs.empty()) {
            left << QString::fromUtf8(sel.getFeatName());
        }
    }
    if (!left.isEmpty()) {
        Gui::getMainWindow()->showMessage(
            tr("Reattach: not %1 of %2, left selected: %3")
                .arg(m_what, QString::fromUtf8(dvp->Label.getValue()),
                     left.join(QStringLiteral(", "))),
            10000);
    }
    if (!m_gathering) {
        // a full set made of what was selected: nothing to wait for
        return;
    }
    armButton();
    setCursorOnPage(true);
    holdOwner(true);
    show();
}

void ReattachPicker::gather(const std::string& sub)
{
    if (std::find(m_set.begin(), m_set.end(), sub) != m_set.end()) {
        m_said = tr("Reattach: %1 is picked already. %2")
                     .arg(QString::fromStdString(sub), m_need);
        return;
    }
    m_set.push_back(sub);
    const SetVerdict verdict = m_check(m_set);
    m_said = verdict.said;
    if (verdict.refused) {
        m_set.pop_back();
        return;
    }
    m_need = verdict.said;
    m_setValid = verdict.valid;
    if (!verdict.valid) {
        return;
    }
    const bool first = !m_applied;
    m_applied = true;
    m_busy = true;
    if (m_applySet) {
        m_applySet(m_set, first);
    }
    m_busy = false;
    if (verdict.full) {
        end();
    }
}

void ReattachPicker::holdOwner(bool on)
{
    if (on) {
        TechDraw::DrawViewPart* dvp = m_view ? m_view() : nullptr;
        if (!m_heldFrame.empty() || !dvp || !m_kinds.contains(QStringLiteral("Vertex"))) {
            return;
        }
        m_heldFrame = dvp->getFullName();
        QGIView::holdFrame(m_heldFrame, true);
        return;
    }
    if (m_heldFrame.empty()) {
        return;
    }
    const std::string held = m_heldFrame;
    m_heldFrame.clear();
    QGIView::holdFrame(held, false);
}

bool ReattachPicker::take(const std::string& docName, const std::string& objName,
                          const std::string& sub)
{
    TechDraw::DrawViewPart* dvp = m_view ? m_view() : nullptr;
    if (!dvp || (!m_gathering && m_walk.empty()) || docName != dvp->getDocument()->getName()
        || objName != dvp->getNameInDocument()) {
        return false;
    }
    std::string kind;
    try {
        kind = TechDraw::DrawUtil::getGeomTypeFromName(sub);
    }
    catch (const Base::Exception&) {
        return false;
    }
    if (!m_kinds.contains(QString::fromStdString(kind))) {
        return false;
    }
    if (m_gathering) {
        gather(sub);
        return true;
    }
    const int index = m_walk.front();
    m_walk.erase(m_walk.begin());
    ++m_walked;
    m_busy = true;
    if (m_replacer) {
        m_replacer(index, sub);
    }
    m_busy = false;
    return true;
}

void ReattachPicker::onSelectionChanged(const Gui::SelectionChanges& msg)
{
    if (msg.Type != Gui::SelectionChanges::AddSelection || m_busy || !isPicking()) {
        return;
    }
    if (!msg.pDocName || !msg.pObjectName || !msg.pSubName) {
        return;
    }
    std::string sub(msg.pSubName);
    std::string::size_type dot = sub.rfind('.');
    if (dot != std::string::npos) {
        sub = sub.substr(dot + 1);
    }
    if (!take(msg.pDocName, msg.pObjectName, sub)) {
        // not an element of the view, or not of a kind taken: waited past,
        // and said (register 305 (b))
        TechDraw::DrawViewPart* dvp = m_view ? m_view() : nullptr;
        Gui::getMainWindow()->showMessage(
            tr("Reattach: pick %1 of %2")
                .arg(m_what, dvp ? QString::fromUtf8(dvp->Label.getValue()) : QString()),
            5000);
        return;
    }
    // the pick done with, so that the next one is a pick of its own
    QTimer::singleShot(0, this, []() { Gui::Selection().clearSelection(); });
    next();
}

void ReattachPicker::next()
{
    if (m_gathering) {
        show();
        return;
    }
    if (m_walk.empty()) {
        end();
        return;
    }
    show();
}

void ReattachPicker::refreshed()
{
    if (isPicking()) {
        show();
    }
}

void ReattachPicker::show()
{
    if (m_gathering) {
        // every row is replaced by the set: all bold
        if (m_list) {
            for (int row = 0; row < m_list->count(); ++row) {
                QListWidgetItem* item = m_list->item(row);
                QFont font = item->font();
                font.setBold(bool(item->flags() & Qt::ItemIsEnabled));
                item->setFont(font);
            }
        }
        // what is picked so far marked, or before any pick what is to be
        // replaced
        std::vector<std::string> marked = m_set;
        if (marked.empty() && m_list) {
            for (int index : rowsToWalk(nullptr)) {
                marked.push_back(rowName(index).toStdString());
            }
        }
        markOnPage(marked);
        Gui::getMainWindow()->showHints({
            {.message = m_said, .sequences = {}},
            {.message = tr("%1 ends"), .sequences = {{Gui::InputHint::UserInput::KeyEscape}}},
        });
        m_hints = true;
        return;
    }
    if (!m_list || m_walk.empty()) {
        return;
    }
    const int index = m_walk.front();
    for (int row = 0; row < m_list->count(); ++row) {
        QListWidgetItem* item = m_list->item(row);
        QFont font = item->font();
        font.setBold(item->data(Qt::UserRole).toInt() == index
                     && (item->flags() & Qt::ItemIsEnabled));
        item->setFont(font);
    }
    if (QListWidgetItem* item = rowOf(index)) {
        m_list->scrollToItem(item);
    }
    markOnPage({rowName(index).toStdString()});

    TechDraw::DrawViewPart* dvp = m_view ? m_view() : nullptr;
    QString text;
    if (m_all && m_total > 1) {
        // none selected walks them all: said from the first, so that the
        // user who wanted one sees why a second press ends it early
        text = tr("Reattach %1 (%2 of %3, all rows; select rows for fewer): pick %4 of %5")
                   .arg(rowName(index))
                   .arg(m_walked + 1)
                   .arg(m_total)
                   .arg(m_what, dvp ? QString::fromUtf8(dvp->Label.getValue()) : QString());
    }
    else {
        text = tr("Reattach %1 (%2 of %3): pick %4 of %5")
                   .arg(rowName(index))
                   .arg(m_walked + 1)
                   .arg(m_total)
                   .arg(m_what, dvp ? QString::fromUtf8(dvp->Label.getValue()) : QString());
    }
    Gui::getMainWindow()->showHints({
        {.message = text, .sequences = {}},
        {.message = tr("%1 ends"), .sequences = {{Gui::InputHint::UserInput::KeyEscape}}},
    });
    m_hints = true;
}

void ReattachPicker::unshow()
{
    if (m_list) {
        for (int row = 0; row < m_list->count(); ++row) {
            QListWidgetItem* item = m_list->item(row);
            QFont font = item->font();
            if (font.bold()) {
                font.setBold(false);
                item->setFont(font);
            }
        }
    }
    unmarkAll(pageVP(m_page.getObject()));
    if (m_hints) {
        m_hints = false;
        if (auto mw = Gui::getMainWindow()) {
            mw->hideHints();
        }
    }
}

void ReattachPicker::end()
{
    const bool armed = m_button && m_blinker.contains(m_button);
    m_walk.clear();
    m_gathering = false;
    m_set.clear();
    m_setValid = false;
    holdOwner(false);
    if (armed) {
        m_blinker.remove(m_button);
        m_button->setMinimumWidth(m_ownMinWidth);
    }
    if (m_button && m_button->isChecked()) {
        QSignalBlocker block(m_button);
        m_button->setChecked(false);
    }
    setCursorOnPage(false);
    unshow();
    m_page = App::DocumentObjectT();
}

void ReattachPicker::setCursorOnPage(bool on)
{
    if (on) {
        TechDraw::DrawViewPart* dvp = m_view ? m_view() : nullptr;
        m_page = App::DocumentObjectT(dvp ? dvp->findParentPage() : nullptr);
    }
    ViewProviderPage* vp = pageVP(m_page.getObject());
    if (QGVPage* view = vp ? vp->getQGVPage() : nullptr) {
        view->setPickCursor(on);
    }
}

void ReattachPicker::markOnPage(const std::vector<std::string>& elements)
{
    ViewProviderPage* vp = pageVP(m_page.getObject());
    unmarkAll(vp);
    TechDraw::DrawViewPart* dvp = m_view ? m_view() : nullptr;
    QGSPage* scene = vp ? vp->getQGSPage() : nullptr;
    QGIView* qgiv = scene && dvp ? scene->findQViewForDocObj(dvp) : nullptr;
    if (!qgiv) {
        return;
    }
    for (const std::string& element : elements) {
        if (!element.empty()) {
            markOne(qgiv, dvp, element);
        }
    }
}

void ReattachPicker::markOne(QGIView* qgiv, TechDraw::DrawViewPart* dvp,
                             const std::string& element)
{
    std::string kind;
    int index = -1;
    try {
        kind = TechDraw::DrawUtil::getGeomTypeFromName(element);
        index = TechDraw::DrawUtil::getIndexFromName(element);
    }
    catch (const Base::Exception&) {
        return;
    }
    for (QGraphicsItem* child : qgiv->childItems()) {
        QGIPrimPath* prim = nullptr;
        if (auto edge = dynamic_cast<QGIEdge*>(child)) {
            if (kind == "Edge" && edge->getProjIndex() == index) {
                prim = edge;
            }
        }
        else if (auto vertex = dynamic_cast<QGIVertex*>(child)) {
            // one the page keeps hidden (frames off: the point mode's,
            // register 442) would show no mark -- found, it counts as not
            // found, and the picker's own dot stands for it. Its
            // visibility is the page's, never changed here (register 369)
            if (kind == "Vertex" && vertex->getProjIndex() == index && vertex->isVisible()) {
                prim = vertex;
            }
        }
        else if (auto face = dynamic_cast<QGIFace*>(child)) {
            if (kind == "Face" && face->getProjIndex() == index) {
                prim = face;
            }
        }
        if (prim) {
            prim->setMarked(true);
            return;
        }
    }
    // A vertex the view draws no dot for (frames off), or only a hidden
    // one: a dot of the picker's own, marked, there while the mark is
    if (kind == "Vertex") {
        const std::vector<TechDraw::VertexPtr> verts = dvp->getVertexGeometry();
        if (index < 0 || index >= int(verts.size()) || !verts[index]) {
            return;
        }
        auto gdoc = Gui::Application::Instance->getDocument(dvp->getDocument());
        auto vpp = gdoc ? dynamic_cast<ViewProviderViewPart*>(gdoc->getViewProvider(dvp))
                        : nullptr;
        auto marker = new MarkerDot(Rez::guiX(vpp ? vpp->lineWidthScaled() : 0.5)
                                    * (vpp ? vpp->VertexScale.getValue() : 3.0));
        qgiv->addToGroup(marker);
        marker->setData(MarkerKey, true);
        marker->setPos(Rez::guiX(verts[index]->x()), Rez::guiX(verts[index]->y()));
        marker->setZValue(ZVALUE::VERTEX);
        marker->setMarked(true);
    }
}

#include "moc_ReattachPicker.cpp"  // NOLINT
