// SPDX-License-Identifier: LGPL-2.1-or-later
/****************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
 *                                                                          *
 *   This file is part of FreeCAD.                                          *
 *                                                                          *
 *   FreeCAD is free software: you can redistribute it and/or modify it     *
 *   under the terms of the GNU Lesser General Public License as            *
 *   published by the Free Software Foundation, either version 2.1 of the   *
 *   License, or (at your option) any later version.                        *
 *                                                                          *
 ****************************************************************************/

#ifndef GUI_CONTROLROW_H
#define GUI_CONTROLROW_H

#include <map>
#include <set>
#include <vector>

#include <QPointer>
#include <QWidget>

class QAbstractButton;
class QFrame;
class QToolButton;

namespace Gui
{

/** A dock's row of controls that never leaves a control out of reach.
 *
 * Laid out flat in a QHBoxLayout, such a row is the dock's minimum width:
 * the Animation timeline's (some twenty widgets) asked for 1446 px and the
 * Transaction log's branch row for 1045, and docked side by side the main
 * window asked for 3000 px on a 1920 screen (docs/SmokeTesting.md, step 1).
 * So the row asks for little. Where it is narrower than its controls, those
 * that do not fit -- from the end, a label with the control after it -- are
 * hidden and a button at the row's end opens them in a popup: the controls
 * themselves, so what they show and do is theirs, put back in their places
 * when the popup closes (363). It used to scroll sideways, and as an
 * overlay its scroll bar was the overlay's, hidden at rest: the controls
 * past the edge were out of sight with nothing to say so.
 *
 * Where everything fits the row is as it was: no button, the controls laid
 * out by their own layout, the row as high as they are. A control its owner
 * hides stays hidden, in the row and out of the popup.
 *
 * A label with the dynamic property AloneProperty, set before setWidget(), is
 * none of the control after it: it is shown or hidden by itself.
 *
 *   auto row = new ControlRow(parent);
 *   auto inner = new QWidget(row);
 *   auto bar = new QHBoxLayout(inner);   // the controls, as before
 *   row->setWidget(inner);
 */
class ControlRow: public QWidget
{
public:
    explicit ControlRow(QWidget* parent);
    ~ControlRow() override;

    static const char* AloneProperty;

    void setWidget(QWidget* inner);
    /// Judge what fits by the least width of each control, not by the width it
    /// asks for: for controls that can be drawn narrower. Before setWidget().
    void setControlsShrink(bool on)
    {
        shrinks = on;
    }
    /** Have the button tell that `control` is on while it is hidden: it is
     * drawn pressed, and its tooltip begins with `says`. For a control whose
     * being on has to be seen (a comparison drawn over the model).
     */
    void tellWhenOn(QAbstractButton* control, const QString& says);
    QWidget* widget() const
    {
        return inner;
    }

    QSize sizeHint() const override;
    QSize minimumSizeHint() const override;

protected:
    void resizeEvent(QResizeEvent* event) override;
    bool eventFilter(QObject* watched, QEvent* event) override;

private:
    void watch(QWidget* child);
    int rowHeight() const;
    void relayout();
    void scheduleRelayout();
    void place();
    void openPopup();
    void closePopup();
    void markMore();

    QWidget* inner = nullptr;
    QToolButton* more = nullptr;
    QPointer<QFrame> popup;
    // hidden by the row for want of room, in their order
    std::vector<QPointer<QWidget>> overflowed;
    // hidden by their owner: not the row's to show
    std::set<QWidget*> ownerHidden;
    /// Each control's height as the row's layout takes it, the last time it
    /// was shown (register 651): a control the row hides measures 0 there
    mutable std::map<QWidget*, int> layoutHeights;
    // in the popup, with where they stood in the row's layout
    struct Moved
    {
        QPointer<QWidget> widget;
        int index;
    };
    std::vector<Moved> moved;
    QPointer<QAbstractButton> told;
    QString toldText;
    bool shrinks = false;
    bool busy = false;
    bool pending = false;
    bool focusWasIn = false;
};

}  // namespace Gui

#endif  // GUI_CONTROLROW_H
