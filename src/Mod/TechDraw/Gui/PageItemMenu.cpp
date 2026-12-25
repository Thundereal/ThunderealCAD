// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"
#ifndef _PreComp_
# include <algorithm>
# include <map>
# include <memory>
# include <optional>
# include <string>
# include <vector>
# include <QActionGroup>
# include <QCoreApplication>
# include <QGraphicsItem>
# include <QImage>
# include <QMenu>
# include <QPainter>
#endif

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <Gui/Application.h>
#include <Gui/BitmapFactory.h>
#include <Gui/Command.h>
#include <Gui/Control.h>
#include <Gui/Document.h>
#include <Gui/Selection.h>
#include <Mod/TechDraw/App/DrawPage.h>
#include <Mod/TechDraw/App/DrawUtil.h>
#include <Mod/TechDraw/App/DrawViewDimension.h>
#include <Mod/TechDraw/App/DrawViewPart.h>
#include <Mod/TechDraw/App/LineGenerator.h>

#include "DrawGuiUtil.h"
#include "LineLook.h"
#include "PageItemMenu.h"
#include "PagePick.h"
#include "QGIDecoration.h"
#include "QGIEdge.h"
#include "QGIFace.h"
#include "QGIVertex.h"
#include "QGIView.h"
#include "QGVPage.h"
#include "ViewProviderDimension.h"
#include "ViewProviderPage.h"

using namespace TechDraw;

namespace TechDrawGui
{

namespace
{

enum class Kind
{
    Dimension,
    View,
    Line,
    Point,   ///< a cosmetic vertex
    Other
};

/// An item by name: what it is may be gone by the time an entry is chosen
struct Target
{
    std::string doc;
    std::string name;
    std::string sub;   ///< "Edge3", "Vertex5"; empty for the object

    App::DocumentObject* object() const
    {
        auto document = App::GetApplication().getDocument(doc.c_str());
        return document ? document->getObject(name.c_str()) : nullptr;
    }
    DrawViewPart* part() const
    {
        return dynamic_cast<DrawViewPart*>(object());
    }
    int index() const
    {
        return DrawUtil::getIndexFromName(sub);
    }
    bool operator==(const Target& other) const
    {
        return doc == other.doc && name == other.name && sub == other.sub;
    }
};

Target targetOf(const App::DocumentObject* obj, const std::string& sub = {})
{
    return {obj->getDocument()->getName(), obj->getNameInDocument(), sub};
}

Kind kindOf(const Target& target)
{
    if (!target.sub.empty()) {
        return DrawUtil::getGeomTypeFromName(target.sub) == "Edge" ? Kind::Line : Kind::Point;
    }
    auto obj = target.object();
    if (dynamic_cast<DrawViewDimension*>(obj)) {
        return Kind::Dimension;
    }
    return DrawGuiUtil::canLock(dynamic_cast<DrawView*>(obj)) || dynamic_cast<DrawViewPart*>(obj)
        ? Kind::View
        : Kind::Other;
}

/// What \a item stands for on the page, as a click on it selects it -- but a
/// face, and a point the part has, for the view they are of
std::optional<Target> targetOf(QGraphicsItem* item)
{
    for (; item; item = item->parentItem()) {
        std::string sub;
        if (auto edge = dynamic_cast<QGIEdge*>(item)) {
            sub = DrawUtil::makeGeomName("Edge", edge->getProjIndex());
        }
        else if (auto vertex = dynamic_cast<QGIVertex*>(item)) {
            sub = DrawUtil::makeGeomName("Vertex", vertex->getProjIndex());
        }
        else if (auto deco = dynamic_cast<QGIDecoration*>(item)) {
            // a section line, a detail's circle: the view it is of
            if (auto obj = deco->getFeatureT().getObject()) {
                return targetOf(obj);
            }
        }
        if (!sub.empty()) {
            auto view = dynamic_cast<QGIView*>(item->parentItem());
            auto part = view ? dynamic_cast<DrawViewPart*>(view->getViewObject()) : nullptr;
            if (!part || part->isRemoving()) {
                return std::nullopt;
            }
            if (dynamic_cast<QGIVertex*>(item)) {
                auto point = part->getProjVertexByIndex(DrawUtil::getIndexFromName(sub));
                if (!point || point->getCosmeticTag().empty()) {
                    return targetOf(part);
                }
            }
            return targetOf(part, sub);
        }
        if (auto view = dynamic_cast<QGIView*>(item)) {
            auto obj = view->getViewObject();
            if (!obj || obj->isRemoving()) {
                return std::nullopt;
            }
            return targetOf(obj);
        }
    }
    return std::nullopt;
}

/// What is under the pointer
struct Hit
{
    Target item;                  ///< what the menu is of
    std::optional<Target> pick;   ///< the edge, the vertex or the face there, any vertex
};

bool isFace(const Target& target)
{
    return !target.sub.empty() && DrawUtil::getGeomTypeFromName(target.sub) == "Face";
}

/// The edge, the vertex or the face \a item is, as a click on it selects it
std::optional<Target> pickOf(QGraphicsItem* item)
{
    std::string sub;
    if (auto edge = dynamic_cast<QGIEdge*>(item)) {
        sub = DrawUtil::makeGeomName("Edge", edge->getProjIndex());
    }
    else if (auto vertex = dynamic_cast<QGIVertex*>(item)) {
        sub = DrawUtil::makeGeomName("Vertex", vertex->getProjIndex());
    }
    else if (auto face = dynamic_cast<QGIFace*>(item)) {
        // what is drawn of a section's cut, and a hatch's last good region,
        // have no number: they are no face of the view to measure
        if (face->getProjIndex() >= 0) {
            sub = DrawUtil::makeGeomName("Face", face->getProjIndex());
        }
    }
    auto view = sub.empty() ? nullptr : dynamic_cast<QGIView*>(item->parentItem());
    auto part = view ? dynamic_cast<DrawViewPart*>(view->getViewObject()) : nullptr;
    if (!part || part->isRemoving()) {
        return std::nullopt;
    }
    return targetOf(part, sub);
}

std::optional<Hit> targetAt(QGVPage* page, const QPointF& scenePos)
{
    if (!page->scene()) {
        return std::nullopt;
    }
    const QList<QGraphicsItem*> under = page->items(page->mapFromScene(scenePos));
    // What a click on the item selects; for what is drawn over the faces of a
    // section, its cut, which no click selects: the face of the view under it
    auto pickThere = [&under](QGraphicsItem* item) {
        // a hatch's tiles, and the area they lie in, are part of the face
        while (item && !dynamic_cast<QGIPrimPath*>(item) && !dynamic_cast<QGIView*>(item)) {
            item = item->parentItem();
        }
        std::optional<Target> pick = pickOf(item);
        if (!pick && dynamic_cast<QGIFace*>(item)) {
            for (auto below : under) {
                if (below->isVisible() && below->parentItem() == item->parentItem()
                    && dynamic_cast<QGIFace*>(below) && (pick = pickOf(below))) {
                    break;
                }
            }
        }
        return pick;
    };
    QGraphicsItem* picked = PagePick::pick(under, scenePos);
    if (auto target = targetOf(picked)) {
        return Hit {*target, pickThere(picked)};
    }
    // a view's frame, a picture, the paper between a view's lines
    for (auto item : under) {
        if (item->isVisible()) {
            if (auto target = targetOf(item)) {
                return Hit {*target, pickThere(item)};
            }
        }
    }
    return std::nullopt;
}

/// Everything selected, once each
std::vector<Target> selectedItems()
{
    std::vector<Target> selected;
    for (auto& sel : Gui::Selection().getSelectionEx("*", App::DocumentObject::getClassTypeId(),
                                                     Gui::ResolveMode::NoResolve)) {
        auto obj = sel.getObject();
        if (!obj) {
            continue;
        }
        if (sel.getSubNames().empty()) {
            selected.push_back(targetOf(obj));
        }
        for (auto& sub : sel.getSubNames()) {
            // a face stands for its view, as it does under the pointer
            const bool whole = sub.empty() || DrawUtil::getGeomTypeFromName(sub) == "Face";
            Target target = targetOf(obj, whole ? std::string() : sub);
            if (std::find(selected.begin(), selected.end(), target) == selected.end()) {
                selected.push_back(target);
            }
        }
    }
    return selected;
}

/// \a items selected, and nothing else
void selectOnly(const std::vector<Target>& items)
{
    Gui::Selection().clearSelection();
    for (auto& item : items) {
        Gui::Selection().addSelection(item.doc.c_str(), item.name.c_str(),
                                      item.sub.empty() ? nullptr : item.sub.c_str());
    }
}

/// Whether \a target is an edge or a vertex of a view: what a dimension takes
bool isPick(const Target& target)
{
    if (target.sub.empty() || !target.part()) {
        return false;
    }
    const std::string type = DrawUtil::getGeomTypeFromName(target.sub);
    return type == "Edge" || type == "Vertex";
}

/// The faces selected in views of \a page
std::vector<Target> selectedFaces(const Target& page)
{
    std::vector<Target> faces;
    for (auto& sel : Gui::Selection().getSelectionEx("*", App::DocumentObject::getClassTypeId(),
                                                     Gui::ResolveMode::NoResolve)) {
        auto part = dynamic_cast<DrawViewPart*>(sel.getObject());
        auto itsPage = part ? part->findParentPage() : nullptr;
        if (!itsPage || !(targetOf(itsPage) == page)) {
            continue;
        }
        for (auto& sub : sel.getSubNames()) {
            const Target target = targetOf(part, sub);
            if (isFace(target)) {
                faces.push_back(target);
            }
        }
    }
    return faces;
}

/** The items the entries work on: every one selected of the kind of \a hit
 * where it is one of them; else it alone, selected now.
 *
 * A point the part has gives the menu of its view, and so does the paper
 * between a view's lines. Edges and vertices picked for a dimension stay
 * picked there (register 956): the menu begins with it. With none picked, the
 * face there is what is selected, as a click on it does; the entries of the
 * menu are its view's.
 */
std::vector<Target> takeSelection(const Hit& under, const Target& page)
{
    const Target& hit = under.item;
    const std::vector<Target> selected = selectedItems();
    auto isSelected = [&selected](const Target& target) {
        return std::find(selected.begin(), selected.end(), target) != selected.end();
    };
    const bool onFace = under.pick && isFace(*under.pick);
    if (onFace) {
        const bool itsPicks =
            std::any_of(selected.begin(), selected.end(), [&hit](const Target& target) {
                return target.doc == hit.doc && target.name == hit.name && isPick(target);
            });
        const std::vector<Target> faces = selectedFaces(page);
        const bool picked = std::find(faces.begin(), faces.end(), *under.pick) != faces.end();
        // the view itself is selected, not a face of it, which stands for it
        // in what is selected: one of several to lock or to delete
        const bool whole = isSelected(hit)
            && std::none_of(faces.begin(), faces.end(), [&hit](const Target& face) {
                               return face.doc == hit.doc && face.name == hit.name;
                           });
        if (!itsPicks && !picked && !whole) {
            selectOnly({*under.pick});
        }
        if (!whole) {
            return {hit};
        }
    }
    else if (under.pick && !(*under.pick == hit)) {
        // one of the part's own points
        if (!isSelected(*under.pick)) {
            selectOnly({*under.pick});
        }
        return {hit};
    }
    if (!isSelected(hit)) {
        const bool ofItsPicks = !under.pick && kindOf(hit) == Kind::View
            && std::any_of(selected.begin(), selected.end(), [&hit](const Target& target) {
                   return target.doc == hit.doc && target.name == hit.name && isPick(target);
               });
        if (!ofItsPicks) {
            selectOnly({hit});
        }
        return {hit};
    }
    const Kind kind = kindOf(hit);
    std::vector<Target> same;
    for (auto& target : selected) {
        if (kindOf(target) == kind) {
            same.push_back(target);
        }
    }
    return same;
}

/// The steps made while it lives are booked to a page, whichever window is
/// active and whatever input came last (docs/MultiViewEdit.md sec 12.2)
class OnPage
{
public:
    explicit OnPage(const Target& page)
        : m_before(App::GetApplication().getInputView())
    {
        auto obj = page.object();
        auto gdoc = obj ? Gui::Application::Instance->getDocument(obj->getDocument()) : nullptr;
        if (gdoc) {
            App::GetApplication().setInputView(gdoc->undoViewIdOf(obj));
        }
    }
    ~OnPage()
    {
        App::GetApplication().setInputView(m_before);
    }
    OnPage(const OnPage&) = delete;
    OnPage& operator=(const OnPage&) = delete;

private:
    int m_before;
};

/// The line styles: each entry its name and, in a column on the right, a sample
/// of the line. Not an icon: a style, or a style sheet, makes an icon's place a
/// square, a small one that shrinks a sample or one as high as it is wide.
class StyleMenu: public QMenu
{
public:
    StyleMenu(const QString& title, QWidget* parent)
        : QMenu(title, parent)
        , m_generator(std::make_unique<LineGenerator>())
    {}

    /// An entry for each line of the standard; its number is its data
    void addStyles()
    {
        ensurePolished();
        m_ink = inkOf(this);
        // the column of a shortcut, blank, as wide as a sample
        const int space = std::max(1, fontMetrics().horizontalAdvance(QLatin1Char(' ')));
        const QString room((Width + Margin) / space + 1, QLatin1Char(' '));
        int number = 0;
        for (auto& name : m_generator->getLoadedDescriptions()) {
            if (!m_generator->isDrawn(++number)) {
                // a line it was given could not be seen, nor picked again;
                // Hide This Line does that, with a way back (register 869)
                continue;
            }
            QAction* action = addAction(QString::fromStdString(name) + QLatin1Char('\t') + room);
            action->setData(number);
        }
    }

protected:
    void paintEvent(QPaintEvent* event) override
    {
        QMenu::paintEvent(event);
        QPainter painter(this);
        for (auto action : actions()) {
            const QRect row = actionGeometry(action);
            const QRect place(isRightToLeft() ? row.left() + Margin
                                              : row.right() - Margin - Width,
                              row.top(), Width, row.height());
            LineLook::drawSample(&painter, place, m_generator.get(), action->data().toInt(),
                                 m_ink);
        }
    }

private:
    static constexpr int Width = 80;
    static constexpr int Margin = 14;

    /// What reads on \a menu: asked of a menu as it paints itself, whose
    /// colours a style sheet gives and the palette may not know (register 863)
    static QColor inkOf(QMenu* menu)
    {
        QMenu probe(menu->parentWidget());
        probe.addAction(QStringLiteral("        "));
        probe.ensurePolished();
        const QImage seen = probe.grab().toImage();
        const QColor text = probe.palette().color(QPalette::Active, QPalette::WindowText);
        if (seen.isNull()) {
            return text;
        }
        const QColor ground = seen.pixelColor(seen.width() / 2, seen.height() / 2);
        return LineLook::readable(text, ground.lightness() < 128 ? Qt::white : Qt::black, ground);
    }

    std::unique_ptr<LineGenerator> m_generator;
    QColor m_ink;
};

/// Builds one menu
class Builder
{
public:
    Builder(QMenu* menu, const Target& page, const std::vector<Target>& items,
            const std::optional<Target>& face)
        : m_menu(menu)
        , m_page(page)
        , m_items(items)
        , m_face(face)
    {}

    void build()
    {
        dimension();
        switch (kindOf(m_items.front())) {
            case Kind::Dimension:
                decimals();
                flipArrows();
                remove(m_items);
                break;
            case Kind::View:
                lock();
                unhideLines();
                remove(m_items);
                break;
            case Kind::Line:
                lines();
                break;
            case Kind::Point:
            case Kind::Other:
                lock();
                remove(m_items);
                break;
        }
    }

private:
    static QString tr(const char* text)
    {
        return QCoreApplication::translate("TechDrawGui::PageItemMenu", text);
    }

    /// An entry that runs a command on the selection, with its text and icon
    QAction* command(const char* name, const QString& text = QString())
    {
        auto cmd = Gui::Application::Instance->commandManager().getCommandByName(name);
        if (!cmd) {
            return nullptr;
        }
        QString shown = text.isEmpty()
            ? QCoreApplication::translate(cmd->className(), cmd->getMenuText())
            : text;
        QAction* action = m_menu->addAction(shown);
        if (cmd->getPixmap() && *cmd->getPixmap()) {
            action->setIcon(Gui::BitmapFactory().iconFromTheme(cmd->getPixmap()));
        }
        action->setObjectName(QString::fromLatin1(name));
        const Target page = m_page;
        const std::string run = name;
        QObject::connect(action, &QAction::triggered, action, [page, run]() {
            OnPage booked(page);
            Gui::Application::Instance->commandManager().runCommandByName(run.c_str());
        });
        return action;
    }

    /// The dimension that fits the edges and vertices picked in a view of this
    /// page. The tool takes them itself, and offers the others that fit. With
    /// none picked, the area of the face under the pointer
    void dimension()
    {
        const std::vector<Target> selected = selectedItems();
        const bool any =
            std::any_of(selected.begin(), selected.end(), [this](const Target& target) {
                if (!isPick(target)) {
                    return false;
                }
                auto page = target.part()->findParentPage();
                return page && targetOf(page) == m_page;
            });
        if (!any && !m_face) {
            return;
        }
        QAction* action = command("TechDraw_Dimension");
        if (!action) {
            return;
        }
        if (!any) {
            onItems(action, {*m_face}, "TechDraw_Dimension");
        }
        m_menu->addSeparator();
    }

    /// \a action works on \a items and on nothing else that is selected, as the
    /// picks a menu keeps: its command takes the selection, so they are that first
    void onItems(QAction* action, const std::vector<Target>& items, const char* name)
    {
        action->disconnect();
        const Target page = m_page;
        const std::string run = name;
        QObject::connect(action, &QAction::triggered, action, [items, page, run]() {
            OnPage booked(page);
            selectOnly(items);
            Gui::Application::Instance->commandManager().runCommandByName(run.c_str());
        });
    }

    void decimals()
    {
        bool more = false;
        bool fewer = false;
        for (auto& item : m_items) {
            const int places =
                DrawGuiUtil::decimalPlaces(dynamic_cast<DrawViewDimension*>(item.object()));
            more = more || (places >= 0 && places < 9);
            fewer = fewer || places > 0;
        }
        if (more) {
            command("TechDraw_ExtensionIncreaseDecimal");
        }
        if (fewer) {
            command("TechDraw_ExtensionDecreaseDecimal");
        }
    }

    void flipArrows()
    {
        const std::vector<Target> items = m_items;
        const Target page = m_page;
        bool all = true;
        for (auto& item : items) {
            auto vp = dynamic_cast<ViewProviderDimension*>(
                Gui::Application::Instance->getViewProvider(item.object()));
            all = all && vp && vp->FlipArrowheads.getValue();
        }
        QAction* action = m_menu->addAction(tr("Flip Arrows"));
        action->setObjectName(QStringLiteral("FlipArrows"));
        action->setCheckable(true);
        action->setChecked(all);
        QObject::connect(action, &QAction::triggered, action, [items, page, all]() {
            OnPage booked(page);
            Gui::Command::openCommand(QT_TRANSLATE_NOOP("Command", "Flip Arrows"));
            App::GetApplication().markStepDiscrete();
            for (auto& item : items) {
                if (auto vp = dynamic_cast<ViewProviderDimension*>(
                        Gui::Application::Instance->getViewProvider(item.object()))) {
                    vp->FlipArrowheads.setValue(!all);
                }
            }
            Gui::Command::commitCommand();
        });
    }

    void lock()
    {
        int count = 0;
        bool all = true;
        for (auto& item : m_items) {
            auto view = item.sub.empty() ? dynamic_cast<DrawView*>(item.object()) : nullptr;
            if (DrawGuiUtil::canLock(view)) {
                ++count;
                all = all && view->LockPosition.getValue();
            }
        }
        if (!count) {
            return;
        }
        if (QAction* action = command("TechDraw_ExtensionLockUnlockView", tr("Lock Position"))) {
            onItems(action, m_items, "TechDraw_ExtensionLockUnlockView");
            // a tick, which some styles show round an icon if there is one
            action->setIcon(QIcon());
            action->setCheckable(true);
            action->setChecked(all);
        }
    }

    void unhideLines()
    {
        std::vector<Target> views;
        for (auto& item : m_items) {
            auto part = item.part();
            if (part && !LineLook::switchedOff(part).empty()) {
                views.push_back(item);
            }
        }
        if (views.empty()) {
            return;
        }
        const Target page = m_page;
        QAction* action = m_menu->addAction(tr("Unhide All Lines"));
        action->setObjectName(QStringLiteral("UnhideAllLines"));
        QObject::connect(action, &QAction::triggered, action, [views, page]() {
            changeLines(page, QT_TRANSLATE_NOOP("Command", "Unhide All Lines"), [&]() {
                std::vector<Target> lines;
                for (auto& view : views) {
                    if (auto part = view.part()) {
                        for (int i : LineLook::switchedOff(part)) {
                            lines.push_back(targetOf(part, DrawUtil::makeGeomName("Edge", i)));
                        }
                    }
                }
                return lines;
            }(), [](LineFormat& look) { look.m_visible = true; });
        });
    }

    void lines()
    {
        std::vector<Target> styled;     // whose own style the page draws
        std::vector<Target> shown;
        std::vector<Target> cosmetic;
        for (auto& item : m_items) {
            auto part = item.part();
            if (!part) {
                continue;
            }
            if (!LineLook::isHiddenEdge(part, item.index())) {
                styled.push_back(item);
            }
            if (LineLook::of(part, item.index()).m_visible) {
                shown.push_back(item);
            }
            if (!LineLook::cosmeticTag(part, item.index()).empty()) {
                cosmetic.push_back(item);
            }
        }
        if (!styled.empty()) {
            styles(styled);
        }
        const Target page = m_page;
        if (!shown.empty()) {
            QAction* action = m_menu->addAction(shown.size() == 1 ? tr("Hide This Line")
                                                                   : tr("Hide These Lines"));
            action->setObjectName(QStringLiteral("HideLine"));
            QObject::connect(action, &QAction::triggered, action, [shown, page]() {
                changeLines(page, QT_TRANSLATE_NOOP("Command", "Hide Line"), shown,
                            [](LineFormat& look) { look.m_visible = false; });
                // what cannot be seen is not left selected, for the next key
                Gui::Selection().clearSelection();
            });
        }
        if (!cosmetic.empty()) {
            remove(cosmetic);
        }
    }

    void styles(const std::vector<Target>& items)
    {
        int now = LineLook::drawnStyle(items.front().part(), items.front().index());
        for (auto& item : items) {
            if (LineLook::drawnStyle(item.part(), item.index()) != now) {
                now = 0;
            }
        }
        auto menu = new StyleMenu(tr("Style"), m_menu);
        menu->setObjectName(QStringLiteral("LineStyle"));
        menu->addStyles();
        m_menu->addMenu(menu);
        const Target page = m_page;
        for (auto action : menu->actions()) {
            const int number = action->data().toInt();
            if (number == now) {
                QFont font = action->font();
                font.setBold(true);
                action->setFont(font);
            }
            QObject::connect(action, &QAction::triggered, action, [items, page, number]() {
                changeLines(page, QT_TRANSLATE_NOOP("Command", "Line Style"), items,
                            [number](LineFormat& look) { look.setLineNumber(number); });
            });
        }
    }

    void remove(const std::vector<Target>& items)
    {
        m_menu->addSeparator();
        QAction* action = command("Std_Delete");
        if (!action) {
            return;
        }
        // The key deletes what is selected, all of it; an edge of the part
        // among it is its view to the key. So the selection is made these
        // items first.
        onItems(action, items, "Std_Delete");
    }

    /// \a change made on the look of each of \a lines, in one step
    template<typename Change>
    static void changeLines(const Target& page, const char* step, const std::vector<Target>& lines,
                            Change change)
    {
        std::map<DrawViewPart*, LineLook::Looks> looks;
        for (auto& line : lines) {
            if (auto part = line.part()) {
                LineFormat look = LineLook::of(part, line.index());
                change(look);
                looks[part].set(part, line.index(), look);
            }
        }
        if (looks.empty()) {
            return;
        }
        OnPage booked(page);
        Gui::Command::openCommand(step);
        App::GetApplication().markStepDiscrete();
        for (auto& [part, look] : looks) {
            LineLook::write(part, look);
        }
        Gui::Command::commitCommand();
    }

    QMenu* m_menu;
    Target m_page;
    std::vector<Target> m_items;
    std::optional<Target> m_face;   ///< the face under the pointer
};

}  // namespace

bool PageItemMenu::hasItemAt(QGVPage* page, const QPointF& scenePos)
{
    return targetAt(page, scenePos).has_value();
}

bool PageItemMenu::fill(QMenu* menu, QGVPage* page, const QPointF& scenePos)
{
    // An edit's picks are the selection, and its panel has the last word on
    // what it works on
    if (Gui::Control().activeDialog()) {
        return false;
    }
    auto drawPage = page->getDrawPage();
    const auto hit = targetAt(page, scenePos);
    if (!hit || !drawPage) {
        return false;
    }
    const Target itsPage = targetOf(drawPage);
    const std::vector<Target> items = takeSelection(*hit, itsPage);
    const bool onFace = hit->pick && isFace(*hit->pick);
    Builder(menu, itsPage, items, onFace ? hit->pick : std::nullopt).build();
    return !menu->isEmpty();
}

}  // namespace TechDrawGui
