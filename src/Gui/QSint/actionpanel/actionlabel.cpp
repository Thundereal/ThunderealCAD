/***************************************************************************
 *                                                                         *
 *   Copyright: https://code.google.com/p/qsint/                           *
 *   License:   LGPL                                                       *
 *                                                                         *
 ***************************************************************************/

#include "actionlabel.h"

#include <QApplication>
#include <QHelpEvent>
#include <QStyleOptionToolButton>
#include <QStylePainter>
#include <QToolTip>


namespace QSint
{


const char* ActionLabelStyle =
    "QSint--ActionLabel[class='action'] {"
        "background-color: transparent;"
        "border: 1px solid transparent;"
        "color: #0033ff;"
        "text-align: left;"
        "font: 11px;"
    "}"

    "QSint--ActionLabel[class='action']:!enabled {"
        "color: #999999;"
    "}"

    "QSint--ActionLabel[class='action']:hover {"
        "color: #0099ff;"
        "text-decoration: underline;"
    "}"

    "QSint--ActionLabel[class='action']:focus {"
        "border: 1px dotted black;"
    "}"

    "QSint--ActionLabel[class='action']:on {"
        "background-color: #ddeeff;"
        "color: #006600;"
    "}"
;


ActionLabel::ActionLabel(QWidget *parent) :
    QToolButton(parent)
{
    init();
}

ActionLabel::ActionLabel(QAction *action, QWidget *parent) :
    QToolButton(parent)
{
    init();

    setDefaultAction(action);
}

void ActionLabel::init()
{
    setProperty("class", "action");

    setCursor(Qt::PointingHandCursor);

    setToolButtonStyle(Qt::ToolButtonTextBesideIcon);

    setStyleSheet(QString(ActionLabelStyle));

    setSizePolicy(QSizePolicy::Preferred, QSizePolicy::Preferred);

    setFocusPolicy(Qt::StrongFocus);
}

QSize ActionLabel::sizeHint() const
{
    QString s(text());
    if (s.isEmpty())
        s = QStringLiteral("XXXX");
    return hintFor(s);
}

QSize ActionLabel::hintFor(const QString &s) const
{
    ensurePolished();

    int w = 0, h = 0;

    QStyleOptionToolButton opt;
    initStyleOption(&opt);

    QFontMetrics fm = fontMetrics();
    QSize sz = fm.size(Qt::TextShowMnemonic, s);
    w += sz.width();
    h = qMax(h, sz.height());
    opt.rect.setSize(QSize(w, h)); // PM_MenuButtonIndicator depends on the height

    if (!icon().isNull()) {
        int ih = opt.iconSize.height();
        int iw = opt.iconSize.width() + 4;
        w += iw;
        h = qMax(h, ih);
    }

    if (menu())
        w += style()->pixelMetric(QStyle::PM_MenuButtonIndicator, &opt, this);

    h += 4;
    w += 8;

    QSize sizeHint = style()->sizeFromContents(QStyle::CT_PushButton, &opt, QSize(w, h), this);

    return sizeHint;
}

QSize ActionLabel::minimumSizeHint() const
{
    // The text's first letter and an ellipsis: a task box asks only for what
    // its layout needs, and narrower than its text a title or an entry
    // elides it (shownText()) rather than being cut, or the panel scrolled
    // across (register 771: Draft's "Modify Objects" in a 150 px Combo View)
    QString s(text());
    s.remove(QLatin1Char('&'));
    if (s.isEmpty())
        return sizeHint();
    const QString least = s.left(1) + QChar(0x2026);
    QSize hint = hintFor(least);
    // A style may give a push button a least width of its own (macOS), which
    // is not the label's: what is added around the whole text, as shownText()
    // counts it, is enough around the short one
    QFontMetrics fm = fontMetrics();
    const int around = hintFor(s).width() - fm.size(Qt::TextShowMnemonic, s).width();
    hint.setWidth(qMin(hint.width(), around + fm.size(Qt::TextShowMnemonic, least).width()));
    return hint;
}

QString ActionLabel::shownText() const
{
    const QString s(text());
    if (s.isEmpty())
        return s;
    QFontMetrics fm = fontMetrics();
    const int full = fm.size(Qt::TextShowMnemonic, s).width();
    // what the label adds around its text, as sizeHint() adds it
    const int room = width() - (hintFor(s).width() - full);
    if (room >= full)
        return s;
    return fm.elidedText(s, Qt::ElideRight, qMax(room, 0), Qt::TextShowMnemonic);
}

void ActionLabel::paintEvent(QPaintEvent *)
{
    // QToolButton::paintEvent(), the text elided to the width
    QStylePainter p(this);
    QStyleOptionToolButton opt;
    initStyleOption(&opt);
    opt.text = shownText();
    p.drawComplexControl(QStyle::CC_ToolButton, opt);
}

bool ActionLabel::event(QEvent *e)
{
    // An elided title with no tool tip of its own shows its whole text
    if (e->type() == QEvent::ToolTip && toolTip().isEmpty()) {
        const QString s = shownText();
        if (s != text()) {
            QString whole(text());
            whole.remove(QLatin1Char('&'));
            QToolTip::showText(static_cast<QHelpEvent*>(e)->globalPos(), whole, this);
            return true;
        }
    }
    return QToolButton::event(e);
}


} // namespace

