// SPDX-License-Identifier: LGPL-2.1-or-later
/****************************************************************************
 *                                                                          *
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
 *                                                                          *
 ***************************************************************************/

#include "PreCompiled.h"

#include <algorithm>
#include <cmath>
#include <QApplication>
#include <QCheckBox>
#include <QComboBox>
#include <QCursor>
#include <QFontMetrics>
#include <QHBoxLayout>
#include <QHelpEvent>
#include <QKeyEvent>
#include <QLabel>
#include <QMenu>
#include <QMouseEvent>
#include <QPainter>
#include <QRegion>
#include <QSpinBox>
#include <QStyle>
#include <QTimer>
#include <QWheelEvent>
#include <QWidget>
#include <QWidgetAction>
#include <Inventor/nodes/SoCamera.h>
#include <Inventor/sensors/SoNodeSensor.h>

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/Expression.h>
#include <App/PropertyUnits.h>
#include <Base/Color.h>
#include <Base/Console.h>
#include <Base/Parameter.h>
#include <Base/Placement.h>
#include <Base/Quantity.h>

#include "OnViewValue.h"
#include "Control.h"
#include "Document.h"
#include "EditableDatumLabel.h"
#include "FieldGuard.h"
#include "MiscParams.h"
#include "OverlayManager.h"
#include "OverlayWidgets.h"
#include "QuantitySpinBox.h"
#include "SoDatumLabel.h"
#include "SpinBox.h"
#include "Tree.h"
#include "TreeParams.h"
#include "Utilities.h"
#include "ViewerContext.h"
#include "ViewProvider.h"
#include "Widgets.h"
#include "Inventor/Draggers/Gizmo.h"

using namespace Gui;

struct OnViewValueSet::Entry
{
    QPointer<QuantitySpinBox> box;
    QString title;
    Place place = Place::TopMiddle;
    std::vector<Gizmo*> handles;
    /// Where each handle stands, in world coordinates; by the handle's place
    std::vector<Base::Vector3d> anchors;
    MenuProvider menu;
    int group = 0;
    /// Not used by the feature now: no label, passed over by Tab
    bool hidden = false;
    QMetaObject::Connection boxConnection;
    std::unique_ptr<EditableDatumLabel> label;
    /// The label's text size as last shown: in edit its text is blank, and
    /// placed by that the label moved, the edit box with it (entry 244)
    QSize shownSize;
    /// What the label beside a handle was laid out for -- the handle, the
    /// side it stands off on, the text's size -- and the offset that gave:
    /// kept while those stand, so a camera move does not touch the label
    /// (its anchor follows the view by itself, register 470)
    Gizmo* laidHandle = nullptr;
    int laidSide = 0;
    QSize laidSize;
    SbVec2f laidOffset;
};

namespace
{
/// The sketcher's colour of a dimension an expression drives
SbColor expressionColor()
{
    auto hGrp = App::GetApplication().GetParameterGroupByPath(
        "User parameter:BaseApp/Preferences/View");
    SbColor color;
    float transparency = 0.f;
    color.setPackedValue(uint32_t(hGrp->GetUnsigned("ExprBasedConstrDimColor", 0xFF7F00FF)),
                         transparency);
    return color;
}

/// The sketcher's colour of a dimension (EditableDatumLabel::initColors)
SbColor dimensionColor()
{
    auto hGrp = App::GetApplication().GetParameterGroupByPath(
        "User parameter:BaseApp/Preferences/View");
    SbColor color;
    float transparency = 0.f;
    color.setPackedValue(uint32_t(hGrp->GetUnsigned("ConstrainedDimColor", 0xFF2600FF)),
                         transparency);
    return color;
}

/** A value's text colour on the view's background: a little darker on a
 * light one, where the light outline alone does not set it off (the
 * reporter: "darken in light theme, only a bit"). The sketch has *Light
 * colours of its own for it; these values keep theirs, darkened.
 */
SbColor onBackground(const SbColor& color)
{
    return viewBackgroundIsLight() ? SbColor(color * 0.8f) : color;
}

/// A key that starts a number
bool startsNumber(const QKeyEvent* event)
{
    if (event->modifiers() & (Qt::ControlModifier | Qt::AltModifier | Qt::MetaModifier)) {
        return false;
    }
    const QString text = event->text();
    if (text.size() != 1) {
        return false;
    }
    const QChar c = text.at(0);
    return c.isDigit() || c == QLatin1Char('-') || c == QLatin1Char('+')
        || c == QLatin1Char('.') || c == QLatin1Char(',');
}

/// A box's value with its unit. A box a form model made (Gui::Fw) may hold
/// its unit in the model only: the property it is bound to has it (entry
/// 170, a pad's length read "Length 5").
Base::Quantity quantityOf(const QuantitySpinBox* box)
{
    Base::Quantity value = box->value();
    if (value.getUnit().isEmpty() && box->isBound()) {
        if (auto prop = dynamic_cast<App::PropertyQuantity*>(box->boundPath().getProperty())) {
            value.setUnit(prop->getUnit());
        }
    }
    return value;
}

/** The edit's menu button (entry 173, docs/OnViewValueEditing.md 8.3): the
 * view cell's menu button (ViewArea.cpp) -- three strokes, faint at rest, on
 * a ground of its own when hovered -- as tall as an on-view label, always
 * shown while the set is in a view with widgets. A click opens the edit's
 * menu below it.
 */
class OnViewMenuButton: public QWidget
{
public:
    OnViewMenuButton(OnViewValueSet* set, QWidget* parent)
        : QWidget(parent)
        , set(set)
    {
        setObjectName(QStringLiteral("OnViewMenuButton"));
        setCursor(Qt::ArrowCursor);
        setToolTip(OnViewValueSet::tr("Edit menu"));
        setAttribute(Qt::WA_Hover);
    }

protected:
    bool event(QEvent* event) override
    {
        // The handles' tip (entry 246): Gui::ToolTip's label, whose shape is
        // its rounded border, beside the pointer -- not Qt's square one
        if (event->type() == QEvent::ToolTip) {
            const auto help = static_cast<QHelpEvent*>(event);
            ToolTip::showText(help->globalPos(), toolTip(), this, true, ToolTip::NoCorner);
            return true;
        }
        return QWidget::event(event);
    }
    void mousePressEvent(QMouseEvent* event) override
    {
        if (event->button() != Qt::LeftButton) {
            return QWidget::mousePressEvent(event);
        }
        ToolTip::hideText();
        event->accept();
        if (set) {
            QPointer<OnViewValueSet> keep = set;
            // after the press: the menu runs a loop of its own
            QTimer::singleShot(0, set, [keep]() {
                if (keep) {
                    keep->openMenuBelowButton();
                }
            });
        }
    }
    void enterEvent(QEnterEvent* event) override
    {
        QWidget::enterEvent(event);
        hover = true;
        update();
    }
    void leaveEvent(QEvent* event) override
    {
        QWidget::leaveEvent(event);
        hover = false;
        ToolTip::hideText();
        update();
    }
    void paintEvent(QPaintEvent*) override
    {
        QPainter p(this);
        p.setRenderHint(QPainter::Antialiasing);
        if (hover) {
            // the cell button's chrome ground (ViewArea.cpp paintChromeGround)
            p.setPen(QPen(QColor(255, 255, 255), 1));
            p.setBrush(OverlayDragFrame::accentColor(this));
            p.drawRoundedRect(QRectF(rect()).adjusted(0.5, 0.5, -0.5, -0.5), 3, 3);
        }
        QColor c = hover ? QColor(Qt::white) : palette().color(QPalette::WindowText);
        if (!hover) {
            c.setAlpha(110);
        }
        // The cell button's mark scaled up (the reporter 2026-10-19 10:29,
        // 10:34, 13:39: strips as thick as the gaps between them, the whole
        // "more squarer like the cell menu"): three strips of t with gaps of
        // t make a block 5t tall, as wide as it is tall, square ended, on
        // whole pixels so the strips stay sharp
        const int t = std::max(3, int(std::lround(height() * 0.13)));
        const int block = 5 * t;
        const int left = (width() - block) / 2;
        const int top = (height() - block) / 2;
        p.setPen(Qt::NoPen);
        p.setBrush(c);
        p.setRenderHint(QPainter::Antialiasing, false);
        for (int i = 0; i < 3; ++i) {
            p.drawRect(QRect(left, top + i * 2 * t, block, t));
        }
    }

private:
    QPointer<OnViewValueSet> set;
    bool hover = false;
};

/// How wide and tall \a label draws its text, in the view widget's pixels:
/// the font and size SoDatumLabel::drawImage() takes
QSize labelTextSize(const EditableDatumLabel* label)
{
    const SoDatumLabel* datum = label->label;
    if (!datum || datum->string.getNum() == 0) {
        return {};
    }
    QFont font(QString::fromUtf8(datum->name.getValue().getString()), datum->size.getValue());
    QFontMetrics fm(font);
    const QString text = QString::fromUtf8(datum->string[0].getString());
    return {fm.horizontalAdvance(text), fm.height()};
}
}  // namespace

namespace
{
/// The sets alive, for a key of a view without a widget (takeViewerKey())
std::vector<OnViewValueSet*>& liveSets()
{
    static std::vector<OnViewValueSet*> sets;
    return sets;
}
}  // namespace

OnViewValueSet::OnViewValueSet(QObject* parent)
    : QObject(parent)
{
    liveSets().push_back(this);
    wheelTimer.setSingleShot(true);
    wheelTimer.setInterval(40);
    connect(&wheelTimer, &QTimer::timeout, this, &OnViewValueSet::writeTyped);
}

OnViewValueSet::~OnViewValueSet()
{
    auto& sets = liveSets();
    sets.erase(std::remove(sets.begin(), sets.end(), this), sets.end());
    attach(nullptr);
    truncate(0);
}

bool OnViewValueSet::takeViewerKey(ViewerContext* viewer, int key,
                                   Qt::KeyboardModifiers modifiers, bool press,
                                   const QString& text)
{
    if (!viewer) {
        return false;
    }
    for (OnViewValueSet* set : liveSets()) {
        if (set->liveView() == viewer && !set->keyWidget) {
            return set->takeMirrorKey(key, modifiers, press, text);
        }
    }
    return false;
}

void OnViewValueSet::viewerLeftButton(ViewerContext* viewer, bool press, const QPoint& pos)
{
    for (OnViewValueSet* set : liveSets()) {
        if (!viewer || set->liveView() != viewer || set->keyWidget) {
            continue;
        }
        // The desktop's filter (eventFilter(), entry 159): only a click --
        // a press that moves is the camera's -- and only if nothing was
        // made active by it meanwhile
        if (press) {
            set->clickMayClear = false;
            if (set->active >= 0 && !set->dragHandle) {
                bool overHandle = false;
                for (const auto& entry : set->entries) {
                    for (Gizmo* handle : entry->handles) {
                        overHandle = overHandle || handle->isHovered();
                    }
                }
                if (!overHandle) {
                    set->clickMayClear = true;
                    set->clickPos = pos;
                    set->clickActivations = set->activations;
                }
            }
        }
        else if (set->clickMayClear) {
            set->clickMayClear = false;
            const double slack = QApplication::startDragDistance() * viewer->devicePixelRatio();
            if ((pos - set->clickPos).manhattanLength() <= slack) {
                const int before = set->clickActivations;
                QPointer<OnViewValueSet> self(set);
                QTimer::singleShot(0, set, [self, before]() {
                    if (self && self->activations == before && self->active >= 0
                        && self->typing < 0 && !self->stepTyping && !self->dragHandle) {
                        self->setActive(-1);
                    }
                });
            }
        }
    }
}

void OnViewValueSet::featureRecomputed(const App::Document* doc, bool failed)
{
    for (OnViewValueSet* set : liveSets()) {
        if (!set->dragBox || (!set->dragHandle && !set->dragSettling)) {
            continue;
        }
        ViewerContext* view = set->liveView();
        Gui::Document* gdoc = view ? view->getDocument() : nullptr;
        if (doc && gdoc && gdoc->getDocument() != doc) {
            continue;
        }
        set->dragRecomputed(failed);
    }
}

void OnViewValueSet::dragRecomputed(bool failed)
{
    // "how about instead of zero refuse, just auto revert to the last
    // working value. Do not go through the normal undo stack, as the whole
    // drag may continue multiple working step, but the whole drag is one
    // transaction" -- "if failed, I mean" (the user, 2026-10-19). The box
    // written back is written by its owner as any change of it, inside the
    // drag's step, which stays open until the recompute that write
    // schedules has run (TaskFeatureParameters::closeStep).
    QPointer<QuantitySpinBox> box = dragBox;
    if (!box) {
        dragBox = nullptr;
        dragTurnHandle = nullptr;
        dragSettling = false;
        return;
    }
    // The state now, signed as the drag goes: the turn is part of it
    const double now = dragTurned ? -box->rawValue() : box->rawValue();
    const bool atGood = std::abs(now - dragGood) < 1e-12;
    if (!failed) {
        dragGood = now;
    }
    else if (!atGood) {
        Base::Console().Log("On-view drag: %s failed, back to %g\n",
                            box->text().toUtf8().constData(), dragGood);
        // and held there while the pointer stays on the side that failed:
        // its further moves write nothing, so fail no more -- "the value
        // and the handle stay at the last working one until the mouse
        // reaches a working value again", the note-taker's reading of
        // entry 191 (the user's own words: back to the last working value,
        // the whole drag one transaction)
        if (dragHandle) {
            dragHoldSide = now > dragGood ? 1 : -1;
        }
        // The last working STATE: its turn too. A failing value just past
        // the start (a Pad's 0.0 turned) given back its length alone was
        // that length the other way round, a shape that never recomputed
        // as working (notes' call, 2026-11-29)
        // A value that turns nothing is negative itself, a tolerance or a
        // start offset: -28 went back to 28 (register 1260)
        const bool turns = dragTurnHandle ? dragTurnHandle->canTurn() : dragTurned;
        const bool goodTurned = turns && dragGood < 0.0;
        if (goodTurned != dragTurned && dragTurnHandle && dragTurnHandle->toggleTurn()) {
            dragTurned = goodTurned;
        }
        box->setValue(turns ? std::abs(dragGood) : dragGood);
        // still settling: the write back's own recompute comes next
        return;
    }
    if (dragSettling) {
        dragSettling = false;
        dragBox = nullptr;
        dragTurnHandle = nullptr;
    }
}

double OnViewValueSet::heldDragValue(Gizmo* handle, double value)
{
    if (handle != dragHandle || dragHoldSide == 0) {
        return value;
    }
    // Over the start, the turn other than the last working state's: not
    // held, tried -- a value that failed at the start (a Pad's 0.0) says
    // nothing of the other way, which the pointer has reached; a turned
    // value that fails too goes back to the last working state again, its
    // turn with it (dragRecomputed()). A drag that never turns is held as
    // before: its value is negative itself, a tolerance or a taper (1260)
    if (handle->canTurn() && (value < 0.0) != (dragGood < 0.0)) {
        dragHoldSide = 0;
        return value;
    }
    // still past the last working value, on the side that failed: held
    if ((value - dragGood) * dragHoldSide > 0.0) {
        return dragGood;
    }
    // back to it or behind it: the drag follows the pointer again, and a
    // value that fails further on is a new excursion
    dragHoldSide = 0;
    return value;
}

bool OnViewValueSet::viewerMenuButton(ViewerContext* viewer, std::array<int, 3>& place)
{
    for (OnViewValueSet* set : liveSets()) {
        if (viewer && set->liveView() == viewer && !set->keyWidget && set->count() > 0
            && set->viewerButton[2] > 0) {
            place = set->viewerButton;
            return true;
        }
    }
    return false;
}

void OnViewValueSet::viewCoverChanged(ViewerContext* viewer)
{
    for (OnViewValueSet* set : liveSets()) {
        if (viewer && set->liveView() == viewer) {
            set->placeLabels();
        }
    }
}

bool OnViewValueSet::buildViewerMenu(ViewerContext* viewer, QMenu& menu, bool button)
{
    if (!viewer) {
        return false;
    }
    if (button) {
        // The page's menu button: the edit's menu with no handle, the
        // active value's entries first, as the desktop's button opens it
        for (OnViewValueSet* set : liveSets()) {
            if (set->liveView() == viewer && set->count() > 0) {
                set->buildMenu(menu, nullptr);
                return true;
            }
        }
        return false;
    }
    for (OnViewValueSet* set : liveSets()) {
        if (set->liveView() != viewer || set->dragHandle) {
            continue;
        }
        for (const auto& entry : set->entries) {
            for (Gizmo* handle : entry->handles) {
                if (handle->isHovered()) {
                    set->buildMenu(menu, handle);
                    return true;
                }
            }
        }
    }
    return false;
}

bool OnViewValueSet::takeMirrorKey(int key, Qt::KeyboardModifiers modifiers, bool press,
                                   const QString& text)
{
    if (!press) {
        // the release of a key taken on its press is not the view's either
        auto it = std::find(takenKeys.begin(), takenKeys.end(), key);
        if (it == takenKeys.end()) {
            return false;
        }
        takenKeys.erase(it);
        return true;
    }
    // What the view widget's filter does (eventFilter(), takeKey()), less
    // Space: it opens a QMenu on the host's screen; the client's right
    // click on a handle is its menu (buildViewerMenu()). Enter and digits
    // open the active value's label: on a mirror its box is built unshown
    // and streamed to the client as an on-view entry, which then has the
    // keys (EditableDatumLabel::startEdit, docs/ThinClient.md sec 8.7)
    const bool plain =
        !(modifiers & (Qt::ControlModifier | Qt::AltModifier | Qt::MetaModifier));
    bool taken = false;
    if (dragHandle && key == Qt::Key_Escape) {
        dragHandle->cancelDrag();
        taken = true;
    }
    else if (typing < 0 && active >= 0 && plain
             && (key == Qt::Key_Return || key == Qt::Key_Enter)) {
        taken = startTyping(active);
    }
    else if (typing < 0 && active >= 0 && !dragHandle) {
        QKeyEvent first(QEvent::KeyPress, key, modifiers, text);
        if (startsNumber(&first)) {
            taken = startTyping(active, &first);
        }
    }
    else if (typing < 0 && !entries.empty() && plain
             && (key == Qt::Key_Tab || key == Qt::Key_Backtab)) {
        moveActive(key == Qt::Key_Backtab || (modifiers & Qt::ShiftModifier));
        taken = true;
    }
    else if (typing < 0 && active >= 0 && plain && key == Qt::Key_Escape) {
        setActive(-1);
        taken = true;
    }
    if (taken && std::find(takenKeys.begin(), takenKeys.end(), key) == takenKeys.end()) {
        takenKeys.push_back(key);
    }
    return taken;
}

void OnViewValueSet::setupHandle(int index, Gizmo* handle)
{
    // The view keeps the focus: a value is typed at the handle, not in the
    // panel's box
    handle->setFocusBoxOnRelease(false);
    handle->setReleaseCallback([this, index, handle](bool) {
        setActive(index, handle);
    });
    // A right click on the handle opens its menu, and the pointer over it
    // says so (entry 135, the reporter 2026-10-15 11:30 and 11:35)
    handle->setMenu(
        [self = QPointer<OnViewValueSet>(this), index, handle]() {
            if (!self || index >= self->count()) {
                return;
            }
            self->setActive(index, handle);
            self->openMenu(handle, true);
        },
        handleHint());
    // The pointer over it lights its value's handles and its group's
    // (entry 144)
    handle->setHoverCallback([self = QPointer<OnViewValueSet>(this), index](bool over) {
        if (!self) {
            return;
        }
        if (over) {
            self->preselected = index;
        }
        else if (self->preselected == index) {
            self->preselected = -1;
        }
        self->highlight();
    });
    // A step that follows the zoom changed with it: the step label says so
    // (8.9)
    handle->setStepListener([self = QPointer<OnViewValueSet>(this), handle]() {
        if (self && handle == self->stepHandle()) {
            self->updateStepLabel();
            self->placeLabels();
        }
    });
    // Past a value that failed, the drag is held at the last that worked
    // (entry 191; heldDragValue())
    handle->setValueFilter([self = QPointer<OnViewValueSet>(this), handle](double value) {
        return self ? self->heldDragValue(handle, value) : value;
    });
    // A drag is one undo step (entry 136)
    handle->setDragCallback([self = QPointer<OnViewValueSet>(this), index, handle](
                                Gizmo::DragEvent event) {
        if (!self) {
            return;
        }
        // A cancelled drag put the box back without a word: its owner writes
        // the property from the box's signal, unless it rolls the drag back
        // itself
        if (event == Gizmo::DragEvent::Cancelled && self->cancelWritesBack
            && index < self->count()) {
            if (QuantitySpinBox* box = self->entries[index]->box) {
                Q_EMIT box->valueChanged(box->value());
                Q_EMIT box->valueChanged(box->value().getValue());
            }
        }
        switch (event) {
            case Gizmo::DragEvent::Started:
                // A handle dragged is the active one from the drag's start,
                // its label by it as it moves (entry 241, the reporter
                // 2026-11-02: "dragging can happen when the handle is not
                // activated yet, I want it become active"). What a dress-up
                // does with a handle made active waits for the drag's end.
                self->dragActivated = false;
                if (index < self->count() && (self->active != index || self->activeHandle != handle)
                    && !self->entries[index]->hidden
                    && !(self->entries[index]->box && self->entries[index]->box->hasExpression())) {
                    self->dragPrevActive = self->active;
                    self->dragPrevHandle = self->namedHandle;
                    self->holdAnnouncement = true;
                    self->setActive(index, handle);
                    self->holdAnnouncement = false;
                    self->dragActivated = true;
                }
                self->dragHandle = handle;
                // The value it starts from is taken to work: a failed
                // recompute in the drag goes back to the last that did
                // (featureRecomputed())
                self->dragBox = index < self->count() ? self->entries[index]->box : nullptr;
                // signed from the drag's start, which is not turned
                self->dragGood = self->dragBox ? self->dragBox->rawValue() : 0.0;
                self->dragTurned = false;
                self->dragTurnHandle = handle;
                self->dragSettling = false;
                self->dragHoldSide = 0;
                Q_EMIT self->stepBegun();
                break;
            case Gizmo::DragEvent::Moved:
                // the turn this move left, for a failed recompute's write
                // back after the drag has ended too
                if (handle == self->dragHandle) {
                    self->dragTurned = handle->isTurnedInDrag();
                }
                // its label and tool tip follow it -- read from the box,
                // whose signal a delayed update holds back in the drag
                if (index < self->count()) {
                    self->updateLabel(index);
                }
                if (handle == self->activeHandle) {
                    self->placeLabels();
                }
                break;
            case Gizmo::DragEvent::Finished:
            case Gizmo::DragEvent::Cancelled:
                if (self->dragHandle == handle) {
                    self->dragHandle = nullptr;
                }
                if (self->dragActivated) {
                    self->dragActivated = false;
                    if (event == Gizmo::DragEvent::Cancelled) {
                        // nothing done, nothing made active: the value
                        // active before the drag is again
                        self->setActive(self->dragPrevActive, self->dragPrevHandle);
                    }
                    else {
                        // the release made it active already, and said so
                        self->announceHandle();
                    }
                }
                // A finished drag's last value is still to be recomputed --
                // its step stays open for that recompute -- and may still
                // go back; a cancelled one is rolled back as it is
                self->dragSettling = event == Gizmo::DragEvent::Finished && self->dragBox;
                if (!self->dragSettling) {
                    self->dragBox = nullptr;
                    self->dragTurnHandle = nullptr;
                }
                Q_EMIT self->stepEnded(event == Gizmo::DragEvent::Cancelled);
                break;
        }
    });
}

int OnViewValueSet::addValue(QuantitySpinBox* box, const QString& title, Place place,
                             Gizmo* handle)
{
    auto entry = std::make_unique<Entry>();
    entry->box = box;
    entry->title = title;
    entry->place = place;
    const int index = static_cast<int>(entries.size());
    // The label follows the box, whoever changes it: the panel, a drag, a
    // value typed here
    entry->boxConnection =
        connect(box, qOverload<double>(&QuantitySpinBox::valueChanged), this, [this, index]() {
            updateLabel(index);
        });
    entries.push_back(std::move(entry));
    if (handle) {
        addHandle(index, handle);
    }
    if (liveView()) {
        makeLabels();
        placeLabels();
    }
    return index;
}

void OnViewValueSet::addHandle(int index, Gizmo* handle)
{
    if (index < 0 || index >= count() || !handle) {
        return;
    }
    auto& entry = entries[index];
    entry->handles.push_back(handle);
    entry->anchors.emplace_back();
    setupHandle(index, handle);
    updateHandleTips(index);
    handle->setHighlighted(index == active);
    handle->setHiddenInView(!handlesShown);
    // a value with a handle has its label by it, no longer at the top
    if (liveView()) {
        showLabels();
        placeLabels();
    }
}

void OnViewValueSet::clearHandles(int index)
{
    if (index < 0 || index >= count()) {
        return;
    }
    auto& entry = entries[index];
    for (Gizmo* handle : entry->handles) {
        if (handle == activeHandle) {
            activeHandle = nullptr;
        }
        if (handle == namedHandle) {
            namedHandle = nullptr;
        }
        if (handle == announcedHandle) {
            announcedHandle = nullptr;
        }
        if (handle == dragPrevHandle) {
            dragPrevHandle = nullptr;
        }
        if (handle == dragTurnHandle) {
            dragTurnHandle = nullptr;
        }
        handle->setReleaseCallback(nullptr);
        handle->setMenu(nullptr);
        handle->setDragCallback(nullptr);
        handle->setHoverCallback(nullptr);
        handle->setStepListener(nullptr);
        handle->setPreselected(false);
        handle->setHiddenInView(false);
        if (handle == rightPressHandle) {
            rightPressHandle = nullptr;
        }
        // taken away in its drag: the drag's step ends here
        if (handle == dragHandle) {
            dragHandle = nullptr;
            Q_EMIT stepEnded(false);
        }
        handle->setFocusBoxOnRelease(true);
    }
    entry->handles.clear();
    entry->anchors.clear();
    if (liveView()) {
        showLabels();
        placeLabels();
    }
}

void OnViewValueSet::setHandleAnchor(Gizmo* handle, const Base::Vector3d& world)
{
    for (auto& entry : entries) {
        for (std::size_t i = 0; i < entry->handles.size(); ++i) {
            if (entry->handles[i] == handle) {
                entry->anchors[i] = world;
                if (handle == activeHandle) {
                    placeLabels();
                }
                return;
            }
        }
    }
}

void OnViewValueSet::setFrame(const Base::Matrix4D& toWorld)
{
    frame = toWorld;
    if (activeHandle) {
        placeLabels();
    }
}

void OnViewValueSet::placeAnchors(const Base::Matrix4D& toWorld)
{
    frame = toWorld;
    for (auto& entry : entries) {
        for (std::size_t i = 0; i < entry->handles.size(); ++i) {
            const SbVec3f pos = entry->handles[i]->getDraggerPlacement().pos;
            entry->anchors[i] = toWorld * Base::Vector3d(pos[0], pos[1], pos[2]);
        }
    }
    if (activeHandle) {
        placeLabels();
    }
}

void OnViewValueSet::setHidden(int index, bool hidden)
{
    if (index < 0 || index >= count() || entries[index]->hidden == hidden) {
        return;
    }
    entries[index]->hidden = hidden;
    if (hidden && typing == index) {
        endTyping(false);
    }
    if (hidden && active == index) {
        setActive(-1);
        return;
    }
    showLabels();
    placeLabels();
}

void OnViewValueSet::setMenu(int index, MenuProvider provider)
{
    if (index >= 0 && index < count()) {
        entries[index]->menu = std::move(provider);
    }
}

void OnViewValueSet::setGroup(int index, int group)
{
    if (index >= 0 && index < count()) {
        entries[index]->group = group;
        highlight();
    }
}

void OnViewValueSet::truncate(int keep)
{
    keep = std::max(0, keep);
    if (keep >= count()) {
        return;
    }
    if (typing >= keep) {
        endTyping(false);
    }
    if (active >= keep) {
        setActive(-1);
    }
    while (count() > keep) {
        disconnect(entries.back()->boxConnection);
        // The handles stay with their owner, who deletes them next; what the
        // set gave them goes
        clearHandles(count() - 1);
        entries.pop_back();
    }
}

int OnViewValueSet::count() const
{
    return static_cast<int>(entries.size());
}

int OnViewValueSet::valueOf(const Gizmo* handle) const
{
    for (int i = 0; i < count(); ++i) {
        const auto& handles = entries[i]->handles;
        if (std::find(handles.begin(), handles.end(), handle) != handles.end()) {
            return i;
        }
    }
    return -1;
}

ViewerContext* OnViewValueSet::getView() const
{
    return liveView();
}

ViewerContext* OnViewValueSet::liveView() const
{
    return viewLife.expired() ? nullptr : view;
}

void OnViewValueSet::attach(ViewerContext* newView)
{
    // A view that is gone is only let go of: every use of it below asks
    // liveView(), its labels forgot it with it (OnViewEntry::forgetViewer),
    // and the camera sensor and the connection let go of what is gone
    if (newView == view && liveView()) {
        return;
    }
    if (view) {
        endTyping(false);
        setActive(-1);
        dropLabels();
        connCameraReplaced.disconnect();
        if (cameraSensor) {
            cameraSensor->detach();
            delete cameraSensor;
            cameraSensor = nullptr;
        }
        if (keyWidget) {
            keyWidget->removeEventFilter(this);
        }
        keyWidget = nullptr;
        delete menuButton.data();
        QObject::disconnect(coverConnection);
    }
    view = newView;
    viewLife = view ? view->lifetime() : std::weak_ptr<const void>();
    if (!view) {
        return;
    }

    cameraSensor = new SoNodeSensor(
        [](void* data, SoSensor*) {
            static_cast<OnViewValueSet*>(data)->onCamera();
        },
        this);
    if (SoCamera* camera = view->getCamera()) {
        cameraSensor->attach(camera);
    }
    // A change of projection replaces the camera node
    connCameraReplaced = view->signalCameraReplaced.connect([this]() {
        if (!cameraSensor || !view) {
            return;
        }
        cameraSensor->detach();
        if (SoCamera* camera = view->getCamera()) {
            cameraSensor->attach(camera);
        }
        onCamera();
    });

    // Keys typed in the view go to the viewer itself (setFocusToView); a view
    // without widgets (a mirror) has none
    keyWidget = view->getWidget();
    if (keyWidget) {
        keyWidget->installEventFilter(this);
        // The edit's menu button, always shown (entry 173); the column of
        // top-middle labels and it keep clear of what is laid over the view
        // (8.4), placed again when that moves
        menuButton = new OnViewMenuButton(this, keyWidget);
        menuButton->show();
        coverConnection = connect(OverlayManager::instance(), &OverlayManager::coverChanged,
                                  this, [this]() {
                                      placeLabels();
                                  });
    }

    makeLabels();
    placeLabels();
}

void OnViewValueSet::attachToEdit(const ViewProvider* vp, const GizmoContainer* container)
{
    if (vp) {
        if (auto editView = vp->getEditViewer()) {
            attach(editView);
        }
    }
    if (container) {
        placeAnchors(container->getWorldMatrix());
    }
    refresh();
}

namespace {

/// Where the label ground's opacity is kept, with the gizmos' settings
ParameterGrp::handle groundParams()
{
    return App::GetApplication().GetParameterGroupByPath(
        "User parameter:BaseApp/Preferences/Gui/Gizmos");
}

/// The label ground's opacity, in percent: 0, the default, for none
int groundOpacity()
{
    return std::clamp(int(groundParams()->GetInt("OnViewLabelBackgroundOpacity", 0)), 0, 100);
}

/** The ground under a value's label: the tree's item ground as the tree
 * paints it (docs/HandsOnQueue.md entry 240, the reporter: "add some
 * transparent background for each on view lable, using the same background
 * color from tree item"), else the tree's item background setting, else the
 * window's base colour; as opaque as the setting says, none by default (the
 * reporter: "Add label background transparency setting, default 0. ...
 * another branch added label outline, which should be enough for
 * readability").
 */
QColor labelGround()
{
    QColor colour;
    if (auto tree = TreeWidget::instance()) {
        const QBrush brush = tree->effectiveOverlayItemBackground();
        if (brush.style() != Qt::NoBrush) {
            colour = brush.color();
        }
    }
    if (!colour.isValid() && TreeParams::getItemBackground()) {
        Base::Color stored;
        stored.setPackedValue(TreeParams::getItemBackground());
        colour = QColor::fromRgbF(stored.r, stored.g, stored.b, stored.a);
    }
    if (!colour.isValid()) {
        colour = QApplication::palette().color(QPalette::Base);
    }
    colour.setAlpha(groundOpacity() * 255 / 100);
    return colour;
}

void setGround(EditableDatumLabel* label)
{
    const QColor ground = labelGround();
    label->label->backgroundColor.setValue(
        float(ground.redF()), float(ground.greenF()), float(ground.blueF()));
    label->label->backgroundAlpha = float(ground.alphaF());
}

/** The border a sketch's dimensions and its on-view parameters have, so a
 * value reads on any background without a ground (the reporter: "show the
 * outline"). The Sketcher's preferences, kept in the View group; their
 * defaults repeated here (Sketcher::SketcherParams), which Gui cannot reach.
 */
void setOutline(EditableDatumLabel* label)
{
    auto grp =
        App::GetApplication().GetParameterGroupByPath("User parameter:BaseApp/Preferences/View");
    const unsigned long packed = viewBackgroundIsLight()
        ? grp->GetUnsigned("ConstrainedOutlineColorLight", 0xFFF4F2FF)
        : grp->GetUnsigned("ConstrainedOutlineColor", 0x280000FF);
    SbColor outline;
    float transparency {};
    outline.setPackedValue(uint32_t(packed), transparency);
    label->setOutline(outline, float(std::max<long>(0, grp->GetInt("ConstraintOutlineWidth", 1))));
}

}  // namespace

void OnViewValueSet::makeLabels()
{
    for (auto& entry : entries) {
        if (entry->label) {
            continue;
        }
        auto label = std::make_unique<EditableDatumLabel>(view, Base::Placement());
        label->setLabelType(SoDatumLabel::TEXT, EditableDatumLabel::Function::Dimensioning);
        label->setPoints(SbVec3f(0, 0, 0), SbVec3f(0, 0, 0));
        label->setPickable(true);
        setGround(label.get());
        setOutline(label.get());
        connect(label.get(), &EditableDatumLabel::clicked, this, &OnViewValueSet::onLabelClicked);
        entry->label = std::move(label);
    }
    makeStepLabel();
    for (int i = 0; i < count(); ++i) {
        updateLabel(i);
    }
    showLabels();
}

void OnViewValueSet::dropLabels()
{
    endStepTyping();
    stepLabel.reset();
    for (auto& entry : entries) {
        entry->label.reset();
    }
}

void OnViewValueSet::showLabels()
{
    // The top middle ones always, a handle's while its value is active
    for (int i = 0; i < count(); ++i) {
        auto& label = entries[i]->label;
        if (!label) {
            continue;
        }
        const bool shown = !entries[i]->hidden
            && ((entries[i]->place == Place::TopMiddle && !atHandle(i)) || i == active);
        if (shown && !label->isActive()) {
            label->activate();
        }
        else if (!shown && label->isActive()) {
            label->deactivate();
        }
    }
    updateStepLabel();
}

void OnViewValueSet::placeLabels()
{
    if (!liveView()) {
        return;
    }
    SoCamera* camera = view->getCamera();
    if (!camera) {
        return;
    }
    const SbVec2s size = view->getViewportRegion().getViewportSizePixels();
    const double ratio = std::max(1.0, view->devicePixelRatio());
    // Where a label at a pixel stands where a view has no focal distance of
    // its own; each view's own is taken as it draws
    const float focal = camera->focalDistance.getValue();

    // At the top middle: a value with no handle shown, and an active value
    // whose handles this view hides, as there is none to stand by (8.5)
    auto atTop = [this](int i) {
        const auto& entry = entries[i];
        return !entry->hidden && entry->label
            && ((entry->place == Place::TopMiddle && !atHandle(i))
                || (!handlesShown && i == active));
    };
    // The column stands in the middle of what no overlay covers (8.4), the
    // menu button at the first label's left
    int widest = 0;
    int firstWidth = 0;
    bool first = true;
    for (int i = 0; i < count(); ++i) {
        if (atTop(i)) {
            const int w = labelTextSize(entries[i]->label.get()).width();
            widest = std::max(widest, w);
            if (first) {
                firstWidth = w;
                first = false;
            }
        }
    }
    // The step label (8.9) stands right of the button, or of the first
    // label: room for it on either side, the column staying in the middle
    int stepWidth = 0;
    if (stepLabel && stepLabel->isActive()) {
        if (!stepLabel->isInEdit() || stepShownSize.isEmpty()) {
            stepShownSize = labelTextSize(stepLabel.get());
        }
        stepWidth = stepShownSize.width();
    }
    const int needed = widest + 2 * (menuButtonSide() + 8) + (stepWidth > 0 ? 2 * (stepWidth + 8) : 0);
    int middle = clearMiddle(needed);
    const short middlePixel = middle >= 0 ? short(middle * ratio) : short(size[0] / 2);
    placeMenuButton(middle, firstWidth);
    // A view with no widget is a client's, whose own interface may cover
    // its top -- a browser's tool bars: the column goes below what covers
    // its middle (docs/OnViewValueEditing.md sec 9.5a)
    int below = 0;
    if (!keyWidget) {
        const double width = size[0] / ratio;
        const double height = size[1] / ratio;
        const double left = width / 2 - needed / 2.0;
        const double right = width / 2 + needed / 2.0;
        for (const auto& r : view->coveredRects()) {
            if (r[0] < right && r[0] + r[2] > left && r[1] < height / 3) {
                below = std::max(below, r[1] + r[3]);
            }
        }
        // The menu button (entry 173) is the page's to draw: where the
        // desktop's would stand, told to it (viewerMenuButton())
        const int side = menuButtonSide();
        const int mid = int(width / 2);
        const int x = firstWidth > 0 ? mid - firstWidth / 2 - 8 - side : mid - side / 2;
        viewerButton = {std::max(0, x), std::max(0, below + TopMargin - side / 2), side};
    }

    if (stepWidth > 0) {
        // In the top row: after the first top-middle label, which the button
        // stands at the left of; with none, after the button
        const int side = menuButtonSide();
        const double mid = middle >= 0 ? middle : size[0] / ratio / 2.0;
        const double left = firstWidth > 0 ? mid + firstWidth / 2.0 + 8 : mid + side / 2.0 + 8;
        // A pixel from the top left, which the view resolves each frame
        // (register 470)
        stepLabel->setPixelAnchor(SbVec2f(float(int((left + stepWidth / 2.0) * ratio)),
                                          float(int((below + TopMargin) * ratio))),
                                  focal);
        stepLabel->setPoints(SbVec3f(0, 0, 0), SbVec3f(0, 0, 0));
    }

    int row = 0;
    for (int i = 0; i < count(); ++i) {
        auto& entry = entries[i];
        if (!entry->label) {
            continue;
        }
        if (entry->hidden) {
            continue;
        }
        if (atTop(i)) {
            // One under the other, from the top middle down: pixels from the
            // top left, which the view resolves each frame (register 470)
            entry->label->setPixelAnchor(
                SbVec2f(float(middlePixel),
                        float(int((below + TopMargin + row * TopMargin) * ratio))),
                focal);
            entry->label->setPoints(SbVec3f(0, 0, 0), SbVec3f(0, 0, 0));
            entry->laidHandle = nullptr;
            ++row;
        }
        else {
            // Beside the active handle, at its foot
            if (i != active || entry->handles.empty()) {
                continue;
            }
            std::size_t h = 0;
            auto it = std::find(entry->handles.begin(), entry->handles.end(), activeHandle);
            if (it != entry->handles.end()) {
                h = std::distance(entry->handles.begin(), it);
            }
            // In edit, the size the label had shown: the edit box opens where
            // the label stood (entry 244, the reporter: "click or enter to
            // edit will move the edit box instead of show in place of the
            // label")
            if (!entry->label->isInEdit() || entry->shownSize.isEmpty()) {
                entry->shownSize = labelTextSize(entry->label.get());
            }
            // At the handle's foot as the view shows it, off it by pixels;
            // the offset laid out again only when the handle, the side it
            // stands off on or the text changed (register 470)
            const HandleLabelAnchor at =
                handleLabelAnchor(entry->handles[h], entry->anchors[h], entry->shownSize);
            if (entry->laidHandle != entry->handles[h] || entry->laidSide != at.side
                || entry->laidSize != entry->shownSize) {
                entry->laidHandle = entry->handles[h];
                entry->laidSide = at.side;
                entry->laidSize = entry->shownSize;
                entry->laidOffset = at.offset;
            }
            entry->label->setPointAnchor(at.point, entry->laidOffset);
            entry->label->setPoints(SbVec3f(0, 0, 0), SbVec3f(0, 0, 0));
        }
    }
}

bool OnViewValueSet::atHandle(int index) const
{
    if (!handlesShown || index < 0 || index >= count()) {
        return false;
    }
    // a value an expression drives is never active: shown where its place
    // says, or not at all
    if (entries[index]->box && entries[index]->box->hasExpression()) {
        return false;
    }
    const auto& handles = entries[index]->handles;
    return std::any_of(handles.begin(), handles.end(), [](Gizmo* handle) {
        return handle->getVisibility();
    });
}

OnViewValueSet::HandleLabelAnchor
OnViewValueSet::handleLabelAnchor(Gizmo* handle, const Base::Vector3d& anchor,
                                  const QSize& text) const
{
    const double ratio = std::max(1.0, view->devicePixelRatio());
    const auto toSb = [](const Base::Vector3d& v) {
        return SbVec3f(float(v.x), float(v.y), float(v.z));
    };
    HandleLabelAnchor result;
    const std::optional<Gizmo::HandleBase> base =
        frame && handle ? handle->getHandleBase() : std::nullopt;
    if (!base) {
        // where the owner said the handle stands, up and to the right
        const float offset = float(int(HandleOffset * ratio));
        result.point = toSb(anchor);
        result.offset.setValue(offset, offset);
        result.side = 16;
        return result;
    }
    // The handle's foot as it stands now -- an arrow moves with its value --
    // and which way the handle reaches from it, on the screen
    const auto fromSb = [](const SbVec3f& v) {
        return Base::Vector3d(v[0], v[1], v[2]);
    };
    const Base::Vector3d foot = *frame * fromSb(base->point);
    Base::Vector3d way = *frame * fromSb(base->point + base->direction) - foot;
    const SbVec2s at = view->getPointOnViewport(toSb(foot));
    // a point along the handle as far as some 100 pixels make at the foot,
    // for a way on the screen not rounded to a pixel
    const SbVec3f near0 = view->getPointOnFocalPlane(at);
    const SbVec3f near1 = view->getPointOnFocalPlane(SbVec2s(short(at[0] + 100), at[1]));
    way.Normalize();
    const SbVec2s along = view->getPointOnViewport(toSb(foot + way * (near1 - near0).length()));
    double dx = along[0] - at[0];
    double dy = along[1] - at[1];
    const double length = std::hypot(dx, dy);
    double nx = std::sqrt(0.5);
    double ny = nx;
    if (length >= 4.0) {
        dx /= length;
        dy /= length;
        if (base->radial) {
            // out from the axis, past the knob
            nx = dx;
            ny = dy;
        }
        else {
            // beside the arrow, on its upper or right side: the arrow
            // reaches away from its foot, the label stays clear of it
            nx = -dy;
            ny = dx;
            if (nx + ny < 0) {
                nx = -nx;
                ny = -ny;
            }
        }
    }
    // Seen end on (no way on the screen): up and to the right. The label's
    // middle as far out as its half size along that way, and the clearance
    const double half = (std::abs(nx) * text.width() + std::abs(ny) * text.height()) * ratio / 2.0;
    const double reach = half + HandleClearance * ratio * (base->radial ? 2.0 : 1.0);
    result.point = toSb(foot);
    result.offset.setValue(float(int(nx * reach)), float(int(ny * reach)));
    // The side it stands off on: which way along each axis, and how it was
    // decided. A change of it is a change of layout; a turn within it is not
    result.side = (nx >= 0 ? 1 : 0) | (ny >= 0 ? 2 : 0) | (base->radial ? 4 : 0)
        | (length >= 4.0 ? 8 : 0);
    return result;
}

void OnViewValueSet::announceHandle()
{
    if (namedHandle != announcedHandle) {
        announcedHandle = namedHandle;
        Q_EMIT activeHandleChanged(namedHandle);
    }
}

QString OnViewValueSet::labelText(int index) const
{
    if (index < 0 || index >= count() || !entries[index]->box) {
        return {};
    }
    const auto& entry = entries[index];
    const Base::Quantity value = quantityOf(entry->box);
    // "Radius 2 mm", not "Radius 2.00 mm" (as the omni search writes it)
    QString text = trimTrailingZeros(QString::fromStdString(value.getUserString()), QLocale());
    if (!entry->title.isEmpty()) {
        text = entry->title + QLatin1Char(' ') + text;
    }
    if (entry->box->hasExpression()) {
        // what drives it, after the value
        const App::ObjectIdentifier& path = entry->box->boundPath();
        if (auto obj = path.getDocumentObject()) {
            auto info = obj->getExpression(path);
            if (info.expression) {
                text += QStringLiteral(" = ") + QString::fromStdString(info.expression->toString());
            }
        }
    }
    return text;
}

QString OnViewValueSet::handleHint()
{
    return tr("Drag to change the value; click to type it.\n"
              "Right click for the menu.");
}

void OnViewValueSet::updateHandleTips(int index)
{
    // The value as its label reads, first, over what the handle does (entry
    // 241 (d), the reporter 2026-11-02: "on highlight handle, show tooltip
    // with lable text and value (in the first line if there's already
    // tooltips)")
    const QString text = labelText(index);
    const QString tip = text.isEmpty() ? handleHint() : text + QLatin1Char('\n') + handleHint();
    for (Gizmo* handle : entries[index]->handles) {
        handle->setMenuToolTip(tip);
    }
}

void OnViewValueSet::updateLabel(int index)
{
    if (index < 0 || index >= count()) {
        return;
    }
    auto& entry = entries[index];
    updateHandleTips(index);
    if (!entry->label || !entry->box || entry->label->isInEdit()) {
        return;
    }
    const QString text = labelText(index);
    entry->label->setColor(onBackground(entry->box->hasExpression() ? expressionColor()
                                                                    : dimensionColor()));
    entry->label->label->string = text.toUtf8().constData();
}

void OnViewValueSet::highlight()
{
    // Every handle of the active value -- a default drives all its edges --
    // and of every value of its group, selected; those of the value under
    // the pointer and of its group, pre-selected (entry 144)
    const int group = active >= 0 && active < count() ? entries[active]->group : 0;
    const int hovered = preselected >= 0 && preselected < count() ? preselected : -1;
    const int hoverGroup = hovered >= 0 ? entries[hovered]->group : 0;
    for (int i = 0; i < count(); ++i) {
        const bool lit = i == active || (group > 0 && entries[i]->group == group);
        const bool prelit = i == hovered || (hoverGroup > 0 && entries[i]->group == hoverGroup);
        for (Gizmo* handle : entries[i]->handles) {
            handle->setHighlighted(lit);
            // a selected one too: lit by the pointer while over it
            handle->setPreselected(prelit);
        }
    }
}

void OnViewValueSet::refresh()
{
    highlight();
    for (int i = 0; i < count(); ++i) {
        updateLabel(i);
    }
    showLabels();
    placeLabels();
}

void OnViewValueSet::onCamera()
{
    placeLabels();
    Q_EMIT cameraChanged();
}

void OnViewValueSet::setActive(int index, Gizmo* handle)
{
    if (index < -1 || index >= count()) {
        index = -1;
    }
    // what a click on nothing checks for: a value made active meanwhile
    ++activations;
    // A value an expression drives is not typed in the view, nor one the
    // feature does not use now
    if (index >= 0
        && ((entries[index]->box && entries[index]->box->hasExpression())
            || entries[index]->hidden)) {
        index = -1;
    }
    if (typing >= 0 && typing != index) {
        endTyping(false);
    }
    const bool changed = index != active;
    active = index;
    activeHandle = nullptr;
    namedHandle = nullptr;
    if (active >= 0) {
        const auto& handles = entries[active]->handles;
        if (handle && std::find(handles.begin(), handles.end(), handle) != handles.end()) {
            activeHandle = handle;
            namedHandle = handle;
        }
        else if (!handles.empty()) {
            activeHandle = handles.front();
        }
    }
    highlight();
    showLabels();
    placeLabels();
    if (active >= 0) {
        focusView();
    }
    if (changed) {
        Q_EMIT activeChanged(active);
    }
    // a drag that made its handle active says so at its end (setupHandle())
    if (!holdAnnouncement) {
        announceHandle();
    }
}

int OnViewValueSet::getActive() const
{
    return active;
}

Gizmo* OnViewValueSet::getActiveHandle() const
{
    return active >= 0 ? activeHandle : nullptr;
}

int OnViewValueSet::getTyping() const
{
    return typing;
}

void OnViewValueSet::openMenuBelowButton()
{
    // The button's click: below the button, whatever handle is active -- at
    // the active handle it opened far from where the user clicked (entry
    // 173, the reporter 2026-10-19 14:09)
    if (!menuButton || !menuButton->isVisible()) {
        openMenu(nullptr, true);
        return;
    }
    openMenu(nullptr, false, menuButton->mapToGlobal(QPoint(0, menuButton->height())));
}

void OnViewValueSet::openMenu(Gizmo* handle, bool atPointer, std::optional<QPoint> at)
{
    if (!handle) {
        handle = getActiveHandle();
    }
    const int index = handle ? valueOf(handle) : active;
    QMenu menu(keyWidget);
    buildMenu(menu, handle);
    if (menu.isEmpty()) {
        return;
    }
    if (at) {
        menu.exec(*at);
        focusView();
        return;
    }
    // Opened by a click, where the pointer is; by a key, at the handle, or
    // below the menu button with no handle to stand by
    QPoint where = QCursor::pos();
    if (!atPointer && !handle && menuButton && menuButton->isVisible()) {
        where = menuButton->mapToGlobal(QPoint(0, menuButton->height()));
    }
    if (!atPointer && handle && index >= 0 && liveView() && keyWidget) {
        const auto& entry = entries[index];
        auto it = std::find(entry->handles.begin(), entry->handles.end(), handle);
        if (it != entry->handles.end()) {
            const Base::Vector3d& anchor = entry->anchors[std::distance(entry->handles.begin(), it)];
            const SbVec2s at = view->getPointOnViewport(
                SbVec3f(float(anchor.x), float(anchor.y), float(anchor.z)));
            where = keyWidget->mapToGlobal(view->toQPoint(at));
        }
    }
    menu.exec(where);
    focusView();
}

namespace
{
std::vector<OnViewValueSet::MenuExtension>& menuExtensions()
{
    static std::vector<OnViewValueSet::MenuExtension> extensions;
    return extensions;
}

/// A row of a menu that is a widget: a label and \a field, laid out as the
/// menu's text is
QWidgetAction* fieldRow(QMenu* menu, const QString& text, QWidget* field)
{
    auto action = new QWidgetAction(menu);
    auto row = new QWidget(menu);
    auto layout = new QHBoxLayout(row);
    layout->setContentsMargins(menu->style()->pixelMetric(QStyle::PM_MenuHMargin) + 24, 2, 8, 2);
    auto label = new QLabel(text, row);
    layout->addWidget(label);
    layout->addStretch();
    field->setParent(row);
    layout->addWidget(field);
    action->setDefaultWidget(row);
    return action;
}

/// A check box row of a menu
QWidgetAction* checkRow(QMenu* menu, const QString& text, QCheckBox*& box)
{
    auto action = new QWidgetAction(menu);
    auto row = new QWidget(menu);
    auto layout = new QHBoxLayout(row);
    layout->setContentsMargins(menu->style()->pixelMetric(QStyle::PM_MenuHMargin) + 4, 2, 8, 2);
    box = new QCheckBox(text, row);
    layout->addWidget(box);
    action->setDefaultWidget(row);
    return action;
}
}  // namespace

void OnViewValueSet::addMenuExtension(MenuExtension extension)
{
    menuExtensions().push_back(std::move(extension));
}

void OnViewValueSet::buildMenu(QMenu& menu, Gizmo* handle)
{
    const int index = handle ? valueOf(handle) : active;
    if (index >= 0 && index < count() && entries[index]->menu) {
        entries[index]->menu(menu, handle);
    }
    if (!menu.isEmpty()) {
        menu.addSeparator();
    }
    // The view's own, not a preference (8.5); after the menu has closed: a
    // handle hidden under the pointer while its menu runs is taken from it
    QAction* shown = menu.addAction(tr("Show handles"));
    shown->setCheckable(true);
    shown->setChecked(handlesShown);
    connect(shown, &QAction::toggled, this, [this](bool on) {
        QTimer::singleShot(0, this, [this, on]() {
            setHandlesShown(on);
        });
    });
    for (const auto& extension : menuExtensions()) {
        extension(*this, menu);
    }
    addSettingsMenu(menu);
}

void OnViewValueSet::addSettingsMenu(QMenu& menu)
{
    // The drag settings of Preferences > Part/Part Design > General, as
    // widgets written to the preference the moment they change (entry 171:
    // "change it takes effect immediately"); a widget in a menu does not
    // close it, so several can be set at once. Global for now
    // (docs/UserSettings.md: per user later, through these same accessors).
    QMenu* settings = menu.addMenu(tr("Settings"));

    QCheckBox* delayed = nullptr;
    settings->addAction(checkRow(settings, tr("Disable recompute while dragging"), delayed));
    // each named after its preference, which is what a test finds it by
    delayed->setObjectName(QStringLiteral("OnViewSettingDelayedGizmoUpdate"));
    delayed->setChecked(MiscParams::getDelayedGizmoUpdate());
    delayed->setToolTip(tr("Prevents the model from recalculating while manipulating draggers. "
                           "The shape updates only after release of the mouse button."));
    connect(delayed, &QCheckBox::toggled, [](bool on) {
        MiscParams::setDelayedGizmoUpdate(on);
    });

    // The step itself is the top row's (the step label, 8.9); here whether
    // a drag snaps to it, and the key that makes it a tenth
    QCheckBox* snap = nullptr;
    settings->addAction(checkRow(settings, tr("Snap to the step"), snap));
    snap->setObjectName(QStringLiteral("OnViewSettingEnableCoarseSnap"));
    snap->setChecked(MiscParams::getEnableCoarseSnap());
    snap->setToolTip(tr("Dragging a handle snaps its value to the step shown at the top of the "
                        "view. Off, a drag moves freely in tenths of the step. Turn it off to "
                        "place a handle by eye."));
    connect(snap, &QCheckBox::toggled, [](bool on) {
        MiscParams::setEnableCoarseSnap(on);
    });

    auto modifier = new QComboBox;
    modifier->setObjectName(QStringLiteral("OnViewSettingFineSnapModifier"));
    modifier->addItem(tr("Shift"), static_cast<int>(Qt::ShiftModifier));
    modifier->addItem(tr("Ctrl"), static_cast<int>(Qt::ControlModifier));
    modifier->setCurrentIndex(
        GizmoContainer::getFineSnapModifier() == Qt::ControlModifier ? 1 : 0);
    modifier->setToolTip(
        tr("Holding this key while dragging a handle snaps to a tenth of the step."));
    settings->addAction(fieldRow(settings, tr("Hold for a tenth of the step"), modifier));
    connect(modifier, qOverload<int>(&QComboBox::currentIndexChanged), [modifier](int i) {
        MiscParams::setFineSnapModifier(modifier->itemData(i).toInt());
    });

    // the values' labels' ground, the tree's item colour (entry 240): its
    // opacity, none by default, the labels shown taking it at once
    auto ground = new QSpinBox;
    ground->setObjectName(QStringLiteral("OnViewSettingLabelBackgroundOpacity"));
    ground->setRange(0, 100);
    ground->setSuffix(QStringLiteral(" %"));
    ground->setValue(groundOpacity());
    ground->setToolTip(tr("How opaque the ground under a value's label is, in the tree's "
                          "item colour; 0 for none"));
    settings->addAction(fieldRow(settings, tr("Label background opacity"), ground));
    connect(ground, qOverload<int>(&QSpinBox::valueChanged), this, [this](int v) {
        groundParams()->SetInt("OnViewLabelBackgroundOpacity", v);
        for (auto& entry : entries) {
            if (entry->label) {
                setGround(entry->label.get());
            }
        }
    });
}

int OnViewValueSet::menuButtonSide() const
{
    // as tall as a label: its text's height and a margin
    for (const auto& entry : entries) {
        if (entry->label) {
            const int h = labelTextSize(entry->label.get()).height();
            if (h > 0) {
                return h + 8;
            }
        }
    }
    return 24;
}

int OnViewValueSet::clearMiddle(int needed) const
{
    if (!keyWidget) {
        return -1;
    }
    const int middle = keyWidget->width() / 2;
    const QRegion covered = OverlayManager::instance()->covered(keyWidget);
    if (covered.isEmpty()) {
        return middle;
    }
    // Only the band the column stands in counts: an overlay lower down hides
    // none of it
    const QRect band(0, 0, keyWidget->width(), TopMargin * 2 + menuButtonSide());
    const QRect clear = (QRegion(band) - covered).boundingRect();
    if (clear.isEmpty() || clear.width() < needed) {
        return middle;
    }
    return clear.center().x();
}

void OnViewValueSet::placeMenuButton(int middle, int labelWidth)
{
    if (!menuButton || !keyWidget || middle < 0) {
        return;
    }
    const int side = menuButtonSide();
    // at the first top-middle label's left, centred with it; with none, at
    // the top middle itself
    const int x = labelWidth > 0 ? middle - labelWidth / 2 - 8 - side : middle - side / 2;
    menuButton->setGeometry(std::max(0, x), std::max(0, TopMargin - side / 2), side, side);
    menuButton->raise();
}

void OnViewValueSet::setHandlesShown(bool shown)
{
    if (handlesShown == shown) {
        return;
    }
    handlesShown = shown;
    for (const auto& entry : entries) {
        for (Gizmo* handle : entry->handles) {
            handle->setHiddenInView(!shown);
        }
    }
    // an active value with no handle to stand by has its label at the top
    // middle (8.5)
    showLabels();
    placeLabels();
}

bool OnViewValueSet::startTyping(int index, QKeyEvent* first)
{
    if (index < 0 || index >= count() || !liveView()) {
        return false;
    }
    auto& entry = entries[index];
    if (!entry->label || !entry->box || entry->box->hasExpression()) {
        return false;
    }
    endTyping(false);
    if (active != index) {
        setActive(index);
    }
    typing = index;
    EditableDatumLabel* label = entry->label.get();
    const Base::Quantity value = quantityOf(entry->box);
    typingStart = value.getValue();
    wheelRest = 0;
    wheelPos.reset();
    // An open label is one undo step, however far the wheel turns in it
    Q_EMIT stepBegun();
    // This set's filter on the label's box, ahead of the label's own: Enter,
    // Tab and Escape are handled here (takeLabelKey)
    label->startEdit(value.getValue(), this);
    label->setSpinboxValue(value.getValue(), value.getUnit());
    // Setting the value again unselected the number; selected, the first key
    // replaces it
    label->setFocusToSpinbox();

    // The key that closes the label is pressed in its box, and the focus is
    // back in the view by the time it is let go: its release is the view's
    // to ignore -- Escape's would leave the edit
    auto closedBy = [this](std::initializer_list<int> keys) {
        for (int k : keys) {
            if (std::find(takenKeys.begin(), takenKeys.end(), k) == takenKeys.end()) {
                takenKeys.push_back(k);
            }
        }
    };
    // Emptied: a default has no "no value of its own", the box keeps it
    typingConnections.push_back(
        connect(label, &EditableDatumLabel::parameterUnset, this, [this, closedBy]() {
            closedBy({Qt::Key_Return, Qt::Key_Enter, Qt::Key_Tab});
            endTyping(false);
        }));
    typingConnections.push_back(
        connect(label, &EditableDatumLabel::focusLost, this, [this]() {
            // Later: the focus may be going to what Enter or Tab opens. The
            // focus going elsewhere commits what was typed and closes the
            // label (the reporter, 10:13: "typed then click away without
            // enter will commit and dismiss").
            QTimer::singleShot(0, this, [this]() {
                if (typing >= 0) {
                    writeTyped();
                    endTyping(true);
                }
            });
        }));

    if (first) {
        label->sendKeyEvent(first);
    }
    return true;
}

void OnViewValueSet::commit(int index, double value)
{
    QPointer<QuantitySpinBox> box = entries[index]->box;
    // Written while the label is open: inside its step
    if (box) {
        value = std::clamp(value, box->minimum(), box->maximum());
        // The box's owner writes the property from here, as from the panel
        box->setValue(value);
    }
    endTyping(true);
    if (index < count()) {
        updateLabel(index);
    }
    focusView();
}

void OnViewValueSet::writeTyped()
{
    if (typing < 0 || typing >= count()) {
        return;
    }
    auto& entry = entries[typing];
    // What the label's box parsed as it was typed (isSet: something valid
    // was), in the value's own unit -- its text read again lost the unit
    if (!entry->label || !entry->box || !entry->label->isSet) {
        return;
    }
    const double value = std::clamp(entry->label->value, entry->box->minimum(),
                                    entry->box->maximum());
    if (value != entry->box->rawValue()) {
        // The box's owner writes the property from here, as from the panel
        entry->box->setValue(value);
    }
}

bool OnViewValueSet::takeLabelKey(QKeyEvent* event)
{
    const int key = event->key();
    auto taken = [this](int k) {
        if (std::find(takenKeys.begin(), takenKeys.end(), k) == takenKeys.end()) {
            takenKeys.push_back(k);
        }
    };
    if (stepTyping) {
        // The step label (8.9): Enter and Tab write the step and close it --
        // refused, it stays open with the step it had, selected; Escape
        // closes it as it was
        if (key == Qt::Key_Return || key == Qt::Key_Enter || key == Qt::Key_Tab
            || key == Qt::Key_Backtab) {
            taken(key);
            if (writeStepTyped()) {
                endStepTyping();
            }
            else if (Gizmo* handle = stepHandle(); handle && stepLabel) {
                const Base::Quantity step = stepQuantity(handle);
                stepLabel->setSpinboxValue(step.getValue(), step.getUnit());
                stepLabel->isSet = false;
                stepLabel->setFocusToSpinbox();
            }
            return true;
        }
        if (key == Qt::Key_Escape) {
            taken(key);
            endStepTyping();
            return true;
        }
        return false;
    }
    if (typing < 0 || typing >= count()) {
        return false;
    }
    if (key == Qt::Key_Return || key == Qt::Key_Enter) {
        // Committed and closed, the value still the active one (the user,
        // 2026-12-25: "I would expect the edit box to close"; it stayed open
        // from 2026-10-15 on, as asked for then). Open it stays only with
        // what was not taken as typed: no value, or one out of the range
        taken(key);
        auto& entry = entries[typing];
        if (!entry->label || !entry->label->hasValidInput()) {
            return true;
        }
        const bool typed = entry->label->isSet;
        const double asked = entry->label->value;
        writeTyped();
        // the owner's answer to the write may have closed it
        if (typing < 0 || typing >= count()) {
            return true;
        }
        QuantitySpinBox* box = entries[typing]->box;
        if (box && typed && (asked < box->minimum() || asked > box->maximum())) {
            const Base::Quantity value = box->value();
            entries[typing]->label->setSpinboxValue(value.getValue(), value.getUnit());
            entries[typing]->label->isSet = false;
            entries[typing]->label->setFocusToSpinbox();
            return true;
        }
        endTyping(true);
        return true;
    }
    if (key == Qt::Key_Escape) {
        // What was typed goes, and what the wheel wrote goes back: the step
        // is given up, as a drag's that is cancelled
        taken(key);
        wheelTimer.stop();
        QuantitySpinBox* box = entries[typing]->box;
        const bool back = box && box->rawValue() != typingStart;
        if (back) {
            box->setValue(typingStart);
        }
        endTyping(false, back);
        return true;
    }
    if (key == Qt::Key_Tab || key == Qt::Key_Backtab) {
        // Committed, closed, and on to the next value (10:13)
        const bool back = key == Qt::Key_Backtab || (event->modifiers() & Qt::ShiftModifier);
        taken(key);
        auto& label = entries[typing]->label;
        if (label && label->refusesInput()) {
            return true;
        }
        writeTyped();
        endTyping(true);
        moveActive(back);
        return true;
    }
    return false;
}

bool OnViewValueSet::wheelIsBoxs(const QPoint& globalPos)
{
    // The box stands by its handle and goes with it as the value changes, and
    // with the view as that zooms: a wheel that goes on with the pointer where
    // it was goes on where it went, or the second notch over the box zoomed
    if (!wheelPos || (globalPos - *wheelPos).manhattanLength() > 4) {
        const auto& label = entries[typing]->label;
        wheelOnBox = label && label->isBoxAt(globalPos);
        wheelPos = globalPos;
    }
    return wheelOnBox;
}

bool OnViewValueSet::takeLabelWheel(QWheelEvent* event)
{
    if (typing < 0 || typing >= count()) {
        return false;
    }
    auto& entry = entries[typing];
    if (!entry->label || !entry->box) {
        return false;
    }
    // Over the box the wheel is the box's, a part of a notch as well: the
    // view behind it does not zoom
    event->accept();
    const QPoint turned = event->angleDelta();
    wheelRest += turned.y() ? turned.y() : turned.x();
    const int notches = wheelRest / QWheelEvent::DefaultDeltasPerStep;
    if (!notches) {
        return true;
    }
    wheelRest -= notches * QWheelEvent::DefaultDeltasPerStep;
    // The step a drag of its handle snaps to, a tenth of it with the same key
    // held; a value with no handle here steps as its box in the panel does
    Gizmo* handle = stepHandle();
    double step = handle ? handle->dragStep() : entry->box->singleStep();
    if (event->modifiers() == GizmoContainer::getFineSnapModifier()) {
        step /= 10.0;
    }
    if (!(step > 0.0)) {
        return true;
    }
    // On to the multiples of the step, where a drag stops too: 10.3 goes to
    // 11 and to 10. On one already within what the numbers leave of it
    double value = entry->label->value;
    if (GizmoContainer::isCoarseSnapEnabled()) {
        const double at = value / step;
        const double slack = 1e-6;  // not `near`: a macro of windows.h
        value =
            ((notches > 0 ? std::floor(at + slack) : std::ceil(at - slack)) + notches) * step;
    }
    else {
        // "Snap to the step" off: as a drag then, a tenth of the step on from
        // where it is, and the key changes nothing
        value += notches * (handle ? handle->dragStep() : entry->box->singleStep()) / 10.0;
    }
    value = std::clamp(value, entry->box->minimum(), entry->box->maximum());
    entry->label->setSpinboxValue(value, entry->box->value().getUnit());
    entry->label->isSet = true;
    // Seen in the model while the box is open, but one write for the notches
    // that come while a recompute runs. With "Disable recompute while
    // dragging" it waits for Enter, Tab or the focus going elsewhere
    if (!MiscParams::getDelayedGizmoUpdate() && !wheelTimer.isActive()) {
        wheelTimer.start();
    }
    return true;
}

void OnViewValueSet::endTyping(bool keep, bool abort)
{
    wheelTimer.stop();
    for (const auto& connection : typingConnections) {
        disconnect(connection);
    }
    typingConnections.clear();
    const int index = typing;
    typing = -1;
    if (index < 0) {
        return;
    }
    // the label's step ends, open since startTyping()
    Q_EMIT stepEnded(abort);
    // A view with no widget keeps which entry has its keys itself: the
    // closed label's no longer, so the next key comes to this set again
    if (!keyWidget && liveView()) {
        view->onViewParameterFocused(nullptr);
    }
    if (index >= count()) {
        return;
    }
    if (auto& label = entries[index]->label) {
        if (label->isInEdit()) {
            label->stopEdit(keep);
        }
    }
    updateLabel(index);
    focusView();
}

Gizmo* OnViewValueSet::stepHandle() const
{
    // the active value's handle, shown in this view: what a drag here moves
    if (!handlesShown || active < 0 || active >= count() || !activeHandle) {
        return nullptr;
    }
    return activeHandle;
}

Base::Quantity OnViewValueSet::stepQuantity(Gizmo* handle) const
{
    const double step = handle->dragStep();
    switch (handle->stepKind()) {
        case Gizmo::StepKind::Length:
            return Base::Quantity(step, Base::Unit::Length);
        case Gizmo::StepKind::Angle:
            return Base::Quantity(step, Base::Unit::Angle);
        case Gizmo::StepKind::Own:
            break;
    }
    // the handle's own, in its value's unit: a surface's weight has none
    const QuantitySpinBox* box = active >= 0 && active < count() ? entries[active]->box.data()
                                                                 : nullptr;
    return Base::Quantity(step, box ? box->value().getUnit() : Base::Unit());
}

QString OnViewValueSet::stepLabelText() const
{
    Gizmo* handle = stepHandle();
    if (!handle) {
        return {};
    }
    // "Step 1 mm", not "Step 1.00 mm", as a value's label reads
    const QString step = trimTrailingZeros(
        QString::fromStdString(stepQuantity(handle).getUserString()), QLocale());
    QString text = tr("Step %1").arg(step);
    if (handle->stepFollowsZoom()) {
        text += QLatin1Char(' ') + tr("(zoom)");
    }
    return text;
}

void OnViewValueSet::makeStepLabel()
{
    if (stepLabel || !view) {
        return;
    }
    stepLabel = std::make_unique<EditableDatumLabel>(view, Base::Placement());
    stepLabel->setLabelType(SoDatumLabel::TEXT, EditableDatumLabel::Function::Dimensioning);
    stepLabel->setPoints(SbVec3f(0, 0, 0), SbVec3f(0, 0, 0));
    stepLabel->setPickable(true);
    setGround(stepLabel.get());
    setOutline(stepLabel.get());
    connect(stepLabel.get(), &EditableDatumLabel::clicked, this, [this]() {
        onStepClicked();
    });
}

void OnViewValueSet::updateStepLabel()
{
    if (!stepLabel) {
        return;
    }
    Gizmo* handle = stepHandle();
    if (!handle) {
        endStepTyping();
        if (stepLabel->isActive()) {
            stepLabel->deactivate();
        }
        return;
    }
    if (!stepLabel->isInEdit()) {
        // a handle's own step is not the user's to set: greyed
        const bool own = handle->stepKind() == Gizmo::StepKind::Own;
        stepLabel->setColor(onBackground(own ? SbColor(0.55F, 0.55F, 0.55F) : dimensionColor()));
        stepLabel->label->string = stepLabelText().toUtf8().constData();
    }
    if (!stepLabel->isActive()) {
        stepLabel->activate();
    }
}

void OnViewValueSet::onStepClicked()
{
    // a click on it is no click away from the active value (entry 159)
    ++activations;
    startStepTyping();
}

bool OnViewValueSet::startStepTyping()
{
    Gizmo* handle = stepHandle();
    if (!stepLabel || !stepLabel->isActive() || !handle
        || handle->stepKind() == Gizmo::StepKind::Own || !liveView()) {
        return false;
    }
    if (stepTyping) {
        return true;
    }
    // a value's open label is left as a click away leaves it: what was
    // typed in it written
    if (typing >= 0) {
        writeTyped();
        endTyping(true);
    }
    stepTyping = true;
    const Base::Quantity step = stepQuantity(handle);
    stepLabel->startEdit(step.getValue(), this);
    stepLabel->setSpinboxValue(step.getValue(), step.getUnit());
    // what is typed from here: the step shown is not typed (isSet)
    stepLabel->isSet = false;
    stepLabel->setFocusToSpinbox();
    // the key that closes it is let go in the view: its release is taken
    auto closedBy = [this](std::initializer_list<int> keys) {
        for (int k : keys) {
            if (std::find(takenKeys.begin(), takenKeys.end(), k) == takenKeys.end()) {
                takenKeys.push_back(k);
            }
        }
    };
    // Emptied: a length step follows the zoom again
    stepTypingConnections.push_back(connect(
        stepLabel.get(), &EditableDatumLabel::parameterUnset, this, [this, closedBy]() {
            closedBy({Qt::Key_Return, Qt::Key_Enter, Qt::Key_Tab});
            Gizmo* handle = stepHandle();
            if (handle && handle->stepKind() == Gizmo::StepKind::Length) {
                followZoom();
            }
            endStepTyping();
        }));
    // The focus going elsewhere writes what was typed, as a value's label
    stepTypingConnections.push_back(
        connect(stepLabel.get(), &EditableDatumLabel::focusLost, this, [this]() {
            QTimer::singleShot(0, this, [this]() {
                if (stepTyping) {
                    writeStepTyped();
                    endStepTyping();
                }
            });
        }));
    placeLabels();
    return true;
}

bool OnViewValueSet::writeStepTyped()
{
    Gizmo* handle = stepHandle();
    if (!stepLabel || !handle || handle->stepKind() == Gizmo::StepKind::Own) {
        return true;
    }
    if (stepLabel->getText().trimmed().isEmpty()) {
        // emptied: a length step follows the zoom again
        if (handle->stepKind() == Gizmo::StepKind::Length) {
            followZoom();
            return true;
        }
        return false;
    }
    // What the label's box parsed as it was typed (isSet), as a value's
    // label reads it (writeTyped()): nothing typed, nothing to write
    if (!stepLabel->isSet) {
        return true;
    }
    // In base units, mm and deg, whatever unit it was typed in. No step is 0
    // or less: refused, nothing written (an absurd one is the user's).
    const double step = stepLabel->value;
    if (!(step > 0.0)) {
        return false;
    }
    if (handle->stepKind() == Gizmo::StepKind::Length) {
        MiscParams::setLinearDragStep(step);
    }
    else {
        MiscParams::setAngularDragStep(step);
    }
    return true;
}

void OnViewValueSet::endStepTyping()
{
    for (const auto& connection : stepTypingConnections) {
        disconnect(connection);
    }
    stepTypingConnections.clear();
    if (!stepTyping) {
        return;
    }
    stepTyping = false;
    if (!keyWidget && liveView()) {
        view->onViewParameterFocused(nullptr);
    }
    // the preference is written already (writeStepTyped()): the label shows
    // it from there
    if (stepLabel && stepLabel->isInEdit()) {
        stepLabel->stopEdit(false);
    }
    updateStepLabel();
    placeLabels();
    focusView();
}

void OnViewValueSet::followZoom()
{
    MiscParams::setLinearDragStep(0.0);
    if (!stepTyping) {
        updateStepLabel();
        placeLabels();
    }
}

void OnViewValueSet::openStepMenu(const QPoint& globalPos)
{
    Gizmo* handle = stepHandle();
    if (!handle || handle->stepKind() == Gizmo::StepKind::Own) {
        return;
    }
    QMenu menu(keyWidget);
    menu.setObjectName(QStringLiteral("OnViewStepMenu"));
    // after the menu has closed: typing takes the focus
    QAction* type = menu.addAction(tr("Type a step"));
    connect(type, &QAction::triggered, this, [this]() {
        QTimer::singleShot(0, this, [this]() {
            startStepTyping();
        });
    });
    if (handle->stepKind() == Gizmo::StepKind::Length) {
        QAction* follow = menu.addAction(tr("Follow zoom"));
        follow->setCheckable(true);
        follow->setChecked(handle->stepFollowsZoom());
        follow->setToolTip(tr("The step follows the zoom: finer as you zoom in, coarser as you "
                              "zoom out."));
        // pinned it is the typed step's; following, a typed step pins it
        follow->setEnabled(!handle->stepFollowsZoom());
        connect(follow, &QAction::triggered, this, [this]() {
            followZoom();
        });
    }
    menu.exec(globalPos);
}

void OnViewValueSet::focusView()
{
    if (liveView() && keyWidget && !keyWidget->hasFocus()) {
        view->setFocusToView();
    }
}

void OnViewValueSet::onLabelClicked(EditableDatumLabel* label)
{
    for (int i = 0; i < count(); ++i) {
        auto& entry = entries[i];
        if (entry->label.get() != label) {
            continue;
        }
        if (entry->box && entry->box->hasExpression()) {
            // its expression is where it is changed: the panel's box shows it
            entry->box->setFocus();
            entry->box->selectAll();
            return;
        }
        if (typing != i) {
            startTyping(i);
        }
        return;
    }
}

void OnViewValueSet::moveActive(bool back)
{
    // from none to the first or the last; each value an expression drives is
    // passed over
    int index = active;
    for (int tries = 0; tries < count(); ++tries) {
        if (index < 0) {
            index = back ? count() - 1 : 0;
        }
        else {
            index = (index + (back ? count() - 1 : 1)) % count();
        }
        if (entries[index]->box && !entries[index]->box->hasExpression()
            && !entries[index]->hidden) {
            setActive(index);
            return;
        }
    }
}

bool OnViewValueSet::takeKey(QKeyEvent* event, bool overrideOnly)
{
    // An open label's box has the keys itself
    if (typing >= 0 || entries.empty()) {
        return false;
    }
    const int key = event->key();
    const bool plain = !(event->modifiers()
                         & (Qt::ControlModifier | Qt::AltModifier | Qt::MetaModifier));
    if ((key == Qt::Key_Tab || key == Qt::Key_Backtab) && plain) {
        if (overrideOnly) {
            return true;
        }
        moveActive(key == Qt::Key_Backtab || (event->modifiers() & Qt::ShiftModifier));
        return true;
    }
    // Space: the edit's menu (docs/OnViewValueEditing.md 8.2) -- the active
    // handle's, as a right click on it opens it, or with no active value
    // the menu button's. In an edit with values Space no longer toggles
    // visibility.
    if (key == Qt::Key_Space && plain) {
        if (!overrideOnly) {
            // after the key: the menu runs a loop of its own
            QTimer::singleShot(0, this, [this]() {
                openMenu();
            });
        }
        return true;
    }
    if (active < 0) {
        return false;
    }
    if (key == Qt::Key_Escape && plain) {
        if (!overrideOnly) {
            setActive(-1);
        }
        return true;
    }
    if ((key == Qt::Key_Return || key == Qt::Key_Enter) && plain) {
        if (!overrideOnly) {
            startTyping(active);
        }
        return true;
    }
    if (startsNumber(event)) {
        if (!overrideOnly) {
            startTyping(active, event);
        }
        return true;
    }
    return false;
}

bool OnViewValueSet::eventFilter(QObject* watched, QEvent* event)
{
    // The open label's box: Enter, Tab and Escape are this set's, ahead of
    // the label (it is the only box this set watches)
    if (watched != keyWidget && (typing >= 0 || stepTyping)
        && qobject_cast<QuantitySpinBox*>(watched)) {
        if (event->type() == QEvent::ShortcutOverride) {
            const int key = static_cast<QKeyEvent*>(event)->key();
            if (key == Qt::Key_Return || key == Qt::Key_Enter || key == Qt::Key_Escape
                || key == Qt::Key_Tab || key == Qt::Key_Backtab) {
                event->accept();
                return true;
            }
        }
        else if (event->type() == QEvent::KeyPress
                 && takeLabelKey(static_cast<QKeyEvent*>(event))) {
            return true;
        }
        return QObject::eventFilter(watched, event);
    }
    // The wheel over the open label's box, which lets the pointer through: the
    // box's, not the view's
    if (watched == keyWidget && typing >= 0 && typing < count()
        && event->type() == QEvent::Wheel) {
        auto wheel = static_cast<QWheelEvent*>(event);
        if (wheelIsBoxs(wheel->globalPosition().toPoint()) && takeLabelWheel(wheel)) {
            return true;
        }
    }
    if (watched == keyWidget && dragHandle) {
        // During a drag Esc or another mouse button cancels it, the value back
        // to where it began (entry 136); the key and the button are taken,
        // so neither leaves the edit nor opens a menu
        if (event->type() == QEvent::KeyPress
            && static_cast<QKeyEvent*>(event)->key() == Qt::Key_Escape) {
            if (std::find(takenKeys.begin(), takenKeys.end(), int(Qt::Key_Escape))
                == takenKeys.end()) {
                takenKeys.push_back(Qt::Key_Escape);
            }
            dragHandle->cancelDrag();
            return true;
        }
        if (event->type() == QEvent::MouseButtonPress
            && static_cast<QMouseEvent*>(event)->button() != Qt::LeftButton) {
            cancelButton = static_cast<QMouseEvent*>(event)->button();
            dragHandle->cancelDrag();
            return true;
        }
    }
    if (watched == keyWidget && cancelButton && event->type() == QEvent::MouseButtonRelease
        && static_cast<QMouseEvent*>(event)->button() == cancelButton) {
        cancelButton = 0;
        return true;
    }
    // A right click on the step label: its menu (8.9), not the view's
    if (watched == keyWidget && !dragHandle && event->type() == QEvent::MouseButtonPress
        && static_cast<QMouseEvent*>(event)->button() == Qt::RightButton) {
        Gizmo* handle = stepHandle();
        stepRightPress = stepLabel && stepLabel->isActive() && stepLabel->isHovered() && handle
            && handle->stepKind() != Gizmo::StepKind::Own;
        if (stepRightPress) {
            return true;
        }
    }
    if (watched == keyWidget && stepRightPress && event->type() == QEvent::MouseButtonRelease
        && static_cast<QMouseEvent*>(event)->button() == Qt::RightButton) {
        stepRightPress = false;
        const QPoint at = static_cast<QMouseEvent*>(event)->globalPosition().toPoint();
        // after the event: the menu runs a loop of its own
        QTimer::singleShot(0, this, [this, at]() {
            openStepMenu(at);
        });
        return true;
    }
    // A right click on a handle: its menu (entry 135), not the view's
    if (watched == keyWidget && !dragHandle && event->type() == QEvent::MouseButtonPress
        && static_cast<QMouseEvent*>(event)->button() == Qt::RightButton) {
        rightPressHandle = nullptr;
        rightPressFromHover = false;
        for (const auto& entry : entries) {
            for (Gizmo* handle : entry->handles) {
                if (handle->isHovered()) {
                    rightPressHandle = handle;
                }
            }
        }
        // on no handle: on what one stands for -- a preview face, the edge
        // or face under it (entry 202 (b)) -- that handle's menu
        if (!rightPressHandle && hoverHandleProvider) {
            Gizmo* handle = hoverHandleProvider();
            if (handle && valueOf(handle) >= 0) {
                rightPressHandle = handle;
                rightPressFromHover = true;
                rightPressPos = static_cast<QMouseEvent*>(event)->position().toPoint();
            }
        }
        if (rightPressHandle) {
            return true;
        }
    }
    if (watched == keyWidget && rightPressHandle && event->type() == QEvent::MouseButtonRelease
        && static_cast<QMouseEvent*>(event)->button() == Qt::RightButton) {
        Gizmo* handle = rightPressHandle;
        const bool fromHover = rightPressFromHover;
        rightPressHandle = nullptr;
        rightPressFromHover = false;
        // still over what was pressed on: the handle, or for what a handle
        // stands for, where the press was (the press itself may take the
        // pre-selection away)
        const bool still = fromHover
            ? (static_cast<QMouseEvent*>(event)->position().toPoint() - rightPressPos)
                      .manhattanLength()
                  <= 4
            : handle->isHovered();
        if (valueOf(handle) >= 0 && still) {
            // after the event: the menu runs a loop of its own
            QTimer::singleShot(0, this, [this, handle]() {
                if (valueOf(handle) >= 0) {
                    handle->openMenu();
                }
            });
        }
        return true;
    }
    // A click anywhere but on a handle -- on nothing, or picking anything
    // else -- leaves no value active (entry 159, the reporter 2026-10-16
    // 10:37, and 2026-10-19 15:18 and 15:21: "click picking anything else
    // should also clear the active handle"); what it picks is selected as
    // usual. Only a click: a press that moves is the camera's. Looked at
    // after the scene had the release, and only if nothing was made active
    // meanwhile -- a click on a handle or on a label makes its value active.
    if (watched == keyWidget && !dragHandle && event->type() == QEvent::MouseButtonPress
        && static_cast<QMouseEvent*>(event)->button() == Qt::LeftButton) {
        clickMayClear = false;
        if (active >= 0) {
            bool overHandle = false;
            for (const auto& entry : entries) {
                for (Gizmo* handle : entry->handles) {
                    overHandle = overHandle || handle->isHovered();
                }
            }
            if (!overHandle) {
                clickMayClear = true;
                clickPos = static_cast<QMouseEvent*>(event)->globalPosition().toPoint();
                clickActivations = activations;
            }
        }
    }
    if (watched == keyWidget && clickMayClear && event->type() == QEvent::MouseButtonRelease
        && static_cast<QMouseEvent*>(event)->button() == Qt::LeftButton) {
        clickMayClear = false;
        const QPoint at = static_cast<QMouseEvent*>(event)->globalPosition().toPoint();
        if ((at - clickPos).manhattanLength() <= QApplication::startDragDistance()) {
            const int before = clickActivations;
            QTimer::singleShot(0, this, [this, before]() {
                if (activations == before && active >= 0 && typing < 0 && !stepTyping
                    && !dragHandle) {
                    setActive(-1);
                }
            });
        }
    }
    if (watched == keyWidget && event->type() == QEvent::Resize) {
        // the column and the menu button stand by the view's middle
        QTimer::singleShot(0, this, [this]() {
            placeLabels();
        });
    }
    // Enter held down: it closed the label, and its repeats, which come to the
    // view now, would open it again
    if (watched == keyWidget
        && (event->type() == QEvent::ShortcutOverride || event->type() == QEvent::KeyPress)) {
        auto ke = static_cast<QKeyEvent*>(event);
        if (ke->isAutoRepeat() && (ke->key() == Qt::Key_Return || ke->key() == Qt::Key_Enter)
            && std::find(takenKeys.begin(), takenKeys.end(), ke->key()) != takenKeys.end()) {
            event->accept();
            return true;
        }
    }
    if (watched == keyWidget) {
        switch (event->type()) {
            case QEvent::ShortcutOverride:
                // A key taken here is not a shortcut: digits change the view
                // and Space toggles visibility otherwise
                if (takeKey(static_cast<QKeyEvent*>(event), true)) {
                    event->accept();
                    return true;
                }
                break;
            case QEvent::KeyPress: {
                auto ke = static_cast<QKeyEvent*>(event);
                if (!ke->isAutoRepeat()) {
                    // a fresh press: whatever release was waiting is gone
                    takenKeys.erase(std::remove(takenKeys.begin(), takenKeys.end(), ke->key()),
                                    takenKeys.end());
                }
                if (takeKey(ke, false)) {
                    if (std::find(takenKeys.begin(), takenKeys.end(), ke->key())
                        == takenKeys.end()) {
                        takenKeys.push_back(ke->key());
                    }
                    return true;
                }
                break;
            }
            case QEvent::KeyRelease: {
                // the release of a key taken on its press is not the view's
                auto ke = static_cast<QKeyEvent*>(event);
                auto it = std::find(takenKeys.begin(), takenKeys.end(), ke->key());
                if (it != takenKeys.end()) {
                    if (!ke->isAutoRepeat()) {
                        takenKeys.erase(it);
                    }
                    return true;
                }
                break;
            }
            case QEvent::Resize:
                // the top middle moved
                QTimer::singleShot(0, this, [this]() {
                    placeLabels();
                });
                break;
            default:
                break;
        }
    }
    return QObject::eventFilter(watched, event);
}

#include "moc_OnViewValue.cpp"
