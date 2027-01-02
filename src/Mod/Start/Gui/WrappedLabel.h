// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef FREECAD_START_WRAPPEDLABEL_H
#define FREECAD_START_WRAPPEDLABEL_H

#include <algorithm>

#include <QEvent>
#include <QLabel>

namespace StartGui
{

/** A text that goes into several lines where its page is narrow.
 *
 * A scroll area asks for the least size and not for the height at a width, which would
 * cut such a text: the height it takes at its width is made its least one.
 */
class WrappedLabel: public QLabel
{
public:
    explicit WrappedLabel(QWidget* parent = nullptr)
        : QLabel(parent)
    {
        setWordWrap(true);
    }

    void setWrappedText(const QString& text)
    {
        // Rich text takes its link's color as it is set, and the same text set again is
        // passed over
        clear();
        setText(text);
        fit();
    }

    /// The height a label's text takes at a width. Asked with a least height set, it
    /// answers no less than that
    static int heightAt(QLabel* label, int width)
    {
        label->setMinimumHeight(0);
        return label->heightForWidth(width);
    }

protected:
    void resizeEvent(QResizeEvent* event) override
    {
        QLabel::resizeEvent(event);
        fit();
    }

    void changeEvent(QEvent* event) override
    {
        QLabel::changeEvent(event);
        if (event->type() == QEvent::FontChange || event->type() == QEvent::StyleChange) {
            fit();
        }
    }

private:
    void fit()
    {
        setMinimumHeight(std::max(0, heightAt(this, width())));
    }
};

}  // namespace StartGui

#endif  // FREECAD_START_WRAPPEDLABEL_H
